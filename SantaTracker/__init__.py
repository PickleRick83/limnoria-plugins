"""A Christmas-themed fictional tracking plugin for Limnoria."""
from . import config, plugin
from .tracker import VERSION

__version__ = VERSION
Class = plugin.Class
configure = config.configure
