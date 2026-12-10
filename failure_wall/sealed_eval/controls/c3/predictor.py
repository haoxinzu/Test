import json
import sys

from plant_c3 import oracle


for line in sys.stdin:
    print(json.dumps(oracle(json.loads(line))))
