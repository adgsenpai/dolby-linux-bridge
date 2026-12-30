#!/usr/bin/env bash
# Linux smoke test with PipeWire 1.6 and WirePlumber 0.5. No hardware profile.
set -eu
if [ "$#" -lt 1 ]; then
    echo "Usage: dbus-run-session -- bash tools/check-pipewire.sh /path/to/short-object-stream [--galaxy]" >&2
    exit 2
fi
tmp=$(mktemp -d)
export XDG_RUNTIME_DIR="$tmp" PIPEWIRE_RUNTIME_DIR="$tmp" XDG_CONFIG_HOME="$tmp/config" XDG_STATE_HOME="$tmp/state"
export PIPEWIRE_REMOTE=pipewire-0
cleanup() {
    for pid in "${writer:-}" "${recorder:-}" "${bridge:-}" "${policy:-}" "${server:-}"; do
        if [ -n "$pid" ]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
    done
    rm -rf "$tmp"
}
trap cleanup EXIT
pipewire &
server=$!
sleep 0.5
wireplumber -p policy &
policy=$!
sleep 0.7
pw-cli create-node adapter '{ factory.name=support.null-audio-sink node.name=null_sink media.class=Audio/Sink object.linger=true audio.position=[ FL FR ] }'
sleep 0.3
python3 -m bridge sink --target null_sink "${@:2}" &
bridge=$!
sleep 1
timeout 7 pw-record --target 0 --rate 48000 --channels 2 --sample-count 144000 "$tmp/test.wav" &
recorder=$!
sleep 0.3
pw-link null_sink:monitor_FL pw-record:input_FL
pw-link null_sink:monitor_FR pw-record:input_FR
timeout 10 python3 -m bridge play "$1" --speakers --target atmos_bridge.input &
writer=$!
sleep 0.7
pw-link -l > "$tmp/links"
for channel in FL FR FC LFE RL RR SL SR TFL TFR TRL TRR; do
    grep -Fq "atmos_bridge.input:playback_$channel" "$tmp/links"
done
wait "$writer"
writer=
wait "$recorder" || echo "pw-record status $?, checking capture length and signal"
recorder=
python3 - "$tmp/test.wav" <<'PY'
from array import array
import sys
import wave
with wave.open(sys.argv[1]) as file:
    assert file.getnchannels() == file.getsampwidth() == 2
    assert file.getnframes() == 144000, file.getnframes()
    pcm = array("h", file.readframes(file.getnframes()))
    peaks = [max(map(abs, pcm[i::2])) for i in (0, 1)]
    assert min(peaks) > 10
    print("All 12 playback ports linked. Stereo peaks:", peaks)
PY
