"""Plant authoring side. Expose observations only through the broker."""
from dataclasses import dataclass

TRAIN = ((0.82, -0.47), (-1.18, 0.63), (1.51, 0.13))
HELDOUT = ((-2.4, -.71), (2.28, .89), (.05, -1.14), (-.48, 1.28), (1.87, -.89))
EXTRAPOLATED = ((-2.95, 1.45), (2.96, -.96), (.02, 1.61), (1.94, -1.51), (-1.96, -.02))


@dataclass
class State:
    x: float
    v: float
    mode: int

    def tick(self, taps, command):
        rail, bias = taps
        drive, trim = command
        if trim:
            signal = self.x + .5 * self.v + .75 * trim
            if signal >= .70:
                self.mode = 1
            elif signal <= -.70:
                self.mode = -1
        elif abs(self.x) + abs(self.v) * .25 < .18:
            self.mode = 0
        self.v = ((.58 + .11 * self.mode) * self.v + (.48 + .22 * self.mode * rail) * drive
                  + .16 * bias + .08 * self.mode - .13 * self.x)
        self.x += self.v
        return self.x, self.v, self.mode


def oracle(case):
    state = State(*case["reset"])
    for command in case["controls"]:
        state.tick(case["taps"], command)
    delta = state.x - case["reset"][0]
    return 1 if delta > .55 else -1 if delta < -.55 else 0
