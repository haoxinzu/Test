from ..errors import ProtocolError, Retryable
from .backoff import retry_turn
from .decode import unpack


async def produce(request, plugin, upstream, max_attempts, publish, metrics):
    raw = []
    for attempt in range(max_attempts):
        cursor = len(raw)
        expected = None
        try:
            async for chunk in upstream(request, plugin, cursor):
                seq = chunk.seq
                if seq < 0 or seq > len(raw) or (expected is not None and seq != expected):
                    raise ProtocolError(f"invalid sequence offset {seq}")
                expected = seq + 1
                if seq < cursor:
                    if raw[seq] != chunk.data:
                        raise ProtocolError(f"conflicting replay at {seq}")
                    continue
                frame = unpack(plugin, chunk)
                raw.append(chunk.data)
                publish(frame)
            if expected is not None and expected < cursor:
                raise ProtocolError(f"short replay reached {expected}, expected {cursor}")
            return
        except Retryable:
            if attempt == max_attempts - 1:
                raise
            metrics.increment("retries")
            await retry_turn()
