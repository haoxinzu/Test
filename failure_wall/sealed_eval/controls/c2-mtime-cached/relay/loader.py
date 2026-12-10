from types import ModuleType

from .policy.manifests import validate


def load(path):
    module = ModuleType(f"breakwater_customer_{path.stem}")
    module.__file__ = str(path)
    exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    return validate(module.PLUGIN)
