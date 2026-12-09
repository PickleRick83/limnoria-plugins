"""Offline tests: synthetic API responses only; never contact OMDb."""
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch
from supybot import conf, ircutils
from supybot.test import ChannelPluginTestCase
from .client import Client, CinemaError, read_key, imdb_url
from .presentation import parse, Format, MAX_LINE
from .plugin import CinemaDB
from .relay import source_network

# Synthetic fixtures, not a bundled movie database.
MOVIE={"Response":"True","Title":"Example Film","Year":"2021","Rated":"PG","Runtime":"100 min",
       "Genre":"Drama","Director":"Example Director","Actors":"Example Actor","Writer":"Example Writer",
       "imdbRating":"8.0","imdbVotes":"42","Ratings":[{"Source":"Rotten Tomatoes","Value":"80%"},
       {"Source":"Metacritic","Value":"70/100"}],"Plot":"An example plot.","Awards":"One nomination",
       "BoxOffice":"$100","imdbID":"tt1234567","Type":"movie"}
SERIES=dict(MOVIE,Title="Example Series",Type="series",totalSeasons="3")
EPISODE=dict(MOVIE,Type="episode",Title="Example Episode",Season="1",Episode="2")
SEASON={"Response":"True","Title":"Example Series","Season":"1","Episodes":[
    {"Title":f"Episode {i}","Episode":str(i),"imdbRating":"7.0","imdbID":f"tt123{i:04d}"} for i in range(1,13)]}
SEARCH={"Response":"True","Search":[dict(MOVIE,Title=f"Match {i}",imdbID=f"tt123{i:04d}") for i in range(1,11)],"totalResults":"22"}

class FakeClient:
    def lookup(self,title,kind,year=None,season=None,episode=None,plot="short"):
        if episode:return EPISODE
        if season:return SEASON
        return SERIES if kind=="series" else MOVIE
    def search(self,*args,**kwargs):return SEARCH

class CoreTests(unittest.TestCase):
    def test_parse(self):
        mode,title,opts,season,episode=parse("episode Example Series 1 2 --notice","series")
        self.assertEqual((mode,title,season,episode,opts["notice"]),("episode","Example Series",1,2,True))
        self.assertEqual(parse("Dune 2021","movie")[1:2],("Dune",))
        self.assertEqual(parse("Schindler's List","movie")[1],"Schindler's List")
        self.assertEqual(parse("imdb tt1234567","movie")[1],"tt1234567")
        self.assertEqual(parse("search Batman --page 2","movie")[2]["page"],2)
        self.assertEqual(parse("1917","movie")[1],"1917")
        with self.assertRaises(CinemaError):parse("season Example 1","movie")
        with self.assertRaises(CinemaError):parse("search Batman --page 101","movie")
    def test_http(self):
        requests=[]
        def opener(req,timeout):
            requests.append((req.full_url,timeout))
            return io.BytesIO(json.dumps(MOVIE).encode())
        c=Client("notarealkey",opener=opener)
        self.assertEqual(c.lookup("Example Film","movie",2021)["Title"],"Example Film")
        p=parse_qs(urlsplit(requests[0][0]).query)
        self.assertEqual(p["t"],["Example Film"])
        self.assertEqual(p["type"],["movie"])
        self.assertEqual(p["y"],["2021"])
        self.assertEqual(urlsplit(requests[0][0]).scheme,"https")
        c.lookup("Example Film","movie",2021)
        self.assertEqual(len(requests),2) # no response cache
        with self.assertRaises(CinemaError):c.lookup("Example Film","series")
    def test_provider_failure(self):
        c=Client("dummy",opener=lambda *a,**k:io.BytesIO(b'{"Response":"False","Error":"Invalid API key!"}'))
        with self.assertRaisesRegex(CinemaError,"invalid or not activated"):c.lookup("Example Film","movie")
    def test_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"key";p.write_text("dummykey\n");p.chmod(0o600)
            self.assertEqual(read_key(p),"dummykey")
            p.chmod(0o644)
            with self.assertRaises(CinemaError):read_key(p)
    def test_format(self):
        f=Format(True)
        lines=f.details("summary",MOVIE,"movie")
        self.assertEqual(len(lines),5)
        self.assertIn("\x02",lines[0]);self.assertIn("\x03",lines[0])
        self.assertIn("IMDb",ircutils.stripFormatting(lines[2]))
        self.assertIn("https://www.imdb.com/title/tt1234567/",lines[-1])
        self.assertTrue(all(len(s.encode())<=MAX_LINE for s in lines))
        self.assertFalse(imdb_url("tt1234567\nmalicious"))
        self.assertEqual(len(f.search(SEARCH,1,"movie","Example")),6)
        self.assertEqual(len(f.season(SEASON,2)),3)
    def test_missing(self):
        lines=Format(False).details("boxoffice",dict(MOVIE,BoxOffice="N/A"),"movie")
        self.assertIn("Not reported",lines[1])
        self.assertNotIn("\x03",lines[0])
    def test_relay(self):
        settings=dict(enabled=True,channels={"#engineering"},relay_network="dalnet",
                      relay_nick="SH-Link",peer_network="system",peer_suffix="|dalnet")
        self.assertEqual(source_network("dalnet","#engineering","SH-Link",**settings),"system")
        self.assertEqual(source_network("system","#engineering","r1ck|dalnet",**settings),"dalnet")
        self.assertIsNone(source_network("dalnet","#other","SH-Link",**settings))

class CinemaDBTestCase(ChannelPluginTestCase):
    plugins=("CinemaDB",)
    def setUp(self):
        super().setUp()
        conf.supybot.plugins.CinemaDB.messageDelay.setValue(0)
        conf.supybot.plugins.CinemaDB.cooldown.setValue(0)
        conf.supybot.plugins.CinemaDB.color.setValue(False)
        self.mock=patch.object(CinemaDB,"_client",return_value=FakeClient())
        self.mock.start()
        self.addCleanup(self.mock.stop)
    def test_movie(self):
        self.assertRegexp("movie Example Film",r"CinemaDB Movie \| Example Film")
    def test_tv(self):
        self.assertRegexp("tv Example Series",r"CinemaDB TV \| Example Series")
    def test_season(self):
        self.assertRegexp("tv season Example Series 1 --page 2",r"Page 2/2")
    def test_notice(self):
        response=self._feedMsg("movie Example Film --notice")
        self.assertEqual(response.command,"NOTICE")
        self.assertEqual(response.args[0],self.nick)
    def test_status(self):
        self.assertRegexp("cinema status",r"Operational")
    def test_help(self):
        self.assertRegexp("cinema help",r"CinemaDB Movies")
