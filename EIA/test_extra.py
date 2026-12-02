"""Offline tests for weekly petroleum, JODI and isolated grid client."""
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from urllib.parse import urlsplit
from subprocess import CompletedProcess, TimeoutExpired

# Load modules without importing Limnoria-only package __init__.
pkg=types.ModuleType("EIA")
pkg.__path__=[str(Path(__file__).parent)]
sys.modules["EIA"]=pkg
from EIA.client import Client,EIAError
from EIA.jodi import JodiClient,country_code,parse_csv
from EIA.grid_client import GridClient

def payload(rows):
    return io.BytesIO(json.dumps({"response":{"data":rows}}).encode())

class Tests(unittest.TestCase):
    def test_weekly(self):
        def opener(req,timeout):
            self.assertTrue(urlsplit(req.full_url).path.endswith("PET.WCRFPUS2.W"))
            return payload([{"period":"2026-11-20","value":14065,"units":"MBBL/D"},{"period":"2026-11-27","value":14088,"units":"MBBL/D"}])
        self.assertEqual(Client("fake",opener=opener).weekly("production"),"Crude production rate: 14,088 thousand barrels/day (2026-11-27)")

    def test_jodi_csv_and_country(self):
        raw=b"REF_AREA,TIME_PERIOD,ENERGY_PRODUCT,FLOW_BREAKDOWN,UNIT_MEASURE,OBS_VALUE,ASSESSMENT_CODE\nCA,2026-09,CRUDEOIL,INDPROD,KBD,4417.6,1\nCA,2026-09,CRUDEOIL,CLOSTLV,KBBL,63079,1\nCA,2026-09,CRUDEOIL,TOTIMPSB,KBD,-,3\nCA,2026-09,NGL,INDPROD,KBD,999,1\nCA,2026-08,CRUDEOIL,INDPROD,KBD,4200,1\n"
        calls=[]
        def opener(req,timeout):
            calls.append(req.full_url)
            self.assertTrue(req.full_url.endswith("primaryyear2026.csv"))
            return io.BytesIO(raw)
        c=JodiClient(opener=opener)
        code,period,items=c.summary("Canada","2026-09")
        self.assertEqual((code,period),("CA","2026-09"))
        self.assertIn("Production: 4,417.6 thousand barrels/day",items)
        self.assertIn("Imports: not reported",items)
        self.assertIn("Closing stocks: 63,079 thousand barrels",items)
        self.assertEqual(c.summary("CA","2026-09")[2],items)
        self.assertEqual(len(calls),1)
        self.assertEqual(country_code("Saudi Arabia"),"SA")
        with self.assertRaises(EIAError): country_code("bad country")
        with self.assertRaises(EIAError): parse_csv(b"invalid")

    def test_grid_worker_wrapper_cache(self):
        calls=[]
        def runner(args,**kwargs):
            calls.append(args)
            self.assertEqual(args[-2:],["demand","ercot"])
            self.assertEqual(kwargs["timeout"],45)
            self.assertNotIn("EIA_API_KEY",kwargs["env"])
            return CompletedProcess(args,0,stdout=json.dumps({"lines":["Demand: 53,368 MW (2026-12-02 16:55 CST)"]}))
        with tempfile.TemporaryDirectory() as d:
            c=GridClient(d,runner=runner)
            self.assertEqual(c.query("demand","texas")[0],"ercot")
            self.assertIn("53,368",c.query("demand","ercot")[1][0])
            self.assertEqual(len(calls),1)
            with self.assertRaises(EIAError): c.query("demand","invalid")
    def test_grid_timeout(self):
        def runner(args,**kwargs):
            raise TimeoutExpired(args,45)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(EIAError,"timed out"):
                GridClient(d,runner=runner).query("fuelmix","ercot")
    def test_grid_missing_dependency(self):
        def runner(args,**kwargs):
            return CompletedProcess(args,0,stdout='{"error":"Grid Status not installed"}')
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(EIAError,"not installed"):
                GridClient(d,runner=runner).query("demand","ercot")

if __name__=="__main__":
    unittest.main()
