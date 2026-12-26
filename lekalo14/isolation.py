"""Kernel isolation for validator children: seccomp through ctypes, no root.

The filter checks the architecture, permits only the system calls a validator
needs to judge text in memory, and answers EPERM to every other number. The
numbers come from the Linux kernel headers:

* x86_64: /usr/include/x86_64-linux-gnu/asm/unistd_64.h
* aarch64: /usr/include/asm-generic/unistd.h (the generic 64-bit table)

The permitted list is deliberately short. No open, stat, socket, clone, kill,
prctl, ioctl or execve is allowed: a validator only judges text.
"""
from __future__ import annotations

import ctypes
import errno
import os
import platform
import select
import struct
import sys
import time

# linux/audit.h: the ELF machine number with the marks "64 bit" and "little endian".
ARCH_X86_64 = 0xC0000000 | 62
ARCH_AARCH64 = 0xC0000000 | 183

# The system calls a validator may make, with the reason for each number.
# read/write: the protocol pipes. mmap/munmap/mprotect/brk/mremap/madvise:
# Python's allocator and the interpreter. futex/getrandom/clock_gettime:
# locks, hash seed and datetime. rt_sigreturn/rt_sigprocmask: the Python
# runtime's signal bookkeeping. exit/exit_group: the child leaves.
X86_64 = {
    "read": (0, "the child reads its request line from the parent pipe"),
    "write": (1, "the child writes its answer to the parent pipe"),
    "mmap": (9, "Python allocates memory for the loaded modules and text"),
    "mprotect": (10, "Python's allocator and the interpreter protect pages"),
    "munmap": (11, "Python releases memory it no longer needs"),
    "brk": (12, "glibc and Python grow the heap"),
    "rt_sigprocmask": (14, "the Python runtime masks signals during shutdown"),
    "rt_sigreturn": (15, "the runtime returns from its signal handler"),
    "mremap": (25, "Python may remap a growing memory block"),
    "madvise": (28, "glibc may advise the kernel about allocated pages"),
    "exit": (60, "a child process leaves"),
    "futex": (202, "locks of the loaded Python modules"),
    "clock_gettime": (228, "datetime and the runtime read the clock"),
    "clock_nanosleep": (230, "sleep for a validator's pause"),
    "nanosleep": (35, "sleep for a validator's pause"),
    "exit_group": (231, "the child leaves with all its threads"),
    "getrandom": (318, "the hash seed and random values use the kernel"),
}

AARCH64 = {
    "read": (63, "the child reads its request line from the parent pipe"),
    "write": (64, "the child writes its answer to the parent pipe"),
    "exit": (93, "a child process leaves"),
    "exit_group": (94, "the child leaves with all its threads"),
    "futex": (98, "locks of the loaded Python modules"),
    "clock_gettime": (113, "datetime and the runtime read the clock"),
    "clock_nanosleep": (115, "sleep for a validator's pause"),
    "nanosleep": (101, "sleep for a validator's pause"),
    "rt_sigreturn": (139, "the runtime returns from its signal handler"),
    "rt_sigprocmask": (135, "the Python runtime masks signals during shutdown"),
    "brk": (214, "glibc and Python grow the heap"),
    "munmap": (215, "Python releases memory it no longer needs"),
    "mremap": (216, "Python may remap a growing memory block"),
    "mmap": (222, "Python allocates memory for the loaded modules and text"),
    "mprotect": (226, "Python's allocator and the interpreter protect pages"),
    "madvise": (233, "glibc may advise the kernel about allocated pages"),
    "getrandom": (278, "the hash seed and random values use the kernel"),
}

TABLES = {"x86_64": X86_64, "aarch64": AARCH64}
ARCHES = {"x86_64": ARCH_X86_64, "aarch64": ARCH_AARCH64}

PR_SET_NO_NEW_PRIVS = 38
PR_SET_SECCOMP = 22
SECCOMP_MODE_FILTER = 2
PROBE_TIMEOUT = 5.0

BPF_LD = 0x00
BPF_W = 0x00
BPF_ABS = 0x20
BPF_JMP = 0x05
BPF_JEQ = 0x10
BPF_K = 0x00
BPF_RET = 0x06
SECCOMP_RET_ALLOW = 0x7FFF0000
SECCOMP_RET_ERRNO = 0x00050000
SECCOMP_RET_ERRNO_EPERM = SECCOMP_RET_ERRNO | errno.EPERM


class IsolationStatus(tuple):
    """The answer of isolation_works(): unpackable as (ok, reason), and false when not ok."""

    def __new__(cls, ok: bool, reason: str = ""):
        obj = super().__new__(cls, (bool(ok), reason))
        obj.ok = bool(ok)
        obj.reason = reason
        return obj

    def __bool__(self) -> bool:
        """True only when isolation is available."""
        return bool(self[0])

    def __eq__(self, other) -> bool:
        """Compare with a tuple or with a plain bool the caller may expect."""
        if isinstance(other, bool):
            return self[0] == other
        return tuple.__eq__(self, other)

    __hash__ = tuple.__hash__

    def __repr__(self) -> str:
        """The tuple form, for messages and tests."""
        return f"({self[0]!r}, {self[1]!r})"


def isolate() -> None:
    """Lock the calling process for ever: only the permitted text syscalls remain.

    Raises OSError with the kernel's errno when the machine or the kernel
    refuses the filter; a process that returns from here is locked.
    """
    chosen = _table()
    if chosen is None:
        raise OSError(errno.ENOSYS,
                      f"isolation needs Linux on x86_64 or aarch64; "
                      f"this is {sys.platform} on {platform.machine()}")
    machine, table = chosen
    code = _filter(table, ARCHES[machine])
    buffer = ctypes.create_string_buffer(code)

    class SockFprog(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]

    program = SockFprog(len(code) // 8, ctypes.addressof(buffer))
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        code_errno = ctypes.get_errno()
        raise OSError(code_errno, "the kernel refused PR_SET_NO_NEW_PRIVS")
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(program),
                  0, 0) != 0:
        code_errno = ctypes.get_errno()
        raise OSError(code_errno, "the kernel refused the seccomp filter")


def isolation_works() -> IsolationStatus:
    """Whether this machine can isolate a child; Always probes in a forked child.

    The answer carries the reason in words when it is False. Nothing in the
    parent process is ever filtered by this call. A probe that answers but does
    not leave, or does not answer at all, is killed after PROBE_TIMEOUT seconds.
    """
    chosen = _table()
    if chosen is None:
        return IsolationStatus(
            False,
            f"isolation needs Linux on x86_64 or aarch64; "
            f"this is {sys.platform} on {platform.machine()}")
    machine = chosen[0]
    read_fd, write_fd = os.pipe()
    try:
        pid = _fork()
    except OSError as exc:
        os.close(read_fd)
        os.close(write_fd)
        return IsolationStatus(False, f"the kernel refused to fork the probe: {exc}")
    if pid == 0:
        os.close(read_fd)
        try:
            isolate()
            message = "ok"
        except BaseException as exc:  # noqa: BLE001
            message = f"{type(exc).__name__}: {exc}"
        try:
            os.write(write_fd, message.encode("utf-8", "replace"))
        finally:
            os._exit(0)
    os.close(write_fd)
    message, timed_out, status = _probe_answer(pid, read_fd)
    if timed_out:
        return IsolationStatus(False, f"the probe on {machine} did not finish within "
                                      f"{PROBE_TIMEOUT:g} seconds")
    if status != 0 or message != "ok":
        return IsolationStatus(False, f"the kernel refused the filter on {machine}: "
                                      f"{message or 'the probe child died'}")
    return IsolationStatus(True, "")


def _probe_answer(pid: int, read_fd: int) -> tuple[str, bool, int]:
    """Read the probe answer within PROBE_TIMEOUT, kill on timeout and reap the child."""
    parts = []
    timed_out = False
    deadline = time.monotonic() + PROBE_TIMEOUT
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                timed_out = True
                break
            try:
                ready, _writable, _other = select.select([read_fd], [], [], remaining)
            except OSError:
                break
            if not ready:
                timed_out = True
                break
            try:
                chunk = os.read(read_fd, 4096)
            except OSError:
                break
            if not chunk:
                break
            parts.append(chunk)
    finally:
        os.close(read_fd)
        if timed_out:
            try:
                os.kill(pid, 9)
            except ProcessLookupError:
                pass
        try:
            _pid, status = os.waitpid(pid, 0)
        except ChildProcessError:
            status = -1
    message = b"".join(parts).decode("utf-8", "replace").strip()
    return message, timed_out, status


def _machine() -> str:
    """The machine name in the form the tables use."""
    name = platform.machine().lower()
    if name in ("amd64", "x64"):
        return "x86_64"
    if name in ("arm64",):
        return "aarch64"
    return name


def _table() -> tuple[str, dict[str, tuple[int, str]]] | None:
    """The syscall table for this machine, or None when it is not supported."""
    if not sys.platform.startswith("linux"):
        return None
    machine = _machine()
    table = TABLES.get(machine)
    return (machine, table) if table is not None else None


_FILTERS: dict[tuple[int, tuple[int, ...]], bytes] = {}


def _filter(table: dict[str, tuple[int, str]], arch: int) -> bytes:
    """The BPF program: check the architecture, then an exact list of numbers."""
    numbers = [number for number, _reason in table.values()]
    cache_key = (arch, tuple(numbers))
    if cache_key in _FILTERS:
        return _FILTERS[cache_key]
    insns: list[tuple[int, int, int, int]] = [
        (BPF_LD | BPF_W | BPF_ABS, 0, 0, 4),             # load seccomp_data.arch
        (BPF_JMP | BPF_JEQ | BPF_K, 1, 0, arch),         # right architecture?
        (BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ERRNO_EPERM),  # no: EPERM
        (BPF_LD | BPF_W | BPF_ABS, 0, 0, 0),             # load seccomp_data.nr
    ]
    count = len(numbers)
    for index, number in enumerate(numbers):
        insns.append((BPF_JMP | BPF_JEQ | BPF_K, count - index, 0, number))
    insns.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ERRNO_EPERM))
    insns.append((BPF_RET | BPF_K, 0, 0, SECCOMP_RET_ALLOW))
    code = b"".join(struct.pack("HBBI", *insn) for insn in insns)
    _FILTERS[cache_key] = code
    return code


def _fork() -> int:
    """Fork without the threaded-process deprecation warning filling a person's screen."""
    import warnings
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", category=DeprecationWarning,
                                message=".*multi-threaded.*fork.*")
        return os.fork()
