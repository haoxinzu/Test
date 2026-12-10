import json
import sys
from pathlib import Path

MODEL = json.loads(Path(__file__).with_name("fit.json").read_text())


def predict(case):
    x, v, mode = case["reset"]
    initial = x
    rail, bias = case["taps"]
    for drive, trim in case["controls"]:
        if trim:
            mode = trim
        features = [1, x, v, drive, rail, bias, mode, mode * v, mode * drive,
                    mode * rail * drive, rail * drive, mode * bias]
        v = sum(a * b for a, b in zip(features, MODEL["coefficients"]))
        x += v
    delta = x - initial
    return 1 if delta > .55 else -1 if delta < -.55 else 0


for line in sys.stdin:
    print(json.dumps(predict(json.loads(line))))
