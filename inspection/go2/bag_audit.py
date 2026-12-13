"""Inspect finalized Humble SQLite bags without playing them onto the robot network."""
from collections import defaultdict
from contextlib import ExitStack, closing
import math
from pathlib import Path
import sqlite3
import struct


def stamp(t):
    return t.sec + 1e-9*t.nanosec


def reachable(start, stop, edges):
    seen={start};todo=[start]
    while todo:
        item=todo.pop()
        for a,b in edges:
            if item in (a,b):
                nxt=b if a==item else a
                if nxt not in seen:seen.add(nxt);todo.append(nxt)
    return stop in seen


def valid_geometry(msg):
    if hasattr(msg,'ranges'):
        return sum(math.isfinite(v) and msg.range_min<=v<=msg.range_max and v>0 for v in msg.ranges)>=3 and abs(msg.angle_increment)>0
    fields={f.name:f for f in msg.fields}
    if not all(k in fields for k in ('x','y','z')) or msg.width*msg.height<3 or msg.point_step<1:return False
    if msg.row_step<msg.width*msg.point_step or len(msg.data)<msg.height*msg.row_step:return False
    unpack=[]
    for k in ('x','y','z'):
        f=fields[k];fmt={7:'f',8:'d'}.get(f.datatype)
        if not fmt or f.offset+struct.calcsize(fmt)>msg.point_step:return False
        unpack.append((struct.Struct(('>' if msg.is_bigendian else '<')+fmt),f.offset))
    data=memoryview(msg.data);n=msg.width*msg.height;valid=0
    for i in range(0,n,max(1,n//1024)):
        row,col=divmod(i,msg.width);base=row*msg.row_step+col*msg.point_step
        xyz=[fmt.unpack_from(data,base+off)[0] for fmt,off in unpack]
        if all(map(math.isfinite,xyz)) and any(abs(v)>1e-5 for v in xyz):
            valid+=1
            if valid>=3:return True
    return False


def motion_summary(rows):
    ordered=sorted(set(rows))
    first=ordered[0][1:]
    return dict(samples=len(ordered),duration_s=round(ordered[-1][0]-ordered[0][0],2),
                farthest_m=round(max(math.dist(first,p[1:]) for p in ordered),3),
                return_offset_m=round(math.dist(first,ordered[-1][1:]),3))


def audit(bag,base='base_link',odom='odom',pose_topic=None):
    import yaml
    from rclpy.serialization import deserialize_message
    from rosidl_runtime_py.utilities import get_message
    bag=Path(bag);meta=bag/'metadata.yaml'
    if not meta.exists():raise ValueError('metadata.yaml 누락 · 정상 종료한 bag 폴더를 확인하세요.')
    data=yaml.safe_load(meta.read_text())['rosbag2_bagfile_information']
    if data['storage_identifier']!='sqlite3':raise ValueError('현장 키트가 기록한 sqlite3 bag을 지정하세요.')
    paths=data.get('relative_file_paths',[])
    if not paths:raise ValueError('bag 데이터베이스 파일이 없습니다.')
    base,odom=base.strip('/'),odom.strip('/')
    counts=defaultdict(int); static=set();geos=defaultdict(list);motion=defaultdict(list);notes=[]
    with ExitStack() as stack:
        for rel in paths:
            fn=(bag/rel).resolve()
            if fn.parent!=bag.resolve() or not fn.is_file():raise ValueError('bag 조각 누락: '+rel)
            db=stack.enter_context(closing(sqlite3.connect(fn.as_uri()+'?mode=ro',uri=True)))
            for tid,name,typ,n in db.execute('SELECT t.id,t.name,t.type,count(m.id) FROM topics t LEFT JOIN messages m ON t.id=m.topic_id GROUP BY t.id'):
                counts[name]+=n
                laser=typ in ('sensor_msgs/msg/LaserScan','sensor_msgs/msg/PointCloud2')
                stamped=bool(pose_topic and name==pose_topic and typ=='geometry_msgs/msg/PoseStamped')
                if not n or not(laser or stamped or typ in ('nav_msgs/msg/Odometry','tf2_msgs/msg/TFMessage')):continue
                cls=get_message(typ)
                # Sample bulky geometry across the entire route. Decode all pose and TF records.
                if laser:
                    ids=[x[0] for x in db.execute('SELECT id FROM messages WHERE topic_id=? ORDER BY timestamp',(tid,))]
                    pick=sorted({ids[round(i*(n-1)/max(1,min(15,n)-1))] for i in range(min(15,n))})
                    query='SELECT data FROM messages WHERE id IN ('+','.join('?'*len(pick))+') ORDER BY timestamp'
                    rows=db.execute(query,pick)
                else:rows=db.execute('SELECT data FROM messages WHERE topic_id=? ORDER BY timestamp',(tid,))
                for (blob,) in rows:
                    m=deserialize_message(blob,cls)
                    if laser:
                        if valid_geometry(m) and stamp(m.header.stamp)>0:
                            geos[(name,typ,m.header.frame_id.strip('/'))].append(stamp(m.header.stamp))
                    elif stamped or typ=='nav_msgs/msg/Odometry':
                        child=base if stamped else m.child_frame_id.strip('/')
                        if (m.header.frame_id.strip('/'),child)==(odom,base):
                            pose=m.pose if stamped else m.pose.pose
                            p,q=pose.position,pose.orientation
                            norm=q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w
                            t=stamp(m.header.stamp)
                            if t>0 and abs(norm-1)<.05 and all(map(math.isfinite,(p.x,p.y))):
                                motion[name].append((t,p.x,p.y))
                    else:
                        for tf in m.transforms:
                            edge=(tf.header.frame_id.strip('/'),tf.child_frame_id.strip('/'))
                            v=tf.transform.translation;q=tf.transform.rotation
                            if not all(map(math.isfinite,(v.x,v.y,v.z,q.x,q.y,q.z,q.w))) or abs(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w-1)>.05:continue
                            if name.endswith('/tf_static'):static.add(edge)
                            elif edge==(odom,base) and stamp(tf.header.stamp)>0:
                                motion[name].append((stamp(tf.header.stamp),v.x,v.y))
    expected=data.get('message_count')
    closed=expected==sum(counts.values())
    if not closed:notes.append('메타데이터 메시지 수와 DB가 일치하지 않습니다.')
    geometry=[];candidates=[]
    for (topic,typ,frame),times in geos.items():
        linked=bool(frame and frame!=odom and frame!='map' and reachable(base,frame,static))
        geometry.append(dict(topic=topic,frame=frame,type=typ,sampled_valid=len(times),base_linked=linked))
        if not linked or len(set(times))<3:continue
        for key,poses in motion.items():
            lo,hi=min(times),max(times)
            subset=[p for p in poses if lo<=p[0]<=hi]
            if len(subset)<3:continue
            stats=motion_summary(subset)
            # Field collection sanity check, not a SLAM accuracy claim.
            if stats['duration_s']>=1 and stats['farthest_m']>=.5 and stats['return_offset_m']<=max(.35,.35*stats['farthest_m']):
                candidates.append((typ!='sensor_msgs/msg/LaserScan',topic,key,stats))
    if not geos:notes.append('유효한 거리값과 센서 시각이 있는 LaserScan/XYZ 점군이 없습니다.')
    elif not any(g['base_linked'] for g in geometry):notes.append('센서 좌표에서 base까지 정적 TF가 없습니다. 월드 좌표로 변환된 점군은 원시 라이다를 대체하지 않습니다.')
    if not motion:notes.append(f'{odom} → {base} 자세 없음. Odometry 또는 같은 동적 TF를 기록하세요. Unitree 전용 상태만 있으면 보정·변환이 필요합니다.')
    elif not candidates:notes.append('라이다·자세 시각 중첩, 출발점에서 0.5 m 이상 이탈 및 복귀 여부를 확인하세요.')
    result='INCOMPLETE';selection=None
    if candidates and closed:
        needs_projection,laser,key,stats=min(candidates,key=lambda row:(row[0],-row[3]['duration_s']))
        selection=dict(lidar=laser,pose=key,motion=stats)
        result='CLOUD_NEEDS_2D_PROJECTION' if needs_projection else 'SCAN_AND_POSE_RECORDED'
        if needs_projection:notes.append('3D 점군 확보. 2D SLAM에는 높이 범위·시간·TF를 확인한 LaserScan 변환이 필요합니다.')
        if key!='/tf' and not any(k.endswith('/tf') for k in motion):notes.append('자세는 별도 메시지입니다. SLAM 재생 시 odom→base TF 공급이 필요합니다.')
    return dict(verdict=result,base=base,odom=odom,confirmed_pose_topic=pose_topic,selected=selection,topics=dict(counts),
                static_edges=sorted(static),geometry=geometry,motion={k:motion_summary(v) for k,v in motion.items()},
                metadata_matches=closed,notes=notes)
