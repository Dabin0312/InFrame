#!/usr/bin/env bash
# Run inside a sourced ROS Humble / Go2 driver environment.
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
map="${1:?usage: bash run-corridor.sh /path/to/school.yaml [--preflight]}"
shift
map="$(cd "$(dirname "$map")" && pwd)/$(basename "$map")"
out="${PATROL_OUT:-$PWD/inspection-$(date +%Y%m%d-%H%M%S)}"
registry="${ASSET_REGISTRY:-$(dirname "$map")/assets.yaml}"
registry="$(cd "$(dirname "$registry")" && pwd)/$(basename "$registry")"
cd "$here"
source /opt/ros/humble/setup.bash
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
exec .venv/bin/python autopatrol.py --map "$map" --registry "$registry" --out "$out" --rgb-topic "${RGB_TOPIC:-/camera/image_rect_color}" --camera-info "${CAMERA_INFO:-/camera/camera_info}" --scan-topic "${SCAN_TOPIC:-/scan}" --odom-topic "${ODOM_TOPIC:-/odom}" --base-frame "${BASE_FRAME:-base_link}" --device "${INFRAME_DEVICE:-cpu}" "$@"
