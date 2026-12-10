from ..manifest import Plugin


def validate(plugin):
    if not isinstance(plugin, Plugin):
        raise TypeError("PLUGIN must be a Plugin")
    if not plugin.id or not isinstance(plugin.priority, int):
        raise ValueError("missing plugin identity or priority")
    if not plugin.routes or not plugin.dialects or not callable(plugin.decode):
        raise ValueError(f"incomplete manifest {plugin.id}")
    return plugin
