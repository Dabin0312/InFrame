"""ROS 2 Humble field tools: observe, take one RGB photo, record only sensor streams."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

TYPES = {
 'sensor_msgs/msg/LaserScan':'scan', 'sensor_msgs/msg/PointCloud2':'cloud',
 'sensor_msgs/msg/Imu':'imu', 'sensor_msgs/msg/Image':'image', 'sensor_msgs/msg/CompressedImage':'compressed',
 'sensor_msgs/msg/CameraInfo':'calibration', 'nav_msgs/msg/Odometry':'odometry',
 'geometry_msgs/msg/PoseStamped':'pose_stamped', 'tf2_msgs/msg/TFMessage':'transforms', 'unitree_go/msg/SportModeState':'vendor_pose',
 'unitree_go/msg/LowState':'vendor_state', 'unitree_go/msg/Go2FrontVideoData':'vendor_video', 'livox_ros_driver2/msg/CustomMsg':'vendor_lidar',
 'livox_ros_driver/msg/CustomMsg':'vendor_lidar', 'rosgraph_msgs/msg/Clock':'clock'
}


def write(path, obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
    tmp.replace(path)


def qos_for(node, topic):
    from rclpy.qos import QoSProfile, ReliabilityPolicy as R, DurabilityPolicy as D
    pubs=node.get_publishers_info_by_topic(topic)
    latched=topic.endswith('/tf_static') or (pubs and all(p.qos_profile.durability==D.TRANSIENT_LOCAL for p in pubs))
    reliable = bool(pubs) and all(p.qos_profile.reliability == R.RELIABLE for p in pubs)
    return QoSProfile(depth=20, reliability=R.RELIABLE if reliable else R.BEST_EFFORT,
                      durability=D.TRANSIENT_LOCAL if latched else D.VOLATILE)


def graph(node, seconds):
    import rclpy
    until=time.monotonic()+seconds
    while time.monotonic()<until:rclpy.spin_once(node,timeout_sec=.12)
    return dict(node.get_topic_names_and_types())


def inventory(seconds):
    import rclpy
    from rosidl_runtime_py.utilities import get_message
    rclpy.init()
    node=rclpy.create_node('inframe_field_probe')
    try:
        topics=graph(node,1.8)
        rows,counts,edges,subs={},Counter(),{},[]
        def observer(topic):
            def seen(msg):
                counts[topic]+=1
                if hasattr(msg,'header'):rows[topic]['frame']=msg.header.frame_id
                if hasattr(msg,'encoding'):rows[topic]['encoding']=msg.encoding
                if hasattr(msg,'transforms'):
                    edges[topic].update((t.header.frame_id,t.child_frame_id) for t in msg.transforms)
            return seen
        for topic,types in sorted(topics.items()):
            if len(types)!=1 or types[0] not in TYPES:continue
            typ=types[0]
            pubs=node.get_publishers_info_by_topic(topic)
            row=rows[topic]=dict(type=typ,kind=TYPES[typ],publishers=len(pubs),messages=0)
            edges[topic]=set()
            try:
                cls=get_message(typ)
                q=qos_for(node,topic)
                row['latched']=q.durability.name=='TRANSIENT_LOCAL'
                row['reliability']=q.reliability.name.lower()
                subs.append(node.create_subscription(cls,topic,observer(topic),q))
            except (ImportError,AttributeError,ValueError,RuntimeError) as e:row['type_error']=str(e)
        start=time.monotonic()
        while time.monotonic()-start<seconds:rclpy.spin_once(node,timeout_sec=.1)
        for topic,row in rows.items():
            row['messages']=counts[topic]
            if edges[topic]:row['transforms']=sorted(edges[topic])
        return dict(all_topics=topics,sensors=rows,window_s=seconds,ros_domain=os.environ.get('ROS_DOMAIN_ID','0'),
                    rmw=rclpy.get_rmw_implementation_identifier(),host_time=time.time())
    finally:
        node.destroy_node();rclpy.shutdown()


def show(info):
    for k,r in info['sensors'].items():
        print(f"{k:40} {r['kind']:13} 발행 {r['publishers']:2}  수신 {r['messages']:4}  {r.get('frame','')} {r.get('encoding','')} {r.get('type_error','')}")
    if not info['sensors']:print('센서 토픽 없음 · 유선 연결, ROS 도메인, DDS 인터페이스, 로봇 드라이버를 확인하세요.')


def snap(topic, path):
    import rclpy
    from rosidl_runtime_py.utilities import get_message
    rclpy.init()
    node=rclpy.create_node('inframe_rgb_snapshot')
    try:
        types=graph(node,1.5).get(topic,[])
        if types not in (['sensor_msgs/msg/Image'],['sensor_msgs/msg/CompressedImage']):
            raise ValueError(f'{topic}: RGB Image/CompressedImage 토픽을 찾을 수 없습니다.')
        received=[]
        sub=node.create_subscription(get_message(types[0]),topic,received.append,qos_for(node,topic))
        deadline=time.monotonic()+8
        while not received and time.monotonic()<deadline:rclpy.spin_once(node,timeout_sec=.2)
        if not received:raise ValueError(f'{topic}: 8초간 실제 영상 미수신')
        msg=received[0]
        received_at=time.time()
        details={}
        if hasattr(msg,'format'):
            if 'compressedDepth' in msg.format:raise ValueError('깊이 영상을 선택했습니다. RGB 토픽을 선택하세요.')
            data=bytes(msg.data)
        else:
            encoding=msg.encoding.lower()
            channels={'rgb8':3,'bgr8':3,'rgba8':4,'bgra8':4}
            if encoding in channels:
                import numpy as np
                stride=channels[encoding]
                if msg.width<1 or msg.height<1 or msg.step<msg.width*stride or len(msg.data)!=msg.height*msg.step:
                    raise ValueError('손상된 RGB 프레임 크기 또는 행 간격')
                rows=np.frombuffer(msg.data,dtype=np.uint8).reshape(msg.height,msg.step)
                rgb=rows[:,:msg.width*stride].reshape(msg.height,msg.width,stride)[:,:,:3]
                if encoding.startswith('bgr'):rgb=rgb[:,:,::-1]
                data=f'P6\n{msg.width} {msg.height}\n255\n'.encode()+rgb.tobytes()
            elif encoding in ('yuv422','yuv422_yuy2'):
                import cv2
                from cv_bridge import CvBridge
                ok,encoded=cv2.imencode('.png',CvBridge().imgmsg_to_cv2(msg,desired_encoding='bgr8'))
                if not ok:raise ValueError('영상 저장 실패')
                data=encoded.tobytes()
            else:raise ValueError('색상 영상 인코딩 확인 필요: '+msg.encoding)
            with path.with_name('ros-pixels.bin').open('xb') as pixels:pixels.write(bytes(msg.data))
            details=dict(encoding=msg.encoding,width=msg.width,height=msg.height,step=msg.step,is_bigendian=msg.is_bigendian)
        with path.open('xb') as f:f.write(data)
        stamp=msg.header.stamp
        write(path.with_name('source.json'),dict(mode='ros',topic=topic,frame=msg.header.frame_id,
              type=types[0],stamp_sec=stamp.sec,stamp_nsec=stamp.nanosec,host_receive_unix=received_at,**details))
    finally:
        node.destroy_node();rclpy.shutdown()


def record(args):
    import shutil
    args.directory.mkdir(parents=True,exist_ok=False)
    info=inventory(args.window); write(args.directory/'inventory.json',info);show(info)
    chosen={t:r for t,r in info['sensors'].items() if r['publishers'] and not r.get('type_error')}
    # The Unitree bridge offers the exact original compressed replies. Keep
    # those once in the mapping bag instead of two decoded copies per frame.
    if chosen.get('/inframe/camera_jpeg',{}).get('messages',0):
        for duplicate in ('/inframe/camera_raw','/camera/image_rect_color'):
            chosen.pop(duplicate,None)
    if not chosen:raise ValueError('기록할 센서 발행자가 없습니다. inventory.json을 확인하세요.')
    if shutil.disk_usage(args.directory).free<512*1024**2:raise ValueError('녹화 공간 512 MiB 미만')
    if not any(r['kind'] in ('scan','cloud','vendor_lidar') and r['messages'] for r in chosen.values()):
        print('라이다 실수신 없음 · 기록은 가능하지만 이동 전 센서를 확인하세요.',flush=True)
    profiles={t:dict(reliability=r['reliability'],durability='transient_local' if r['latched'] else 'volatile',
                     history='keep_last',depth=30) for t,r in chosen.items()}
    profile=args.directory/'qos.yaml';write(profile,profiles)
    bag=args.directory/'bag'
    cmd=['ros2','bag','record','-s','sqlite3','--max-cache-size','0','--qos-profile-overrides-path',str(profile),'-o',str(bag),*chosen]
    print('수신을 확인할 토픽:',', '.join(chosen),flush=True)
    print('아래 rosbag 구독(실제 라이다/자세 토픽) 확인 후 조종기로 왕복하세요. 시작과 끝에 잠시 정지. 종료는 Ctrl+C.',flush=True)
    proc=subprocess.Popen(cmd,start_new_session=True)
    interrupted=False
    def finish(*_):
        nonlocal interrupted
        if not interrupted and proc.poll() is None:
            interrupted=True;os.killpg(proc.pid,signal.SIGINT)
    old_term=signal.signal(signal.SIGTERM,finish)
    try:
        try:proc.wait(timeout=args.seconds)
        except (KeyboardInterrupt,subprocess.TimeoutExpired):finish();proc.wait(timeout=45)
    finally:
        signal.signal(signal.SIGTERM,old_term)
        if proc.poll() is None:finish()
    if not (bag/'metadata.yaml').is_file():raise ValueError('완결된 rosbag 메타데이터가 없습니다. 원본 .db3는 보존하세요.')
    from bag_audit import audit
    result=audit(bag,args.base,args.odom,args.pose_topic)
    write(args.directory/'map-inputs.json',result)
    print(result['verdict'],*result['notes'],sep='\n')
    if proc.returncode not in (0,130,-signal.SIGINT):raise ValueError(f'rosbag 비정상 종료 {proc.returncode}')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__);subs=p.add_subparsers(dest='command',required=True)
    a=subs.add_parser('check');a.add_argument('--out',type=Path,required=True);a.add_argument('--window',type=float,default=5)
    a=subs.add_parser('snap');a.add_argument('topic');a.add_argument('output',type=Path)
    for cmd in ('record','audit'):
        a=subs.add_parser(cmd);a.add_argument('directory',type=Path)
        a.add_argument('--base',default='base_link');a.add_argument('--odom',default='odom')
        a.add_argument('--pose-topic',help='학교가 odom에서 본 base 자세로 확인한 PoseStamped 토픽')
        if cmd=='record':
            a.add_argument('--window',type=float,default=3);a.add_argument('--seconds',type=float,help='고정 녹화 시간. 기본 Ctrl+C')
    args=p.parse_args()
    if getattr(args,'window',1)<=0 or (getattr(args,'seconds',None) is not None and args.seconds<=0):p.error('시간은 양수여야 합니다.')
    if args.command=='check':
        if args.out.exists():raise FileExistsError(str(args.out))
        args.out.parent.mkdir(exist_ok=True,parents=True)
        info=inventory(args.window);write(args.out,info);show(info)
        return 0 if any(r['messages'] for r in info['sensors'].values()) else 2
    if args.command=='snap':snap(args.topic,args.output);return 0
    if args.command=='record':res=record(args)
    else:
        from bag_audit import audit
        res=audit(args.directory/'bag',args.base,args.odom,args.pose_topic);write(args.directory/'map-inputs.json',res)
        print(res['verdict'],*res['notes'],sep='\n')
    return 2 if res['verdict']=='INCOMPLETE' else 0

if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,ValueError,RuntimeError,ImportError,subprocess.SubprocessError,KeyboardInterrupt) as e:
        sys.exit(f'수집 도구 중단: {e}')
