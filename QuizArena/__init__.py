"""An original multiplayer IRC knowledge game."""
from supybot import world
from . import config, plugin
__version__ = "1.1.0"
Class = plugin.Class
configure = config.configure
if world.testing:
    from . import test
