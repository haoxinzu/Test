from pathlib import Path

from .discovery import candidates
from .errors import NoPlugin
from .loader import load
from .policy.compatibility import supports
from .policy.ranking import rank


class Registry:
    def __init__(self, directory):
        self.directory = Path(directory)
        self._plugins = tuple(load(path) for path in candidates(self.directory))
        self._resolution = {}

    def resolve(self, request):
        # An artifact does not change decoder during process lifetime.
        key = request.route, request.dialect
        if key not in self._resolution:
            eligible = [plugin for plugin in self._plugins if supports(plugin, request)]
            if not eligible:
                raise NoPlugin(f"no decoder for {request.route}/{request.dialect}")
            self._resolution[key] = min(eligible, key=rank)
        return self._resolution[key]
