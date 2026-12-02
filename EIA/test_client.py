"""Offline tests: python3 EIA/test_client.py (no Limnoria or key needed)."""
import io
import json
import unittest
from urllib.parse import urlsplit, parse_qs
from urllib.error import HTTPError
from client import Client, EIAError, data_params, observation, period_params, state_code, fmt

def response(payload):
    return io.BytesIO(json.dumps({"response":payload}).encode())

class Tests(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(fmt("0"), "0")
        self.assertEqual(fmt("1234.56"), "1,234.56")
        self.assertEqual(fmt("W"),"not reported")
        self.assertEqual(fmt("NaN"),"not reported")

    def test_dates(self):
        self.assertEqual(period_params("2024",True),{"start":"2024","end":"2024"})
        self.assertEqual(period_params("2024-09"),{"start":"2024-09","end":"2024-09"})
        for period in ("2024","2024-13","x"):
            with self.assertRaises(EIAError):
                period_params(period)
        self.assertEqual(state_code("tx"),"TX")
        with self.assertRaises(EIAError):
            state_code("XY")

    def test_series_cache_history_and_missing(self):
        calls=[]
        def opener(req,timeout):
            calls.append(req.full_url)
            return response({"data":[{"period":"2024-09","value":None},{"period":"2024-08","value":"1234","units":"thousand barrels"},{"period":"2024-07","value":"0","units":"thousand barrels"}]})
        c=Client("test-secret",opener=opener)
        result=c.petroleum("production",count=3)
        self.assertIn("1,234 thousand barrels (2024-08)",result)
        self.assertIn("0 thousand barrels",result)
        self.assertEqual(c.petroleum("production",count=3),result)
        self.assertEqual(len(calls),1)
        self.assertEqual(urlsplit(calls[0]).path,"/v2/seriesid/PET.MCRFPUS1.M")
        self.assertNotIn("test-secret",result)

    def test_retail(self):
        def opener(req,timeout):
            u=urlsplit(req.full_url)
            q=parse_qs(u.query)
            self.assertEqual(u.path,"/v2/seriesid/ELEC.PRICE.TX-RES.M")
            self.assertNotIn("start",q)
            return response({"data":[{"period":"2024-10","price":"99"},{"period":"2024-09","price":"14.25","price-units":"cents per kilowatthour"}]})
        row=Client("fake",opener=opener).retail("TX","RES","2024-09",["price"])
        self.assertEqual(observation(row,"price"),"14.25 cents per kilowatthour (2024-09)")

    def test_exact_historical_period(self):
        def opener(req,timeout):
            return response({"data":[{"period":"2026-09","value":99},{"period":"2026-08","value":80}]})
        c=Client("fake",opener=opener)
        self.assertIn("80 thousand barrels (2026-08)",c.petroleum("production","2026-08"))
        self.assertNotIn("99",c.petroleum("production","2026-08"))
        self.assertIn("not reported",c.petroleum("production","2020-01"))

    def test_older_period_filtered_fallback(self):
        calls=[]
        def opener(req,timeout):
            q=parse_qs(urlsplit(req.full_url).query)
            calls.append(q)
            if q.get("start")==["2020-01"]:
                return response({"data":[{"period":"2020-01","value":10}]})
            return response({"data":[{"period":"2026-09","value":99}]})
        rows=Client("fake",opener=opener).series("PET.MCRFPUS1.M","2020-01")
        self.assertEqual(rows[0]["value"],10)
        self.assertEqual(calls[-1]["end"],["2020-01"])

    def test_503_fallback(self):
        calls=[]
        def opener(req,timeout):
            q=parse_qs(urlsplit(req.full_url).query)
            calls.append(q)
            if "sort[0][column]" in q:
                raise HTTPError(req.full_url,503,"fake",None,None)
            return response({"data":[{"period":"2024-09","value":100}]})
        result=Client("fake",opener=opener).petroleum("production")
        self.assertIn("100 thousand barrels",result)
        self.assertEqual(len(calls),2)
        self.assertEqual(calls[1]["length"],["1"])

    def test_reserves_fallback(self):
        def opener(req,timeout):
            if "RES_EPCCOND" in req.full_url:
                raise HTTPError(req.full_url,503,"fake",None,None)
            return response({"data":[{"period":2021,"value":41151,"units":"MMBBL"}]})
        result=Client("fake",opener=opener).petroleum("reserves")
        self.assertIn("41,151 million barrels",result)
        self.assertIn("excludes lease condensate",result)

    def test_summary_common_period(self):
        def opener(req,timeout):
            path=urlsplit(req.full_url).path
            if "PRICE" in path:
                return response({"data":[{"period":"2024-10","price":15},{"period":"2024-09","price":14}]})
            return response({"data":[{"period":"2024-09","sales":100}]})
        row=Client("fake",opener=opener).retail("TX","RES",fields=["price","sales"])
        self.assertEqual(row["period"],"2024-09")
        self.assertEqual(row["price"],14)
        self.assertEqual(row["sales"],100)

    def test_state_profile_discovery(self):
        def opener(req,timeout):
            u=urlsplit(req.full_url)
            if u.path.endswith("/summary"):
                return response({"facets":[{"id":"state","description":"State"}],"frequency":[{"id":"annual"}],"data":{"cap":{"alias":"Net Summer Capacity, All Sectors","units":"MW"},"rank":{"alias":"Net Summer Capacity, All Sectors (U.S. Rank)"},"price":{"alias":"Average Retail Price of Electricity","units":"cents/kWh"}}})
            q=parse_qs(u.query)
            self.assertEqual(q["facets[state][]"],["TX"])
            self.assertEqual(set(q["data[]"]),{"cap","price"})
            return response({"data":[{"period":"2024","cap":"154000","price":"12.5"}]})
        p=Client("fake",opener=opener).state_profile("TX","2024")
        self.assertEqual(observation(*p["capacity"]),"154,000 MW (2024)")

    def test_capacity(self):
        def opener(req,timeout):
            u=urlsplit(req.full_url)
            self.assertTrue(u.path.endswith("/capability/data"))
            q=parse_qs(u.query)
            self.assertEqual(q["facets[stateId][]"],["TX"])
            self.assertEqual(q["facets[producertypeid][]"],["TOT"])
            self.assertEqual(q["facets[energysourceid][]"],["ALL"])
            return response({"data":[{"period":"2025","capability":150000,"capability-units":"megawatts"}]})
        row,field=Client("fake",opener=opener).capacity("TX")
        self.assertEqual(observation(row,field),"150,000 megawatts (2025)")

    def test_generation(self):
        def opener(req,timeout):
            self.assertEqual(urlsplit(req.full_url).path,"/v2/seriesid/ELEC.GEN.ALL-NY-99.M")
            return response({"data":[{"period":"2024-09","generation":"50"}]})
        self.assertEqual(Client("fake",opener=opener).generation("NY")["generation"],"50")

    def test_key_and_http_errors(self):
        with self.assertRaisesRegex(EIAError,"not configured"):
            Client("").get("electricity")
        def opener(req,timeout):
            raise HTTPError(req.full_url,429,"fake",None,None)
        with self.assertRaisesRegex(EIAError,"rate limit") as ctx:
            Client("test-secret",opener=opener).get("electricity")
        self.assertNotIn("test-secret",str(ctx.exception))

    def test_invalid_response(self):
        with self.assertRaises(EIAError):
            Client("fake",opener=lambda *a,**kw:io.BytesIO(b"invalid")).get("electricity")

if __name__=="__main__":
    unittest.main()
