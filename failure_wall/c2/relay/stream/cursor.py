class Cursor:
    def __init__(self):
        self.next = 0

    def advance(self, sequence):
        self.next = sequence + 1
