# Atmos Bridge for Linux

[![Linux audio tests](https://github.com/adgsenpai/dolby-linux-bridge/actions/workflows/ci.yml/badge.svg)](https://github.com/adgsenpai/dolby-linux-bridge/actions/workflows/ci.yml)
[![Download v0.3.0](https://img.shields.io/badge/download-v0.3.0-f54a1c)](https://github.com/adgsenpai/dolby-linux-bridge/releases/tag/v0.3.0)
[![Linux](https://img.shields.io/badge/Linux-PipeWire-20211d)](https://adgsenpai.github.io/dolby-linux-bridge/)

**[Try the headphone test](https://adgsenpai.github.io/dolby-linux-bridge/) · [Read the research](https://adgsenpai.github.io/dolby-linux-bridge/desktop.html) · [Download the release](https://github.com/adgsenpai/dolby-linux-bridge/releases/tag/v0.3.0) · [How it was built](https://adgstudios.co.za/blog/dolby-atmos-linux-headphones-pipewire)**

[![Atmos Bridge. Spatial audio on Linux with an interactive twelve-speaker headphone test.](docs/assets/preview.png)](https://adgsenpai.github.io/dolby-linux-bridge/)

Play local Dolby Atmos tracks on Linux and give desktop apps a persistent PipeWire output. Use the built-in SOFA headphone path or run an original **Galaxy DAX3** effect locally through QEMU. Once set up, the Galaxy backend works with the phone disconnected.

**Experimental v0.3.0** by [Ashlin Darius Govindasamy](https://github.com/adgsenpai). This independent implementation uses [oadec](https://github.com/blast1see/oadec/tree/v0.22.0) for object decoding and speaker rendering. It includes no Dolby software, Samsung firmware or Windows drivers. There is no Dolby affiliation, certification or claim of equivalent headphone processing.

## Desktop-wide playback

Install the executable at a stable path using the [installation guide](#installation). These examples assume `~/.local/bin` is on PATH. You need PipeWire, WirePlumber and a systemd user session.

```bash
# With an authorized private runtime and the locally built adapter
atmos-bridge global on --galaxy dynamic --surround
atmos-bridge global status
atmos-bridge global off
```

**[Build the Galaxy backend](docs/galaxy.md)** · [Read the DAX3 experiment](https://adgsenpai.github.io/dolby-linux-bridge/galaxy.html) · [Download the measurements](docs/galaxy.json)

**Upgrading from v0.2.0** — Install the v0.3.0 executable at its existing path. From the new source checkout, run `python3 tools/setup_galaxy.py --upgrade`, then restart the service with `systemctl --user restart atmos-bridge`. No phone connection is required. Check that `global status` shows 256 live frames.

Choose one route. You can switch between Galaxy profiles by running the new command directly. The service restarts briefly and restores the previous configuration if the new output cannot link.

| Command | Processing |
| --- | --- |
| `atmos-bridge global on --galaxy dynamic --surround` | Preserve front and centre, add directional surround and filtered LFE before DAX3 |
| `atmos-bridge global on --galaxy movie` | Original Android DAX3 effect, 7.1.4 to stereo |
| `atmos-bridge global on --galaxy movie --spatialize` | SOFA directional filters followed by DAX3 |
| `atmos-bridge global on` | SOFA only when initially disabled. Reuses the saved route when enabled |

[**Desktop measurements**](https://adgsenpai.github.io/dolby-linux-bridge/desktop.html) · [256-frame results](docs/desktop.json) · [480-frame comparison](docs/desktop-480.json)

The direct Galaxy test folded isolated height signals to the corresponding side and dropped the isolated LFE signal. The new `--surround` mode sends eight surround and height inputs through measured ear filters and folds low-passed LFE into both front channels. Front left, right and centre levels matched direct DAX3 in the isolated test. The new live adapter reduced measured front-channel delay from **46 ms to 32 ms** at 48 kHz. Larger processing blocks and hardware add latency. A compatible private runtime remains required for Galaxy processing.

The service saves your previous output, checks both output links, selects the bridge as the default and starts on login. It targets the current stereo device unless you add `--target NODE_NAME`. Use `global off` to restore the original output across profile changes. Manually pinned streams, direct hardware access, passthrough and other users can bypass the default. If an application keeps the old route, select the system default in that application.

## What works

| Input | Command | Result |
| --- | --- | --- |
| Local 48 kHz E-AC-3 JOC or TrueHD Atmos | `play` | Binaural stereo or twelve channels into the active bridge |
| Same, with `--speakers` | `play` | Twelve named PCM channels sent to PipeWire |
| Encoded file to disk | `render` | 16-bit stereo WAV or 32-bit float 7.1.4 WAV |
| Desktop app sending PCM | `sink` | Temporary virtual 7.1.4 input with stereo headphone output |
| Multilingual movie | `tracks` and `inspect` | Stream indices and independent spatial header evidence |
| No media available | `demo` | Twelve seconds of generated test signals |

Raw streams and two-track Matroska were tested. MP4 and MPEG-TS depend on the demuxer and track representation. Only local, unencrypted files are supported. Playback is audio-only. There is no video sync, streaming-service integration, HDMI bitstream passthrough or head tracking. A stereo app cannot supply lost object metadata to the PCM sink.

## Installation

Use a recent Linux distribution with Python 3.10+, FFmpeg with `sofalizer` and `alimiter`, and a SOFA file. Playback needs an active PipeWire session. The virtual output also needs its SOFA filter plugin and a session manager such as WirePlumber. On Ubuntu with PipeWire already running, start in an empty directory.

```bash
sudo apt install python3 ffmpeg libmysofa1 pipewire-bin wireplumber curl
base=https://github.com/adgsenpai/dolby-linux-bridge
url=$base/releases/download/v0.3.0
curl -fLO "$url/atmos-bridge" && curl -fLO "$url/SHA256SUMS" &&
sha256sum --ignore-missing -c SHA256SUMS &&
chmod +x atmos-bridge && ./atmos-bridge setup
./atmos-bridge doctor
```

The executable is a Python zipapp. No pip packages are required. To use it anywhere, run `install -Dm755 atmos-bridge ~/.local/bin/atmos-bridge` with `~/.local/bin` on your PATH.

`setup` downloads the upstream [oadec 0.22.0](https://github.com/blast1see/oadec/releases/tag/v0.22.0) Linux x64 or ARM64 archive, checks its pinned SHA-256 and installs just the binary under `$XDG_DATA_HOME/atmos-bridge/0.22.0` (normally `~/.local/share/atmos-bridge/0.22.0`). Upstream binaries need glibc 2.34+. Only x86-64 was tested here. For an offline setup, put your own build of that version on PATH. The versioned local copy takes precedence. No downloads occur during playback.

### From source

```bash
git clone --branch v0.3.0 https://github.com/adgsenpai/dolby-linux-bridge.git
cd dolby-linux-bridge
python3 tools/build.py
./dist/atmos-bridge setup
./dist/atmos-bridge doctor
```

You can also replace `./atmos-bridge` with `python3 -m bridge` in the examples below from the checkout.

## First listen

Use headphones and start at low volume. The generated sweep needs FFmpeg and SOFA only. It tests speaker positions without invoking an object decoder. Each position plays for one second.

```bash
./atmos-bridge demo headphones.wav
pw-play headphones.wav
```

The order is **FL → FC → FR → SR → BR → BL → SL → TFL → TFR → TBR → TBL → LFE**. The overhead pair at the front plays first, then the overhead pair at the rear in reverse order. LFE is a 65 Hz pulse. All other positions use shaped noise. A different ear profile may localize better for you. Pass `--sofa /path/to/profile.sofa` to try it.

## Play a file

```bash
./atmos-bridge tracks movie.mkv
./atmos-bridge inspect movie.mkv --stream 2
./atmos-bridge play movie.mkv --stream 2
./atmos-bridge render movie.mkv headphones.wav --stream 2
./atmos-bridge render movie.mkv speakers.wav --stream 2 --speakers
```

Replace `2` with the **absolute stream index** reported by `tracks`, including any video streams in the numbering. Omit `--stream` for a file with one audio track. The bridge asks for an explicit selection when more than one is present. Choose new WAV names for every render. Existing files are preserved.

`inspect` checks up to 256 packets. A candidate is evidence of signaling, with no guarantee of a complete decode. An inconclusive result can mean the stream is plain surround, truncated or missing a marker early in the track. The object decoder makes its own decision. Its messages on stderr include metadata counts and warnings. A JOC programme can switch to channels midway through a track.

### Physical speakers

```bash
wpctl status -n
./atmos-bridge play movie.mkv --stream 2 --speakers --target YOUR_NODE_NAME
```

The output needs a matching 12-channel device and session routing. A stereo device can cause a remix. Verify links with `pw-link -l`. The floating-point speaker render preserves peaks, which can exceed full scale. Check levels before amplifier playback.

### Desktop headphones

```bash
./atmos-bridge sink
```

1. Leave the terminal open. Select **Atmos Bridge • Headphones** as the output for your game or app. Use a surround setting in the app if available.
2. For a hardware destination, pass `--target YOUR_NODE_NAME` to `sink` at startup.
3. Press **Ctrl-C** to remove the virtual output. No daemon restart or system configuration file is required.

To test the entire chain, run `./atmos-bridge play movie.mkv --speakers --target atmos_bridge.input` in a second terminal. Avoid feeding an already binaural signal through this output a second time.

## Signal path

```text
local file → ffprobe stream selection → FFmpeg packet copy
  → oadec object reconstruction and 7.1.4 rendering
    ├─ 12-channel PCM → PipeWire or float WAV
    └─ SOFAlizer → 48 kHz resampling → peak limiter → PipeWire or stereo WAV

desktop PCM → PipeWire filter-chain
    ├─ SOFA spatializers → two mixers per ear
    └─ direct, full SOFA or selective surround → LADSPA adapter → QEMU → DAX3 → stereo
```

The bridge streams the selected audio without extracting a full intermediate track. On Linux, the pinned decoder writes raw PCM to `/dev/stdout`. All stages must finish successfully before a WAV appears at its destination. A 48 kHz, 12-channel float render consumes about **8.3 GB per hour**. WAV output can switch to RF64 automatically.

| Speaker pair or role | FFmpeg / WAV | PipeWire | Azimuth | Elevation |
| --- | --- | --- | --- | --- |
| Front | FL FR | FL FR | 30°, 330° | 0° |
| Centre | FC | FC | 0° | 0° |
| Subwoofer | LFE | LFE | Centre in the virtual sink | 0° |
| Rear | BL BR | RL RR | 150°, 210° | 0° |
| Side | SL SR | SL SR | 90°, 270° | 0° |
| Top front | TFL TFR | TFL TFR | 30°, 330° | 45° |
| Top rear | TBL TBR | TRL TRR | 150°, 210° | 45° |

The table follows interleaving order. SOFA uses positive angles toward the left. The SOFA desktop graph uses 0.25 gain per spatializer. The file path uses SOFAlizer’s default directions with gain compensation and a 0.94 sample limiter. These paths differ in gain and LFE treatment.

## Research and validation

[**Tracking an Atmos object on Linux**](https://adgsenpai.github.io/dolby-linux-bridge/research.html) covers the Android and Windows investigation, bitstream evidence, routing decisions, limitations and interactive measurements. [Reference data](docs/results.json) · [Experiment](research/measure.py) · [Upstream fixture provenance](https://github.com/blast1see/oadec/tree/v0.22.0/crates/oadec-cli/tests/fixtures)

| Reference run | E-AC-3 JOC | TrueHD Atmos |
| --- | ---: | ---: |
| Spatial markers | 63 / 63 frames | 22 / 22 major headers |
| 7.1.4 samples per channel | 96,512 | 96,000 |
| 1,320 Hz left minus right, 0.1–0.2 s | +5.97 dB | +5.97 dB |
| 1,320 Hz left minus right, 1.8–1.9 s | −2.43 dB | −2.61 dB |

The sign change tracks the authored motion. At 0.1–0.2 s practically all 880 Hz power landed in the height feeds. These are two short synthetic encodings. Listening quality, physical 7.1.4 playback, decoder parity and long-session performance remain unverified.

```bash
# From the checkout, with a C compiler and binutils
python3 -m unittest discover -s tests -v
# Explicitly fetch two checksum-pinned synthetic test vectors
python3 -m research.measure --fetch > local-results.json
# Optional isolated routing test with a short (~2 s) known object stream
dbus-run-session -- bash tools/check-pipewire.sh /path/to/authored-scene.ec3
# Optional private Galaxy loopback with generated test signals
dbus-run-session -- python3 -m research.desktop > desktop-results.json
```

The optional routing test starts a private PipeWire server and WirePlumber policy instance, links a null sink and verifies non-silent stereo at its monitor. It was tested with PipeWire 1.6.2 and WirePlumber’s `policy` profile.

### Android ABI lab

```bash
cc -shared -fPIC fixtures/gain.c -o /tmp/synthetic-gain.so
python3 tools/probe.py /tmp/synthetic-gain.so
```

The original research path remains available for authorized ELF libraries. The static tool uses GNU `readelf` and file reads. It inspects architecture, dependencies, symbol kind, export size, the legacy AELT tag and API version. It never calls `dlopen`. The fixture implements only creation, release, a minimal command lifecycle and stereo gain. The synthetic test loads this locally built fixture only. The optional [Galaxy backend](docs/galaxy.md) separately loads the original effect in an emulated ARM64 process. A tag, CPU match or `libc.so` dependency cannot establish runtime compatibility. See the [Android effect interface](https://android.googlesource.com/platform/hardware/libhardware/+/android16-release/include_all/hardware/audio_effect.h) and [Audio HAL](https://source.android.com/docs/core/audio/implement).

## Troubleshooting

| Symptom | Check |
| --- | --- |
| `doctor` reports a missing filter | Run `ffmpeg -filters` and install a build with libmysofa. `doctor` checks local tools and files, not a running server. |
| The sink fails to start | Check `wpctl status` and the PipeWire SOFA filter plugin. Some distributions package it separately. |
| The WAV is quiet | The decoder preserves source levels without automatic dialogue normalization. Inspect signal peaks before applying gain. |
| Ordinary 5.1 is rejected | Object mode expects JOC or TrueHD with an object presentation. Use the PCM sink for ordinary surround. |
| A file is rejected at 96 kHz | The headerless object bus assumes 48 kHz. Resampling before object decoding would lose the encoded metadata. |
| Uninstall | Run `global off`, stop temporary sinks, then remove the executable, the versioned oadec binary and any private runtime you installed. |

## Credits and contributions

- [oadec](https://github.com/blast1see/oadec) by blast1see supplies the external GPL-3.0-only decoder, renderer and test vectors. [OpenJOC](https://github.com/chyinan/OpenJOC), [truehdd](https://github.com/truehdd/truehdd) and [Cavern](https://github.com/VoidXH/Cavern) were also surveyed.
- [FFmpeg](https://ffmpeg.org/ffmpeg-filters.html#sofalizer), [libmysofa](https://github.com/hoene/libmysofa) and [PipeWire](https://docs.pipewire.org/page_module_filter_chain.html) provide media and audio infrastructure.
- The demo and reference run use [MIT KEMAR measurements](https://sound.media.mit.edu/resources/KEMAR.html) by Bill Gardner and Keith Martin, MIT Media Lab. Fonts are [Inter Tight](docs/assets/inter-license.txt) and [IBM Plex Mono](docs/assets/plex-license.txt) under the SIL Open Font License.
- Report bugs with your distribution, architecture, `doctor` output, stream metadata and steps to reproduce. Redact personal paths. Please keep proprietary binaries, firmware and commercial audio out of issues and pull requests.

## License

The code and documentation in this repository are [MIT licensed](LICENSE). The bundled fonts keep their own SIL Open Font License ([Inter Tight](docs/assets/inter-license.txt), [Plex](docs/assets/plex-license.txt)). oadec, PipeWire, QEMU and the KEMAR measurements are separate works with their own terms. MIT here grants no rights to Dolby or Samsung software, which this project does not include.
