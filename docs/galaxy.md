# Galaxy DAX3 on Linux

[Research note and measurements](https://adgsenpai.github.io/dolby-linux-bridge/galaxy.html) · [Source](../native/) · [Main guide](../README.md)

The optional Galaxy backend runs the original ARM64 Android effect through QEMU on Linux. The desktop audio thread runs native code. The effect receives 7.1.4 float PCM at 48 kHz and returns stereo. For local object tracks, the separate oadec decoder supplies the PCM.

**Tested configuration** — Ubuntu 26.04 x86-64, PipeWire 1.6.2, WirePlumber 0.5, systemd user services, QEMU 10.2, Clang 21 and a Galaxy Android 17 runtime reporting DAX3_S_3.14.0.0_r1. Other firmware can use different parameter numbers, export different symbols, require Android services, or omit this library entirely. No Windows driver is involved.

## Upgrade an existing installation

With the v0.3.0 checkout and the build tools below, rebuild the adapter directly from your private installation. The phone can remain disconnected. Use the same executable location that originally enabled global mode.

```bash
python3 tools/build.py
install -Dm755 dist/atmos-bridge ~/.local/bin/atmos-bridge
python3 tools/setup_galaxy.py --upgrade
systemctl --user restart atmos-bridge
atmos-bridge global on --galaxy dynamic --surround
atmos-bridge global status
```

The installer tests both workers in a temporary directory before replacing the locally built host files. It leaves Android libraries, tuning and the previous live adapter in place. The new CLI also works with the older 480-frame transport. After the upgrade, check for `"live_block_frames": 256`. File rendering keeps its 480-frame worker.

## Build locally

Use a trusted device and runtime you have permission to use. The project distributes no Dolby libraries, Android binaries or tuning files. QEMU executes code with your user permissions. It provides CPU emulation, not a sandbox.

1. Start with the tagged checkout. On Ubuntu with PipeWire already running, install the build tools and the optional SOFA dependencies.

```bash
sudo apt install git python3 adb binutils build-essential clang lld ladspa-sdk qemu-user \
    pipewire-bin wireplumber ffmpeg libmysofa1
git clone --branch v0.3.0 https://github.com/adgsenpai/dolby-linux-bridge.git
cd dolby-linux-bridge
python3 tools/build.py
install -Dm755 dist/atmos-bridge ~/.local/bin/atmos-bridge
```

2. Connect one compatible phone over USB and authorize this computer for Android debugging. Check the device locally. Avoid posting device serials or terminal logs.

```bash
adb devices
python3 tools/setup_galaxy.py
```

The installer uses read-only `adb pull` for the readable legacy effect in `/system/lib64`, dependencies identified by `readelf`, Bionic, Android’s linker and `/vendor/etc/dolby/dax-default.xml`. It never requests root or writes to the phone. If access is denied or the required effect is missing, stop and use the SOFA path. The installer does not support an AIDL-only effect.

3. After the silent startup test passes, disconnect the phone and disable USB debugging if you no longer need it. The runtime stays in a user-only directory at `$XDG_DATA_HOME/atmos-bridge/galaxy`, normally `~/.local/share/atmos-bridge/galaxy`. A warning about absent `/linkerconfig/ld.config.txt` occurred on the working setup. Check the following library identification and processed frame count. A failing worker stops setup.

For an offline rebuild, pass `--from-dir /path/to/previous/galaxy` to the installer. The input directory has the Android libraries at its root, `system/bin/linker64` and `vendor/etc/dolby/dax-default.xml`. The installer rebuilds both hosts and locates QEMU on PATH. It refuses to overwrite an existing runtime. Stop the service and move the old directory aside first. Use `CLANG=clang-21` or `CC=gcc` to select a compiler.

## Choose the desktop output

Start at low volume. Select a working stereo target before enabling the bridge. The example assumes `~/.local/bin` is on PATH.

```bash
atmos-bridge global on --galaxy dynamic --surround
atmos-bridge global status
wpctl status -n
```

- **Selective surround** (`--surround`) preserves the front pair and centre, applies SOFA responses to the other eight directional channels, and sends LFE through a 120 Hz low-pass filter at −10 dB to each front channel before DAX3. Use headphones for the binaural cues. The flag applies to `global on` and `sink`. It requires libmysofa and PipeWire’s built-in convolver. Use `--sofa FILE` for custom responses.
- **Direct DAX3** (`atmos-bridge global on --galaxy dynamic`) uses the original effect with the wired-headphone endpoint, even if the Linux device is HDMI. The available profiles are `dynamic`, `movie`, `music`, `voice` and `game`. The direct test folded the height feeds to the corresponding side and dropped the isolated LFE input.
- **SOFA then DAX3** adds directional headphone filtering for all twelve channels. It can sound quieter. Use `atmos-bridge global on --galaxy movie --spatialize`. To supply a different response file, replace `--spatialize` with `--sofa /path/to/headphones.sofa`.
- **SOFA only** is available with `atmos-bridge global on` from the disabled state. It needs no phone or emulator.
- **One application** can use `atmos-bridge sink --galaxy movie --target NODE_NAME` while global mode is off. Select Atmos Bridge in the application. Ctrl-C removes it.

The bridge sets the default output in the current user’s PipeWire session. WirePlumber normally restores that selection on login. Use `--target NODE_NAME` with `global on` to choose an output other than the current default. If the target disappears, the service waits for the same name to return. Switch device or profile with another `global on` command. Include `--surround` to keep that mode. A brief restart applies the change. If the new graph cannot connect, the bridge restores the prior configuration. A bare `global on` reselects the saved route.

Apps pinned to a physical output, direct ALSA hardware clients, passthrough streams, other accounts and some already-running streams can bypass the default. Choose the default device in the app or reconnect its stream. The bridge does not affect microphones. A stereo stream carries no recoverable Atmos objects.

## Verify playback and export

```bash
# No audio device or encoded file needed
python3 -m research.galaxy > local.json
dbus-run-session -- python3 -m research.desktop > desktop-results.json
atmos-bridge demo profile-test.wav --galaxy movie

# Optional object playback and export, with the separate decoder
atmos-bridge setup
atmos-bridge play film.mkv --stream 2
atmos-bridge render film.mkv result.wav --stream 2 --galaxy movie
```

When the bridge is the default, `play` automatically sends the twelve speaker channels to it. The `render` and `demo` commands with `--galaxy` use direct DAX3, warm up on silence and compensate for the measured 768-frame delay. Confirm the impulse result on other firmware before trusting alignment. A stereo export already has processing applied. Play it on the physical output to avoid applying the effect twice.

The optional loopback test uses a separate PipeWire server with a null sink. It expects the [short synthetic JOC fixture](https://github.com/blast1see/oadec/tree/v0.22.0/crates/oadec-cli/tests/fixtures) or a comparable two-second object stream.

```bash
dbus-run-session -- bash tools/check-pipewire.sh /path/to/authored-scene.ec3 --galaxy
dbus-run-session -- bash tools/check-pipewire.sh /path/to/authored-scene.ec3 --galaxy --spatialize
```

## Recovery and removal

```bash
atmos-bridge global off
wpctl status -n
```

This restores the saved output selection if the bridge is still selected, removes the managed user unit and deletes `~/.config/atmos-bridge/desktop.json`. A manual switch to another device is respected. To remove the runtime, delete only the private `galaxy` directory described above after stopping playback.

If the command itself is unavailable, manually select the physical output in sound settings, then run `systemctl --user disable --now atmos-bridge.service`. Restore the executable at its original location and run `global off` to clean up. Inspect `journalctl --user -u atmos-bridge.service -n 30` locally if startup fails. A disconnected output or failed worker can interrupt playback. The service retries after four seconds. The [loopback measurements](https://adgsenpai.github.io/dolby-linux-bridge/desktop.html) showed 32 ms front-channel delay with the new 256-frame transport and 46 ms with the older 480-frame adapter. Larger negotiated blocks can increase buffering. Hardware latency and player buffers are additional. Emulation under load can cause dropouts.
