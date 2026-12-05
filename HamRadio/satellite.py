"""CelesTrak GP elements and optional Skyfield SGP4 predictions."""
from datetime import datetime, timedelta, timezone
from .client import HamError, clean, numeric, grid
from .activity import utc

SATELLITES={"ISS":25544,"AO-91":43017,"AO-92":43137,"SO-50":27607,"RS-44":44909,"AO-7":7530,"FO-29":24278}

def orbit(client,name,now=None):
    now=now or datetime.now(timezone.utc)
    name=name.upper()
    if name not in SATELLITES:raise HamError("Supported: "+", ".join(SATELLITES))
    ident=SATELLITES[name]
    with client.lock:
        if client.orbit_blocked:raise HamError("CelesTrak paused after provider error; owner must investigate and reload plugin")
        url=f"https://celestrak.org/NORAD/elements/gp.php?CATNR={ident}&FORMAT=CSV"
        try:data=client.get(url,7200,csv_data=True,failure_ttl=7200)
        except HamError:
            client.orbit_blocked=True
            raise
        if not data or not isinstance(data[0],dict) or str(data[0].get("NORAD_CAT_ID"))!=str(ident):
            client.orbit_blocked=True
            raise HamError("CelesTrak returned no matching orbital elements; provider paused")
    row=data[0]
    epoch=utc(row.get("EPOCH"))
    if epoch is None:raise HamError("Orbital epoch unavailable")
    return row,epoch

def orbit_summary(client,name,now=None):
    row,epoch=orbit(client,name,now)
    motion=numeric(row.get("MEAN_MOTION"))
    if motion<=0:raise HamError("Invalid orbital mean motion")
    return f"{clean(row.get('OBJECT_NAME'))} | NORAD {row['NORAD_CAT_ID']} | Inclination: {numeric(row.get('INCLINATION')):.2f}° | Period: {1440/motion:.2f} min | Epoch: {epoch.strftime('%Y-%m-%d %H:%M UTC')} | CelesTrak; not radio status"

def skyfield_tools():
    try:from skyfield.api import EarthSatellite, load, wgs84
    except ImportError:raise HamError("Optional satellite predictions require skyfield; ask the bot owner to install it")
    return EarthSatellite,load,wgs84

def predict(client,name,locator=None,now=None):
    now=now or datetime.now(timezone.utc)
    coords=grid(locator) if locator else None
    EarthSatellite,load,wgs84=skyfield_tools()
    row,epoch=orbit(client,name,now)
    if abs((now-epoch).total_seconds())>7*86400:raise HamError("Orbital elements older than 7 days or future dated; prediction unavailable")
    try:
        ts=load.timescale(builtin=True)
        sat=EarthSatellite.from_omm(ts,row)
        t=ts.from_datetime(now)
        if coords is None:
            point=wgs84.geographic_position_of(sat.at(t))
            height=wgs84.height_of(sat.at(t)).km
            return [f"{name.upper()} | Estimated subpoint {point.latitude.degrees:.2f}°, {point.longitude.degrees:.2f}° | Altitude {height:.0f} km | {now.strftime('%Y-%m-%d %H:%M UTC')} | CelesTrak/SGP4"]
        site=wgs84.latlon(*coords)
        times,events=sat.find_events(site,t,ts.from_datetime(now+timedelta(hours=24)),altitude_degrees=10)
        result=[]
        rise=None; peak=None
        for instant,event in zip(times,events):
            if event==0:rise=instant;peak=None
            elif event==1 and rise is not None:
                alt,az,_=(sat-site).at(instant).altaz()
                if peak is None or alt.degrees>peak[1]:peak=(instant,alt.degrees,az.degrees)
            elif event==2:
                if rise is not None and peak is not None:
                    result.append(f"Rise {rise.utc_strftime('%m-%d %H:%M')} | Peak {peak[0].utc_strftime('%H:%M')} {peak[1]:.0f}° elev / {peak[2]:.0f}° az | Set {instant.utc_strftime('%H:%M')} UTC")
                rise=None;peak=None
            if len(result)>=3:break
        return [f"{name.upper()} | {locator.upper()} grid center | Next complete passes above 10° in 24h | Estimated, UTC | CelesTrak/SGP4"]+(result or ["No complete passes found within search window."])
    except (ValueError,TypeError,KeyError,OverflowError,RuntimeError) as e:
        raise HamError("Orbital prediction failed; data may be invalid") from None
