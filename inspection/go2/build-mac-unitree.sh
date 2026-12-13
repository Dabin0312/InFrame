#!/bin/bash
# Run inside the activated native RoboStack Humble environment.
set -eo pipefail
kit=$(cd "$(dirname "$0")" && pwd)
prefix=${1:?native install prefix}
src=${INFRAME_UNITREE_SRC:-$kit/vendor/unitree_ros2/src}
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for pkg in unitree_api unitree_go; do
    mkdir -p "$tmp/$pkg"
    cp -R "$src/$pkg/msg" "$src/$pkg/package.xml" "$tmp/$pkg/"
    cat > "$tmp/$pkg/CMakeLists.txt" <<EOF
cmake_minimum_required(VERSION 3.16)
project($pkg)
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(geometry_msgs REQUIRED)
file(GLOB definitions RELATIVE "\${CMAKE_CURRENT_SOURCE_DIR}" "msg/*.msg")
rosidl_generate_interfaces(\${PROJECT_NAME} \${definitions} DEPENDENCIES geometry_msgs)
ament_export_dependencies(rosidl_default_runtime)
ament_package()
EOF
    cmake -S "$tmp/$pkg" -B "$tmp/$pkg-build" -DCMAKE_INSTALL_PREFIX="$prefix" -DBUILD_TESTING=OFF -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DPython3_EXECUTABLE="$CONDA_PREFIX/bin/python"
    cmake --build "$tmp/$pkg-build" --parallel 5
    cmake --install "$tmp/$pkg-build"
done
