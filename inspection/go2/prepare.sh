#!/usr/bin/env bash
# Install on the operator's Linux laptop before departure.
set -eo pipefail
cd "$(dirname "$0")"
root="$PWD"
mode="${1:-all}"
if [[ "$mode" != reader && "$mode" != sdk && "$mode" != ros && "$mode" != all ]]; then
  echo "usage: bash prepare.sh [all|reader|sdk|ros]" >&2; exit 1
fi
(cd v9 && sha256sum --quiet -c SHA256SUMS)
(cd label-model && sha256sum --quiet -c SHA256SUMS)
(cd patrol-model && sha256sum --quiet -c SHA256SUMS)
(cd vendor && sha256sum --quiet -c SHA256SUMS)
if [[ "$mode" = all || "$mode" = reader ]]; then
  python_bin="${READER_PYTHON:-python3}"
  "$python_bin" -m venv --system-site-packages .venv
  .venv/bin/python -m pip install --upgrade pip
  if [[ "$(uname -sm)" = "Linux x86_64" ]]; then
    .venv/bin/python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.5.1 torchvision==0.20.1
  fi
  .venv/bin/python -m pip install -r v9/requirements-photo.txt 'numpy<2' 'opencv-python<4.12' 'onnxruntime>=1.17,<2' 'rapidocr==3.4.5'
  checkdir="$(mktemp -d)"
  .venv/bin/python -c 'from inspection_fields import ocr; ocr()'
  HF_HUB_OFFLINE=1 .venv/bin/python photo.py --asset prep-01 --images examples/workshop-front-0.png examples/workshop-left-0.png --out "$checkdir/result"
  .venv/bin/python -c 'import json,sys; assert json.load(open(sys.argv[1]))["final"]=="inside"' "$checkdir/result/inspection.json"
  echo "v9 두 시점 실행 확인: $checkdir/result/report.html"
fi
if [[ "$mode" = all || "$mode" = sdk ]]; then
  # Use a separate environment so CycloneDDS for the native video client does not alter ROS or v9.
  python3 -m venv .sdk-env
  if ! .sdk-env/bin/python -m pip install --only-binary=:all: cyclonedds==0.10.2; then
    mkdir -p .build
    tar -xzf vendor/cyclonedds-0.10.2.tar.gz -C .build
    cmake -S .build/cyclonedds-0.10.2 -B .build/dds -DCMAKE_INSTALL_PREFIX="$root/.sdk-dds" -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF
    cmake --build .build/dds --parallel 2
    cmake --install .build/dds
    CYCLONEDDS_HOME="$root/.sdk-dds" .sdk-env/bin/python -m pip install cyclonedds==0.10.2
  fi
  .sdk-env/bin/python -m pip install vendor/unitree_sdk2_python-814556d.tar.gz
  bash sdk-python -c 'from unitree_sdk2py.go2.video.video_client import VideoClient; assert callable(VideoClient.GetImageSample)'
fi
if [[ "$mode" = all || "$mode" = ros ]]; then
  source /opt/ros/humble/setup.bash
  command -v colcon >/dev/null
  (cd vendor/unitree_ros2 && colcon build --packages-select unitree_api unitree_go --cmake-args -DBUILD_TESTING=OFF)
  source vendor/unitree_ros2/install/local_setup.bash
  /usr/bin/python3 -c 'import rclpy,yaml,cv_bridge; from unitree_go.msg import SportModeState; from nav_msgs.msg import Odometry; from sensor_msgs.msg import PointCloud2'
  ros2 pkg prefix rosbag2_storage_default_plugins
  ros2 pkg prefix rmw_cyclonedds_cpp
  for pkg in slam_toolbox nav2_bringup nav2_map_server pointcloud_to_laserscan; do ros2 pkg prefix "$pkg"; done
  /usr/bin/python3 -c 'import scipy, numpy, cv2, rosbag2_py; from rosidl_runtime_py.utilities import get_message'
  if [[ -x .venv/bin/python ]]; then
    .venv/bin/python -c 'import rclpy,cv2; from nav2_msgs.action import NavigateToPose; from tf2_ros import Buffer'
  fi
fi
