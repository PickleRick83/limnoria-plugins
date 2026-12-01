"""Phone metadata and optional U.S. and international provider lookups."""

from collections import OrderedDict
from http.client import HTTPException
import json
from pathlib import Path
import re
from threading import Lock
import time
import unicodedata
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

import phonenumbers
from phonenumbers import carrier, geocoder
from supybot import callbacks, ircdb, ircutils
from supybot.commands import optional, wrap


API_URL = "https://verirouteintel.com/api/v1/lrn"
NUMLOOKUP_URL = "https://api.numlookupapi.com/v1/validate/"
MAX_RESPONSE = 64 * 1024
NUMLOOKUP_TTL = 3600
NUMLOOKUP_CACHE_LIMIT = 250
NUMBER = re.compile(r"\+?[0-9(). \-]{3,49}")
REGION = re.compile(r"[A-Za-z]{2}")
USAGE = "Use !phone 202-555-0142, !phone +1 202-555-0142, or !phone GB 020 7946 0958."
TYPES = {
    phonenumbers.PhoneNumberType.FIXED_LINE: "Landline",
    phonenumbers.PhoneNumberType.MOBILE: "Mobile",
    phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE: "Landline or mobile",
    phonenumbers.PhoneNumberType.TOLL_FREE: "Toll-free",
    phonenumbers.PhoneNumberType.PREMIUM_RATE: "Premium rate",
    phonenumbers.PhoneNumberType.SHARED_COST: "Shared cost",
    phonenumbers.PhoneNumberType.VOIP: "VoIP",
    phonenumbers.PhoneNumberType.PERSONAL_NUMBER: "Personal number",
    phonenumbers.PhoneNumberType.PAGER: "Pager",
    phonenumbers.PhoneNumberType.UAN: "Universal access number",
    phonenumbers.PhoneNumberType.VOICEMAIL: "Voicemail",
}


def parse_number(text):
    region = "US"
    first, _, remainder = text.partition(" ")
    if REGION.fullmatch(first) and remainder:
        region, text = first.upper(), remainder.lstrip()
        if region not in phonenumbers.SUPPORTED_REGIONS:
            raise ValueError("Use a two-letter numbering region, such as US, GB or AU.")
    if not NUMBER.fullmatch(text):
        raise ValueError(USAGE)
    try:
        number = phonenumbers.parse(text, region)
    except phonenumbers.NumberParseException:
        raise ValueError("Could not parse that phone number. Include the country code for international numbers.") from None
    if not phonenumbers.is_valid_number(number):
        raise ValueError("That number does not match a valid numbering-plan pattern.")
    return number


def local_details(number):
    region = phonenumbers.region_code_for_number(number)
    area = geocoder.description_for_number(number, "en")
    original = carrier.name_for_number(number, "en")
    line = TYPES.get(phonenumbers.number_type(number), "Unknown")
    label = ircutils.bold(ircutils.mircColor("Phone", "teal"))
    normalized = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
    fields = [f"{label}: {normalized}", f"Number type: {line}"]
    if region and region != "001":
        fields.append(f"Region: {region}")
    if area:
        fields.append(f"Numbering area: {area}")
    if original:
        fields.append(f"Original carrier: {original}")
    return " | ".join(fields)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, target):
        raise URLError("Unexpected phone provider redirect.")


def clean_field(value):
    if not isinstance(value, str):
        return ""
    return " ".join("".join(
        " " if char.isspace() else char for char in value
        if char.isspace() or not unicodedata.category(char).startswith("C")
    ).split())[:80]


def fetch_json(request):
    with build_opener(NoRedirect()).open(request, timeout=7) as response:
        raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError("Phone provider response too large.")
    record = json.loads(raw)
    if not isinstance(record, dict) or record.get("success") is False or record.get("error"):
        raise ValueError("Invalid phone provider response.")
    return record


def current_carrier(number, api_key):
    digits = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)[1:]
    body = json.dumps({"phone_number": digits, "include_enhanced_lrn": True}).encode("utf-8")
    request = Request(
        API_URL, data=body, method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "SystemHalt-Flux-PhoneLookup/1.0",
        },
    )
    record = fetch_json(request)
    record = record.get("data", record)
    if not isinstance(record, dict):
        raise ValueError("Invalid VeriRoute data.")
    if record.get("phone_number") and str(record["phone_number"]).lstrip("+") != digits:
        raise ValueError("VeriRoute returned a different number.")
    record = record.get("enhanced_lrn", record)
    if not isinstance(record, dict):
        raise ValueError("Invalid VeriRoute carrier data.")
    return clean_field(record.get("carrier")), clean_field(record.get("carrier_type"))


def numlookup_details(e164, api_key):
    request = Request(
        NUMLOOKUP_URL + e164,
        headers={
            "apikey": api_key,
            "Accept": "application/json",
            "User-Agent": "SystemHalt-Flux-PhoneLookup/1.3.1",
        },
    )
    record = fetch_json(request)
    valid = record.get("valid")
    if valid is False:
        return "NumLookup did not validate this number."
    if valid is not True:
        raise ValueError("NumLookup did not return a validation result.")
    returned = record.get("e164_format") or record.get("international_format")
    if returned and re.sub(r"[^0-9]", "", str(returned)) != e164[1:]:
        raise ValueError("NumLookup returned a different number.")
    fields = ["Numbering plan: valid"]
    for label, value in (
        ("Country", record.get("country_name") or record.get("country_code")),
        ("Numbering area", record.get("location")),
        ("Number type", record.get("line_type") or record.get("number_type")),
        ("Numbering-plan carrier", record.get("carrier")),
    ):
        value = clean_field(value)
        if value:
            fields.append(f"{label}: {value}")
    return " | ".join(fields) + " [NumLookup]"


class PhoneLookup(callbacks.Plugin):
    """Display local metadata and optionally query phone validation providers."""

    threaded = True

    def __init__(self, irc):
        super().__init__(irc)
        self._numlookup_cache = OrderedDict()
        self._numlookup_lock = Lock()

    def _numlookup(self, number, key):
        e164 = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
        with self._numlookup_lock:
            cached = self._numlookup_cache.get(e164)
            if cached and time.monotonic() < cached[0]:
                self._numlookup_cache.move_to_end(e164)
                return cached[1] + " [cached]"
            reply = numlookup_details(e164, key)
            self._numlookup_cache[e164] = (time.monotonic() + NUMLOOKUP_TTL, reply)
            self._numlookup_cache.move_to_end(e164)
            if len(self._numlookup_cache) > NUMLOOKUP_CACHE_LIMIT:
                self._numlookup_cache.popitem(last=False)
            return reply

    def _live(self, irc, number, mode):
        use_veriroute = mode == "carrier"
        if use_veriroute and phonenumbers.region_code_for_number(number) != "US":
            irc.error("VeriRoute carrier lookup is available for U.S. numbers.", private=True, notice=True)
            return
        provider = "VeriRoute" if use_veriroute else "NumLookup"
        path = self.registryValue("keyFile" if use_veriroute else "numLookupKeyFile")
        if not path:
            irc.error(f"{provider} lookup is not configured. Use !phone without live for local details.", private=True, notice=True)
            return
        try:
            with Path(path).open(encoding="utf-8") as handle:
                key = handle.read(1024).strip()
            if not re.fullmatch(r"[!-~]{1,512}", key):
                raise ValueError("Invalid API key.")
        except (OSError, ValueError):
            irc.error(f"Could not read a valid {provider} API key from the configured file.", private=True, notice=True)
            return
        try:
            if not use_veriroute:
                irc.reply(self._numlookup(number, key), private=True, notice=True)
                return
            name, classification = current_carrier(number, key)
        except HTTPError as error:
            error.close()
            if error.code in (401, 403):
                irc.error(f"{provider} denied the request. Check the API key and access.", private=True, notice=True)
            elif error.code == 429:
                irc.error(f"{provider} is limiting requests or the monthly quota has been used.", private=True, notice=True)
            else:
                irc.error(f"{provider} returned HTTP {error.code}.", private=True, notice=True)
            return
        except (OSError, HTTPException, ValueError):
            irc.error(f"{provider} lookup is temporarily unavailable.", private=True, notice=True)
            return
        if not name:
            irc.reply("VeriRoute did not report a current carrier.", private=True, notice=True)
            return
        fields = [f"Current carrier: {name}"]
        if classification:
            fields.append(f"Carrier classification: {classification}")
        irc.reply(" | ".join(fields) + " [VeriRoute]", private=True, notice=True)

    def phone(self, irc, msg, args, text):
        """[live|carrier] [region] <number>

        Show local numbering-plan metadata. Use live for NumLookup in enabled
        channels. Bot owners can also use live or carrier by private message.
        """
        text = " ".join((text or "").split())
        first, _, remainder = text.partition(" ")
        mode = first.casefold()
        use_provider = mode in ("live", "carrier")
        if use_provider:
            if msg.channel:
                if mode == "carrier":
                    irc.error("VeriRoute is available to the bot owner by private message.", private=True, notice=True)
                    return
                if not self.registryValue("publicLive", msg.channel, irc.network):
                    irc.error("NumLookup is disabled in this channel. Use !phone without live for local details.", private=True, notice=True)
                    return
            elif not ircdb.checkCapability(msg.prefix, "owner", ignoreDefaultAllow=True):
                irc.error("Use !phone live in an enabled channel.", private=True, notice=True)
                return
            text = remainder
        try:
            number = parse_number(text)
        except ValueError as error:
            irc.error(str(error), private=True, notice=True)
            return
        if use_provider:
            self._live(irc, number, mode)
        else:
            irc.reply(local_details(number), private=True, notice=True)

    phone = wrap(phone, [optional("text")])


Class = PhoneLookup
