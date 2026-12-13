#!/usr/bin/env bash
set -eo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
map="${1:?provide absolute occupancy map yaml}"
if [[ "${ROS_DISTRO:-}" != humble ]]; then source /opt/ros/humble/setup.bash; fi
share="$(ros2 pkg prefix --share nav2_bringup)"
runtime="$(mktemp -d /tmp/inframe-nav.XXXXXXXX)"
trap 'rm -f "$runtime"/nav2.yaml "$runtime"/map.yaml "$runtime"/image.*; rmdir "$runtime"' EXIT
profile="$runtime/nav2.yaml"
python3 "$here/patrol_nav_params.py" "$share/params/nav2_params.yaml" "$profile"
# Humble launch rewrites parameter strings; point it at an ASCII path even when
# the operator's site folder or occupancy image has a Korean name.
python3 - "$map" "$runtime" <<'PYMAP'
from pathlib import Path
import sys, yaml
source = Path(sys.argv[1]).resolve(strict=True)
out = Path(sys.argv[2])
meta = yaml.safe_load(source.read_text())
image = (source.parent / meta["image"]).resolve(strict=True)
link = out / ("image" + image.suffix)
link.symlink_to(image)
meta["image"] = link.name
(out / "map.yaml").write_text(yaml.safe_dump(meta, sort_keys=False))
PYMAP
extra=()
# Give each native Mac Nav2 node its own process and shutdown lifecycle.
if [[ "$(uname -s)" == Darwin ]]; then extra+=(use_composition:=False); fi
ros2 launch nav2_bringup bringup_launch.py "${extra[@]}" map:="$runtime/map.yaml" params_file:="$profile" slam:=False use_sim_time:=False autostart:=True
