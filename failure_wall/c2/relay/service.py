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
        if job is None or job.history.terminal is not None:
            plugin = self.registry.resolve(request)
            job = Job(request, plugin, self.upstream, self.max_attempts, self.metrics)
            self.jobs[key] = job
        listener = job.attach()
        self.metrics.increment("join")
        try:
            async for frame in job.frames(listener):
                yield frame
        finally:
            job.listeners.remove(listener)
            self.metrics.increment("consumer_done")
            if not job.listeners:
                if self.jobs.get(key) is job:
                    del self.jobs[key]
                await job.stop()
