from .audit import describe


async def collect(relay, request):
    return describe(request), [frame async for frame in relay.subscribe(request)]
