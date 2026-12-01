"""Show official Mega Millions and Powerball draw results."""

from importlib import reload

from . import config, plugin

reload(plugin)

__version__ = "1.0.1"
configure = config.configure
Class = plugin.Class
