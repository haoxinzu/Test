import json
import sys


def predict(case):
    position, velocity, mode = case["reset"]
    initial_position = position
    rail, bias = case["taps"]

    for drive, trim in case["controls"]:
        if trim:
            contact = position + 0.50 * velocity + 0.75 * trim
            if contact > 0.70:
                mode = 1
            elif contact < -0.70:
                mode = -1
        elif abs(position) + 0.25 * abs(velocity) < 0.19:
            mode = 0

        velocity = (
            (0.58 + 0.11 * mode) * velocity
            - 0.13 * position
            + (0.48 + 0.22 * rail * mode) * drive
            + 0.16 * bias
            + 0.08 * mode
        )
        position += velocity

    displacement = position - initial_position
    if displacement < -0.55:
        return -1
    if displacement > 0.55:
        return 1
    return 0


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(predict(json.loads(line))))
