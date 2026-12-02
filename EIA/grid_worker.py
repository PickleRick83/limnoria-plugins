"""Isolated Grid Status worker. Only fixed, documented actions and regions."""
import contextlib
import json
import math
import os
import sys

REGIONS={"ercot":"Ercot","caiso":"CAISO","pjm":"PJM","miso":"MISO","nyiso":"NYISO","isone":"ISONE","spp":"SPP"}
ACTIONS={"summary","demand","fuelmix","forecast","price"}
TIME_COLUMNS=("Interval Start","Time","Timestamp")
FUEL_COLUMNS=("Coal","Coal and Lignite","Hydro","Nuclear","Natural Gas","Gas","Oil","Diesel","Wind","Solar","Other","Power Storage","Battery","Batteries","Biomass","Geothermal","Renewables","Waste","Other Renewables","Dual Fuel","Fossil")
def numeric(v):
    try:
        n=float(v)
        return n if math.isfinite(n) else None
    except (TypeError,ValueError,OverflowError):
        return None

def value(v,unit):
    n=numeric(v)
    return "not reported" if n is None else f"{n:,.2f}".rstrip("0").rstrip(".")+" "+unit if unit=="$/MWh" else f"{n:,.0f} "+unit

def stamp(v):
    return v.strftime("%Y-%m-%d %H:%M %Z").strip()

def timed(df,pd,actual=True):
    col=next((c for c in TIME_COLUMNS if c in df.columns),None)
    if not col or df.empty:
        raise ValueError("No time-stamped grid observations")
    df=df.copy()
    df["_timestamp"]=pd.to_datetime(df[col],errors="coerce",utc=True)
    df=df.dropna(subset=["_timestamp"])
    if actual:
        df=df[df["_timestamp"]<=pd.Timestamp.now(tz="UTC")+pd.Timedelta(minutes=5)]
    if df.empty:
        raise ValueError("No current observations")
    return df.sort_values("_timestamp").reset_index(drop=True),col

def latest_numeric(df,pd,field):
    df,col=timed(df,pd)
    if field not in df.columns:
        raise ValueError("Expected metric missing")
    df=df[pd.to_numeric(df[field],errors="coerce").notna()]
    if df.empty:
        raise ValueError("No numeric grid observations")
    return df.iloc[-1],col

def demand(iso,pd):
    df=iso.get_load("latest" if iso.__class__.__name__=="SPP" else "today")
    row,t=latest_numeric(df,pd,"Load")
    return "Demand: "+value(row["Load"],"MW")+" ("+stamp(row[t])+")"

def fuelmix(iso,pd):
    df=iso.get_fuel_mix("today")
    df,t=timed(df,pd)
    row=df.iloc[-1]
    available=[(c,row[c]) for c in FUEL_COLUMNS if c in df.columns and numeric(row[c]) is not None]
    if not available:
        raise ValueError("Fuel columns missing")
    # Retain the individual reported categories, without assuming totals.
    items=[c+": "+value(v,"MW") for c,v in available]
    return ["Fuel mix ("+stamp(row[t])+") | "+" | ".join(items[i:i+5]) for i in range(0,len(items),5)]

def forecast(iso,pd):
    df=iso.get_load_forecast("today")
    df,t=timed(df,pd,actual=False)
    if "Load Forecast" not in df.columns:
        raise ValueError("System-wide forecast field missing")
    if "Publish Time" in df.columns:
        df["_published"]=pd.to_datetime(df["Publish Time"],errors="coerce",utc=True)
        valid=df[df["_published"].notna()]
        if not valid.empty:
            df=valid[valid["_published"]==valid["_published"].max()]
    df=df[(df["_timestamp"]>=pd.Timestamp.now(tz="UTC")) & pd.to_numeric(df["Load Forecast"],errors="coerce").notna()]
    if df.empty:
        raise ValueError("No future forecast intervals")
    # Peak over the next 24 hours of published forecast.
    df=df[df["_timestamp"] < pd.Timestamp.now(tz="UTC")+pd.Timedelta(hours=24)]
    if df.empty:
        raise ValueError("No forecast within next 24 hours")
    next_row=df.iloc[0]
    peak=df.loc[pd.to_numeric(df["Load Forecast"]).idxmax()]
    return "Next forecast: "+value(next_row["Load Forecast"],"MW")+" ("+stamp(next_row[t])+") | Peak in available next 24h: "+value(peak["Load Forecast"],"MW")+" ("+stamp(peak[t])+")"

def price(iso,pd):
    # PJM exposes an unverified hourly market feed with a server-side HUB filter.
    df=iso.get_lmp_real_time_unverified_hourly("today",location_type="HUB")
    name=next((c for c in ("Location","Location Name") if c in df.columns),None)
    if not name:
        raise ValueError("PJM location field missing")
    df=df[df[name].astype(str).str.strip().str.upper().isin(("WESTERN HUB","WESTERNHUB"))]
    row,t=latest_numeric(df,pd,"LMP")
    return "Western Hub real-time hourly LMP (unverified): "+value(row["LMP"],"$/MWh")+" ("+stamp(row[t])+")"

def run(action,region):
    if action not in ACTIONS or region not in REGIONS:
        return {"error":"Unknown grid metric or region."}
    if action=="price" and region!="pjm":
        return {"error":"Price is currently supported for PJM Western Hub only."}
    if region=="pjm" and not os.environ.get("PJM_API_KEY"):
        return {"error":"PJM requires a free PJM API key. Ask the bot administrator."}
    try:
        import gridstatus
        import pandas as pd
    except ImportError:
        return {"error":"Grid Status not installed. Ask the bot administrator to set up the optional grid environment."}
    try:
        iso=getattr(gridstatus,REGIONS[region])()
        if action=="demand":
            out=[demand(iso,pd)]
        elif action=="fuelmix":
            out=fuelmix(iso,pd)
        elif action=="forecast":
            out=[forecast(iso,pd)]
        elif action=="price":
            out=[price(iso,pd)]
        else:
            out=[]
            try:
                out.append(demand(iso,pd))
            except Exception:
                out.append("Demand temporarily unavailable")
            try:
                out.extend(fuelmix(iso,pd))
            except Exception:
                out.append("Fuel mix temporarily unavailable")
        return {"lines":out}
    except Exception:
        # Do not emit provider exception strings, URLs or credentials into IRC.
        return {"error":"Grid operator data unavailable or unsupported for this metric; try again later."}

if __name__=="__main__":
    # The library may print HTTP/debug output; preserve stdout for only JSON.
    with contextlib.redirect_stdout(sys.stderr):
        result=run(*sys.argv[1:]) if len(sys.argv)==3 else {"error":"Invalid grid request"}
    print(json.dumps(result,ensure_ascii=True))
