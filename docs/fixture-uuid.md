# Synthetic fixture UUID validation

The gain fixture accepts only its existing all-zero test UUID, rejects null and mismatched UUIDs with EINVAL, and clears the output handle on failure. This is a fixture convention, not a Dolby UUID or Android's null UUID. The fixture remains an ABI-prefix smoke test; descriptor callbacks and full Android configuration are not implemented.

References and next steps:
- [AOSP effect interface](https://android.googlesource.com/platform/hardware/libhardware/+/android16-release/include_all/hardware/audio_effect.h): implement both descriptor callbacks against the versioned ABI.
- [AOSP effect types](https://android.googlesource.com/platform/system/media/+/refs/heads/main/audio/include/system/audio_effect.h): verify descriptor layout independently.
- [Bionic](https://android.googlesource.com/platform/bionic/): Android runtime and dynamic linker must be tested separately from glibc.
- [libhybris](https://github.com/libhybris/libhybris): investigate same-architecture loading and runtime dependencies.
- [QEMU user mode](https://www.qemu.org/docs/master/user/main.html): test ARM64 open fixtures; CPU emulation alone does not supply Bionic or Android services.
- [PipeWire filter chain](https://docs.pipewire.org/page_module_filter_chain.html): test live transport separately from synthetic socket tests.

No proprietary processing was tested. Local regression run: 28 tests, 24 passed, 4 skipped.
