from dataclasses import dataclass


END = object()


@dataclass(frozen=True, slots=True)
class Failure:
    error: Exception
