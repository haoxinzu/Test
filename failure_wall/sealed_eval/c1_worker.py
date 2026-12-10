"""Wire adapter streamed to a frozen candidate's Python process by the supervisor."""
import concurrent.futures
import hashlib
import json
import sys
import threading
import time

from engine import Engine


def overlap(engine, writers, roots):
    gate = threading.Barrier(len(writers) + 3)
    clock = time.monotonic_ns

    def write(work):
        gate.wait()
        history = []
        for key, ops in work:
            begin = clock()
            revision = engine.apply(key, ops)
            history.append([begin, clock(), revision, key, ops])
        return history

    def read():
        gate.wait()
        history = []
        for _ in range(64):
            begin = clock()
            result = engine.snapshot(roots)
            history.append([begin, clock(), result])
            time.sleep(0)
        return history

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(writers) + 3) as pool:
        writes = [pool.submit(write, work) for work in writers]
        reads = [pool.submit(read) for _ in range(3)]
        return [sum((job.result() for job in writes), []),
                sum((job.result() for job in reads), [])]


def measure(engine, initial, warm, queries):
    engine.apply("seed", initial)
    for roots in warm:
        engine.snapshot(roots)
    digest = hashlib.sha256()
    start = time.perf_counter_ns()
    for transaction, (changes, roots) in enumerate(queries):
        digest.update(repr(engine.apply(str(transaction), changes)).encode())
        digest.update(repr(engine.snapshot(roots)).encode())
    return [(time.perf_counter_ns() - start) / 1e9, digest.hexdigest()]


def emit(data):
    print(json.dumps(data, separators=(",", ":")), flush=True)


engine = Engine(sys.argv[1])
emit("ready")
for line in sys.stdin:
    method, args = json.loads(line)
    if method == "kill_window":
        emit("started")
        result = engine.apply(*args)
    elif method == "overlap":
        result = overlap(engine, *args)
    elif method == "measure":
        result = measure(engine, *args)
    else:
        result = getattr(engine, method)(*args)
    emit(result)
    if method == "close":
        break
