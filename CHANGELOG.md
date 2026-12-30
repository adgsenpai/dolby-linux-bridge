# v0.3.0 · 30 December 2026

**Selective surround and lower desktop delay** by [Ashlin Darius Govindasamy](https://github.com/adgsenpai).

[Interactive comparison](https://adgsenpai.github.io/dolby-linux-bridge/desktop.html) · [Install or upgrade Galaxy processing](https://github.com/adgsenpai/dolby-linux-bridge/blob/v0.3.0/docs/galaxy.md) · [Linux installation](https://github.com/adgsenpai/dolby-linux-bridge/tree/v0.3.0#installation)

- `--surround` leaves the front pair and centre on DAX3. It applies ear responses to eight surround and height inputs and sends filtered bass to both ears.
- A 256-frame desktop adapter reduced front-channel delay from 46 to 32 ms in a four-channel PipeWire loopback. The measurement excludes physical hardware, player buffers and larger negotiated blocks.
- Change the Galaxy profile or destination with another `global on` command. A short restart applies the change. The bridge restores the previous configuration if the new route cannot connect.
- `tools/setup_galaxy.py --upgrade` rebuilds the host from an existing private installation without reconnecting the phone. The 480-frame offline export path is unchanged.

## Upgrade from v0.2.0

Use the tagged source checkout and the [build prerequisites](https://github.com/adgsenpai/dolby-linux-bridge/blob/v0.3.0/docs/galaxy.md#build-locally). These commands assume the existing service uses `~/.local/bin/atmos-bridge`.

```bash
python3 tools/build.py
install -Dm755 dist/atmos-bridge ~/.local/bin/atmos-bridge
python3 tools/setup_galaxy.py --upgrade
systemctl --user restart atmos-bridge
~/.local/bin/atmos-bridge global on --galaxy dynamic --surround
~/.local/bin/atmos-bridge global status
```

Run `atmos-bridge global off` to restore the original output. The default applies to this user’s PipeWire session. Direct hardware access and pinned outputs can bypass it.

## Downloads and limits

Verify downloaded assets with `sha256sum --ignore-missing -c SHA256SUMS`. **atmos-bridge** is the Linux Python zipapp. **desktop.json** and **desktop-480.json** contain the live measurements. **galaxy.json** and **results.json** contain earlier tests. The optional **headphone-test.wav** uses MIT KEMAR data by Bill Gardner and Keith Martin.

The release includes no vendor binaries or device tuning. The Galaxy adapter requires a compatible, separately supplied private runtime. The added spatial and bass processing runs on Linux. Distinct waveforms do not establish perceived height or equivalence to Samsung’s full audio chain. No Dolby affiliation or certification.

---

# v0.2.0 · 30 December 2026

**Galaxy DAX3 and desktop-wide playback** by [Ashlin Darius Govindasamy](https://github.com/adgsenpai).

[New research and interactive measurements](https://adgsenpai.github.io/dolby-linux-bridge/galaxy.html) · [Galaxy setup](https://github.com/adgsenpai/dolby-linux-bridge/blob/v0.2.0/docs/galaxy.md) · [Linux installation](https://github.com/adgsenpai/dolby-linux-bridge/tree/v0.2.0#installation)

- A native PipeWire adapter and an ARM64 guest now run a compatible Galaxy DAX3 effect on x86-64 Linux. Build them from the tagged source with your own authorized runtime. No Dolby or Samsung files are included.
- `global on` sets a persistent per-user output. `global status` reports links and connected streams. `global off` restores the old output.
- `--galaxy` selects direct DAX3. Adding `--spatialize` places SOFA headphone filters before the effect. The standard path works independently of a phone.
- `render` and `demo` support five Galaxy profiles with delay compensation for the tested build. `play` sends 7.1.4 directly when the bridge is the default.
- The new research includes impulse and per-channel measurements. Local tests covered 12-channel playback, native and PulseAudio-compatible routing, service restart and rollback.

## Try the standard path

Download **atmos-bridge** and **SHA256SUMS** to a fresh directory. Use Python 3.10+, FFmpeg with SOFAlizer, libmysofa, PipeWire, WirePlumber and a systemd user session.

```bash
sha256sum --ignore-missing -c SHA256SUMS &&
install -Dm755 atmos-bridge ~/.local/bin/atmos-bridge
~/.local/bin/atmos-bridge doctor
~/.local/bin/atmos-bridge global on
~/.local/bin/atmos-bridge global status
~/.local/bin/atmos-bridge global off
```

For object playback run `~/.local/bin/atmos-bridge setup` to install the pinned external oadec decoder. The optional **headphone-test.wav** uses MIT KEMAR data by Bill Gardner and Keith Martin. **galaxy.json** contains the new DAX3 measurements and **results.json** contains the earlier object tests.

## Experimental limits

The Galaxy backend is a compatibility host for one Android build. The direct channel test showed a profile-dependent stereo downmix and a silent isolated LFE channel. Headphone localization and parity with Samsung’s full audio chain remain unverified. Allow about 46 ms for the adapter and effect before device latency. Apps that bypass the desktop default are unaffected. No Dolby affiliation or certification.

---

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
