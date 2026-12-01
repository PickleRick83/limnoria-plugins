"""Regression tests for the IRC command and Flux relay rules."""

from types import SimpleNamespace
from unittest.mock import patch

from supybot.test import ChannelPluginTestCase

from . import config, data, plugin


class OilAndMilesTestCase(ChannelPluginTestCase):
    channel = "#engineering"
    plugins = ("OilAndMiles",)

    def test_command_and_attribution(self):
        row = {
            "official_name": "Catalyst System Efficiency Below Threshold Bank 1",
            "what_it_does_not_prove": "The code alone does not identify a failed part.",
            "url": "https://oilandmiles.com/articles/p0420-code",
        }
        with patch.object(data.DataClient, "oil", return_value=row) as request:
            response = self.getMsg("car code p0420")
        request.assert_called_once_with("/codes/P0420.json", dict)
        self.assertEqual(response.command, "PRIVMSG")
        reply = response.args[1]
        self.assertTrue(reply.startswith("\x02\x0310P0420"))
        self.assertIn("Data: Oil & Miles, CC BY 4.0 " + row["url"], reply)

    def test_relay_origins(self):
        callback = self.irc.getCallback("OilAndMiles")
        cases = (
            ("DALnet", "#Engineering", "sh-link", True),
            ("system", "#engineering", "driver|DALnet", True),
            ("SystemHalt", "#engineering", "driver|DALNET", True),
            ("dalnet", "#engineering", "driver", False),
            ("system", "#engineering", "r1ck", False),
            ("system", "#help", "driver|DALnet", False),
            ("othernetwork", "#engineering", "SH-Link", False),
            ("dalnet", None, "SH-Link", False),
        )
        for network, channel, nick, ignored in cases:
            with self.subTest(network=network, channel=channel, nick=nick):
                irc = SimpleNamespace(network=network)
                msg = SimpleNamespace(channel=channel, nick=nick)
                self.assertEqual(callback._mirrored(irc, msg), ignored)

    def test_mirrored_commands_do_not_reply_or_fetch(self):
        cases = (
            (config.plugin.dalnetNetworks, "SH-Link"),
            (config.plugin.systemhaltNetworks, "r1ck|DALnet"),
        )
        for setting, nick in cases:
            with self.subTest(nick=nick):
                original = setting()
                setting.setValue([self.irc.network])
                try:
                    with patch.object(data.DataClient, "oil") as request:
                        self.assertNoResponse("car code P0420", timeout=0.25,
                                              frm=f"{nick}!relay@example.org")
                    request.assert_not_called()
                finally:
                    setting.setValue(original)

    def test_missing_record_has_own_reply(self):
        with patch.object(data.DataClient, "oil", side_effect=data.MissingRecord):
            reply = self.getMsg("car code P0420").args[1]
        self.assertIn("No matching record in Oil & Miles.", reply)

    def test_channel_keeps_numbered_lookup_argument(self):
        cases = ("coverage 2017 Honda CR-V #2",
                 "compare timing-belt 2019 Honda Odyssey / 2019 Honda Pilot")
        for command in cases:
            with self.subTest(command=command):
                verb, _, query = command.partition(" ")
                with patch.object(plugin.OilAndMiles, "_run", return_value="ok") as run:
                    self.getMsg("car " + command)
                run.assert_called_once_with(verb, query)

    def test_vin_shortcut_does_not_echo_input(self):
        reply = self.getMsg("car vin 1HGCM82633A004352", private=True).args[1]
        self.assertIn("/decoders/vin-decoder", reply)
        self.assertNotIn("1HGCM82633A004352", reply)

    def test_long_utf8_reply_preserves_source(self):
        url = "https://oilandmiles.com/articles/p0420-code"
        reply = plugin.make_reply("Example", "ø" * 300, "Data: Oil & Miles, CC BY 4.0", url)
        self.assertLessEqual(len(reply.encode()), plugin.REPLY_BYTES)
        self.assertTrue(reply.endswith(url))
