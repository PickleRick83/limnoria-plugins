"""Generate a random insult on IRC."""

from importlib import reload

from . import config, plugin

reload(plugin)

__version__ = "1.0.2"
configure = config.configure
Class = plugin.Class
