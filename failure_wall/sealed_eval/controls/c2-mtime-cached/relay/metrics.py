from collections import Counter


class Metrics:
    def __init__(self):
        self.counts = Counter()

    def increment(self, name):
        self.counts[name] += 1
