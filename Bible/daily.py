"""Persistent, opt-in daily announcement routing, one origin per channel name."""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import tempfile
import threading

from .core import BibleError

def channel_key(channel):
    # RFC1459-style folding, conservative one origin across same-named relays.
    return channel.lower().translate(str.maketrans("[]\\^","{}|~"))

def utc_time(value):
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d",value):
        raise BibleError("Use a UTC time in HH:MM format, e.g. 14:00.")
    return value

class DailyStore:
    def __init__(self,path):
        self.path = Path(path)
        self.lock = threading.RLock()
        self.data = {}
        if self.path.exists():
            try:
                obj=json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(obj,dict):
                    raise ValueError("invalid object")
                for k,v in obj.items():
                    if not isinstance(v,dict) or not all(isinstance(v.get(x),str) for x in ("network","channel","time","last")) or not isinstance(v.get("enabled"),bool):
                        raise ValueError("invalid record")
                    utc_time(v["time"])
                    if k!=channel_key(v["channel"]):
                        raise ValueError("invalid route")
                self.data=obj
            except (OSError,ValueError,TypeError,BibleError) as exc:
                raise BibleError("Daily settings could not be loaded; automatic announcements disabled.") from exc

    def _save(self,new):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix=".bible-daily-",dir=self.path.parent)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as f:
                json.dump(new,f,indent=2,sort_keys=True)
                f.flush();os.fsync(f.fileno())
            os.replace(tmp,self.path)
        except OSError:
            try:os.unlink(tmp)
            except OSError:pass
            raise
        self.data=new

    def get(self,channel):
        with self.lock:
            return dict(self.data.get(channel_key(channel),{}))

    def targets(self):
        with self.lock:
            return [dict(v) for v in self.data.values() if v["enabled"]]

    def change(self,network,channel,enabled,when=None):
        k=channel_key(channel)
        with self.lock:
            old=self.data.get(k,{})
            if enabled:
                record={"network":network,"channel":channel,"enabled":True,
                        "time":utc_time(when or old.get("time","12:00")),"last":old.get("last","")}
            else:
                record={"network":old.get("network",network),"channel":old.get("channel",channel),
                        "enabled":False,"time":old.get("time","12:00"),"last":old.get("last","")}
            self._save(dict(self.data,**{k:record}))
            return dict(record)

    def claim(self,target,now=None):
        """Mark one date before enqueueing to favor avoiding duplicates on restart."""
        now=now or datetime.now(timezone.utc)
        when=now.strftime("%H:%M"); day=now.date().isoformat()
        k=channel_key(target["channel"])
        with self.lock:
            record=self.data.get(k)
            if record!=target or not record or not record["enabled"] or record["last"]==day or when<record["time"]:
                return False
            new=dict(record,last=day)
            self._save(dict(self.data,**{k:new}))
            return True
