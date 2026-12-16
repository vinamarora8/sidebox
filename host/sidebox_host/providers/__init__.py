"""Every feature on the Mac side. Add new providers here."""

from sidebox_host.providers.base import Provider
from sidebox_host.providers.claude import Claude
from sidebox_host.providers.clock import Clock
from sidebox_host.providers.github import GitHub
from sidebox_host.providers.macro import Macro
from sidebox_host.providers.slack import Slack
from sidebox_host.providers.spotify import Spotify
from sidebox_host.providers.volume import Volume

ALL: list[type[Provider]] = [Clock, Spotify, Claude, Volume, Macro, GitHub, Slack]
