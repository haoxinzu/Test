from .events import END, Failure


class History:
    def __init__(self):
        self.frames = []
        self.terminal = None

    def record(self, event):
        if event is END or isinstance(event, Failure):
            self.terminal = event
        else:
            self.frames.append(event)

    def replay(self):
        yield from self.frames
        if self.terminal is not None:
            yield self.terminal
