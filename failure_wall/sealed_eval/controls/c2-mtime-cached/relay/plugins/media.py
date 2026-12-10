from relay.manifest import Plugin


def decode(data):
    return data.lower()


PLUGIN = Plugin("media", 20, ("media",), ("plain",), decode)
