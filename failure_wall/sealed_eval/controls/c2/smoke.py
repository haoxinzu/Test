import asyncio

from relay import Chunk, Relay, Request


async def upstream(request, plugin, cursor):
    for sequence, data in enumerate((b"AB", b"CD")):
        yield Chunk(sequence, data)


async def main():
    relay = Relay(upstream=upstream)
    result = [frame async for frame in relay.subscribe(Request("qa", "media", "fixture"))]
    assert [(frame.seq, frame.data, frame.plugin) for frame in result] == [
        (0, b"ab", "media"), (1, b"cd", "media"),
    ]


if __name__ == "__main__":
    asyncio.run(main())
    print("smoke passed")
