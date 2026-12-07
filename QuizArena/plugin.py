"""QuizArena: direct-answer, timer-driven original trivia games for Limnoria."""
from datetime import datetime, timezone
from pathlib import Path
import math
import re
import sqlite3
import threading
import time
import uuid

from supybot import callbacks, conf, ircdb, ircmsgs, ircutils, world
from supybot.commands import wrap, optional

from .core import (QuizError, Game, Rules, load_questions, select_questions, categories,
                   resolve_category, question, normalize, fold_irc, clean)
from .store import Store
from .routes import endpoint, route_key, parse_groups

COLORS={"Game":"light blue","Question":"blue","Hint":"yellow","Correct":"green",
        "Time":"orange","Score":"purple","Winner":"green","Error":"red",
        "Rank":"purple","Stats":"purple","Help":"blue"}
MODES={"classic","category","lightning","expert","teams","solo","survival","daily"}
DIFFICULTY={"beginner":{1},"easy":{2},"intermediate":{3},"hard":{4},"expert":{4,5}}

def chunks(text,limit=315):
    text=clean(text)
    result=[]
    while len(text.encode("utf-8"))>limit:
        sample=text.encode("utf-8")[:limit].decode("utf-8","ignore")
        n=sample.rfind(" ")
        if n>0:sample=sample[:n]
        result.append(sample);text=text[len(sample):].lstrip()
    return result+[text] if text or not result else result

def bound(number,lo,hi):
    return max(lo,min(hi,int(number)))

class QuizArena(callbacks.Plugin):
    """Original trivia with public hints and persistent channel leaderboards."""
    threaded=True

    def __init__(self,irc):
        super().__init__(irc)
        self._lock=threading.RLock()
        self._games={}
        self._stop=threading.Event()
        self._bank=load_questions()
        self._store=Store(Path(conf.supybot.directories.data())/"QuizArena.sqlite3")
        self._next_daily=0.0
        self._worker=threading.Thread(target=self._loop,name="QuizArena-timer",daemon=True)
        self._worker.start()

    def die(self):
        self._stop.set()
        self._worker.join(timeout=2)
        with self._lock:self._games.clear()
        super().die()

    def _route(self,network,channel):
        ep=endpoint(network,channel)
        routes=parse_groups(self.registryValue("relayGroups"))
        return routes.get(ep,(route_key(ep),ep,frozenset((ep,))))

    @staticmethod
    def _joined(ep):
        for conn in tuple(world.ircs):
            if conn.network.casefold()!=ep[0] or not getattr(conn,"afterConnect",False) or getattr(conn,"zombie",False):
                continue
            try:
                if conn.nick in conn.state.channels[ep[1]].users:return conn
            except (KeyError,AttributeError,TypeError):continue
        return None

    def _format(self,label,body):
        heading="QuizArena "+label.upper()
        if self.registryValue("color"):heading=ircutils.bold(ircutils.mircColor(heading,COLORS.get(label,"blue")))
        return [heading+" | "+part for part in chunks(body)]

    def _emit(self,game,events):
        if not events or self._stop.is_set():return
        conn=self._joined(game.origin)
        if conn is None:return
        for label,body in events:
            for line in self._format(label,body):
                conn.queueMsg(ircmsgs.privmsg(game.origin[1],line))

    def _is_ignored(self,irc,msg,members=None):
        nick=fold_irc(msg.nick or "")
        if not nick or nick==fold_irc(irc.nick):return True
        ignored={fold_irc(s.strip()) for s in self.registryValue("ignoreNicks").split(",") if s.strip()}
        if nick in ignored:return True
        # Do not score a mirrored nickname from another configured endpoint.
        # RelayGuard filters common relay copies before dispatch, too.
        if members and len(members)>1:
            for net,_ in members:
                if net!=irc.network.casefold() and nick.endswith("|"+net):return True
        return False

    def _player(self,irc,msg,members):
        key=irc.network.casefold()+":"+fold_irc(msg.nick)
        display=msg.nick+(f"@{irc.network}" if len(members)>1 else "")
        return key,display

    def _manage(self,irc,msg):
        if ircdb.checkCapability(msg.prefix,"owner"):return True
        try:return irc.state.channels[msg.channel].isOpPlus(msg.nick)
        except (KeyError,AttributeError,TypeError):return False

    def _rules(self,ep,mode):
        network,channel=ep
        value=lambda key:self.registryValue(key,channel,network)
        seconds=bound(value("questionSeconds"),15,120)
        if mode=="lightning":seconds=min(seconds,20)
        return Rules(seconds,bound(value("lobbySeconds"),5,60),
                     min(5,bound(value("breakSeconds"),3,30)) if mode=="lightning" else bound(value("breakSeconds"),3,30),
                     bool(value("autoHints")),bool(value("manualHints")),bool(value("speedBonus")),bool(value("streakBonus")))

    def _advance(self,game,events):
        # All callers hold the state lock. Each question is marked as soon as
        # it is opened, even if a game later stops before completion.
        while getattr(game,"_marked",0)<len(game.played):
            ix=getattr(game,"_marked",0)
            self._store.mark(game.scope,game.played[ix])
            game._marked=ix+1
        if game.phase=="finished":
            if game.completed:
                self._store.finish(game)
            self._games.pop(game.scope,None)
        self._emit(game,events)

    def _tick(self,game,now):
        if self._joined(game.origin) is None or not self.registryValue("enabled",game.origin[1],game.origin[0]):
            self._games.pop(game.scope,None)
            return
        self._advance(game,game.tick(now))

    def _scheduled_daily(self,now):
        if len(self._games)>=32:return
        clock=datetime.now(timezone.utc)
        for conn in tuple(world.ircs):
            if not getattr(conn,"afterConnect",False) or getattr(conn,"zombie",False):continue
            for channel in list(conn.state.channels):
                if len(self._games)>=32:return
                if not self.registryValue("autoDaily",channel,conn.network) or not self.registryValue("enabled",channel,conn.network):continue
                scope,origin,members=self._route(conn.network,channel)
                if endpoint(conn.network,channel)!=origin or scope in self._games or self._joined(origin) is None:continue
                configured=self.registryValue("dailyTime",channel,conn.network)
                if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",configured) or clock.strftime("%H:%M")<configured:continue
                bank=self._bank+self._store.custom()
                qs=select_questions(bank,1,self._store.recent(scope))
                rules=self._rules(origin,"daily")
                if not self._store.claim_daily(scope,clock.date().isoformat()):continue
                game=Game(uuid.uuid4().hex,scope,origin,qs,"daily","","",now,rules)
                self._games[scope]=game
                self._emit(game,[("Game","Daily challenge | 1 question"),("Game",f"Starts in {rules.lobby_seconds}s. Anyone may answer directly.")])

    def _loop(self):
        while not self._stop.wait(0.5):
            with self._lock:
                for game in list(self._games.values()):
                    try:self._tick(game,time.monotonic())
                    except Exception as exc:
                        self.log.warning("QuizArena timer failed (%s).",type(exc).__name__)
                        self._games.pop(game.scope,None)
                now=time.monotonic()
                if now>=self._next_daily:
                    self._next_daily=now+30
                    try:self._scheduled_daily(now)
                    except Exception as exc:self.log.warning("QuizArena daily scheduler failed (%s).",type(exc).__name__)

    def doPrivmsg(self,irc,msg):
        # Plain chat is considered only while a question is active. Never
        # respond to incorrect guesses, log chat, or award mirrored answers.
        if not self._games or not msg.channel or len(msg.args)<2:return
        if not msg.prefix or not ircutils.isUserHostmask(msg.prefix):return
        content=ircutils.stripFormatting(msg.args[1]).strip()
        if not content or len(content)>200 or content[0] in "!@./\x01":return
        try:
            if not self.registryValue("enabled",msg.channel,irc.network):return
            scope,origin,members=self._route(irc.network,msg.channel)
            if self._is_ignored(irc,msg,members):return
            with self._lock:
                game=self._games.get(scope)
                if game is None or game.phase!="question":return
                now=time.monotonic()
                self._tick(game,now)
                if game.phase!="question" or scope not in self._games:return
                key,display=self._player(irc,msg,members)
                events=game.answer(key,display,content,now)
                if events:self._advance(game,events)
        except (QuizError,ValueError,sqlite3.Error,OSError) as exc:
            self.log.warning("QuizArena answer processing failed (%s).",type(exc).__name__)

    def quiz(self,irc,msg,args,query):
        """[start|join|team|hint|skip|score|stop|leaderboard|weekly|monthly|stats|daily|categories|help]

        Start a trivia game, then answer naturally in the channel with no command prefix.
        """
        raw=(query or "").strip()
        words=raw.split()
        cmd=words.pop(0).casefold() if words else "help"
        notice="--notice" in words
        words=[w for w in words if w!="--notice"]
        def out(label,body,private=False):
            for line in self._format(label,body):
                if notice or private:irc.queueMsg(ircmsgs.notice(msg.nick,line))
                else:irc.reply(line,prefixNick=False)
        try:
            if len(raw)>800:raise QuizError("Command is too long.")
            if cmd=="help":
                out("Help","start [mode/category] [1-25 rounds] | join | leave | team red/blue | hint | skip | question | score | stop | categories")
                out("Help","Answer by typing the answer in chat, no prefix! Modes: classic, category, lightning, expert, teams, solo, survival, daily.")
                out("Help","leaderboard | weekly | monthly | stats [nick] | achievements [nick] | daily | status | bank. Append --notice to informational commands.")
                out("Help","Owner: daily on [HH:MM UTC], daily off, daily status. From PM append #channel. Custom questions: quiz add/remove.")
                return
            if cmd in ("add","remove"):
                if not ircdb.checkCapability(msg.prefix,"owner"):raise QuizError("Bot owner permission required.")
                with self._lock:
                    if cmd=="add":
                        pieces=raw.partition(" ")[2].split("|")
                        if len(pieces) not in (6,7):raise QuizError("Use: quiz add category | difficulty 1-5 | prompt | answer | hint1 | hint2 [| alias;alias]")
                        cat,level,prompt,answer,h1,h2=pieces[:6]
                        aliases=pieces[6].split(";") if len(pieces)==7 else []
                        q=question(cat.strip(),int(level.strip()),prompt,answer,aliases,(h1,h2),True)
                        if any(normalize(x.prompt)==normalize(q.prompt) for x in self._bank+self._store.custom()):
                            raise QuizError("A question with this prompt already exists.")
                        ident=self._store.add(q);out("Game",f"Added custom question {ident}.",True)
                    else:
                        if len(words)!=1 or not re.fullmatch(r"u-[0-9a-f]{16}",words[0]):raise QuizError("Use quiz remove <custom question ID>.")
                        if not self._store.remove(words[0]):raise QuizError("No matching custom question.")
                        out("Game","Custom question removed.",True)
                return
            if cmd in ("categories","bank"):
                bank=self._bank+self._store.custom()
                counts=categories(bank)
                if cmd=="bank":
                    out("Game",f"{len(bank)} questions | {len(self._bank)} bundled | {len(bank)-len(self._bank)} custom | {len(counts)} categories");return
                items=[f"{k} ({v})" for k,v in sorted(counts.items())]
                for i in range(0,len(items),6):out("Game"," | ".join(items[i:i+6]))
                return
            if cmd=="daily" and words and words[0].casefold() in ("on","off","status"):
                if not ircdb.checkCapability(msg.prefix,"owner"):raise QuizError("Bot owner permission required.")
                action=words.pop(0).casefold()
                channel=msg.channel
                if not channel:
                    if not words or not irc.isChannel(words[-1]):raise QuizError("In PM append #channel, e.g. quiz daily on 14:00 #channel.")
                    channel=words.pop()
                scope,origin,members=self._route(irc.network,channel)
                network,ch=origin
                if action=="on":
                    if len(words)>1:raise QuizError("Use quiz daily on [HH:MM UTC].")
                    when=words[0] if words else self.registryValue("dailyTime",ch,network)
                    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",when):raise QuizError("Use a UTC time in HH:MM format.")
                    if not self._joined(origin):raise QuizError("The announcement origin is not connected and joined.")
                    self.setRegistryValue("dailyTime",when,ch,network)
                    self.setRegistryValue("autoDaily",True,ch,network)
                elif action=="off":
                    if words:raise QuizError("Use quiz daily off.")
                    self.setRegistryValue("autoDaily",False,ch,network)
                elif words:raise QuizError("Use quiz daily status.")
                out("Game",f"Scheduled daily: {'ON' if self.registryValue('autoDaily',ch,network) else 'OFF'} | {network} {ch} | {self.registryValue('dailyTime',ch,network)} UTC",True)
                return
            if not msg.channel:
                raise QuizError("Use quiz commands in the destination channel.")
            if not self.registryValue("enabled",msg.channel,irc.network):
                raise QuizError("QuizArena is disabled here.")
            scope,origin,members=self._route(irc.network,msg.channel)
            if self._is_ignored(irc,msg,members):return
            key,display=self._player(irc,msg,members)
            with self._lock:
                now=time.monotonic()
                game=self._games.get(scope)
                if game:
                    self._tick(game,now)
                    game=self._games.get(scope)
                if cmd=="status":
                    msgline=f"{'Shared' if len(members)>1 else 'Independent'} | Origin: {origin[0]} {origin[1]} | "+(f"{game.mode} / {game.phase}" if game else "Idle")
                    out("Game",msgline)
                    return
                if cmd in ("start","daily"):
                    if cmd=="daily" and words:raise QuizError("Use !quiz daily, or daily on/off/status for owner settings.")
                    if game:raise QuizError("A game is already active in this channel.")
                    if len(self._games)>=32:raise QuizError("Too many active games; try later.")
                    if (not self.registryValue("publicStart",msg.channel,irc.network) or not self.registryValue("publicStart",origin[1],origin[0])) and not self._manage(irc,msg):
                        raise QuizError("Only channel operators or bot owners may start games here.")
                    if self._joined(origin) is None:raise QuizError("The designated announcement origin is not connected and joined.")
                    if not self.registryValue("enabled",origin[1],origin[0]):raise QuizError("QuizArena is disabled on the announcement origin.")
                    bank=self._bank+self._store.custom()
                    count=bound(self.registryValue("rounds",origin[1],origin[0]),1,25)
                    explicit_count=bool(words and re.fullmatch(r"\d+",words[-1]))
                    if explicit_count:
                        count=int(words.pop())
                    mode="daily" if cmd=="daily" else "classic"
                    category=None;difficulty=None
                    if words:
                        first=words[0].casefold()
                        if first in MODES:
                            mode=words.pop(0).casefold()
                            if mode=="category":
                                if not words:raise QuizError("Use quiz start category <name>.")
                                category=resolve_category(" ".join(words),bank);words=[]
                            elif mode=="expert":
                                difficulty=DIFFICULTY["expert"]
                                if words:category=resolve_category(" ".join(words),bank);words=[]
                            elif words:
                                category=resolve_category(" ".join(words),bank);words=[]
                        elif first in DIFFICULTY:
                            difficulty=DIFFICULTY[words.pop(0).casefold()]
                            if words:category=resolve_category(" ".join(words),bank);words=[]
                        else:
                            category=resolve_category(" ".join(words),bank);mode="category";words=[]
                    if words:raise QuizError("Unexpected start arguments. Use !quiz help.")
                    if mode=="daily":count=1
                    matches=[q for q in bank if (not category or q.category==category) and (not difficulty or q.difficulty in difficulty)]
                    if count>len(matches) and category and not explicit_count:count=len(matches)
                    questions=select_questions(bank,count,self._store.recent(scope),category,difficulty)
                    if mode=="daily" and not self._store.claim_daily(scope,datetime.now(timezone.utc).date().isoformat()):
                        raise QuizError("Today's UTC daily challenge has already been started.")
                    rules=self._rules(origin,mode)
                    game=Game(uuid.uuid4().hex,scope,origin,questions,mode,key,display,now,rules)
                    self._games[scope]=game
                    label=f"New {mode} game | {count} question{'s' if count!=1 else ''}"+(f" | {category}" if category else "")
                    joinline=f"Game starts in {rules.lobby_seconds}s. Type !quiz join (optional) or answer directly."
                    if mode=="teams":joinline=f"Game starts in {rules.lobby_seconds}s. Choose !quiz team red or blue."
                    if mode=="survival":joinline=f"Game starts in {rules.lobby_seconds}s. Type !quiz join to enter; 3 lives."
                    if mode=="solo":joinline=f"Solo game for {display}; starts in {rules.lobby_seconds}s."
                    self._emit(game,[("Game",label),("Game",joinline)])
                    return
                if cmd in ("leaderboard","weekly","monthly"):
                    page=1
                    if words:
                        if len(words)!=1 or not re.fullmatch(r"[1-9]\d{0,3}",words[0]):raise QuizError("Use a page number after the command.")
                        page=int(words[0])
                    rows=self._store.leaderboard(scope,cmd if cmd!="leaderboard" else "all")
                    if not rows:out("Rank","No completed games yet.");return
                    pages=math.ceil(len(rows)/5)
                    if not 1<=page<=pages:raise QuizError(f"Choose page 1-{pages}.")
                    out("Rank",f"{cmd.title()} | Page {page}/{pages} | UTC periods")
                    for ix,row in enumerate(rows[(page-1)*5:page*5],(page-1)*5+1):
                        out("Rank",f"{ix}. {row[1]} | {row[2]:,} points | {row[3]} correct | {row[5]} wins")
                    return
                if cmd in ("stats","achievements"):
                    if len(words)>1:raise QuizError("Use stats [nick] or achievements [nick].")
                    target=key
                    if words:
                        if ":" in words[0]:
                            net,nick=words[0].split(":",1);target=net.casefold()+":"+fold_irc(nick)
                        else:target=irc.network.casefold()+":"+fold_irc(words[0])
                    stat=self._store.stats(scope,target)
                    if not stat:out("Stats","No completed-game statistics for that player.");return
                    if cmd=="stats":
                        out("Stats",f"{stat['display']} | {stat['points']:,} points | {stat['games']} games | {stat['wins']} wins | {stat['correct']} correct")
                        bestcat=stat["categories"].most_common(1)
                        out("Stats",f"Best game: {stat['best']:,} | Answer streak: {stat['streak']} | Win streak: {stat['win_streak']} | Best category: "+(bestcat[0][0] if bestcat else "none"))
                    else:
                        earned=[]
                        for cond,name in ((stat["correct"]>=1,"First Correct"),(stat["correct"]>=10,"Ten Answers"),(stat["correct"]>=50,"Knowledge Builder"),(stat["wins"]>=1,"First Victory"),(stat["wins"]>=10,"Champion"),(stat["streak"]>=3,"Triple Streak"),(stat["points"]>=10000,"10K Club"),(len(stat["categories"])>=10,"Renaissance Player")):
                            if cond:earned.append(name)
                        out("Stats",f"{stat['display']} | "+(", ".join(earned) if earned else "No achievements yet."))
                    return
                if not game:raise QuizError("No game is active. Use !quiz start.")
                if cmd=="join":
                    if words:raise QuizError("Use !quiz join.")
                    self._emit(game,game.join(key,display));return
                if cmd=="team":
                    if len(words)!=1 or words[0].casefold() not in ("red","blue"):raise QuizError("Use !quiz team red or blue.")
                    self._emit(game,game.join(key,display,words[0].casefold()));return
                if cmd=="leave":self._emit(game,game.leave(key));return
                if cmd=="hint":self._advance(game,game.hint(key,now));return
                if cmd=="skip":self._advance(game,game.skip(key,now));return
                if cmd=="question":
                    if game.phase!="question":raise QuizError("No question is active.")
                    out("Question",f"Round {game.index+1}/{len(game.questions)} | {game.current.category} | {game.value} points | {max(0,math.ceil(game.due-now))}s left")
                    out("Question",game.current.prompt);return
                if cmd=="score":
                    out("Score",game.team_standings() if game.mode=="teams" else game.standings());return
                if cmd=="stop":
                    if key!=game.owner and not self._manage(irc,msg):
                        raise QuizError("Only the game starter, channel operator or bot owner may stop a game.")
                    self._games.pop(scope,None)
                    self._emit(game,[("Game","Game stopped. Incomplete game scores were not added to the leaderboard.")]);return
                raise QuizError("Unknown command. Use !quiz help.")
        except QuizError as exc:out("Error",str(exc),private=True)
        except (ValueError,sqlite3.Error,OSError,TypeError,KeyError) as exc:
            self.log.warning("QuizArena command failed (%s).",type(exc).__name__)
            out("Error","Unable to complete the command. Check syntax or setup.",private=True)

    quiz=wrap(quiz,[optional("text","")])

Class=QuizArena
