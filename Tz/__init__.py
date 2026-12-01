"""Show local times and convert times worldwide."""

from importlib import reload

from . import config, plugin

reload(plugin)

__version__ = "1.0.0"
configure = config.configure
Class = plugin.Class
