"""Offline tests for spot feeds, alert summaries, and satellite support."""
import json
import csv
import io
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
# Adapter stubs from original tests; client and exception use the same package.
from test_hamradio import IRC, HamRadio, types
from HamRadio.client import Client,HamError,NOAA
from HamRadio.activity import POTA, SPOTS, PSK, spot_rows, parse_filters, psk, alerts
from HamRadio.satellite import orbit_summary, predict, SATELLITES

NOW=datetime(2026,12,5,10,0,tzinfo=timezone.utc)
ORBIT_URL="https://celestrak.org/NORAD/elements/gp.php?CATNR=25544&FORMAT=CSV"
OMM={"OBJECT_NAME":"ISS (ZARYA)","NORAD_CAT_ID":"25544","EPOCH":"2026-12-05T09:00:00.000000","MEAN_MOTION":"15.5","INCLINATION":"51.64","ECCENTRICITY":"0.0005","RA_OF_ASC_NODE":"50","ARG_OF_PERICENTER":"90","MEAN_ANOMALY":"270","BSTAR":"0.0001","MEAN_MOTION_DOT":"0.00001","MEAN_MOTION_DDOT":"0","OBJECT_ID":"1998-067A","EPHEMERIS_TYPE":"0","CLASSIFICATION_TYPE":"U","ELEMENT_SET_NO":"999","REV_AT_EPOCH":"10000"}
def csv_orbit(row):
    f=io.StringIO()
    w=csv.DictWriter(f,fieldnames=list(row));w.writeheader();w.writerow(row)
    return f.getvalue().encode()

class Expansion(unittest.TestCase):
    def setUp(self):
        self.now=1000;self.requests=[]
        self.pota=[{"activator":"W1AW","frequency":"14074","mode":"FT8","reference":"US-1234","name":"Example Park","spotTime":"2026-12-05T09:59:00","expire":1200},
                   {"activator":"W2ABC","frequency":"7074","mode":"FT8","reference":"US-1235","spotTime":"2026-12-05T09:58:00","comments":"QRT"},
                   {"activator":"W3ABC","frequency":"14074","mode":"FT8","spotTime":"2026-12-04T08:00:00"}]
        self.spots={"ok":True,"spots":[{"callsign":"K1ABC","source":"cluster","frequency_mhz":14.025,"mode":"CW","spotted_utc":"2026-12-05T09:55:00Z"},
                                      {"callsign":"K2ABC","source":"sota","ref":"W1/AA-001","frequency_mhz":7.032,"mode":"CW","spotted_utc":"2026-12-05T09:56:00Z"},
                                      {"callsign":"K3ABC","source":"pota","frequency_mhz":14.074,"mode":"FT8","spotted_utc":"2026-12-05T09:57:00Z"},
                                      {"callsign":"K4ABC","source":"cluster","frequency_mhz":14.080,"mode":"FT4","spotted_utc":"2026-12-05T09:58:00Z"}]}
        self.data={POTA:self.pota,SPOTS+"?limit=200":self.spots,NOAA+"alerts.json":[{"issue_datetime":"2026-12-05 09:50:00","message":"Header\r\nWARNING: Geomagnetic storm expected\r\nOther text"}],ORBIT_URL:csv_orbit(OMM)}
        def fetch(url):
            self.requests.append(url)
            if url.startswith(PSK):
                ts=int((NOW-timedelta(minutes=5)).timestamp())
                return f'<receptionReports><receptionReport senderCallsign="W1AW" receiverCallsign="W2ABC" frequency="14074000" flowStartSeconds="{ts}" mode="FT8" sNR="-10" /></receptionReports>'.encode()
            d=self.data[url]
            if isinstance(d,Exception):raise d
            return d if isinstance(d,bytes) else json.dumps(d).encode()
        self.c=Client(fetch,lambda:self.now)
    def test_pota(self):
        out=spot_rows(self.c,"pota",["20m","FT8"],NOW)
        self.assertIn("1 matching",out[0]);self.assertIn("14.07400 MHz",out[1]);self.assertNotIn("W2ABC"," ".join(out))
    def test_spots_filters(self):
        for k,filter_,call in [("dx",["20m","CW"],"K1ABC"),("sota",["40m"],"K2ABC"),("ft8",[],"K3ABC"),("ft4",[],"K4ABC")]:
            self.assertIn(call,spot_rows(self.c,k,filter_,NOW)[1])
        self.assertEqual(len(self.requests),1)
    def test_pagination(self):
        self.spots["spots"]*=4
        out=spot_rows(self.c,"spots",["2"],NOW)
        self.assertIn("Page 2/4",out[0]);self.assertEqual(len(out),7)
        self.assertIn("!ham spots 3",out[-1])
    def test_bad_filters(self):
        for w in [["unknown"],["20m","40m"],["41"],["2","3"]]:
            with self.subTest(w=w),self.assertRaises(HamError):parse_filters(w)
    def test_bad_page(self):
        with self.assertRaises(HamError):spot_rows(self.c,"dx",["4"],NOW)
    def test_spots_no_matches(self):
        self.assertIn("No matching",spot_rows(self.c,"ft8",["2m"],NOW)[1])
    def test_psk(self):
        out=psk(self.c,"W1AW","FT8",NOW)
        self.assertIn("1 reports",out[0]);self.assertIn("SNR: -10 dB",out[1])
        psk(self.c,"W1AW","FT8",NOW);self.assertEqual(len(self.requests),1)
        with self.assertRaises(HamError):psk(self.c,"W2ABC","FT8",NOW)
        self.now+=301
        psk(self.c,"W2ABC","FT8",NOW);self.assertEqual(len(self.requests),2)
    def test_alerts(self):self.assertIn("WARNING: Geomagnetic",alerts(self.c,NOW)[1])
    def test_empty_alerts(self):
        self.data[NOAA+"alerts.json"]=[]
        self.assertIn("No matching",alerts(self.c,NOW)[1])
    def test_orbit(self):
        self.assertIn("92.90 min",orbit_summary(self.c,"ISS",NOW))
        orbit_summary(self.c,"ISS",NOW);self.assertEqual(len(self.requests),1)
        self.now+=7201;orbit_summary(self.c,"ISS",NOW);self.assertEqual(len(self.requests),2)
    def test_orbit_pause(self):
        self.data[ORBIT_URL]=HamError("HTTP 403")
        with self.assertRaises(HamError):orbit_summary(self.c,"ISS",NOW)
        with self.assertRaisesRegex(HamError,"paused"):orbit_summary(self.c,"AO-7",NOW)
        self.assertEqual(len(self.requests),1)
    def test_stale_elements(self):
        self.data[ORBIT_URL]=csv_orbit(dict(OMM,EPOCH="2025-01-01T00:00:00"))
        with patch("HamRadio.satellite.skyfield_tools",return_value=(None,None,None)):
            with self.assertRaisesRegex(HamError,"older"):predict(self.c,"ISS",None,NOW)
    def test_pass_validation(self):
        with self.assertRaises(HamError):predict(self.c,"ISS","BAD",NOW)
    def test_missing_dependency(self):
        with patch("HamRadio.satellite.skyfield_tools",side_effect=HamError("Install skyfield")):
            with self.assertRaisesRegex(HamError,"skyfield"):predict(self.c,"ISS",None,NOW)
        self.assertEqual(self.requests,[])
    def test_real_predict_if_installed(self):
        try:import skyfield
        except ImportError:self.skipTest("Skyfield optional dependency not installed")
        position=predict(self.c,"ISS",None,NOW)
        self.assertIn("Altitude",position[0])
        passes=predict(self.c,"ISS","FN31",NOW)
        self.assertIn("Next complete passes",passes[0])
        self.assertGreater(len(passes),1)
    def test_adapter(self):
        irc=IRC();bot=HamRadio(irc);bot.client=self.c;bot.settings={"enabled":True,"relayFilter":False}
        msg=types.SimpleNamespace(nick="user",channel="#chat")
        with patch("HamRadio.plugin.spot_rows",side_effect=lambda c,k,w:spot_rows(c,k,w,NOW)),patch("HamRadio.plugin.alerts",side_effect=lambda c:alerts(c,NOW)),patch("HamRadio.plugin.psk",side_effect=lambda c,call,mode:psk(c,call,mode,NOW)):
            for cmd,expected in [("pota","W1AW"),("dx 20m CW","K1ABC"),("sota","K2ABC"),("ft8","K3ABC"),("ft4","K4ABC"),("psk W1AW","SNR"),("alerts","WARNING"),("sat ISS","92.90"),("sat","AO-7"),("contests","contestcalendar.com"),("worldcall","hamdb.org")]:
                with self.subTest(cmd=cmd):
                    irc.lines.clear();bot.ham(irc,msg,[],cmd);self.assertIn(expected,"\n".join(irc.lines));self.assertNotIn("HamRadio Error","\n".join(irc.lines))
        bot.ham(irc,msg,[],"dx --notice");self.assertTrue(irc.notices)

if __name__=="__main__":unittest.main()
