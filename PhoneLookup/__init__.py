"""Inspect phone-number metadata and optionally look up U.S. carriers."""

from importlib import reload

from . import config, plugin

reload(config)
reload(plugin)

__version__ = "1.3.1"
configure = config.configure
Class = plugin.Class
