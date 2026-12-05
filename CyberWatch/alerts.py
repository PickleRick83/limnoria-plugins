"""Persistent opt-in, single-origin alert destinations."""
import copy
import json
import os
from pathlib import Path
import re
import tempfile
import threading
from .client import CyberError, clean

SOURCES=("kev","dsa","critical")
MAX_DEST=32
MAX_SEEN=15000
MAX_WATCH=25

class AlertStore:
    def __init__(self,path):
        self.path=Path(path)
        self.lock=threading.RLock()
        self.data={}
        self.error=None
        try:
            if self.path.exists():
                if self.path.stat().st_size>32*1024*1024:raise ValueError
                data=json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(data,dict) or data.get("version")!=1 or not isinstance(data.get("channels"),dict):raise ValueError
                channels=data["channels"]
                if len(channels)>MAX_DEST:raise ValueError
                for key,v in channels.items():
                    if not isinstance(key,str) or not isinstance(v,dict) or not isinstance(v.get("channel"),str) or v["channel"].casefold()!=key or not isinstance(v.get("network"),str) or not isinstance(v.get("enabled"),bool) or type(v.get("interval")) is not int or not 15<=v["interval"]<=1440 or type(v.get("revision")) is not int:raise ValueError
                    if not isinstance(v.get("watch"),list) or len(v["watch"])>MAX_WATCH or not all(isinstance(x,str) and 1<=len(x)<=64 for x in v["watch"]):raise ValueError
                    if not isinstance(v.get("seen"),dict):raise ValueError
                    for src,ids in v["seen"].items():
                        if src not in SOURCES or not isinstance(ids,list) or len(ids)>MAX_SEEN or not all(isinstance(x,str) and len(x)<=100 for x in ids):raise ValueError
                self.data=channels
        except (OSError,ValueError,TypeError,KeyError):
            self.error="CyberWatch alert state unreadable; alerts paused. Ask the bot owner to inspect it."

    def check(self):
        if self.error:raise CyberError(self.error)

    def _save(self,data):
        self.check()
        temp=None
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.NamedTemporaryFile("w",encoding="utf-8",dir=self.path.parent,prefix=".cyberwatch-",delete=False) as f:
                temp=Path(f.name)
                os.fchmod(f.fileno(),0o600)
                json.dump({"version":1,"channels":data},f,separators=(",",":"))
                f.flush();os.fsync(f.fileno())
            os.replace(temp,self.path)
        except OSError:
            raise CyberError("Could not save alert settings; no changes applied") from None
        finally:
            if temp is not None:temp.unlink(missing_ok=True)
        self.data=data

    def status(self,channel):
        with self.lock:
            self.check()
            v=self.data.get(channel.casefold())
            return copy.deepcopy(v) if v else None

    def targets(self):
        with self.lock:
            if self.error:return []
            return [copy.deepcopy(v) for v in self.data.values() if v["enabled"]]

    def change(self,channel,network,action,value=None):
        with self.lock:
            self.check()
            key=channel.casefold()
            data=copy.deepcopy(self.data)
            if key not in data:
                if len(data)>=MAX_DEST:raise CyberError("Maximum alert destinations reached")
                data[key]={"channel":channel,"network":network,"enabled":False,"interval":30,"watch":[],"seen":{},"revision":0}
            v=data[key]
            if action=="on":
                if v["enabled"] and v["network"].casefold()!=network.casefold():
                    raise CyberError("Alerts already originate on "+v["network"]+"; turn off before moving them")
                if not v["enabled"]:
                    v["network"]=network;v["channel"]=channel;v["enabled"]=True;v["seen"]={}
            elif action=="off":v["enabled"]=False;v["seen"]={}
            elif action=="interval":
                if type(value) is not int or not 15<=value<=1440:raise CyberError("Polling interval must be 15–1440 minutes")
                v["interval"]=value
            elif action in ("add","remove"):
                term=clean(value,64).casefold()
                if not term or len(str(value))>64:raise CyberError("Watch term must be 1–64 characters")
                if action=="add" and term not in v["watch"]:
                    if len(v["watch"])>=MAX_WATCH:raise CyberError("Watchlist limit reached")
                    v["watch"].append(term);v["seen"].pop("critical",None)
                elif action=="remove" and term in v["watch"]:
                    v["watch"].remove(term);v["seen"].pop("critical",None)
            else:raise ValueError("Unknown alert operation")
            v["revision"]+=1
            self._save(data)
            return copy.deepcopy(v)

    def apply_snapshot(self,target,source,records,limit,send):
        """Baseline first success; persist IDs before sending to avoid replay."""
        with self.lock:
            self.check()
            key=target["channel"].casefold()
            current=self.data.get(key)
            if not current or not current["enabled"] or current["revision"]!=target["revision"] or current["network"]!=target["network"]:return 0
            if source not in SOURCES:raise ValueError
            # Each record is (stable ID, formatted alert). Snapshot must be validated by provider.
            records=list(dict(records).items())
            data=copy.deepcopy(self.data)
            seen=data[key]["seen"]
            if source not in seen:
                seen[source]=[i for i,_ in records][-MAX_SEEN:]
                self._save(data)
                return 0
            known=set(seen[source])
            new=[(i,line) for i,line in records if i not in known]
            if not new or limit<=0:return 0
            selected=new[:limit]
            seen[source]=(seen[source]+[i for i,_ in selected])[-MAX_SEEN:]
            self._save(data)
            for _,line in selected:send(line)
            return len(selected)

def watched(record,terms):
    hay=(record["description"]+" "+record.get("record_title","")).casefold()
    return any(re.search(r"(?<![\w.-])"+re.escape(t)+r"(?![\w.-])",hay) for t in terms)
