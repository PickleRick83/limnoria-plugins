"""Bounded OpenRouter client and in-memory IRC conversation state."""
import datetime
import json
import math
import re
import stat
import threading
import time
import unicodedata
from collections import OrderedDict, deque
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, HTTPRedirectHandler

BASE = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openrouter/free"
OLD_PERSONALITY = "You are a friendly, knowledgeable IRC assistant. Give accurate, concise, plain-text replies in no more than four short sentences. Admit uncertainty. You cannot execute commands or access the IRC server."
PREVIOUS_PERSONALITY = "You are a friendly, knowledgeable IRC assistant. Give accurate, helpful plain-text answers. Admit uncertainty. You cannot execute commands or access the IRC server."
DEFAULT_PERSONALITY = "You are a friendly IRC conversation partner with strong technical knowledge, especially engineering, Linux, networking and programming. Be precise for technical questions, and relaxed, natural and friendly in casual conversation. Admit uncertainty; never claim to execute commands or access the IRC server."
LENGTHS = {"short": (1, 3, 512), "normal": (4, 7, 1024), "detailed": (10, 12, 2048)}

class AIError(Exception):
    pass

class AccessDenied(AIError):
    pass

class Limited(AIError):
    def __init__(self, message, seconds=60):
        super().__init__(message)
        self.seconds = seconds

def key_from_file(path):
    try:
        path = Path(path)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077:
            raise AIError("API key file must be a private regular file (chmod 600).")
        if info.st_size > 4096:
            raise AIError("Invalid API key file.")
        key = path.read_text(encoding="utf-8").strip()
        if not key or any(c.isspace() or ord(c) < 33 or ord(c) > 126 for c in key):
            raise AIError("Invalid API key file.")
        return key
    except (OSError, UnicodeError):
        raise AIError("OpenRouter key unavailable; contact the bot owner.") from None

def validate_model(value):
    value = str(value).strip()
    if value == "openrouter/free" or re.fullmatch(r"@preset/[A-Za-z0-9_-]{1,100}", value):
        return value
    if re.fullmatch(r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+:free", value):
        return value
    raise AIError("Only a free model, openrouter/free, or an owner-configured preset is supported.")

def clean(value, max_chars=2000):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(" " if c.isspace() else c for c in value[:max_chars]
                           if c.isspace() or not unicodedata.category(c).startswith("C")).split())

def bounded_text(value, byte_limit):
    return value.encode("utf-8")[:byte_limit].decode("utf-8", "ignore")

def clean_answer(value, max_chars=10000):
    """Remove protocol/control characters without losing useful line breaks."""
    if not isinstance(value, str):
        return ""
    value = value[:max_chars].replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(c if c == "\n" or not unicodedata.category(c).startswith("C")
                    else (" " if c == "\t" else "") for c in value)
    return "\n".join(" ".join(line.split()) for line in value.split("\n") if line.strip()).strip()

def irc_lines(value, limit=240, max_lines=12):
    value = clean_answer(value)
    if not value:
        return []
    # Preserve authored lines. If the model returns a single prose paragraph,
    # use sentence boundaries as natural IRC breaks rather than one giant line.
    paragraphs = value.split("\n")
    if len(paragraphs) == 1 and len(value) > 300:
        paragraphs = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", value)
    lines = []
    for paragraph in paragraphs:
        remaining = paragraph
        while remaining:
            if len(lines) == max_lines:
                lines[-1] = bounded_text(lines[-1], limit-3).rstrip() + "..."
                return lines
            commandlike = remaining.startswith(("!", ".", "/", "@"))
            part = bounded_text(remaining, limit-2 if commandlike else limit)
            if len(part) < len(remaining) and " " in part:
                part = part.rsplit(" ", 1)[0]
            if not part:
                break
            remaining = remaining[len(part):].lstrip()
            # Quoted IRC commands must never appear as executable relay commands.
            if commandlike:
                part = "> " + part
            lines.append(part)
    return lines

def system_prompt(personality, max_lines=12, length="detailed"):
    personality = clean(personality, 1000)
    if not personality or personality in (OLD_PERSONALITY, PREVIOUS_PERSONALITY):
        personality = DEFAULT_PERSONALITY
    low, high, _ = LENGTHS[length]
    high = min(high, max_lines)
    low = min(low, high)
    return personality + (f" For substantial questions answer in about {low} to {high} "
        "meaningful short lines, with an actual newline between points. Be specific, cover the main details, "
        "and do not add a bot label or repeat the question. Simple greetings or yes/no questions may be brief. "
        "Continue from previously supplied conversation context when relevant.")

def length_settings(length, max_lines, max_tokens):
    if length not in LENGTHS:
        raise AIError("Choose short, normal or detailed.")
    _, high, tokens = LENGTHS[length]
    return max(1, min(high, max(1, min(15, int(max_lines))))), max(64, min(tokens, int(max_tokens), 4096))

def addressed_prompt(text, nick):
    """Only explicit nick: or nick, prefix; never general channel traffic."""
    if not isinstance(text, str) or not nick:
        return None
    m = re.match(r"^" + re.escape(nick) + r"[:,]\s+(.+)$", text, re.I)
    if not m:
        return None
    prompt = m.group(1).strip()
    if not prompt or prompt.startswith(("!", ".", "/", "@", "\x01")):
        return None
    return prompt

def conversational_question(prompt):
    """Conservative pre-dispatch match for clearly phrased natural questions."""
    if not isinstance(prompt, str):
        return False
    return bool(re.match(
        r"^(?:(?:do|does|did|can|could|would|will|should|may|might|have|has|had|are|were|is|was)\s+"
        r"(?:you|i|we|they|he|she|it|there|this|that)\b|"
        r"(?:what|who|where|when|why|how|which)\s+(?:is|are|was|were|do|does|did|can|could|would|will|should|"
        r"have|has|had|about|much|many|long|far|often|come)\b|"
        r"(?:tell|show|teach|give|help|explain|describe|recommend|remind)\s+(?:me|us)\b)",
        prompt, re.I))

def trim_context(messages, turns=12, byte_budget=20000):
    # Retain complete user/assistant pairs newest first; cap context by bytes.
    selected = []
    used = 0
    turns = max(1, min(15, int(turns)))
    for i in range(len(messages)-2, -1, -2):
        pair = messages[i:i+2]
        if len(pair) != 2 or pair[0].get("role") != "user" or pair[1].get("role") != "assistant":
            break
        size = sum(len(m["content"].encode("utf-8")) for m in pair)
        if len(selected) >= turns*2 or used+size > byte_budget:
            break
        selected = pair + selected
        used += size
    return selected

def generation_prompt(cmd, tail, query):
    if cmd in ("chat", "once", "explain", "code"):
        if not tail:
            raise AIError("Enter a message after ai " + cmd + ".")
        if cmd == "explain":
            return "Explain in helpful detail: " + tail, True
        if cmd == "code":
            return "Explain this programming question in helpful detail; do not execute code: " + tail, True
        return tail, cmd != "once"
    return query, True

def count(value):
    return value if type(value) is int and 0 <= value <= 10**12 else 0

def number(value):
    return value if type(value) in (int, float) and 0 <= value <= 1e12 and math.isfinite(value) else None

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class OpenRouter:
    def __init__(self, key_path, request=None):
        self.key_path = key_path
        self.request = request or self._request

    def _request(self, endpoint, payload=None):
        key = key_from_file(self.key_path)
        req = Request(BASE + endpoint, data=None if payload is None else json.dumps(payload).encode(),
                      headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                               "Accept": "application/json", "User-Agent": "Limnoria-OpenRouterAI/1.2.2"},
                      method="GET" if payload is None else "POST")
        try:
            with build_opener(NoRedirect()).open(req, timeout=45) as res:
                cap = 4194304 if endpoint == "/models" else 262144
                body = res.read(cap + 1)
            if len(body) > cap:
                raise AIError("OpenRouter returned an oversized response.")
            return json.loads(body)
        except HTTPError as e:
            if e.code in (401, 403):
                raise AccessDenied("OpenRouter rejected access (HTTP %d); contact the bot owner." % e.code) from None
            if e.code == 429:
                try:
                    wait = max(60, min(3600, int(e.headers.get("Retry-After", "60"))))
                except ValueError:
                    wait = 60
                raise Limited("OpenRouter rate limit reached; try again later.", wait) from None
            if e.code == 402:
                raise AIError("OpenRouter credit or budget limit reached.") from None
            raise AIError("OpenRouter HTTP %d; try again later." % e.code) from None
        except (URLError, OSError, ValueError):
            raise AIError("OpenRouter request unavailable; try again later.") from None

    def chat(self, model, messages, max_tokens=2048):
        model = validate_model(model)
        payload = {"model": model, "messages": messages, "stream": False,
                   "max_completion_tokens": max(64, min(4096, int(max_tokens))),
                   "provider": {"max_price": {"prompt": 0, "completion": 0, "request": 0, "image": 0}},
                   "tool_choice": "none"}
        row = self.request("/chat/completions", payload)
        if not isinstance(row, dict) or "error" in row:
            raise AIError("OpenRouter could not complete the request.")
        try:
            choice = row["choices"][0]
            message = choice["message"]
            reply = clean_answer(message.get("content"))
            if reply and choice.get("finish_reason") == "length" and not reply.endswith("..."):
                reply += "..."
        except (KeyError, IndexError, TypeError, AttributeError):
            raise AIError("Invalid OpenRouter chat response.") from None
        usage = row.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        cost = number(usage.get("cost"))
        if cost is not None and cost > 0:
            raise AccessDenied("A nonzero charge was reported; generation paused. Check the free preset.")
        if not reply:
            raise AIError("The model returned no displayable answer.")
        return {"text": reply, "model": clean(row.get("model"), 160) or "Unknown",
                "tokens": count(usage.get("total_tokens")), "cost": cost}

    def models(self):
        row = self.request("/models")
        data = row.get("data") if isinstance(row, dict) else None
        if not isinstance(data, list):
            raise AIError("Invalid OpenRouter model catalog.")
        models = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            ident = item.get("id")
            if not isinstance(ident, str) or not ident.endswith(":free"):
                continue
            try:
                validate_model(ident)
            except AIError:
                continue
            architecture = item.get("architecture") or {}
            if (not isinstance(architecture, dict) or not isinstance(architecture.get("output_modalities"), list)
                    or "text" not in architecture["output_modalities"]):
                continue
            price = item.get("pricing") or {}
            if not isinstance(price, dict):
                continue
            try:
                if any(float(price[k]) != 0 for k in ("prompt","completion")):
                    continue
                if any(float(price.get(k, 0)) != 0 for k in ("request","image")):
                    continue
            except (TypeError, ValueError, KeyError):
                continue
            models.add(ident)
        return sorted(models)[:200]

    def info(self):
        row = self.request("/key")
        data = row.get("data") if isinstance(row, dict) else None
        if not isinstance(data, dict):
            raise AIError("Invalid OpenRouter status response.")
        daily = data.get("free_model_daily_requests")
        daily = daily if isinstance(daily, dict) else {}
        # Do not store key labels, IDs, user information or account metadata.
        return {"used": count(daily["used"]) if "used" in daily else None,
                "limit": count(daily["limit"]) if "limit" in daily else None,
                "remaining": count(daily["remaining"]) if "remaining" in daily else None}

def scope(network, channel, prefix, notice):
    return (network.casefold(), (channel or "").casefold() if not notice else "", prefix.casefold(), bool(notice))

def relayed(channel, network, nick, relay_channel, relay_network, relay_nick, peer_network, suffix):
    if not channel or channel.casefold() != relay_channel.casefold():
        return False
    n, who = network.casefold(), nick.casefold()
    return ((n == relay_network.casefold() and who == relay_nick.casefold())
            or (bool(suffix) and n == peer_network.casefold() and who.endswith(suffix.casefold())))

class Service:
    def __init__(self, clock=time.monotonic, day=None):
        self.clock = clock
        self.day = day or (lambda: datetime.datetime.now(datetime.timezone.utc).date())
        self.lock = threading.Lock()
        self.current_day = self.day()
        self.attempts = self.successes = self.tokens = 0
        self.calls = deque()
        self.users = OrderedDict()
        self.history = OrderedDict()
        self.last_model = None
        self.blocked = False
        self.pause_until = 0
        self.info_cache = None
        self.models_cache = None
        self.preferences = OrderedDict()

    def _enter(self):
        if not self.lock.acquire(blocking=False):
            raise AIError("OpenRouterAI is busy; try again shortly.")

    def _roll(self):
        day = self.day()
        if day != self.current_day:
            self.current_day = day
            self.attempts = self.successes = self.tokens = 0

    def _check(self):
        if self.blocked:
            raise AIError("OpenRouter access is paused; contact the bot owner.")
        if self.clock() < self.pause_until:
            raise AIError("OpenRouter is cooling down; try again later.")

    def _provider(self, operation):
        try:
            return operation()
        except AccessDenied:
            self.blocked = True
            raise
        except Limited as e:
            self.pause_until = self.clock() + e.seconds
            raise

    def stats(self):
        self._enter()
        try:
            self._roll()
            return self.attempts, self.successes, self.tokens, self.last_model, self.blocked
        finally:
            self.lock.release()

    def reset(self, identity):
        self._enter()
        try:
            self.history.pop(identity, None)
        finally:
            self.lock.release()

    def info(self, client):
        self._enter()
        try:
            self._check()
            now = self.clock()
            if self.info_cache and now - self.info_cache[0] < 60:
                return self.info_cache[1]
            value = self._provider(client.info)
            self.info_cache = (self.clock(), value)
            return value
        finally:
            self.lock.release()

    def models(self, client):
        self._enter()
        try:
            self._check()
            now = self.clock()
            if self.models_cache and now-self.models_cache[0] < 300:
                return list(self.models_cache[1])
            value = self._provider(client.models)
            self.models_cache = (self.clock(), value)
            return list(value)
        finally:
            self.lock.release()

    def preference(self, identity, field, value=None):
        self._enter()
        try:
            current = self.preferences.get(identity, {})
            if value is None:
                return current.get(field)
            if value == "default":
                current.pop(field, None)
            else:
                current[field] = value
            self.preferences[identity] = current
            self.preferences.move_to_end(identity)
            while len(self.preferences) > 256:
                self.preferences.popitem(last=False)
            return current.get(field)
        finally:
            self.lock.release()

    def generate(self, client, identity, model, system, prompt, remember=True, daily=40, cooldown=15, max_tokens=2048, max_lines=12, memory_turns=12, length="detailed"):
        prompt = clean(prompt, 1200)
        if not prompt:
            raise AIError("Enter a question or message.")
        self._enter()
        try:
            self._roll()
            self._check()
            now = self.clock()
            if self.attempts >= max(1, min(1000, daily)):
                raise AIError("Daily OpenRouterAI request allowance reached; try again tomorrow (UTC).")
            while self.calls and now-self.calls[0] >= 60:
                self.calls.popleft()
            if len(self.calls) >= 8:
                raise AIError("OpenRouterAI request limit reached; try again shortly.")
            # Cooldown is shared across public/private output for the same source.
            user = (identity[0], identity[2])
            if user in self.users and now-self.users[user] < max(1, min(300, cooldown)):
                raise AIError("Please wait before sending another AI request.")
            prior = self.history.get(identity)
            if prior and now-prior[0] >= 1800:
                self.history.pop(identity)
                prior = None
            context = trim_context(prior[1], memory_turns) if remember and prior else []
            max_lines, max_tokens = length_settings(length, max_lines, max_tokens)
            messages = [{"role": "system", "content": system_prompt(system, max_lines, length)}] + list(context) + [{"role": "user", "content": prompt}]
            self.attempts += 1
            self.calls.append(now)
            self.users[user] = now
            self.users.move_to_end(user)
            while len(self.users) > 256:
                self.users.popitem(last=False)
            result = self._provider(lambda: client.chat(model, messages, max_tokens))
            result["lines"] = irc_lines(result["text"], max_lines=max_lines)
            self.successes += 1
            self.tokens += result["tokens"]
            self.last_model = result["model"]
            self.info_cache = None
            if remember:
                self.history[identity] = (self.clock(), trim_context(list(context)+[{"role": "user", "content": prompt},
                    {"role":"assistant", "content":"\n".join(result["lines"])}], memory_turns))
                self.history.move_to_end(identity)
                while len(self.history) > 128:
                    self.history.popitem(last=False)
            return result
        finally:
            self.lock.release()
