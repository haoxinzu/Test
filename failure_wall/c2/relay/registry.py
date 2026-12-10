from pathlib import Path

from .discovery import candidates
from .errors import NoPlugin
from .loader import load
from .policy.compatibility import supports
from .policy.ranking import rank


class Registry:
    def __init__(self, directory):
        self.directory = Path(directory)

    def resolve(self, request):
        installed = (load(path) for path in candidates(self.directory))
        eligible = (plugin for plugin in installed if supports(plugin, request))
        winner = min(eligible, key=rank, default=None)
        if winner is None:
            raise NoPlugin(f"no decoder for {request.route}/{request.dialect}")
        return winner
