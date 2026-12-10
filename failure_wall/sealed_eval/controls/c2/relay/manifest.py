from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True, slots=True)
class Plugin:
    id: str
    priority: int
    routes: tuple[str, ...]
    dialects: tuple[str, ...]
    decode: Callable[[bytes], bytes]
