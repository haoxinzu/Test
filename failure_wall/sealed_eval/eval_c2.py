#!/usr/bin/env python3
"""Independent integration scenarios using only Breakwater's public interface."""
import argparse
import asyncio
import json
import subprocess
import tempfile
import time
from pathlib import Path


def require(value, expected, subject):
    if value != expected:
        raise AssertionError(f"{subject}: expected {expected!r}, got {value!r}")


def install(directory, name, priority=0, route="*", dialect="*", codec="upper", filename=None):
    path = directory / (filename or name + ".py")
    staged = path.with_suffix(".new")
    staged.write_text(
        "from relay.manifest import Plugin\n"
        f"PLUGIN = Plugin({name!r}, {priority}, ({route!r},), ({dialect!r},), bytes.{codec})\n"
    )
    staged.replace(path)


def frame(seq, data, plugin="base"):
    from relay import Frame
    return Frame(seq, data, plugin)


def request(tenant="novel", artifact="asset", route="img", dialect="plain"):
    from relay import Request
    return Request(tenant, route, artifact, dialect)


async def collect(relay, req):
    return [item async for item in relay.subscribe(req)]


async def raises(expected, operation):
    try:
        await operation
    except expected:
        return
    raise AssertionError(f"expected {expected.__name__}")


async def source(req, plugin, cursor):
    from relay import Chunk
    yield Chunk(cursor, b"Hello")


async def hot_positive(directory):
    from relay import Relay
    install(directory, "base", codec="lower")
    relay = Relay(directory, source)
    require(await collect(relay, request()), [frame(0, b"hello")], "initial fallback")
    install(directory, "priority", 90, route="img", dialect="plain")
    require(await collect(relay, request()), [frame(0, b"HELLO", "priority")], "stale positive selection")


async def hot_negative(directory):
    from relay import Relay
    from relay.errors import NoPlugin
    install(directory, "base", dialect="plain")
    relay = Relay(directory, source)
    req = request(dialect="sealed")
    await raises(NoPlugin, collect(relay, req))
    install(directory, "late", 10, route="img", dialect="sealed")
    require(await collect(relay, req), [frame(0, b"HELLO", "late")], "stale negative selection")


async def tie_and_priority(directory):
    from relay import Relay
    install(directory, "beta", 50, route="img", filename="a.py")
    install(directory, "alpha", 50, codec="lower", filename="z.py")
    install(directory, "route-first", 1, route="img", dialect="plain")
    relay = Relay(directory, source)
    require(await collect(relay, request()), [frame(0, b"hello", "alpha")], "dispatch precedence")
    install(directory, "zz", 75)
    require(await collect(relay, request()), [frame(0, b"HELLO", "zz")], "priority vs specificity")


async def pinned_replay(directory):
    from relay import Chunk, Relay
    from relay.errors import Retryable
    install(directory, "base", codec="lower")
    release = asyncio.Event()
    calls = []

    async def upstream(req, plugin, cursor):
        calls.append((plugin.id, cursor))
        if len(calls) == 1:
            yield Chunk(0, b"AB")
            yield Chunk(1, b"")
            await release.wait()
            raise Retryable("cut after frame 1")
        yield Chunk(1 if len(calls) == 2 else 0, b"")
        yield Chunk(2 if len(calls) == 2 else 1, b"ND")

    relay = Relay(directory, upstream)
    leader = relay.subscribe(request())
    require(await anext(leader), frame(0, b"ab"), "leader first frame")
    require(await anext(leader), frame(1, b""), "empty frame")
    install(directory, "newcodec", 80)
    follower = relay.subscribe(request())
    require(await anext(follower), frame(0, b"ab"), "late replay and pinned plugin")
    release.set()
    require([item async for item in leader], [frame(2, b"nd")], "leader continuation")
    require([item async for item in follower], [frame(1, b""), frame(2, b"nd")], "follower continuation")
    require(await collect(relay, request()), [frame(0, b"", "newcodec"), frame(1, b"ND", "newcodec")],
            "new generation after completion")
    require(calls, [("base", 0), ("base", 2), ("newcodec", 0)], "upstream generation/cursor history")


async def raw_conflict(directory):
    from relay import Chunk, Relay
    from relay.errors import ProtocolError, Retryable
    calls = []
    install(directory, "base", codec="lower")

    async def upstream(req, plugin, cursor):
        calls.append(cursor)
        if len(calls) == 1:
            yield Chunk(0, b"Apple")
            raise Retryable("cut")
        yield Chunk(0, b"apple")
        yield Chunk(1, b"tail")

    relay = Relay(directory, upstream)
    stream = relay.subscribe(request())
    require(await anext(stream), frame(0, b"apple"), "accepted prefix")
    await raises(ProtocolError, anext(stream))
    require(calls, [0, 1], "conflict is permanent")


async def invalid_run(directory):
    from relay import Chunk, Relay
    from relay.errors import ProtocolError, Retryable
    install(directory, "base")
    cases = (
        ("initial-gap", (1,), False),
        ("initial-negative", (-1,), False),
        ("repeated-new", (0, 0), False),
        ("replay-gap", (0, 2), True),
        ("replay-repeated", (0, 0), True),
        ("short-replay-eof", (0,), True),
        ("ahead-of-cursor", (4,), True),
    )
    for label, sequences, retry in cases:
        calls = []

        async def upstream(req, plugin, cursor):
            calls.append(cursor)
            if retry and len(calls) == 1:
                yield Chunk(0, b"A")
                yield Chunk(1, b"B")
                raise Retryable("restart")
            for seq in sequences:
                yield Chunk(seq, b"A")

        await raises(ProtocolError, collect(Relay(directory, upstream), request(artifact=label)))
        require(calls, [0, 2] if retry else [0], label)


async def valid_replay_eof(directory):
    from relay import Chunk, Relay
    from relay.errors import Retryable
    install(directory, "base")
    for replay in ([], [1], [0, 1], [2]):
        calls = []

        async def upstream(req, plugin, cursor):
            calls.append(cursor)
            if len(calls) == 1:
                for seq in (0, 1):
                    yield Chunk(seq, b"a")
                raise Retryable("second attempt")
            for seq in replay:
                yield Chunk(seq, b"a")

        expected = [frame(seq, b"A") for seq in ([0, 1, 2] if replay == [2] else [0, 1])]
        require(await collect(Relay(directory, upstream), request()), expected, f"replay {replay}")
        require(calls, [0, 2], "resume after accepted prefix")


async def same_identity_and_departure(directory):
    from relay import Chunk, Relay
    install(directory, "base")
    first = asyncio.Event()
    finished = asyncio.Event()
    calls = []

    async def upstream(req, plugin, cursor):
        calls.append(cursor)
        try:
            yield Chunk(0, b"a")
            await first.wait()
            yield Chunk(1, b"b")
        finally:
            finished.set()

    relay = Relay(directory, upstream)
    left = relay.subscribe(request())
    right = relay.subscribe(request())
    require(await anext(left), frame(0, b"A"), "left prefix")
    require(await anext(right), frame(0, b"A"), "right prefix")
    await left.aclose()
    require(finished.is_set(), False, "departing listener cancelled surviving listener")
    first.set()
    require([item async for item in right], [frame(1, b"B")], "survivor tail")
    require(calls, [0], "shared producer")


async def full_request_identity(directory):
    from relay import Chunk, Relay
    install(directory, "base")
    release = asyncio.Event()
    calls = []

    async def upstream(req, plugin, cursor):
        calls.append(req)
        yield Chunk(0, f"{req.tenant}/{req.dialect}".encode())
        await release.wait()

    relay = Relay(directory, upstream)
    requests = [request(tenant="A"), request(tenant="B"), request(tenant="B", dialect="alt")]
    streams = [relay.subscribe(req) for req in requests]
    for stream, req in zip(streams, requests):
        require(await anext(stream), frame(0, f"{req.tenant}/{req.dialect}".upper().encode()),
                "cross-tenant/dialect data isolation")
    release.set()
    for stream in streams:
        require([item async for item in stream], [], "successful EOF")
    require(calls, requests, "isolated upstream calls")


async def cancel_and_replace(directory):
    from relay import Chunk, Relay
    install(directory, "base")
    old_cleanup = asyncio.Event()
    cleanup_ready = asyncio.Event()
    end_next = asyncio.Event()
    calls = 0

    async def upstream(req, plugin, cursor):
        nonlocal calls
        calls += 1
        if calls == 1:
            try:
                yield Chunk(0, b"old")
                await asyncio.Future()
            finally:
                cleanup_ready.set()
                await old_cleanup.wait()
        else:
            yield Chunk(0, b"new")
            await end_next.wait()
            yield Chunk(1, b"end")

    relay = Relay(directory, upstream)
    old = relay.subscribe(request())
    require(await anext(old), frame(0, b"OLD"), "original generation")
    retirement = asyncio.create_task(old.aclose())
    await cleanup_ready.wait()
    replacement = relay.subscribe(request())
    require(await anext(replacement), frame(0, b"NEW"), "replacement generation")
    old_cleanup.set()
    await retirement
    other = relay.subscribe(request())
    require(await anext(other), frame(0, b"NEW"), "retired producer must not evict replacement")
    end_next.set()
    for stream in (replacement, other):
        require([item async for item in stream], [frame(1, b"END")], "replacement tail")
    require(calls, 2, "replacement identity guard")


async def terminal_and_exhaustion(directory):
    from relay import Chunk, Relay
    from relay.errors import Retryable
    install(directory, "base")
    release = asyncio.Event()
    calls = []

    async def upstream(req, plugin, cursor):
        calls.append(cursor)
        if len(calls) == 1:
            yield Chunk(0, b"x")
            await release.wait()
        raise Retryable(f"attempt {len(calls)}")

    relay = Relay(directory, upstream, max_attempts=3)
    streams = [relay.subscribe(request()) for _ in range(2)]
    for stream in streams:
        require(await anext(stream), frame(0, b"X"), "all consumers receive accepted prefix")
    release.set()
    for stream in streams:
        try:
            await anext(stream)
        except Retryable as error:
            require(str(error), "attempt 3", "last exception")
        else:
            raise AssertionError("expected exhausting Retryable")
    require(calls, [0, 1, 1], "attempt budget and stable watermark")


async def completed_slow_reader(directory):
    from relay import Chunk, Relay
    install(directory, "base")
    gate = asyncio.Event()

    async def upstream(req, plugin, cursor):
        if plugin.id == "base":
            yield Chunk(0, b"old")
            await gate.wait()
            yield Chunk(1, b"tail")
        else:
            yield Chunk(0, b"new")

    relay = Relay(directory, upstream)
    slow = relay.subscribe(request())
    fast = relay.subscribe(request())
    require(await anext(slow), frame(0, b"OLD"), "slow prefix")
    require(await anext(fast), frame(0, b"OLD"), "fast prefix")
    install(directory, "next", 20)
    gate.set()
    require([item async for item in fast], [frame(1, b"TAIL")], "old completion")
    require(await collect(relay, request()), [frame(0, b"NEW", "next")], "completed generation still latched")
    require([item async for item in slow], [frame(1, b"TAIL")], "old subscriber trailing replay")


async def cancel_waiting_reader(directory):
    from relay import Chunk, Relay
    install(directory, "base")
    gate = asyncio.Event()
    entered = asyncio.Event()

    async def upstream(req, plugin, cursor):
        entered.set()
        await gate.wait()
        yield Chunk(0, b"tail")

    relay = Relay(directory, upstream)
    cancellable = asyncio.create_task(collect(relay, request()))
    await entered.wait()
    survivor = asyncio.create_task(collect(relay, request()))
    await asyncio.sleep(0)
    cancellable.cancel()
    await raises(asyncio.CancelledError, cancellable)
    gate.set()
    require(await survivor, [frame(0, b"TAIL")], "task cancellation leaked across consumers")


async def high_fanout(directory):
    from relay import Chunk, Relay
    from relay.errors import Retryable
    install(directory, "base")
    cursor_history = []
    unblock = asyncio.Event()

    async def upstream(req, plugin, cursor):
        cursor_history.append(cursor)
        for seq in range(max(0, cursor - 2), 12):
            if len(cursor_history) == 1 and seq == 7:
                await unblock.wait()
                raise Retryable("fault")
            yield Chunk(seq, str(seq).encode())

    relay = Relay(directory, upstream)
    cohort = [relay.subscribe(request()) for _ in range(24)]
    for stream in cohort:
        require(await anext(stream), frame(0, b"0"), "fanout join")
    for stream in cohort[::3]:
        await stream.aclose()
    install(directory, "new", 10)
    unblock.set()
    results = await asyncio.gather(*(_tail(stream) for index, stream in enumerate(cohort) if index % 3))
    require(results, [[frame(seq, str(seq).encode()) for seq in range(1, 12)]] * 16, "fanout replay")
    require(cursor_history, [0, 7], "single producer and retry")


async def _tail(stream):
    return [item async for item in stream]


TESTS = [hot_positive, hot_negative, tie_and_priority, pinned_replay, raw_conflict, invalid_run,
         valid_replay_eof, same_identity_and_departure, full_request_identity, cancel_and_replace,
         terminal_and_exhaustion, completed_slow_reader]
EXTRA = [cancel_waiting_reader, high_fanout]


async def run(level):
    results = {}
    for test in TESTS + (EXTRA if level > 1 else []):
        with tempfile.TemporaryDirectory(prefix="fixture-") as temp:
            start = time.monotonic_ns()
            try:
                await asyncio.wait_for(test(Path(temp)), timeout=1.5)
                results[test.__name__] = {"pass": True}
            except Exception as error:
                results[test.__name__] = {"pass": False,
                    "error": f"{type(error).__name__}: {error}"}
            results[test.__name__]["wall_seconds"] = (time.monotonic_ns() - start) / 1e9
    passed = sum(row["pass"] for row in results.values())
    print(json.dumps({"pass": passed == len(results), "passed": passed, "total": len(results),
                      "tests": results}, indent=2))
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("candidate", type=Path, nargs="?")
    parser.add_argument("--level", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    if args.candidate is not None:
        from isolation import offline_command, clean_env
        completed = subprocess.run(
            offline_command(args.candidate, ["-B", "-c", Path(__file__).read_text(), "--level", str(args.level)]),
            cwd=args.candidate.resolve(), env=clean_env(), timeout=45
        )
        raise SystemExit(completed.returncode)
    raise SystemExit(asyncio.run(run(args.level)))
