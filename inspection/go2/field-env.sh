# Bash: source field-env.sh <robot-facing NIC> [ROS domain]
if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then echo 'source field-env.sh <NIC> [ROS domain]' >&2; exit 1; fi
if [[ ! "${1:-}" =~ ^[a-zA-Z0-9_.:-]+$ ]] || ! ip link show dev "$1" >/dev/null 2>&1; then
  echo 'ip -br address 에서 로봇과 연결한 실제 인터페이스를 선택하세요.' >&2; return 1
fi
if [[ ! "${2:-0}" =~ ^[0-9]+$ ]]; then echo 'ROS domain must be numeric' >&2; return 1; fi
field_kit="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
field_iface="$1"; field_domain="${2:-0}"
source /opt/ros/humble/setup.bash || return 1
if [[ -f "$field_kit/vendor/unitree_ros2/install/local_setup.bash" ]]; then
  source "$field_kit/vendor/unitree_ros2/install/local_setup.bash" || return 1
fi
export GO2_IFACE="$field_iface" ROS_DOMAIN_ID="$field_domain" ROS_LOCALHOST_ONLY=0
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export CYCLONEDDS_URI="<CycloneDDS><Domain><General><Interfaces><NetworkInterface name=\"$field_iface\"/></Interfaces></General></Domain></CycloneDDS>"
ip -br addr show dev "$GO2_IFACE"
echo "ROS_DOMAIN_ID=$ROS_DOMAIN_ID  RMW_IMPLEMENTATION=$RMW_IMPLEMENTATION"
