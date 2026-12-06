"""Offline Bible study and biblical history for Limnoria."""
from supybot import world
from . import config, plugin

__version__ = "1.0.0"
Class = plugin.Class
configure = config.configure

if world.testing:
    from . import test
