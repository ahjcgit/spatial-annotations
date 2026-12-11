#!/usr/bin/env bash
# Capture one original RayNeo still. Keep every attempt in a separate directory.
set -eu
if [[ $# != 3 ]]; then
    echo "Usage: bash capture.sh STUDY CASE SERIAL" >&2
    exit 2
fi
study=$1
case_id=$2
serial=$3
pkg=org.spatial.annotations.branchdemo
jq -e --arg id "$case_id" 'any(.cases[]; .id == $id)' "$study/observations.json" >/dev/null
if [[ -e "$study/seal.json" ]]; then echo "Study is sealed" >&2; exit 1; fi
mkdir -p "$study/raw"
dir=$(mktemp -d "$study/raw/$case_id-XXXXXX")
echo "$dir"
request_id=${dir##*/}
adb=(adb -s "$serial")
"${adb[@]}" shell input keyevent KEYCODE_WAKEUP
"${adb[@]}" shell am start -W -n "$pkg/org.spatial.annotations.CodexProbeActivity" \
    --es command capture --es request_id "$request_id" > "$dir/launch.txt"
for ((i=0; i<60; i++)); do
    if "${adb[@]}" exec-out run-as "$pkg" cat files/codex-probe-status.json > "$dir/status.json" &&
        jq -e --arg id "$request_id" '.requestId == $id and .phase == "captured"' "$dir/status.json" >/dev/null; then
        "${adb[@]}" exec-out run-as "$pkg" cat files/codex-probe-frame.jpg > "$dir/source.jpg"
        digest=$(sha256sum "$dir/source.jpg")
        jq -e --arg hash "${digest%% *}" '.sourceSha256 == $hash' "$dir/status.json" >/dev/null
        exit 0
    fi
    if jq -e --arg id "$request_id" '.requestId == $id and .phase == "error"' "$dir/status.json" >/dev/null; then break; fi
    sleep 0.3
done
echo "Capture failed. Inspect $dir/status.json and launch.txt" >&2
exit 1
