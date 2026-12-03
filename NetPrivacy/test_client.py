import tempfile
import unittest
from pathlib import Path
from client import Client, LookupError, address, protected, parse_result, relayed, safe

def fixture(ip="8.8.8.8"):
    return {"success": True, "data": {"ip": ip,
        "location": {"city": "Ashburn", "region": "Virginia", "country": "US",
                     "country_name": "United States", "postal_code": "20149",
                     "latitude": 39.03, "longitude": -77.5, "timezone": "America/New_York"},
        "network": {"asn": 15169, "isp": "Google LLC", "org": "Google Public DNS"},
        "privacy": {"hosting": True, "proxy": False, "mobile": False}}}

class ClientTest(unittest.TestCase):
    def test_public_ipv4(self):
        self.assertEqual(address("8.8.8.8"), "8.8.8.8")
    def test_public_ipv6(self):
        self.assertEqual(address("2001:4860:4860:0:0:0:0:8888"), "2001:4860:4860::8888")
    def test_invalid(self):
        for value in ("127.0.0.1", "10.0.0.1", "169.254.1.1", "::1", "224.0.0.1", "example.com", "8.8.8.8?x=1", "", None):
            with self.subTest(value=value), self.assertRaises(LookupError):
                address(value)
    def test_resolver_detail(self):
        result = parse_result(fixture(), "8.8.8.8")
        self.assertEqual(result["location"]["city"], "Ashburn")
        self.assertEqual(result["location"]["latitude"], "39.03")
    def test_other_ip_coarse_only(self):
        row = parse_result(fixture("208.67.222.222"), "208.67.222.222")
        self.assertEqual(set(row["location"]), {"region", "country", "country_name"})
    def test_wrong_ip(self):
        with self.assertRaises(LookupError):
            parse_result(fixture(), "1.1.1.1")
    def test_failed_response(self):
        for payload in ({"success":False}, [], {"success":True,"data":None}):
            with self.assertRaises(LookupError):
                parse_result(payload, "8.8.8.8")
    def test_missing_flags(self):
        payload = fixture()
        payload["data"]["privacy"] = {"hosting":"false"}
        self.assertIsNone(parse_result(payload, "8.8.8.8")["privacy"]["hosting"])
    def test_sanitize(self):
        self.assertEqual(safe("a\x02b\r\n"), "ab")
        self.assertLessEqual(len(safe("多"*100).encode()), 90)
    def test_protected_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"protected.txt"
            with self.assertRaises(LookupError):
                protected(p)
            p.write_text("1.1.1.1 # test\n")
            self.assertEqual(protected(p), {"1.1.1.1"})
            p.write_text("not an address")
            with self.assertRaises(LookupError):
                protected(p)
    def test_denied_before_fetch(self):
        c = Client(fetch=lambda _: self.fail("protected address requested"))
        with self.assertRaises(LookupError):
            c.lookup("1.1.1.1", {"1.1.1.1"})
    def test_cache_and_cooldown(self):
        calls = []
        clock = [0]
        c = Client(ttl=10, clock=lambda: clock[0], fetch=lambda ip: (calls.append(ip), fixture(ip))[1])
        self.assertEqual(c.lookup("8.8.8.8", set()), c.lookup("8.8.8.8", set()))
        self.assertEqual(len(calls), 1)
        with self.assertRaises(LookupError):
            c.lookup("1.1.1.1", set())
        clock[0] = 11
        c.lookup("8.8.8.8", set())
        self.assertEqual(len(calls), 2)
        with self.assertRaises(LookupError):
            c.lookup("8.8.8.8", {"8.8.8.8"})
    def test_fresh_status(self):
        clock = [0]
        calls = []
        c = Client(clock=lambda: clock[0], fetch=lambda ip: (calls.append(ip), fixture(ip))[1])
        c.lookup("8.8.8.8", set())
        clock[0] = 4
        c.lookup("8.8.8.8", set(), fresh=True)
        self.assertEqual(len(calls), 2)
    def test_busy(self):
        c = Client(fetch=lambda ip: fixture(ip))
        with c.lock, self.assertRaises(LookupError):
            c.lookup("8.8.8.8", set())
    def test_relay(self):
        args = ("#engineering", "dalnet", "SH-Link", "system", "|dalnet")
        self.assertTrue(relayed("#Engineering", "DALnet", "sh-link", *args))
        self.assertTrue(relayed("#engineering", "system", "r1ck|dalnet", *args))
        self.assertFalse(relayed("#engineering", "dalnet", "r1ck", *args))
        self.assertFalse(relayed("#flux", "dalnet", "SH-Link", *args))
        self.assertFalse(relayed(None, "dalnet", "SH-Link", *args))

if __name__ == "__main__":
    unittest.main()
