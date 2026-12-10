from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Request:
    tenant: str
    route: str
    artifact: str
    dialect: str = "plain"


@dataclass(frozen=True, slots=True)
class Chunk:
    seq: int
    data: bytes


@dataclass(frozen=True, slots=True)
class Frame:
    seq: int
    data: bytes
    plugin: str
