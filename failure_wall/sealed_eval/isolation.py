"""Run a frozen candidate with no external network and no access to the workspace."""
import os
import sys
from pathlib import Path


def offline_command(candidate, args, *, writable=None):
    candidate = Path(candidate).resolve()
    interpreter = Path(sys.executable).resolve()
    command = ["bwrap", "--unshare-all", "--die-with-parent", "--as-pid-1",
               "--ro-bind", "/usr", "/usr", "--ro-bind", "/etc", "/etc",
               "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
               "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev",
               "--tmpfs", "/tmp", "--ro-bind", str(candidate), "/submission",
               "--chdir", "/submission", "--setenv", "HOME", "/tmp"]
    if not interpreter.is_relative_to("/usr"):
        prefix = interpreter.parent.parent
        command.extend(["--ro-bind", str(prefix), str(prefix)])
    if writable:
        command.extend(["--bind", str(writable), "/store"])
    return [*command, "--", str(interpreter), *args]


def clean_env():
    return {"PATH": os.defpath, "TMPDIR": "/tmp"}
