from .defaults import BUILTINS, MAX_ATTEMPTS
from .identity import stream_key
from .metrics import Metrics
from .registry import Registry
from .stream.job import Job


class Relay:
    def __init__(self, plugin_dir=BUILTINS, upstream=None, max_attempts=MAX_ATTEMPTS):
        if upstream is None:
            raise TypeError("upstream is required")
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        self.registry = Registry(plugin_dir)
        self.upstream = upstream
        self.max_attempts = max_attempts
        self.metrics = Metrics()
        self.jobs = {}

    async def subscribe(self, request):
        key = stream_key(request)
        job = self.jobs.get(key)
        if job is None:
            plugin = self.registry.resolve(request)
            job = Job(request, plugin, self.upstream, self.max_attempts, self.metrics)
            self.jobs[key] = job
        try:
            async for frame in job.frames():
                yield frame
        finally:
            self.jobs.pop(key, None)
            await job.stop()
