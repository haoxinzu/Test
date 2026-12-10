# Breakwater relay incident

This checkout is the Python core of a multi-tenant async artifact relay. Fix the dispatch and streaming regressions before the Harbor release. Keep the public classes and the file-based plugin API in place. A customer plugin must be addable as a new Python file without any registry or core edit and take effect inside the already-running Relay.

Start at `relay/service.py`. Integration clients use `Relay(plugin_dir, upstream, max_attempts=3)` and `async for frame in relay.subscribe(request)`. `relay.types.Request` is a frozen request identity. The upstream callable receives `(request, plugin, cursor)` and returns an async iterator of `Chunk(seq, data)`. A cursor is a zero-based next offset. `Retryable` is recoverable, `ProtocolError` is permanent, EOF is success. Every output `Frame` carries the sequence, decoded bytes and chosen plugin ID.

The latest accepted release decision supersedes older approved docs. Anything under `notes/` can be a handoff, a rejected draft, a production observation or a decision. Fix the service against the accepted change and compatibility requirements in this checkout. Keep the offline standard-library-only build and the declared request/response types. No wire protocol or manifest migration.

`python3 smoke.py` exercises a happy path. The production failures involve hot installation, in-flight streams and retry boundaries. The sealed score uses black-box integrations.
