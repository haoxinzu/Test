from ..errors import ProtocolError, Retryable
from .backoff import retry_turn
from .decode import unpack


async def produce(request, plugin, upstream, max_attempts, publish, metrics):
    accepted = []
    for attempt in range(max_attempts):
        requested = len(accepted)
        previous = None
        try:
            chunks = upstream(request, plugin, requested)
            try:
                async for chunk in chunks:
                    seq = chunk.seq
                    if type(seq) is not int or seq < 0:
                        raise ProtocolError(f"invalid sequence {seq!r}")
                    if previous is not None and seq != previous + 1:
                        raise ProtocolError(f"non-contiguous sequence {seq} after {previous}")
                    previous = seq
                    if seq < len(accepted):
                        if accepted[seq] != chunk.data:
                            raise ProtocolError(f"conflicting replay at sequence {seq}")
                        continue
                    if seq > len(accepted):
                        raise ProtocolError(f"missing sequence {len(accepted)} before {seq}")
                    publish(unpack(plugin, chunk))
                    accepted.append(chunk.data)
            finally:
                close = getattr(chunks, "aclose", None)
                if close is not None:
                    await close()
            if previous is not None and previous + 1 < requested:
                raise ProtocolError(f"replay ended before cursor {requested}")
            return
        except Retryable:
            if attempt == max_attempts - 1:
                raise
            metrics.increment("retries")
            await retry_turn()
