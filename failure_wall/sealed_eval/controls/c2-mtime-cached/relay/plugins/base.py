from relay.manifest import Plugin


def decode(data):
    return data


PLUGIN = Plugin("base", -100, ("*",), ("plain",), decode)
