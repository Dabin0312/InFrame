"""Build a Nav2 trinary map from a completed field recording with Humble slam_toolbox."""
import argparse
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import tempfile
import time

import numpy as np
import yaml
from bag_audit import audit

@contextmanager
def offline_domain():
    # Reserve a domain among kit builders and confine replay to loopback.
    for domain in range(101,119):
        lock=open(Path(tempfile.gettempdir())/f'inframe-map-{os.getuid()}-{domain}.lock','a+')
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:lock.close();continue
        os.environ.update(ROS_LOCALHOST_ONLY='1',ROS_DOMAIN_ID=str(domain))
        for name in ('CYCLONEDDS_URI','ROS_DISCOVERY_SERVER','FASTRTPS_DEFAULT_PROFILES_FILE','FASTDDS_DEFAULT_PROFILES_FILE'):
            os.environ.pop(name,None)
        try:yield
        finally:lock.close()
        return
    raise RuntimeError('all local mapping domains busy')

def build(args,folder,report):
    import rclpy
    from ament_index_python.packages import get_package_prefix,get_package_share_directory
    from geometry_msgs.msg import PoseWithCovarianceStamped,TransformStamped
    from nav_msgs.msg import OccupancyGrid
    from sensor_msgs.msg import LaserScan
    from tf2_ros import TransformBroadcaster,StaticTransformBroadcaster
    from rclpy.qos import QoSProfile,ReliabilityPolicy,DurabilityPolicy
    from scipy.spatial.transform import Rotation
    from mapping_input import RecordedInputs,ns
    s=report['selected'];stream=RecordedInputs(args.capture/'bag',args.base,args.odom,s['lidar'],s['pose'],args.height)
    name='slam_toolbox'
    cfg=yaml.safe_load((Path(get_package_share_directory(name))/'config/mapper_params_offline.yaml').read_text())
    cfg[name]['ros__parameters'].update(odom_frame='inframe_odom',base_frame='inframe_base',map_frame='map',
        scan_topic='/inframe_scan',resolution=.05,map_update_interval=.35,use_map_saver=False,
        enable_interactive_mode=False,minimum_time_interval=.05,minimum_travel_distance=.06,minimum_travel_heading=.10)
    (folder/'slam.yaml').write_text(yaml.safe_dump(cfg))
    rclpy.init();node=rclpy.create_node('inframe_offline_mapper')
    clock=time.monotonic; poses=[]; latest=[];maps=[]
    def accept_pose(m):
        p=m.pose.pose;poses.append(dict(stamp_ns=ns(m.header.stamp),x=p.position.x,y=p.position.y,
                                        yaw_rad=2*math.atan2(p.orientation.z,p.orientation.w)))
    def accept_map(m):
        latest[:]=[m];maps.append((clock(),len(poses),ns(m.header.stamp)))
    node.create_subscription(PoseWithCovarianceStamped,'pose',accept_pose,50)
    qos=QoSProfile(depth=1,reliability=ReliabilityPolicy.RELIABLE,durability=DurabilityPolicy.TRANSIENT_LOCAL)
    node.create_subscription(OccupancyGrid,'map',accept_map,qos)
    pub=node.create_publisher(LaserScan,'inframe_scan',10)
    dynamic=TransformBroadcaster(node);static=StaticTransformBroadcaster(node)
    if pub.get_subscription_count():raise RuntimeError('mapping domain is already in use')
    binary=Path(get_package_prefix(name))/'lib'/name/'sync_slam_toolbox_node'
    log=(folder/'slam.log').open('w')
    proc=subprocess.Popen([str(binary),'--ros-args','--params-file',str(folder/'slam.yaml')],stdout=log,stderr=subprocess.STDOUT)
    def spin(duration):
        end=clock()+duration
        while clock()<end:
            if proc.poll() is not None:raise RuntimeError('slam_toolbox exited. '+(folder/'slam.log').read_text()[-1000:])
            rclpy.spin_once(node,timeout_sec=min(.025,max(0,end-clock())))
    count=0;start_pose=None;end_pose=None;first_t=last_t=0
    try:
        until=clock()+25
        while not (pub.get_subscription_count() and node.count_publishers('map') and node.count_publishers('pose') and node.count_subscribers('/tf') and node.count_subscribers('/tf_static')):
            if clock()>until:raise TimeoutError('slam_toolbox discovery timed out')
            spin(.1)
        spin(.45)
        for t,pose,scan,mount in stream.measurements():
            if not count:
                st=TransformStamped();st.header.stamp=scan.header.stamp;st.header.frame_id='inframe_base';st.child_frame_id='inframe_laser'
                st.transform.translation.x,st.transform.translation.y,st.transform.translation.z=map(float,mount[:3,3])
                q=st.transform.rotation;q.x,q.y,q.z,q.w=map(float,Rotation.from_matrix(mount[:3,:3]).as_quat())
                static.sendTransform(st);spin(.2);first_t=t;start_pose=pose
            tr=TransformStamped();tr.header.stamp=scan.header.stamp;tr.header.frame_id='inframe_odom';tr.child_frame_id='inframe_base'
            tr.transform.translation.x,tr.transform.translation.y=map(float,pose[:2])
            tr.transform.rotation.z=math.sin(pose[2]/2);tr.transform.rotation.w=math.cos(pose[2]/2)
            # A slower rate can be selected for very dense scans on a slow laptop.
            dynamic.sendTransform(tr)
            if not count:spin(.15)
            pub.publish(scan);spin(1/args.replay_hz)
            if not count:
                # Wait for the mapped start before replaying a moving robot into a cold solver.
                until=clock()+15
                while not poses and clock()<until:spin(.10)
                if not poses:raise RuntimeError('SLAM could not initialize from the first scan and its calibrated pose')

            count+=1;last_t=t;end_pose=pose
        if not count:raise ValueError('no time-aligned scans')
        print(f'Replayed {count} scans. SLAM poses: {len(poses)}; final sensor stamp: {last_t}',flush=True)
        until=clock()+60
        while clock()<until:
            spin(.10)
            if len(poses)>=3 and maps and maps[-1][2]==last_t and len(maps)>=3 and all(v[1]==len(poses) for v in maps[-3:]):
                if math.dist((poses[-1]['x']-poses[0]['x'],poses[-1]['y']-poses[0]['y']),end_pose[:2]-start_pose[:2]) <= max(.5,.10*s['motion']['farthest_m']):break
        else:
            last_map = maps[-1][2] if maps else None
            raise RuntimeError(f'incomplete SLAM output: {count} scans, {len(poses)} poses, last map {last_map}, last scan {last_t}, final pose {poses[-1:]}. '+(folder/'slam.log').read_text()[-1000:])
        grid=latest[0];info=grid.info
        cells=np.asarray(grid.data).reshape(info.height,info.width)
        nfree=int(np.sum(cells==0));nocc=int(np.sum(cells==100))
        if min(nfree,nocc)==0:raise RuntimeError('map lacks free floor or occupied structure')
        if (stream.total-count)/stream.total>.20:raise ValueError('over 20% of scans invalid or unsynchronized; inspect clocks/TF')
        px=np.where(cells[::-1]==0,254,np.where(cells[::-1]==100,0,205)).astype('uint8')
        (folder/'corridor.pgm').write_bytes(f'P5\n{info.width} {info.height}\n255\n'.encode()+px.tobytes())
        origin=info.origin;q=origin.orientation
        meta=dict(image='corridor.pgm',mode='trinary',resolution=float(info.resolution),
                  origin=[origin.position.x,origin.position.y,2*math.atan2(q.z,q.w)],negate=0,occupied_thresh=.65,free_thresh=.196)
        (folder/'corridor.yaml').write_text(yaml.safe_dump(meta,sort_keys=False))
        (folder/'poses.json').write_text(json.dumps(poses))
        info=dict(capture=str(args.capture),sensor_topic=s['lidar'],pose_source=s['pose'],sensor_frame=stream.sensor_frame,
                  height_band_base_m=args.height,scans_total=stream.total,scans_sent=count,poses_slam=len(poses),free_cells=nfree,
                  occupied_cells=nocc,unknown_cells=int(np.sum(cells<0)),duration_recorded_s=(last_t-first_t)/1e9,
                  slam_return_offset_m=round(math.hypot(poses[-1]['x']-poses[0]['x'],poses[-1]['y']-poses[0]['y']),3),
                  odom_return_offset_m=s['motion']['return_offset_m'])
        (folder/'mapping.json').write_text(json.dumps(info,ensure_ascii=False,indent=2))
        print(json.dumps(info,ensure_ascii=False))
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
            try:proc.wait(6)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
        log.close();node.destroy_node();rclpy.shutdown()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('capture',type=Path);p.add_argument('destination',type=Path)
    p.add_argument('--base',default='base_link');p.add_argument('--odom',default='odom');p.add_argument('--pose-topic')
    p.add_argument('--height',nargs=2,type=float,metavar=('MIN','MAX'),help='cloud-only obstacle slice in base coordinates, metres')
    p.add_argument('--replay-hz',type=float,default=15.)
    a=p.parse_args();a.capture=a.capture.resolve()
    if a.destination.exists():p.error('choose a new destination; the existing map is preserved')
    if not 0<a.replay_hz<=60:p.error('replay rate must be in (0, 60]')
    if a.height and not (np.isfinite(a.height).all() and a.height[0]<a.height[1]):p.error('invalid cloud height band')
    a.base=a.base.strip('/');a.odom=a.odom.strip('/')
    with offline_domain():
        r=audit(a.capture/'bag',a.base,a.odom,a.pose_topic)
        if not r['selected'] or r['verdict']=='INCOMPLETE':p.error('incomplete recording: '+' '.join(r['notes']))
        if r['verdict']=='CLOUD_NEEDS_2D_PROJECTION' and not a.height:p.error('cloud only; provide measured --height MIN MAX in base frame')
        a.destination.parent.mkdir(exist_ok=True,parents=True)
        with tempfile.TemporaryDirectory(dir=a.destination.parent) as tmp:
            folder=Path(tmp)/'result';folder.mkdir()
            build(a,folder,r)
            folder.rename(a.destination)
if __name__=='__main__':main()
