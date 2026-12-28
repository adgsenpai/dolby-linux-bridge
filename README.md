# Android Audio Bridge
Experimental desktop Linux compatibility research targeting authorized Android audio effect libraries, including Dolby software effects. Not affiliated with Dolby. No proprietary binaries are distributed. Actual Dolby processing is not yet demonstrated.

## First milestone
Inspect ELF architecture, dependencies and legacy AELI export without executing vendor code.
Run: python3 tools/probe.py /path/to/authorized/library.so

## Roadmap
1. Identify matching Android ABI and effect API version.
2. Build an NDK effect host using matching AOSP headers; validate with an open test effect.
3. Run on matching Android runtime, then evaluate QEMU or libhybris.
4. Verify authorized vendor effect initialization and PCM processing against device reference.
5. Connect isolated worker to PipeWire; measure latency and underruns.
Do not bypass authorization or redistribute vendor blobs.

References:
- https://github.com/libhybris/libhybris
- https://android.googlesource.com/platform/hardware/libhardware/
- https://android.googlesource.com/platform/frameworks/av/
