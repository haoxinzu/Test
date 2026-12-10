import asyncio

from .attempts import produce
from .buffer import History
from .events import END, Failure


class Job:
    def __init__(self, request, plugin, upstream, max_attempts, metrics):
        self.request = request
        self.plugin = plugin
        self.upstream = upstream
        self.max_attempts = max_attempts
        self.metrics = metrics
        self.history = History()
        self.listeners = set()
        self.task = None

    def publish(self, event):
        self.history.record(event)
        for listener in self.listeners:
            listener.put_nowait(event)

    async def run(self):
        try:
            await produce(self.request, self.plugin, self.upstream, self.max_attempts,
                          self.publish, self.metrics)
        except Exception as error:
            self.publish(Failure(error))
        else:
            self.publish(END)

        finally:
            self.metrics.increment("producer_done")

    def attach(self):
        listener = asyncio.Queue()
        for event in self.history.replay():
            listener.put_nowait(event)
        self.listeners.add(listener)
        if self.task is None:
            self.task = asyncio.create_task(self.run(), name=f"stream:{self.request.artifact}")
        return listener

    async def frames(self, listener):
        while True:
            event = await listener.get()
            if event is END:
                return
            if isinstance(event, Failure):
                raise event.error
            yield event

    async def stop(self):
        if self.task is not None and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
