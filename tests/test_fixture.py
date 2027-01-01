"""Synthetic ABI-prefix smoke test, not a complete Android effect host."""
import ctypes as c
import subprocess
import tempfile
import unittest
from pathlib import Path

class Buffer(c.Structure):
    _fields_ = [("frames", c.c_size_t), ("samples", c.POINTER(c.c_float))]

Handle = c.POINTER(c.c_void_p)
Create = c.CFUNCTYPE(c.c_int32, c.c_void_p, c.c_int32, c.c_int32, c.POINTER(Handle))
Release = c.CFUNCTYPE(c.c_int32, Handle)
Process = c.CFUNCTYPE(c.c_int32, Handle, c.POINTER(Buffer), c.POINTER(Buffer))

Command = c.CFUNCTYPE(c.c_int32, Handle, c.c_uint32, c.c_uint32, c.c_void_p, c.POINTER(c.c_uint32), c.c_void_p)

class Library(c.Structure):
    _fields_ = [("tag", c.c_uint32), ("version", c.c_uint32),
                ("name", c.c_char_p), ("author", c.c_char_p),
                ("create", Create), ("release", Release)]

class FixtureTest(unittest.TestCase):
    def test_pcm(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "gain.so"
            source = Path(__file__).resolve().parents[1] / "fixtures/gain.c"
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", "-shared", "-fPIC",
                            str(source), "-o", str(path)], check=True)
            lib = c.CDLL(str(path))
            api = Library.in_dll(lib, "AELI")
            self.assertEqual(api.tag, 0x41454c54)
            self.assertEqual(api.version >> 16, 3)
            handle = Handle()
            uuid = (c.c_ubyte * 16)()
            self.assertEqual(api.create(uuid, 0, 0, c.byref(handle)), 0)
            self.assertEqual(api.create(uuid, 0, 0, None), -22)
            rejected = Handle()
            wrong = (c.c_ubyte * 16)(1)
            for invalid in (None, wrong):
                self.assertEqual(api.create(invalid, 0, 0, c.byref(rejected)), -22)
                self.assertFalse(rejected)
            try:
                process = Process(c.cast(handle[0], c.POINTER(c.c_void_p))[0])
                command = Command(c.cast(handle[0], c.POINTER(c.c_void_p))[1])
                def send(code):
                    size = c.c_uint32(4)
                    reply = c.c_int32()
                    self.assertEqual(command(handle, code, 0, None, c.byref(size), c.byref(reply)), 0)
                    self.assertEqual(size.value, 4)
                    return reply.value
                self.assertEqual(send(3), -22)
                self.assertEqual(send(0), 0)
                self.assertEqual(send(3), 0)
                samples = (c.c_float * 4)(1, -1, .5, -.5)
                output = (c.c_float * 4)()
                self.assertEqual(process(handle, c.byref(Buffer(2, samples)),
                                         c.byref(Buffer(2, output))), 0)
                self.assertEqual(list(output), [.5, -.5, .25, -.25])
                for invalid in (Buffer(2, None), Buffer(1, samples)):
                    self.assertEqual(process(handle, c.byref(invalid),
                                             c.byref(Buffer(2, output))), -22)
                huge = c.c_size_t(-1).value
                self.assertEqual(process(handle, c.byref(Buffer(huge, samples)),
                                         c.byref(Buffer(huge, output))), -22)
                self.assertEqual(process(handle, c.byref(Buffer(0, None)),
                                         c.byref(Buffer(0, None))), 0)
                self.assertEqual(send(4), 0)
                self.assertEqual(process(handle, c.byref(Buffer(2, samples)),
                                         c.byref(Buffer(2, output))), -61)
            finally:
                self.assertEqual(api.release(handle), 0)
