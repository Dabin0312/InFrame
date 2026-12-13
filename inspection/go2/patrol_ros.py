"""ROS 2 Humble Nav2 and rectified RGB interface; no low-level motor commands."""
import math,time,threading
import numpy as np
from patrol_map import wrap

def unpack_rgb(msg):
    channels={'rgb8':3,'bgr8':3,'rgba8':4,'bgra8':4}.get(msg.encoding)
    if channels is None or msg.step<msg.width*channels or len(msg.data)!=msg.step*msg.height:
        raise ValueError('expected packed RGB/BGR image; check image_rect_color')
    data=np.frombuffer(msg.data,np.uint8).reshape(msg.height,msg.step)
    pix=data[:,:msg.width*channels].reshape(msg.height,msg.width,channels)[:,:,:3]
    return np.ascontiguousarray(pix[:,:,::-1] if msg.encoding.startswith('rgb') else pix).copy()

def stamp_s(header):
    return header.stamp.sec+header.stamp.nanosec/1e9

def yaw_of(q):
    return math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))

def match_map(grid,msg):
    o=msg.info.origin; actual=np.asarray(msg.data,int).reshape(msg.info.height,msg.info.width)
    return (msg.header.frame_id=='map' and actual.shape==grid.safe.shape and abs(msg.info.resolution-grid.res)<1e-5 and
            np.linalg.norm(np.array([o.position.x,o.position.y])-grid.origin[:2])<1e-3 and
            abs(wrap(yaw_of(o.orientation)-grid.origin[2]))<1e-3 and
            np.array_equal(grid.free,actual==0) and np.array_equal(grid.wall,actual==100))

class NavCamera:
    def __init__(self,args,grid):
        import rclpy
        import rclpy.duration, rclpy.time
        from rclpy.action import ActionClient
        from rclpy.qos import QoSProfile,DurabilityPolicy,ReliabilityPolicy,qos_profile_sensor_data
        from tf2_ros import Buffer,TransformListener,TransformException
        from sensor_msgs.msg import CameraInfo,Image,LaserScan
        from nav_msgs.msg import OccupancyGrid,Odometry
        from nav2_msgs.action import NavigateToPose
        from action_msgs.msg import GoalStatus
        self.r=rclpy; rclpy.init();self.node=rclpy.create_node('inframe_corridor_inspection')
        self.start=time.monotonic();self.handle=None;self.pic=None;self.info=None;self.od=None;self.map=None;self.scan=None
        self.quiet_period=None
        self.dist=0.;self.last=None;self.trace=[];self.phase='startup';self.frame=args.base_frame
        self.buffer=Buffer();self.listener=TransformListener(self.buffer,self.node)
        self.tferror=TransformException;self.navtype=NavigateToPose;self.done=GoalStatus.STATUS_SUCCEEDED
        self.client=ActionClient(self.node,NavigateToPose,'navigate_to_pose')
        self.node.create_subscription(Image,args.rgb_topic,lambda m:setattr(self,'pic',m),qos_profile_sensor_data)
        self.node.create_subscription(CameraInfo,args.camera_info,lambda m:setattr(self,'info',m),qos_profile_sensor_data)
        self.node.create_subscription(LaserScan,args.scan_topic,lambda m:setattr(self,'scan',m),qos_profile_sensor_data)
        self.node.create_subscription(Odometry,args.odom_topic,self.odom,qos_profile_sensor_data)
        qos=QoSProfile(depth=1,durability=DurabilityPolicy.TRANSIENT_LOCAL,reliability=ReliabilityPolicy.RELIABLE)
        self.node.create_subscription(OccupancyGrid,'map',lambda m:setattr(self,'map',m),qos)
        from rclpy.executors import SingleThreadedExecutor
        self.executor=SingleThreadedExecutor();self.executor.add_node(self.node)
        self.thread=threading.Thread(target=self.executor.spin,daemon=True);self.thread.start()
        try:
            self.wait(lambda:all(v is not None for v in (self.map,self.info,self.pic,self.od,self.scan)),20)
            if not match_map(grid,self.map):raise RuntimeError('loaded /map differs from patrol map')
            # AMCL publishes map->odom ahead of wall time; allow a new buffer
            # to accumulate overlapping odom and map stamps before the first check.
            def localized():
                try:
                    self.pose()
                    return True
                except TransformException:
                    return False
            self.wait(localized, 12)
            self.watch();self.rgb()
            fx=self.info.p[0] or self.info.k[0]
            if fx<=0 or self.info.width!=self.pic.width or self.info.height!=self.pic.height or self.info.header.frame_id!=self.pic.header.frame_id:raise ValueError('camera calibration mismatch')
            cx=self.info.p[2] or self.info.k[2]
            self.ground_ray(cx,self.pic.height/2)
            self.hfov=math.degrees(2*math.atan(self.info.width/(2*fx)))
            if not self.client.wait_for_server(timeout_sec=8):raise RuntimeError('Nav2 unavailable')
        except BaseException:
            self.close();raise
    def odom(self,m):
        stamp=stamp_s(m.header);velocity=m.twist.twist
        if math.hypot(velocity.linear.x,velocity.linear.y)<=.055 and abs(velocity.angular.z)<=.15:
            previous=self.quiet_period
            began=previous[0] if previous and 0<stamp-previous[1]<=.85 else stamp
            self.quiet_period=(began,stamp)
        else:
            self.quiet_period=None
        self.od=m;pos=m.pose.pose.position;xy=np.array([pos.x,pos.y])
        if self.last is not None:self.dist+=float(np.linalg.norm(xy-self.last))
        self.last=xy
    def now(self):return self.node.get_clock().now().nanoseconds/1e9
    def clock(self):return time.monotonic()-self.start
    def wait(self,predicate,timeout,watch=None):
        until=time.monotonic()+timeout
        while self.r.ok() and time.monotonic()<until:
            time.sleep(.025)
            if watch:watch()
            if predicate():return
        raise TimeoutError('sensor or navigation deadline exceeded')
    def fresh(self,msg,limit=.85):
        if msg is None or not -.15<=self.now()-stamp_s(msg.header)<=limit:raise RuntimeError('stale sensor input')
    def pose(self):
        t=self.buffer.lookup_transform('map',self.frame,self.r.time.Time())
        self.fresh(t,1.25);v=t.transform.translation
        return np.array([v.x,v.y]),yaw_of(t.transform.rotation)
    def ground_ray(self,u,v):
        from scipy.spatial.transform import Rotation
        # Use the timestamp and frame of the RGB actually decoded, even if new messages arrive.
        header=self.capture_header
        t=self.buffer.lookup_transform('map',header.frame_id,self.r.time.Time.from_msg(header.stamp),timeout=self.r.duration.Duration(seconds=.45))
        q=t.transform.rotation;cam=t.transform.translation;info=self.info;p=info.p
        fx,fy,cx,cy=(p[0],p[5],p[2],p[6]) if p[0] and p[5] else (info.k[0],info.k[4],info.k[2],info.k[5])
        ray=Rotation.from_quat([q.x,q.y,q.z,q.w]).apply([(u-cx)/fx,(v-cy)/fy,1])
        if math.hypot(*ray[:2])<.2:raise ValueError('camera must face patrol wall')
        return np.array([cam.x,cam.y]),math.atan2(ray[1],ray[0])
    def watch(self):
        self.fresh(self.od);self.fresh(self.pic);self.fresh(self.scan)
        if not self.scan.ranges or not any(math.isfinite(v) or v==math.inf for v in self.scan.ranges):raise RuntimeError("invalid obstacle scan")
        xy,a=self.pose()
        if not self.trace or self.clock()-self.trace[-1]['t']>.25:self.trace.append(dict(t=self.clock(),x=xy[0],y=xy[1],yaw=a,phase=self.phase))
    def goto(self,p,a):
        self.phase='travel';self.watch();goal=self.navtype.Goal()
        q=goal.pose; q.header.frame_id='map';q.header.stamp=self.node.get_clock().now().to_msg()
        q.pose.position.x=float(p[0]);q.pose.position.y=float(p[1]);q.pose.orientation.z=math.sin(a/2);q.pose.orientation.w=math.cos(a/2)
        pending=self.client.send_goal_async(goal)
        self.wait(pending.done,5);self.handle=pending.result()
        if not self.handle.accepted:raise RuntimeError('Nav2 rejected inspection pose')
        result=self.handle.get_result_async()
        try:
            self.wait(result.done,120,self.watch)
            if result.result().status!=self.done:raise RuntimeError('Nav2 failed to reach pose')
            xy,heading=self.pose()
            if np.linalg.norm(xy-p)>.20 or abs(wrap(heading-a))>.17:raise RuntimeError('Nav2 arrival outside inspection tolerance')
            self.handle=None
        except BaseException:self.stop();raise
    def still(self):
        after=self.now()
        def confirmed():
            span=self.quiet_period
            return span is not None and span[1]-max(span[0],after)>=.7
        self.wait(confirmed,3,self.watch)
    def interval(self):
        t=time.monotonic();self.wait(lambda:time.monotonic()-t>=.25,2,self.watch)
    def rgb(self):
        previous=stamp_s(self.pic.header) if self.pic else 0
        self.wait(lambda:self.pic is not None and stamp_s(self.pic.header)>previous,2.5);self.fresh(self.pic)
        msg=self.pic;self.capture_header=msg.header
        return unpack_rgb(msg)
    def mark(self,name):self.phase=name
    def summary(self):return dict(odometry_distance_m=self.dist,trajectory=self.trace)
    def stop(self):
        if self.handle is not None and self.handle.accepted:
            future=self.handle.cancel_goal_async();self.wait(future.done,3)
            if not future.result().goals_canceling:raise RuntimeError('goal cancellation not acknowledged; inspect base controller')
        self.handle=None
    def close(self):
        try:self.stop()
        finally:
            self.executor.shutdown(timeout_sec=3);self.thread.join(timeout=3);self.node.destroy_node();self.r.shutdown()
