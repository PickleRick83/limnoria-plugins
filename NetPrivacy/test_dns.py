"""Offline DNS response and integration tests."""
import unittest
from client import Client, DNS_TYPES, LookupError, contains_protected, domain_name, parse_dns

def response(name="example.com", kind="A", values=None, status=0):
    if values is None:
        values = ["93.184.215.14"]
    return {"success": True, "data": {"domain": name, "type": kind, "status": status,
            "records": [{"name": name, "type": DNS_TYPES[kind], "TTL": 300, "data": v} for v in values]}}

class DNSTests(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(domain_name("Example.COM."), "example.com")
        self.assertEqual(domain_name("bücher.example"), "xn--bcher-kva.example")
        self.assertEqual(domain_name("_dmarc.example.com"), "_dmarc.example.com")

    def test_bad_names(self):
        for name in ("https://example.com", "example.com/path", "foo", "8.8.8.8", "127.0.0.1", "a..com", "-a.com", "a-.com", "*.com", "8.8.8.8.in-addr.arpa", "example.com?type=ANY", "a"*64+".com", "a.com\n", None):
            with self.subTest(name=name), self.assertRaises(LookupError):
                domain_name(name)

    def test_all_types(self):
        values = {"A": "93.184.215.14", "AAAA": "2606:4700:4700::1111",
                  "MX": "10 mail.example.com.", "NS": "ns.example.com.",
                  "TXT": '"test record"', "CNAME": "example.net.",
                  "CAA": '0 issue "example.net"', "SOA": "ns.example.com. hostmaster.example.com. 1 2 3 4 5"}
        for kind, value in values.items():
            with self.subTest(kind=kind):
                self.assertEqual(parse_dns(response(kind=kind, values=[value]), "example.com", kind)["records"], [(value, 300)])

    def test_nxdomain(self):
        result = parse_dns(response(values=[], status=3), "example.com", "A")
        self.assertEqual(result, {"status": 3, "records": []})

    def test_servfail(self):
        with self.assertRaises(LookupError):
            parse_dns(response(status=2), "example.com", "A")

    def test_wrong_name_type(self):
        for payload in (response(name="example.net"), response(kind="MX"), {"success": True, "data": {"domain": None}}):
            with self.assertRaises(LookupError):
                parse_dns(payload, "example.com", "A")

    def test_wrong_records_and_private_ips(self):
        payload = response(values=["127.0.0.1", "10.0.0.1", "not an ip", "93.184.215.14", "93.184.215.14"])
        payload["data"]["records"].append({"type": 5, "data": "alias.example.com.", "TTL": 300})
        self.assertEqual(parse_dns(payload, "example.com", "A")["records"], [("93.184.215.14", 300)])

    def test_invalid_ttl(self):
        payload = response()
        payload["data"]["records"][0]["TTL"] = -1
        self.assertIsNone(parse_dns(payload, "example.com", "A")["records"][0][1])

    def test_dual_stack_cache_and_limit(self):
        calls = []
        clock = [0]
        def fetch(n, k):
            calls.append((n, k))
            return response(n, k, ["93.184.215.14"] if k == "A" else ["2606:4700:4700::1111"])
        c = Client(clock=lambda: clock[0], dns_fetch=fetch)
        _, results = c.dns("Example.COM.", ("A", "AAAA"), set())
        self.assertEqual(set(results), {"A", "AAAA"})
        self.assertEqual(len(calls), 2)
        c.dns("example.com", ("A",), set())
        self.assertEqual(len(calls), 2)
        with self.assertRaises(LookupError):
            c.dns("example.net", ("A",), set())
        clock[0] = 4
        c.dns("example.net", ("A",), set())
        self.assertEqual(len(calls), 3)

    def test_partial_failure(self):
        def fetch(n, k):
            if k == "AAAA":
                raise LookupError("upstream failed")
            return response(n, k)
        c = Client(dns_fetch=fetch)
        _, result = c.dns("example.com", ("A", "AAAA"), set())
        self.assertIsNone(result["AAAA"])
        self.assertTrue(result["A"]["records"])

    def test_protected_in_dns(self):
        c = Client(dns_fetch=lambda n,k: response(n,k,["1.1.1.1"]))
        with self.assertRaisesRegex(LookupError, "Lookup unavailable"):
            c.dns("example.com", ("A",), {"1.1.1.1"})

    def test_protection_after_cached_response(self):
        c = Client(dns_fetch=lambda n,k: response(n,k,["1.1.1.1"]))
        c.dns("example.com", ("A",), set())
        with self.assertRaises(LookupError):
            c.dns("example.com", ("A",), {"1.1.1.1"})

    def test_protected_ipv6(self):
        c = Client(dns_fetch=lambda n,k: response(n,k,["2606:4700:4700:0:0:0:0:1111"]))
        with self.assertRaises(LookupError):
            c.dns("example.com", ("AAAA",), {"2606:4700:4700::1111"})

    def test_protected_txt(self):
        self.assertTrue(contains_protected("ip4:1.1.1.1/32", {"1.1.1.1"}))
        self.assertTrue(contains_protected("ip6:2606:4700:4700:0:0:0:0:1111", {"2606:4700:4700::1111"}))
        c = Client(dns_fetch=lambda n,k: response(n,k,["ip4:1.1.1.1"]))
        with self.assertRaises(LookupError):
            c.dns("example.com", ("TXT",), {"1.1.1.1"})

    def test_unsupported_type(self):
        c = Client(dns_fetch=lambda *_: self.fail("unsupported type queried"))
        for kinds in (("ANY",),("A","MX"),()):
            with self.assertRaises(LookupError):
                c.dns("example.com", kinds, set())

    def test_shared_lock(self):
        c = Client(dns_fetch=lambda *_: self.fail("busy query attempted"))
        with c.lock, self.assertRaises(LookupError):
            c.dns("example.com", ("A",), set())

if __name__ == "__main__":
    unittest.main()
