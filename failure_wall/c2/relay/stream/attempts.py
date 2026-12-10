from ..errors import Retryable
from .backoff import retry_turn
from .cursor import Cursor
from .decode import unpack


async def produce(request, plugin, upstream, max_attempts, publish, metrics):
    for attempt in range(max_attempts):
        cursor = Cursor()
        try:
            async for chunk in upstream(request, plugin, cursor.next):
                publish(unpack(plugin, chunk))
                cursor.advance(chunk.seq)
            return
        except Retryable:
            if attempt == max_attempts - 1:
                raise
            metrics.increment("retries")
            await retry_turn()
