from ..types import Frame


def unpack(plugin, chunk):
    return Frame(chunk.seq, plugin.decode(chunk.data), plugin.id)
