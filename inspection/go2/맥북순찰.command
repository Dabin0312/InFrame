#!/bin/bash
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
tools_dir=$(cd "$kit/../.." && pwd)/work/field-autopatrol
ros="${INFRAME_ROS_PREFIX:-$tools_dir/rosenv-tools/ros}"
mamba="${INFRAME_MAMBA:-$tools_dir/rosenv-tools/bin/micromamba}"
vision="${INFRAME_VISION_PYTHON:-$tools_dir/.venv/bin/python}"
vision_extra="${INFRAME_OCR_PATH:-$(dirname "$tools_dir")/school-mapping/photo-check/rapidlib}"
action="${1:-help}"; if [[ $# -gt 0 ]]; then shift; fi
if [[ "$action" == help ]]; then
    cat <<'HELP'
InFrame · 맥북 현장 순찰
  unitree-sensors [옵션]                Unitree 원시 신호를 표준 센서 입력으로 변환
  unitree-check <새 결과 폴더>           RGB·라이다·자세와 촬영 원본 저장, 무이동
  unitree-test                         0.08 m/s 1초 전진·정지 실측
  unitree-drive                        Nav2의 속도 명령을 Go2 Sport로 전달
  video <bag 폴더> <새 영상.mp4>         기록한 Go2 원본 RGB를 시간에 맞춰 영상으로 저장
  doctor                              맥에 설치된 항법·판독 환경 확인
  rehearse <새 폴더>                   로봇 없이 복도 기록을 지도로 변환
  sensors <결과.json>                  로봇 센서 수신 확인
  record <새 기록 폴더> [옵션]          조종기로 한 층 왕복, Ctrl+C로 녹화 종료
  map <기록 폴더> <새 지도 폴더> [옵션]  녹화로 지도 작성
  edit <지도.yaml> <새 등록.html>       브라우저 지도 편집
  finish <지도.yaml> <등록.json> <새 사이트 폴더>
  nav <사이트 지도.yaml>                항법 서버 실행
  rviz                                지도에서 출발 자세 지정
  preflight <사이트 지도.yaml>          이동 없이 입력·위치·순서 검사
  patrol <사이트 지도.yaml> <새 결과 폴더>
  scan <점군 토픽> <z최소> <z최대> [옵션]    실시간 점군을 LaserScan으로 변환
  ros <ros2 명령 인자>                  현장 토픽·구독 노드 점검
실기 명령은 GO2_IFACE에 로봇과 연결한 맥의 실제 인터페이스를 지정하세요.
HELP
    exit 0
fi
[[ "$(uname -s)" == Darwin && -x "$ros/bin/python" && -x "$mamba" ]] || { echo '이 Mac의 RoboStack 환경을 확인하세요. 맥북순찰.md 참고.' >&2; exit 1; }
eval "$("$mamba" shell hook --shell bash)"
micromamba activate "$ros"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
case "$action" in
    unitree-sensors|unitree-check|unitree-test|unitree-drive|sensors|record|nav|rviz|preflight|patrol|scan|ros)
        nic="${GO2_IFACE:?맥의 로봇 연결 인터페이스를 GO2_IFACE로 지정하세요}"
        [[ "$nic" =~ ^[a-zA-Z0-9]+$ ]] && /sbin/ifconfig "$nic" >/dev/null || { echo "인터페이스를 찾을 수 없습니다: $nic" >&2; exit 1; }
        export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-0}" ROS_LOCALHOST_ONLY=0
        export CYCLONEDDS_URI="<CycloneDDS><Domain><General><Interfaces><NetworkInterface name=\"$nic\"/></Interfaces></General></Domain></CycloneDDS>"
        ;;
esac
case "$action" in
    unitree-*|doctor|ros|sensors|record)
        overlay="${INFRAME_UNITREE_PREFIX:-$(dirname "$ros")/unitree}"
        if [[ -d "$overlay/share/unitree_api" ]]; then
            export AMENT_PREFIX_PATH="$overlay:${AMENT_PREFIX_PATH:-}"
            pyver=$("$ros/bin/python" -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
            export PYTHONPATH="$overlay/lib/python$pyver/site-packages:${PYTHONPATH:-}"
            export DYLD_FALLBACK_LIBRARY_PATH="$overlay/lib:$ros/lib:${DYLD_FALLBACK_LIBRARY_PATH:-/usr/local/lib:/usr/lib}"
        elif [[ "$action" == unitree-* ]]; then
            echo 'Unitree 메시지 빌드가 필요합니다. Unitree현장.md 참고.' >&2; exit 2
        fi ;;
esac
case "$action" in
    unitree-sensors) exec python "$kit/unitree_inputs.py" "$@" ;;
    unitree-check) exec python "$kit/unitree_check.py" "${1:?새 결과 폴더}" ;;
    unitree-test) exec python "$kit/unitree_drive.py" test ;;
    unitree-drive) exec python "$kit/unitree_drive.py" drive ;;
    video) exec python "$kit/unitree_video.py" "${1:?bag 폴더}" "${2:?새 영상.mp4}" ;;
    doctor)
        if [[ -d "$overlay/share/unitree_api" ]]; then
            python -c 'from unitree_api.msg import Request,Response; from unitree_go.msg import SportModeState; from rclpy.type_support import check_for_type_support; [check_for_type_support(t) for t in (Request,Response,SportModeState)]; print("OK Unitree macOS DDS types")'
        else echo 'Unitree 전용 연결을 사용하려면 Unitree현장.md에서 빌드 절차를 확인하세요.'; fi
        for pkg in slam_toolbox nav2_bringup nav2_controller nav2_bt_navigator rosbag2_storage_default_plugins rviz2 rmw_cyclonedds_cpp; do ros2 pkg prefix "$pkg" >/dev/null && echo "OK $pkg" || exit 1; done
        python -c 'from nav2_msgs.action import NavigateToPose; import rosbag2_py,rclpy,cv2,scipy,yaml'
        (cd "$kit"; unset PYTHONHOME; export PYTHONPATH="$vision_extra"; "$vision" -c 'from asset_pressure import AssetPressureReader; from patrol_search import SearchDetector; from inspection_fields import ocr; ocr(); import torch; print("OK v9 · MPS",torch.backends.mps.is_available())')
        ;;
    rehearse) exec python "$kit/build_school_map.py" "$kit/examples/school-rehearsal/capture" "${1:?새 출력 폴더}" ;;
    sensors) exec python "$kit/sensors.py" check --window 5 --out "${1:?결과.json}" ;;
    record) exec python "$kit/sensors.py" record "$@" --base "${BASE_FRAME:-base_link}" --odom "${ODOM_FRAME:-odom}" ;;
    map) exec python "$kit/build_school_map.py" "$@" --base "${BASE_FRAME:-base_link}" --odom "${ODOM_FRAME:-odom}" ;;
    edit) python "$kit/school_site.py" edit "$1" "$2" && open "$2" ;;
    finish) exec python "$kit/school_site.py" finish "$@" --finish-at last-asset ;;
    nav) exec bash "$kit/start-corridor-nav.sh" "${1:?지도.yaml}" ;;
    rviz) exec rviz2 -d "$(ros2 pkg prefix --share nav2_bringup)/rviz/nav2_default_view.rviz" ;;
    scan) exec python "$kit/cloud_scan.py" "$@" ;;
    ros) exec ros2 "$@" ;;
    preflight|patrol)
        map="${1:?지도.yaml}"; registry="${ASSET_REGISTRY:-$(dirname "$map")/assets.yaml}"
        args=()
        if [[ "$action" == preflight ]]; then args+=(--preflight); out=/dev/null; else out="${2:?새 결과 폴더}"; fi
        export INFRAME_ROS_PYTHONPATH="${PYTHONPATH:-}"
        unset PYTHONHOME
        export PYTHONPATH="$vision_extra"
        exec "$vision" "$kit/autopatrol.py" --map "$map" --out "$out" --registry "$registry" --ros-python "$ros/bin/python" --device "${INFRAME_DEVICE:-mps}" --rgb-topic "${RGB_TOPIC:-/camera/image_rect_color}" --camera-info "${CAMERA_INFO:-/camera/camera_info}" --scan-topic "${SCAN_TOPIC:-/scan}" --odom-topic "${ODOM_TOPIC:-/odom}" --base-frame "${BASE_FRAME:-base_link}" "${args[@]}"
        ;;
    *) echo "지원하는 명령은 help에 표시됩니다." >&2; exit 2 ;;
esac
