"""Live movie and television lookups for Limnoria."""
from supybot import world
from . import config, plugin
Class = plugin.Class
configure = config.configure
__version__ = "1.0.0"
if world.testing:
    from . import test
