"""Time-aligned planar measurements from the kit's ROS 2 SQLite recording."""
import math, sqlite3
from contextlib import closing
from pathlib import Path

import numpy as np
import yaml
from scipy.spatial.transform import Rotation
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
from sensor_msgs.msg import LaserScan

def ns(stamp):
    return stamp.sec*10**9+stamp.nanosec

def transform(translation,quat):
    values=np.array([quat.x,quat.y,quat.z,quat.w])
    if abs(np.linalg.norm(values)-1)>.025:raise ValueError('invalid transform quaternion')
    m=np.eye(4);m[:3,:3]=Rotation.from_quat(values).as_matrix()
    m[:3,3]=[translation.x,translation.y,translation.z]
    if not np.isfinite(m).all():raise ValueError('invalid transform')
    return m

class RecordedInputs:
    def __init__(self,bag,base,odom,geometry,pose,band):
        self.base,self.odom,self.geometry,self.pose_topic=base,odom,geometry,pose
        self.band=band;self.skipped=0;self.total=0;self.sensor_frame=None
        bag=Path(bag).resolve()
        meta=yaml.safe_load((bag/'metadata.yaml').read_text())['rosbag2_bagfile_information']
        self.parts=[(bag/n).resolve() for n in meta['relative_file_paths']]
        if any(p.parent!=bag or not p.is_file() for p in self.parts):raise ValueError('missing bag part')
        # ROS permits namespaced TF topics in a recording.
        with closing(sqlite3.connect(self.parts[0].as_uri()+'?mode=ro',uri=True)) as db:
            static_topics={name for (name,) in db.execute('SELECT name FROM topics') if name.endswith('/tf_static')}
        self.edges={};poses={}
        for topic,m in self.rows(static_topics | {pose}):
            if hasattr(m,'transforms'):
                for t in m.transforms:
                    a,b=t.header.frame_id.strip('/'),t.child_frame_id.strip('/')
                    if topic in static_topics:
                        v=transform(t.transform.translation,t.transform.rotation)
                        if (a,b) in self.edges and not np.allclose(self.edges[a,b],v,atol=1e-4):raise ValueError('inconsistent static transforms')
                        self.edges[a,b]=v;self.edges[b,a]=np.linalg.inv(v)
                    elif (a,b)==(odom,base):
                        poses[ns(t.header.stamp)]=self.planar(t.transform.translation,t.transform.rotation)
            elif topic==pose and m.header.frame_id.strip('/')==odom:
                if hasattr(m,'child_frame_id') and m.child_frame_id.strip('/')!=base:continue
                v=m.pose.pose if hasattr(m.pose,'pose') else m.pose
                poses[ns(m.header.stamp)]=self.planar(v.position,v.orientation)
        self.times=np.array(sorted(poses),dtype=np.int64);self.poses=np.array([poses[t] for t in self.times])
        if len(self.times)<3:raise ValueError('odom → base poses missing')
        self.poses[:,2]=np.unwrap(self.poses[:,2])
    @staticmethod
    def planar(t,q):
        m=transform(t,q);return [t.x,t.y,math.atan2(m[1,0],m[0,0])]
    def rows(self,names):
        for filename in self.parts:
            with closing(sqlite3.connect(filename.as_uri()+'?mode=ro',uri=True)) as db:
                for name,typ,blob in db.execute('SELECT t.name,t.type,m.data FROM messages m JOIN topics t ON m.topic_id=t.id WHERE t.name IN ('+','.join('?'*len(names))+') ORDER BY m.timestamp,m.id',tuple(names)):
                    yield name,deserialize_message(blob,get_message(typ))
    def extrinsic(self,frame):
        todo=[(self.base,np.eye(4))];seen={self.base}
        while todo:
            node,v=todo.pop()
            if node==frame:return v
            for (src,dst),edge in self.edges.items():
                if src==node and dst not in seen:seen.add(dst);todo.append((dst,v@edge))
        raise ValueError(f'missing static TF from {self.base} to {frame}')
    def at(self,t):
        j=int(np.searchsorted(self.times,t))
        if j<len(self.times) and self.times[j]==t:return self.poses[j]
        if j==0 or j==len(self.times) or self.times[j]-self.times[j-1]>500_000_000:return None
        w=(t-self.times[j-1])/(self.times[j]-self.times[j-1])
        return (1-w)*self.poses[j-1]+w*self.poses[j]
    def measurements(self):
        previous=-1
        for _,msg in self.rows({self.geometry}):
            self.total+=1
            t=ns(msg.header.stamp);pose=self.at(t)
            if pose is None or t<=previous:self.skipped+=1;continue
            frame=msg.header.frame_id.strip('/')
            if self.sensor_frame and self.sensor_frame!=frame:raise ValueError('sensor frame changed mid-bag')
            if not self.sensor_frame:
                self.sensor_frame=frame;self.mount=self.extrinsic(frame)
            if hasattr(msg,'ranges'):
                scan=msg;mount=self.mount
                if abs(mount[2,2])<.985:raise ValueError('LaserScan tilted outside planar mapping range; use a level scan')
            else:
                scan=self.project_cloud(msg);mount=np.eye(4);mount[:3,3]=self.mount[:3,3]
            rng=np.asarray(scan.ranges)
            if not (len(rng)>=3 and scan.angle_increment>0 and np.count_nonzero(np.isfinite(rng)&(rng>=scan.range_min)&(rng<=scan.range_max))>=3):
                self.skipped+=1;continue
            scan.header.frame_id='inframe_laser';previous=t
            yield t,pose,scan,mount
    def project_cloud(self,msg):
        return project_cloud(msg,self.mount,self.band)


def project_cloud(msg,mount,band):
    if band is None:raise ValueError('point cloud requires measured --height MIN MAX in base coordinates')
    fields={f.name:f for f in msg.fields}
    endian='>' if msg.is_bigendian else '<';cols=[]
    for name in 'xyz':
        f=fields.get(name)
        if f is None or f.datatype not in (7,8):raise ValueError('XYZ float fields required')
        dtype=np.dtype(endian+('f4' if f.datatype==7 else 'f8'))
        if f.offset+dtype.itemsize>msg.point_step or msg.row_step<msg.width*msg.point_step:raise ValueError('invalid cloud layout')
        cols.append(np.ndarray((msg.height,msg.width),dtype,buffer=msg.data,offset=f.offset,strides=(msg.row_step,msg.point_step)).ravel())
    pts=np.column_stack(cols);pts=pts[np.isfinite(pts).all(axis=1)]@mount[:3,:3].T
    z=pts[:,2]+mount[2,3];pts=pts[(z>=band[0])&(z<=band[1])]
    angles=np.arctan2(pts[:,1],pts[:,0]);dist=np.linalg.norm(pts[:,:2],axis=1)
    n=720;delta=2*math.pi/n;idx=np.rint((angles+math.pi)/delta).astype(int)%n
    # Unobserved azimuths are unknown. Do not turn missing cloud returns into clearing rays.
    ranges=np.full(n,np.nan,dtype=np.float32);hits=(dist>=.15)&(dist<=25.)
    np.fmin.at(ranges,idx[hits],dist[hits])
    s=LaserScan();s.header=msg.header;s.angle_min=-math.pi;s.angle_increment=delta;s.angle_max=-math.pi+(n-1)*delta
    s.range_min=.15;s.range_max=25.;s.ranges=ranges.tolist();return s
