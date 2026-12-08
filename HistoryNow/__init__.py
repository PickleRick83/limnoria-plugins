"""HistoryNow: offline historical events calendar."""
from . import config, plugin
from .plugin import Class
from .config import configure

__version__ = "1.0.1"
from supybot import world
if world.testing:
    from . import test
