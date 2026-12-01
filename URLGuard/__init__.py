"""Preview channel links and optionally check them with Google Safe Browsing."""

from importlib import reload

from . import config, safe_browsing, plugin

reload(safe_browsing)
reload(plugin)

__version__ = "1.0.0"
Class = plugin.Class


def configure(advanced):
    config.conf.registerPlugin("URLGuard", True)
