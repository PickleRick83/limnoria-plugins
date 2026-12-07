"""Pure game rules. All timing uses a monotonic clock supplied by the caller."""
from dataclasses import dataclass, field
from pathlib import Path
from collections import Counter
import hashlib
import random
import re
import unicodedata

class QuizError(Exception):
    pass

def fold_irc(value):
    return value.casefold().translate(str.maketrans("[]\\^","{}|~"))

def clean(value):
    return " ".join("".join(" " if unicodedata.category(c).startswith("C") else c for c in str(value)).split())

def normalize(value):
    # Exact normalized matching, not fuzzy matching. Keep meaningful symbols
    # and decimal points; remove extra punctuation and accent combining marks.
    text = unicodedata.normalize("NFKD", clean(value)).casefold()
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("’","").replace("'","")
    text = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))","",text)
    text = re.sub(r"(?<!\d)\.|\.(?!\d)","",text)
    text = re.sub(r"(?<!\d)-(?!\d)|(?<=\w)-(?=\w)"," ",text)
    text = "".join(c if c.isalnum() or c in "+#.%°−-*/= " else " " for c in text)
    return " ".join(text.replace("−","-").split())

def slug(value):
    return re.sub(r"[^a-z0-9]+","-",normalize(value)).strip("-")

@dataclass(frozen=True)
class Question:
    id: str
    category: str
    difficulty: int
    prompt: str
    answer: str
    aliases: tuple
    hints: tuple

    @property
    def points(self):
        return self.difficulty*100

    @property
    def accepted(self):
        return frozenset(normalize(a) for a in (self.answer,*self.aliases))

    def matches(self,text):
        return normalize(text) in self.accepted

def question(category,difficulty,prompt,answer,aliases,hints,custom=False):
    category,prompt,answer = map(clean,(category,prompt,answer))
    aliases=tuple(clean(a) for a in aliases if clean(a))
    hints=tuple(clean(h) for h in hints)
    if not 1<=int(difficulty)<=5:
        raise QuizError("Difficulty must be 1–5.")
    if not 1<=len(category)<=40 or not 5<=len(prompt)<=220 or not 1<=len(answer)<=80:
        raise QuizError("Category, question or answer length is invalid.")
    if len(hints)!=2 or any(not 3<=len(h)<=140 for h in hints):
        raise QuizError("Provide exactly two hints (3–140 characters each).")
    if len(aliases)>12 or any(len(a)>80 for a in aliases):
        raise QuizError("Maximum 12 short alternative answers.")
    if not normalize(answer) or any(not normalize(a) for a in aliases):
        raise QuizError("Answers must have meaningful characters.")
    if len({normalize(h) for h in hints})!=2 or any(normalize(h) in {normalize(answer),*(normalize(a) for a in aliases)} for h in hints):
        raise QuizError("Hints must not be identical to each other or to the answer.")
    ident=("u-" if custom else "q-")+hashlib.sha256(normalize(prompt).encode()).hexdigest()[:16]
    return Question(ident,category,int(difficulty),prompt,answer,aliases,hints)

def load_questions(path=None):
    rows={}
    for line in Path(path or Path(__file__).with_name("questions.txt")).read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):continue
        fields=line.split("|")
        if len(fields)!=7:raise QuizError("Invalid bundled question record.")
        cat,diff,prompt,answer,aliases,h1,h2=fields
        q=question(cat,int(diff),prompt,answer,aliases.split(";"),(h1,h2))
        if q.id in rows:raise QuizError("Duplicate bundled question.")
        rows[q.id]=q
    if not rows:raise QuizError("Question bank empty.")
    return list(rows.values())

CATEGORY_ALIASES={
    "general":"general-knowledge","trivia":"general-knowledge","history":"world-history",
    "tech":"computers-and-technology","computers":"computers-and-technology","technology":"computers-and-technology",
    "math":"mathematics","movies":"movies-and-television","tv":"movies-and-television",
    "bible":"biblical-knowledge","biblical":"biblical-knowledge","ancient":"ancient-civilizations",
    "politics":"politics-and-government","government":"politics-and-government",
    "military":"military-history","animals":"animals-and-nature","nature":"animals-and-nature","food":"food-and-drink",
}
def categories(bank):
    return Counter(q.category for q in bank)

def resolve_category(value,bank):
    key=slug(value)
    key=CATEGORY_ALIASES.get(key,key)
    for name in categories(bank):
        if slug(name)==key:return name
    raise QuizError("Unknown category. Use !quiz categories.")

def select_questions(bank,count,recent=(),category=None,difficulty=None,randomizer=None):
    if not 1<=count<=25:raise QuizError("Choose 1–25 questions.")
    rng=randomizer or random.SystemRandom()
    pool=[q for q in bank if (not category or q.category==category) and (not difficulty or q.difficulty in difficulty)]
    if not pool:raise QuizError("No questions match those settings.")
    if count>len(pool):raise QuizError(f"Only {len(pool)} questions match; choose fewer rounds.")
    old=set(recent)
    fresh=[q for q in pool if q.id not in old]
    prev=[q for q in pool if q.id in old]
    rng.shuffle(fresh);rng.shuffle(prev)
    return (fresh+prev)[:count]

@dataclass
class Player:
    key: str
    display: str
    team: str = ""
    points: int = 0
    correct: int = 0
    streak: int = 0
    best_streak: int = 0
    lives: int = 3
    categories: Counter = field(default_factory=Counter)

@dataclass(frozen=True)
class Rules:
    question_seconds: int = 45
    lobby_seconds: int = 30
    break_seconds: int = 10
    auto_hints: bool = True
    manual_hints: bool = True
    speed_bonus: bool = False
    streak_bonus: bool = False

class Game:
    def __init__(self,id,scope,origin,questions,mode,owner,display,now,rules):
        self.id=id;self.scope=scope;self.origin=origin
        self.questions=tuple(questions);self.mode=mode;self.owner=owner;self.rules=rules
        self.players={}
        self.phase="lobby";self.due=now+rules.lobby_seconds;self.index=-1
        self.opened=0;self.hints=0;self.last_hint=-1e30;self.skip_votes=set()
        self.winners=set();self.completed=False;self.played=[]
        if owner:self.add_player(owner,display)

    @property
    def current(self):
        return self.questions[self.index] if 0<=self.index<len(self.questions) else None

    @property
    def value(self):
        return self.current.points*(4-self.hints)//4

    def add_player(self,key,display,team=None):
        if key in self.players:
            return self.players[key]
        if len(self.players)>=64:raise QuizError("This game has reached its 64-player limit.")
        if self.mode=="solo" and key!=self.owner:raise QuizError("This is a solo game.")
        if self.mode=="survival" and self.phase!="lobby":raise QuizError("Survival players must join before the game starts.")
        if self.mode=="teams":
            if team not in ("red","blue"):
                red=sum(x.team=="red" for x in self.players.values())
                blue=sum(x.team=="blue" for x in self.players.values())
                team="red" if red<=blue else "blue"
        else:team=""
        p=Player(key,display,team)
        self.players[key]=p
        return p

    def join(self,key,display,team=None):
        if self.phase=="finished":raise QuizError("No game is active.")
        if team is not None and self.mode!="teams":raise QuizError("Team selection is only available in teams mode.")
        if team is not None and self.phase!="lobby":raise QuizError("Teams can only be chosen in the lobby.")
        if key in self.players:
            p=self.players[key]
            if not self._eligible(p):
                if self.mode=="survival":raise QuizError("Eliminated survival players cannot rejoin.")
                p.lives=3
                return [("Game",f"{p.display} rejoined.")]
            if team is not None:
                p.team=team
                return [("Game",f"{p.display} joined the {team} team.")]
            return [("Game",f"{p.display} is already participating.")]
        p=self.add_player(key,display,team)
        return [("Game",f"{p.display} joined"+(f" the {p.team} team." if p.team else "."))]

    def leave(self,key):
        p=self.players.get(key)
        if p is None:raise QuizError("You are not participating.")
        if self.phase=="lobby":
            del self.players[key]
            self.skip_votes.discard(key)
            return [("Game",f"{p.display} left the lobby.")]
        # Retain earned points and statistics; a withdrawing player cannot
        # participate again in survival. Open games allow voluntary rejoining.
        p.lives=0
        self.skip_votes.discard(key)
        return [("Game",f"{p.display} left the active game; earned points are retained.")]

    def standings(self):
        sorted_players=sorted(self.players.values(),key=lambda p:(-p.points,-p.correct,p.display.casefold()))
        return " | ".join(f"{p.display}: {p.points:,}"+(f" ({p.lives} lives)" if self.mode=="survival" else "") for p in sorted_players[:6]) or "No players."
    def team_standings(self):
        return " | ".join(f"{t.title()}: {sum(p.points for p in self.players.values() if p.team==t):,}" for t in ("red","blue"))

    def _eligible(self,p):
        return p.lives>0

    def open_round(self,now):
        self.index+=1
        if self.index>=len(self.questions):return self.finish()
        q=self.current
        self.played.append(q.id)
        self.phase="question";self.opened=now;self.due=now+self.rules.question_seconds
        self.hints=0;self.last_hint=-1e30;self.skip_votes.clear()
        return [("Question",f"Round {self.index+1}/{len(self.questions)} | {q.category} | {q.points} points | {self.rules.question_seconds}s"),
                ("Question",q.prompt)]

    def reveal_hint(self,now):
        self.hints+=1;self.last_hint=now
        return [("Hint",f"{self.hints}/2 | {self.current.hints[self.hints-1]} | {self.value} points remaining")]

    def hint(self,key,now):
        if self.phase!="question":raise QuizError("No question is active.")
        if not self.rules.manual_hints:raise QuizError("Manual hints are disabled.")
        if self.mode in ("solo","survival") and (key not in self.players or not self._eligible(self.players[key])):
            raise QuizError("Only active players can request a hint.")
        if self.hints>=2:raise QuizError("Both hints have already been revealed.")
        spacing=min(8,max(3,self.rules.question_seconds//6))
        initial=min(5,max(2,self.rules.question_seconds//5))
        if now-self.opened<initial or now-self.last_hint<spacing:
            raise QuizError("Please wait a few seconds before requesting the next hint.")
        return self.reveal_hint(now)

    def answer(self,key,display,text,now):
        if self.phase!="question" or now>=self.due or not self.current.matches(text):
            return []
        p=self.players.get(key)
        if p is not None and not self._eligible(p):return []
        if p is None:
            if self.mode in ("solo","survival"):return []
            try:p=self.add_player(key,display)
            except QuizError:return []
        points=self.value
        if self.rules.speed_bonus and now-self.opened<self.rules.question_seconds/3:
            points+=max(1,self.value//10)
        p.streak+=1;p.best_streak=max(p.streak,p.best_streak)
        if self.rules.streak_bonus and p.streak%3==0:points+=50
        p.points+=points;p.correct+=1;p.categories[self.current.category]+=1
        out=[("Correct",f"{p.display} answered {self.current.answer} and earned {points:,} points!")]
        return out+self._end_round(now,p.key)

    def _end_round(self,now,winner=None):
        for key,p in self.players.items():
            if key!=winner:
                p.streak=0
                if self.mode=="survival" and p.lives>0:p.lives-=1
        out=[("Score",self.team_standings() if self.mode=="teams" else self.standings())]
        if self.index+1>=len(self.questions) or (self.mode=="survival" and sum(p.lives>0 for p in self.players.values())<=1):
            return out+self.finish()
        self.phase="break";self.due=now+self.rules.break_seconds
        return out+[("Game",f"Next question in {self.rules.break_seconds} seconds.")]

    def skip(self,key,now):
        if self.phase!="question":raise QuizError("No question is active.")
        if key not in self.players or not self._eligible(self.players[key]):
            raise QuizError("Join the game before voting to skip.")
        active=sum(self._eligible(p) for p in self.players.values())
        needed=active//2+1
        self.skip_votes.add(key)
        if len(self.skip_votes)>=needed:
            return [("Time",f"Question skipped. Answer: {self.current.answer}.")]+self._end_round(now)
        return [("Game",f"Skip votes: {len(self.skip_votes)}/{needed}.")]

    def tick(self,now):
        if self.phase=="lobby" and now>=self.due:
            if (not self.players and self.mode!="daily") or (self.mode=="survival" and len(self.players)<2) or (self.mode=="teams" and len({p.team for p in self.players.values()})<2):
                self.phase="finished"
                return [("Game","Game cancelled: not enough participating players/teams.")]
            return self.open_round(now)
        if self.phase=="break" and now>=self.due:return self.open_round(now)
        if self.phase!="question":return []
        if now>=self.due:
            return [("Time",f"Time expired. Answer: {self.current.answer}.")]+self._end_round(now)
        if self.rules.auto_hints and self.hints<2:
            threshold=self.rules.question_seconds*(self.hints+1)/3
            if now-self.opened>=threshold and now-self.last_hint>=min(8,max(3,self.rules.question_seconds//6)):
                return self.reveal_hint(now)
        return []

    def finish(self):
        self.phase="finished";self.completed=True
        qualified=[p for p in self.players.values() if p.correct>0]
        if not qualified:return [("Winner","No correct answers this game.")]
        if self.mode=="teams":
            scores={t:sum(p.points for p in self.players.values() if p.team==t) for t in ("red","blue")}
            best=max(scores.values());teams={t for t,v in scores.items() if v==best}
            self.winners={p.key for p in qualified if p.team in teams}
            return [("Winner",("Tie: " if len(teams)>1 else "Winning team: ")+", ".join(t.title() for t in sorted(teams))+f" | {best:,} points")]
        if self.mode=="survival":
            living=[p for p in qualified if p.lives>0]
            if living:qualified=living
        best=max(p.points for p in qualified)
        winners=[p for p in qualified if p.points==best]
        self.winners={p.key for p in winners}
        return [("Winner",("Tie: " if len(winners)>1 else "Winner: ")+", ".join(p.display for p in winners[:6])+f" | {best:,} points")]
