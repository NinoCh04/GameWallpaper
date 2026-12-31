"""Private Linux child entry point: terminate the renderer if its parent dies."""
import ctypes
import os
import signal
import sys
from pathlib import Path
from linux_subprocess import host_environment


def main(args=None):
    args = sys.argv[1:] if args is None else args
    if not sys.platform.startswith("linux") or len(args) != 8:
        return 2
    try:
        parent = int(args[0])
    except ValueError:
        return 2
    if (parent <= 0 or not Path(args[1]).is_absolute() or Path(args[1]).name != "swaybg"
            or args[2] != "-o" or args[4] != "-i" or args[6:] != ["-m", "fill"]
            or not Path(args[5]).is_absolute()):
        return 2
    # Set the parent-death signal before exec, without preexec_fn in the
    # multithreaded Qt process. The second parent check closes the race.
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != parent:
        return 2
    os.execve(args[1], args[1:], host_environment())
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
