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

## Synthetic PCM smoke test
The gain fixture exercises the legacy AELI library prefix and process callback
on the host architecture. It is intentionally incomplete: no descriptor,
configuration commands, Android runtime, or Dolby processing. Never load
untrusted libraries with this test. Reference: https://android.googlesource.com/platform/hardware/libhardware/+/refs/heads/main/include_all/hardware/audio_effect.h

The fixture now checks INIT, ENABLE and DISABLE command handling, including
enable-before-init rejection and processing-after-disable rejection. This
models a subset of the legacy lifecycle only; SET_CONFIG, descriptors,
vendor commands and Android runtime execution remain unimplemented.

### Static export triage
The probe now distinguishes exported data objects from functions and reports
whether the symbol size could accommodate the legacy library prefix through
get_descriptor (8 bytes plus five pointers). This is only a structural hint,
not validation of tag, version, callbacks or loadability. Direct libc dependency
names are runtime hints, not proof of Android or glibc compatibility.
Reference: https://android.googlesource.com/platform/hardware/libhardware/+/android16-release/include_all/hardware/audio_effect.h

The native fixture rejects null sample pointers for nonempty buffers, mismatched
frame counts, overflowing stereo float byte counts and null creation output
pointers. Zero-frame calls are allowed while enabled. These checks cannot prove
that caller-owned buffers actually have sufficient allocated capacity.
