# v0.1.0 · 30 December 2026

First experimental Linux release by **Ashlin Darius Govindasamy**.

[Interactive headphone test](https://adgsenpai.github.io/dolby-linux-bridge/) · [Research and measurements](https://adgsenpai.github.io/dolby-linux-bridge/research.html) · [Installation guide](https://github.com/adgsenpai/dolby-linux-bridge/tree/v0.1.0#installation)

## Included

- Playback and WAV export for supported 48 kHz E-AC-3 JOC and TrueHD Atmos tracks using the external [oadec 0.22.0](https://github.com/blast1see/oadec/releases/tag/v0.22.0) renderer.
- Binaural stereo with SOFA measurements, discrete 7.1.4 PCM, and a temporary PipeWire headphone output for desktop apps.
- An independent metadata inspector, static Android library probe, and reproducible synthetic scene measurements.

## Try it

Download **atmos-bridge** and **SHA256SUMS** into a fresh directory. The executable is a Python zipapp for Linux. You need Python 3.10+, FFmpeg with SOFAlizer, libmysofa data and PipeWire for playback.

```bash
sha256sum --ignore-missing -c SHA256SUMS &&
chmod +x atmos-bridge && ./atmos-bridge setup
./atmos-bridge doctor
./atmos-bridge demo headphones.wav
pw-play headphones.wav
```

`setup` downloads and verifies oadec for Linux x86-64 or ARM64. The reference system was x86-64. The optional **headphone-test.wav** asset is a generated 12-position channel check using the MIT KEMAR data by Bill Gardner and Keith Martin. Start at low volume. **results.json** contains the reference measurements.

## Scope

Independent compatibility research with two short synthetic object streams and private PipeWire routing tests. No commercial media or vendor binaries are included. The PCM sink cannot recover encoded objects from a stereo mix. Physical 7.1.4 hardware, long films and licensed Dolby renderer equivalence remain unverified. No Dolby affiliation or certification.
