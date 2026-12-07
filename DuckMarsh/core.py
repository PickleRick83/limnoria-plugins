"""Original fictional arcade rules; equipment effects are game-only abstractions."""
from dataclasses import dataclass,field,fields
from datetime import datetime,timezone
import random

class MarshError(Exception):pass
def fold_irc(value):return value.casefold().translate(str.maketrans("[]\\^","{}|~"))

@dataclass(frozen=True)
class Species:
    name:str; detail:str; weight:int; points:int; coins:int; accuracy:int; action:str; rarity:str="common"

SPECIES=(
    Species("Pond duck","A green-headed visitor",36,100,12,84,"shoot"),
    Species("Reed dart","A nimble little duck",22,160,18,68,"shoot","uncommon"),
    Species("Duskwing","A silver-feathered duck",12,240,25,60,"shoot","rare"),
    Species("Ambercrest","An amber-feathered legend",4,500,50,52,"shoot","legendary"),
    Species("Wooden decoy","A painted wooden decoy",9,70,8,100,"photo"),
    Species("Sanctuary bird","A visitor with a sanctuary tag",11,180,22,100,"photo","uncommon"),
    Species("Stranded duckling","A duckling needing help",6,250,28,100,"rescue","uncommon"),
    Species("Moonveil","An elusive moonlit duck",3,350,35,64,"shoot","rare"),
    Species("Prismwing","A shimmering jewel-feathered duck",1,1000,100,50,"shoot","mythic"),
)
WEATHER=("Sunny","Cloudy","Rainy","Windy","Foggy","Snowy","Clear")
RARITY={"common":0,"uncommon":1,"rare":2,"legendary":3,"mythic":4}
@dataclass(frozen=True)
class Item:
    name:str; category:str; cost:int; level:int; kind:str; effect:str; slot:str=""; pack:int=1

SHOP={
 "standard":Item("Standard ammo","ammo",6,1,"ammo","basic arcade rounds",pack=6),
 "premium":Item("Premium ammo","ammo",15,5,"ammo","small hit bonus",pack=6),
 "lucky":Item("Lucky ammo","ammo",25,10,"ammo","occasional bonus coins",pack=6),
 "golden":Item("Golden ammo","ammo",50,20,"ammo","+25% catch XP",pack=6),
 "sights":Item("Improved sights","guns",100,5,"gear","+5 arcade hit points","optic"),
 "scope":Item("Scope","guns",250,10,"gear","+10 arcade hit points","optic"),
 "silencer":Item("Silencer","guns",300,15,"gear","less chance of escape on a miss","barrel"),
 "choke":Item("Choke","guns",200,15,"gear","+5 arcade hit points","barrel"),
 "magazine":Item("Extended magazine","guns",350,15,"gear","capacity 9 rounds","magazine"),
 "cleaningkit":Item("Cleaning kit","guns",50,1,"consumable","restore equipment condition"),
 "sunglasses":Item("Sunglasses","gear",75,1,"gear","offset sunny penalty","eyewear"),
 "binoculars":Item("Binoculars","gear",150,10,"gear","bonus collection XP","field"),
 "nightvision":Item("Night vision","gear",400,15,"gear","offset night penalty","eyewear"),
 "camouflage":Item("Camouflage","gear",250,15,"gear","occasional extra encounter time","clothing"),
 "camera":Item("Field camera","gear",100,1,"gear","+25% photo XP","camera"),
 "rescuekit":Item("Rescue kit","gear",100,1,"gear","+25% rescue XP","rescue"),
 "bread":Item("Bread","bait",5,1,"consumable","small lure bonus"),
 "crackers":Item("Crackers","bait",8,1,"consumable","moderate lure bonus"),
 "premiumbait":Item("Premium bait","bait",25,5,"consumable","rare encounter bonus"),
 "duckcall":Item("Duck call","bait",100,1,"gear","reusable lure","call"),
 "woodendecoy":Item("Wooden decoy","bait",50,1,"gear","reusable lure","decoy"),
 "goldendecoy":Item("Golden decoy","bait",250,20,"gear","reusable rare bonus","decoy"),
 "elitebadge":Item("Elite badge","gear",1000,50,"gear","elite title and +10% XP","badge"),
}
ALIASES={"ammo":"standard","standardammo":"standard","premiumammo":"premium","luckyammo":"lucky","goldenammo":"golden","extendedmagazine":"magazine","cleaning":"cleaningkit","nightvisiongoggles":"nightvision","fieldcamera":"camera","focus":"sights","lens":"camera","kit":"rescuekit","satchel":"magazine","decoy":"woodendecoy","call":"duckcall"}
def item_key(s):
    k="".join(c for c in s.casefold() if c.isalnum())
    return ALIASES.get(k,k)

DAILY={"shoot":(5,150,20),"photo":(3,100,15),"rescue":(2,150,20)}
def utcday():return datetime.now(timezone.utc).date().isoformat()
def phase_now():
    h=datetime.now(timezone.utc).hour
    return "Dawn" if 5<=h<7 else "Day" if 7<=h<18 else "Dusk" if 18<=h<21 else "Night"

@dataclass
class Player:
    display:str
    points:int=0
    coins:int=50
    ammo:int=6
    hits:int=0
    misses:int=0
    photos:int=0
    rescues:int=0
    penalties:int=0
    streak:int=0
    best:int=0
    inventory:dict=field(default_factory=lambda:{"standard":18})
    owned:list=field(default_factory=list)
    equipped:dict=field(default_factory=dict)
    loaded_type:str="standard"
    selected_ammo:str="standard"
    condition:int=100
    jammed:bool=False
    jams:int=0
    collection:dict=field(default_factory=dict)
    fastest_ms:int=0
    rarest:str=""
    rarest_rank:int=-1
    daily_date:str=""
    daily_counts:dict=field(default_factory=dict)
    daily_claimed:list=field(default_factory=list)
    emergency_at:float=0
    lure_at:float=0
    schema:int=2

    @property
    def capacity(self):return 9 if self.equipped.get("magazine")=="magazine" else 6
    @property
    def level(self):return 1+self.points//1000
    def has(self,item):return item in self.equipped.values()
    @property
    def achievements(self):
        c=((self.hits>=1,"First Catch"),(self.hits>=10,"Marsh Veteran"),(self.photos>=5,"Field Photographer"),(self.rescues>=5,"Wildlife Guardian"),(self.best>=3,"Three in a Row"),(self.points>=10000,"Marsh Legend"),(self.level>=50,"Elite"),(len(self.collection)>=len(SPECIES),"Complete Collection"),(self.rarest_rank>=4,"Mythic Discovery"))
        return [label for ok,label in c if ok]

def from_saved(data):
    """Migrate 1.x player JSON without resetting XP, coins or owned upgrades."""
    data=dict(data)
    if data.get("schema",1)<2:
        owned=[];equipped={}
        for old,new in {"focus":"sights","lens":"camera","kit":"rescuekit","satchel":"magazine"}.items():
            if data.get(old):
                owned.append(new);equipped[SHOP[new].slot]=new
        data.update(owned=owned,equipped=equipped,inventory={"standard":18},schema=2)
    allowed={f.name for f in fields(Player)}
    return Player(**{k:v for k,v in data.items() if k in allowed})

def equip(p,key):
    key=item_key(key)
    item=SHOP.get(key)
    if not item:raise MarshError("Unknown item. Use !shop.")
    if item.kind=="ammo":
        if not p.inventory.get(key,0) and not (p.loaded_type==key and p.ammo):raise MarshError("You do not own that ammunition.")
        p.selected_ammo=key;return
    if item.kind!="gear" or key not in p.owned:raise MarshError("You do not own that reusable equipment.")
    p.equipped[item.slot]=key
    if p.ammo>p.capacity:
        p.inventory[p.loaded_type]=p.inventory.get(p.loaded_type,0)+p.ammo-p.capacity;p.ammo=p.capacity

def unequip(p,key):
    key=item_key(key);item=SHOP.get(key)
    if not item or p.equipped.get(item.slot)!=key:raise MarshError("That item is not equipped.")
    del p.equipped[item.slot]
    if p.ammo>p.capacity:
        p.inventory[p.loaded_type]=p.inventory.get(p.loaded_type,0)+p.ammo-p.capacity;p.ammo=p.capacity

def buy(p,key,quantity=1):
    key=item_key(key);item=SHOP.get(key)
    if not item:raise MarshError("Unknown item. Use !shop.")
    if not 1<=quantity<=20:raise MarshError("Choose a quantity from 1 to 20.")
    if item.kind=="gear" and (quantity!=1 or key in p.owned):raise MarshError("Equipment is a one-time purchase; use !equip if already owned.")
    if p.level<item.level:raise MarshError(f"{item.name} unlocks at level {item.level}.")
    price=item.cost*quantity
    if p.coins<price:raise MarshError(f"Need {price} coins; you have {p.coins}.")
    n=quantity*item.pack
    if item.kind!="gear" and p.inventory.get(key,0)+n>999:raise MarshError("Inventory limit is 999 per item.")
    p.coins-=price
    if item.kind=="gear":
        p.owned.append(key);equip(p,key)
    else:
        p.inventory[key]=p.inventory.get(key,0)+n
        if item.kind=="ammo":equip(p,key)
    return key,item,price,n

def reload_ammo(p,now):
    selected=p.selected_ammo
    available=p.inventory.get(selected,0)
    if not available and p.ammo==0 and not any(p.inventory.get(k,0) for k,v in SHOP.items() if v.kind=="ammo"):
        if p.coins<SHOP["standard"].cost and now>=p.emergency_at:
            p.inventory["standard"]=6;p.selected_ammo=selected="standard";available=6;p.emergency_at=now+1800
        else:raise MarshError("No reserve ammunition. Buy !buy standard or select owned ammo with !equip.")
    if p.ammo and p.loaded_type!=selected:
        if not available:raise MarshError("No reserve of the selected ammunition.")
        p.inventory[p.loaded_type]=p.inventory.get(p.loaded_type,0)+p.ammo;p.ammo=0
    need=p.capacity-p.ammo
    if need<=0:raise MarshError("Your magazine is already full.")
    n=min(need,p.inventory.get(selected,0))
    if n<=0:raise MarshError("No selected reserve ammunition. Use !shop ammo.")
    p.inventory[selected]-=n;p.loaded_type=selected;p.ammo+=n
    return n

def clean_gun(p,kit=False):
    if kit:
        if not p.inventory.get("cleaningkit",0):raise MarshError("No cleaning kit. Use !buy cleaningkit.")
        p.inventory["cleaningkit"]-=1;p.condition=100
    else:p.condition=min(100,p.condition+20)
    p.jammed=False

def refresh_daily(p,day=None):
    day=day or utcday()
    if p.daily_date!=day:p.daily_date=day;p.daily_counts={};p.daily_claimed=[]

@dataclass
class Encounter:
    species:Species; weather:str; expires:float
    launched:float=0
    phase:str="Day"
    golden:bool=False
    remaining:list=field(default_factory=list)

@dataclass(frozen=True)
class Outcome:
    label:str; message:str; resolved:bool; score:int=0; escaped:bool=False

def encounter(now,seconds,rng=None,rare_bonus=0,phase=None):
    rng=rng or random.SystemRandom();phase=phase or phase_now()
    weights=[s.weight*(1+min(1.0,rare_bonus)/1.0 if RARITY[s.rarity]>=2 else 1) *(2 if s.name=="Moonveil" and phase=="Night" else .5 if s.name=="Moonveil" else 1) for s in SPECIES]
    s=rng.choices(SPECIES,weights=weights,k=1)[0]
    remaining=[]
    if s.action=="shoot" and RARITY[s.rarity]<2 and rng.randrange(100)<10:
        remaining=[rng.choice(SPECIES[:2]) for _ in range(rng.randint(1,2))]
    golden=rng.randrange(100)<(20 if phase in ("Dawn","Dusk") else 5)
    return Encounter(s,rng.choice(WEATHER),now+seconds,now,phase,golden,remaining)

def play(p,e,action,now,rng=None,day=None):
    if now>=e.expires:raise MarshError("That encounter has already ended.")
    rng=rng or random.SystemRandom();s=e.species;oldlevel=p.level
    if action not in ("shoot","photo","rescue"):raise MarshError("Use !bang, !photo or !rescue.")
    if action=="shoot":
        if p.jammed:raise MarshError("Arcade equipment jammed. Use !clean.")
        if p.ammo<=0:raise MarshError("No loaded ammunition. Use !reload.")
        # Random game-only malfunction; not a real-world firearm model.
        if rng.randrange(100)<1+(100-p.condition)//10:
            p.jammed=True;p.jams+=1;p.streak=0
            return Outcome("Jam",f"{p.display}'s arcade equipment jammed! Use !clean.",False)
        p.ammo-=1;p.condition=max(0,p.condition-2)
        if s.action!="shoot":
            p.penalties+=1;p.streak=0;loss=min(p.coins,10);p.coins-=loss
            return Outcome("Penalty",f"{p.display} startled {s.name}. -{loss} coins | Ammo {p.ammo}/{p.capacity}.",False)
        weather_penalty=5 if e.weather=="Sunny" and not p.has("sunglasses") else 8 if e.weather in ("Foggy","Rainy","Snowy") else 4 if e.weather=="Windy" else 0
        night_penalty=8 if e.phase=="Night" and not p.has("nightvision") else 0
        chance=max(20,min(96,s.accuracy+(10 if p.has("scope") else 5 if p.has("sights") else 0)+(5 if p.has("choke") else 0)+(8 if p.loaded_type=="premium" else 0)-weather_penalty-night_penalty))
        if rng.randrange(100)>=chance:
            p.misses+=1;p.streak=0
            flee=rng.randrange(100)<(4 if p.has("silencer") else 15)
            if not flee and p.has("camouflage") and rng.randrange(100)<25:e.expires=min(e.expires+5,(e.launched or now)+125)
            return Outcome("Miss",f"{p.display} missed a duck | Ammo {p.ammo}/{p.capacity}"+("" if flee else " | Still open."),False,escaped=flee)
        p.hits+=1;xp=s.points;label="Catch"
        if p.loaded_type=="golden":xp=xp*5//4
    elif action=="photo":
        if s.action=="rescue":raise MarshError("The duckling needs help: !rescue.")
        p.photos+=1;xp=s.points if s.action=="photo" else max(25,s.points//2);label="Photo"
        if p.has("camera"):xp=xp*5//4
    else:
        if s.action!="rescue":raise MarshError("No duckling needs rescue here.")
        p.rescues+=1;xp=s.points*(5 if p.has("rescuekit") else 4)//4;label="Rescue"
    coins=s.coins if action!="photo" or s.action=="photo" else max(3,s.coins//2)
    if action=="shoot" and p.loaded_type=="lucky" and rng.randrange(100)<25:coins+=10
    first=s.name not in p.collection;p.collection[s.name]=p.collection.get(s.name,0)+1
    if first and p.has("binoculars"):xp+=10
    if action=="shoot":
        elapsed=max(1,int((now-(e.launched or now))*1000))
        if not p.fastest_ms or elapsed<p.fastest_ms:p.fastest_ms=elapsed
    if RARITY[s.rarity]>p.rarest_rank:p.rarest_rank=RARITY[s.rarity];p.rarest=s.name
    p.streak+=1;p.best=max(p.best,p.streak)
    bonus=25 if p.streak%3==0 else 0;xp+=bonus
    if e.golden:xp=xp*5//4;coins=coins*5//4
    if p.has("elitebadge"):xp=xp*11//10
    refresh_daily(p,day)
    target,dx,dc=DAILY[action];p.daily_counts[action]=min(target,p.daily_counts.get(action,0)+1)
    extra=""
    if p.daily_counts[action]>=target and action not in p.daily_claimed:
        p.daily_claimed.append(action);xp+=dx;coins+=dc;extra=f" | Daily complete +{dx} XP included"
    p.points+=xp;p.coins+=coins
    if p.level>oldlevel:extra+=f" | LEVEL UP {p.level}!"
    if bonus:extra+=" | Streak bonus"
    verb={"Catch":"caught","Photo":"photographed","Rescue":"rescued"}[label]
    return Outcome(label,f"{'BANG! ' if action=='shoot' else ''}{p.display} {verb} {s.name}! [{s.rarity.upper()}] +{xp} XP | +{coins} coins | Ammo {p.ammo}/{p.capacity}{extra}",True,xp)
