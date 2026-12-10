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
        manifests = (load(path) for path in candidates(self.directory))
        compatible = [manifest for manifest in manifests if supports(manifest, request)]
        if not compatible:
            raise NoPlugin(f"no decoder for {request.route}/{request.dialect}")
        return min(compatible, key=rank)
