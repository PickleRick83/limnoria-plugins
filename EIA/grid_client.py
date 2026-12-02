"""Bounded subprocess wrapper for the optional Grid Status library."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from .client import EIAError,clean
REGIONS={"ercot","caiso","pjm","miso","nyiso","isone","spp"}
ALIASES={"tx":"ercot","texas":"ercot","ca":"caiso","california":"caiso","iso-ne":"isone","ny":"nyiso"}
ACTIONS={"summary","demand","fuelmix","forecast","price"}
class GridClient:
    def __init__(self,datadir,runner=subprocess.run,ttl=120):
        self.datadir=Path(datadir).resolve()
        self.runner=runner
        self.ttl=ttl
        self.cache={}
        self.lock=threading.RLock()
        self.slots=threading.BoundedSemaphore(2)
    def query(self,action,region):
        region=ALIASES.get(region,region)
        if region not in REGIONS or action not in ACTIONS:
            raise EIAError("Unknown grid request. Use grid regions or grid help.")
        key=(action,region)
        with self.lock:
            c=self.cache.get(key)
            if c and time.monotonic()-c[0]<self.ttl:
                return region,c[1]
        py=self.datadir/"eia-grid-venv"/"bin"/"python"
        executable=str(py) if py.is_file() else sys.executable
        worker=str(Path(__file__).with_name("grid_worker.py").resolve())
        env=dict(os.environ)
        # Grid Status and PJM do not need the EIA API key.
        env.pop("EIA_API_KEY",None)
        if region=="pjm" and not env.get("PJM_API_KEY"):
            try:
                env["PJM_API_KEY"]=(self.datadir/"pjm-api.key").read_text().strip()[:1024]
            except OSError:
                pass
        if not self.slots.acquire(blocking=False):
            raise EIAError("Grid requests busy; try again shortly.")
        try:
            result=self.runner([executable,worker,action,region],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=45,env=env,check=False)
            if result.returncode!=0 or len(result.stdout)>16384:
                raise EIAError("Grid worker failed; try again later.")
            payload=json.loads(result.stdout)
        except subprocess.TimeoutExpired:
            raise EIAError("Grid operator request timed out; try again later.") from None
        except (OSError,ValueError):
            raise EIAError("Grid worker unavailable; ask the bot administrator.") from None
        finally:
            self.slots.release()
        if not isinstance(payload,dict):
            raise EIAError("Grid worker returned invalid data.")
        if "error" in payload:
            raise EIAError(clean(payload["error"])[:240])
        lines=[clean(line)[:350] for line in payload.get("lines",[]) if isinstance(line,str)][:5]
        if not lines:
            raise EIAError("No grid observations returned.")
        with self.lock:
            self.cache[key]=(time.monotonic(),lines)
        return region,lines
