from relay.manifest import Plugin


def decode(data):
    return data.strip()


PLUGIN = Plugin("telemetry", 5, ("metrics",), ("line",), decode)
