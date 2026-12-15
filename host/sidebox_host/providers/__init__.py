"""Every feature on the Mac side. Add new providers here."""

from sidebox_host.providers.base import Provider
from sidebox_host.providers.claude import Claude
from sidebox_host.providers.clock import Clock
from sidebox_host.providers.github import GitHub
from sidebox_host.providers.layout import Layout
from sidebox_host.providers.macro import Macro
from sidebox_host.providers.spotify import Spotify
from sidebox_host.providers.volume import Volume

# Layout goes first: the board shows nothing until it has one
ALL: list[type[Provider]] = [Layout, Clock, Spotify, Claude, Volume, Macro, GitHub]
