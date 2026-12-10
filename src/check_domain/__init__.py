"""Check that a domain is correctly delegated, served and signed."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("check-domain")
except PackageNotFoundError:  # running from a source tree that isn't installed
    __version__ = "0+unknown"
