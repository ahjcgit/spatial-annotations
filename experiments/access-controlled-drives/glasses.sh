#!/usr/bin/env bash
# Install the lab build, connect its USB backend and open the wearer sign-in screen.
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/dev_env.sh
study=experiments/access-controlled-drives
if [[ ${1:-} == --web ]]; then
  shift
else
  command -v adb >/dev/null || { echo 'Install Android platform-tools (adb), or run with --web.' >&2; exit 1; }
  (cd "$study" && sha256sum -c drive-labels-lab.apk.sha256)
  serial=${1:-auto}
  if [[ $# -gt 0 ]]; then shift; fi
  set -- --device "$serial" "$@"
fi
if [[ -x .venv/bin/python ]] && .venv/bin/python -c 'import cv2, PIL, fastapi, httpx, sqlalchemy, uvicorn, argon2, qrcode' 2>/dev/null; then
  exec .venv/bin/python "$study/live.py" "$@"
fi
if command -v uv >/dev/null; then
  exec uv run --no-project --python 3.11 --with-requirements backend/requirements-dev.txt \
    --with-requirements backend/requirements-vision.txt python "$study/live.py" "$@"
fi
runtime=artifacts/drive-runtime
[[ -x "$runtime/bin/python" ]] || python3 -m venv "$runtime"
"$runtime/bin/python" -m pip install -r backend/requirements-dev.txt -r backend/requirements-vision.txt
exec "$runtime/bin/python" "$study/live.py" "$@"
