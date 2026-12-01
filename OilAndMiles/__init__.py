"""Automotive lookups and guides for Limnoria."""

from importlib import reload

from supybot import world

from . import config, data, plugin

reload(data)
reload(plugin)

__version__ = "0.1.0"
configure = config.configure
Class = plugin.Class

if world.testing:
    from . import test
