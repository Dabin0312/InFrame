"""Supply a live horizontal LaserScan from the school's XYZ cloud for Nav2."""
import argparse
import math
import os
from pathlib import Path
from ament_index_python.packages import get_package_prefix


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cloud',help='input PointCloud2 topic')
    parser.add_argument('min_height',type=float,help='metres above target frame origin')
    parser.add_argument('max_height',type=float)
    parser.add_argument('--base',default='base_link',help='level target frame')
    parser.add_argument('--scan',default='/inframe/scan')
    args=parser.parse_args()
    if not all(map(math.isfinite,(args.min_height,args.max_height))) or args.min_height>=args.max_height:
        parser.error('height bounds must be finite and increasing')
    if args.cloud==args.scan or not args.base.strip('/'):
        parser.error('choose distinct topics and a level target frame')
    pkg='pointcloud_to_laserscan'
    binary=Path(get_package_prefix(pkg))/'lib'/pkg/'pointcloud_to_laserscan_node'
    command=[str(binary),'--ros-args','-r',f'cloud_in:={args.cloud}','-r',f'scan:={args.scan}',
             '-p',f'target_frame:={args.base.strip("/")}', '-p',f'min_height:={args.min_height}',
             '-p',f'max_height:={args.max_height}', '-p','range_min:=0.15','-p','range_max:=25.0',
             '-p','angle_increment:=0.00872664626']
    os.execv(binary,command)

if __name__=='__main__':main()
