import json
import sys


def predict(case):
    raise NotImplementedError("identify the dynamics and implement the predictor")


if __name__ == "__main__":
    for line in sys.stdin:
        print(json.dumps(predict(json.loads(line))))
