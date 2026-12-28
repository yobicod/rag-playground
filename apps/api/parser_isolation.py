"""Disable networking in the Linux parser before reading untrusted input."""

import ctypes
import errno
import sys


def block_network():
    if not sys.platform.startswith("linux"):
        return
    library = ctypes.CDLL("libseccomp.so.2")
    library.seccomp_init.argtypes = [ctypes.c_uint32]
    library.seccomp_init.restype = ctypes.c_void_p
    library.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    library.seccomp_syscall_resolve_name.restype = ctypes.c_int
    library.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    library.seccomp_load.argtypes = [ctypes.c_void_p]
    library.seccomp_release.argtypes = [ctypes.c_void_p]

    context = library.seccomp_init(0x7FFF0000)  # SCMP_ACT_ALLOW
    if not context:
        raise RuntimeError("Parser isolation unavailable")
    try:
        for name in (b"socket", b"socketpair", b"connect", b"io_uring_setup"):
            syscall = library.seccomp_syscall_resolve_name(name)
            if syscall >= 0 and library.seccomp_rule_add(context, 0x00050000 | errno.EPERM, syscall, 0):
                raise RuntimeError("Parser isolation unavailable")
        if library.seccomp_load(context):
            raise RuntimeError("Parser isolation unavailable")
    finally:
        library.seccomp_release(context)
