"""Show worldwide volcano activity and USGS notices on IRC."""

from importlib import reload

from . import config, plugin, world

reload(world)
reload(plugin)

__version__ = "1.1.1"
configure = config.configure
Class = plugin.Class
