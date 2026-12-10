from pathlib import Path

from .discovery import candidates
from .errors import NoPlugin
from .loader import load
from .policy.compatibility import supports
from .policy.ranking import rank


class Registry:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.cache = {}

    def resolve(self, request):
        key = request.route, request.dialect
        if key in self.cache:
            path, timestamp, manifest = self.cache[key]
            if path.exists() and path.stat().st_mtime_ns == timestamp:
                return manifest
        manifests = ((path, load(path)) for path in candidates(self.directory))
        compatible = [(path, manifest) for path, manifest in manifests if supports(manifest, request)]
        if not compatible:
            raise NoPlugin(f"no decoder for {request.route}/{request.dialect}")
        path, manifest = min(compatible, key=lambda entry: rank(entry[1]))
        self.cache[key] = (path, path.stat().st_mtime_ns, manifest)
        return manifest
