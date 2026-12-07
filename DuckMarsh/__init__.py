"""Original arcade-style multiplayer marsh encounters for IRC."""
from supybot import world
from . import config, plugin
__version__ = "2.1.1"
Class = plugin.Class
configure = config.configure
if world.testing:
    from . import test
