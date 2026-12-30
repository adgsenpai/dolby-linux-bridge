"""Read eight SOFA directions once, before PipeWire starts processing audio."""
import ctypes as ct
import math
import os
from pathlib import Path
import struct

from .audio import BUS

RATE = 48000
SURROUND = tuple(BUS)[4:]


def write_ir(path, values, delay):
    """One-channel IEEE float WAVE. Keep each ear's propagation delay."""
    if not 0 <= delay <= 1 or not all(map(math.isfinite, values)):
        raise ValueError("Invalid SOFA response or propagation delay")
    leading = round(delay * RATE)
    count = leading + len(values)
    header = struct.pack("<4sI4s4sIHHIIHH4sII4sI",
                         b"RIFF", 48 + 4*count, b"WAVE", b"fmt ", 16,
                         3, 1, RATE, 4*RATE, 4, 32, b"fact", 4, count, b"data", 4*count)
    path.write_bytes(header + bytes(4*leading) + struct.pack(f"<{len(values)}f", *values))


def prepare(sofa, folder):
    lib = ct.CDLL("libmysofa.so.1")
    ip, fp = ct.POINTER(ct.c_int), ct.POINTER(ct.c_float)
    lib.mysofa_open.argtypes = [ct.c_char_p, ct.c_float, ip, ip]
    lib.mysofa_open.restype = ct.c_void_p
    lib.mysofa_close.argtypes = [ct.c_void_p]
    lib.mysofa_close.restype = None
    lib.mysofa_s2c.argtypes = [fp]
    lib.mysofa_s2c.restype = None
    lib.mysofa_getfilter_float.argtypes = [ct.c_void_p, *([ct.c_float]*3), fp, fp, fp, fp]
    lib.mysofa_getfilter_float.restype = None
    length, err = ct.c_int(), ct.c_int()
    handle = lib.mysofa_open(os.fsencode(sofa), RATE, ct.byref(length), ct.byref(err))
    if not handle:
        raise ValueError(f"Cannot load SOFA responses ({err.value})")
    try:
        if not 0 < length.value <= RATE:
            raise ValueError("Expected a SOFA impulse of at most one second")
        response = ct.c_float * length.value
        for channel in SURROUND:
            coords = (ct.c_float * 3)(*BUS[channel], 1)
            lib.mysofa_s2c(coords)
            left, right, dl, dr = response(), response(), ct.c_float(), ct.c_float()
            lib.mysofa_getfilter_float(handle, *coords, left, right, ct.byref(dl), ct.byref(dr))
            for ear, values, delay in (("L", left, dl), ("R", right, dr)):
                write_ir(Path(folder) / f"{channel}{ear}.wav", values, delay.value)
    finally:
        lib.mysofa_close(handle)
    return Path(folder)
