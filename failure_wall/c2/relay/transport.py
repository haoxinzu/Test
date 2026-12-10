from typing import AsyncIterator, Protocol

from .manifest import Plugin
from .types import Chunk, Request


class Upstream(Protocol):
    def __call__(self, request: Request, plugin: Plugin,
                 cursor: int) -> AsyncIterator[Chunk]: ...
