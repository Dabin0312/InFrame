"""Bridge Nav2 Twist to high-level Go2 Sport Move / StopMove only."""
import argparse
import json
import math
import signal
import sys
import time

import numpy as np
import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from sensor_msgs.msg import LaserScan, Image
from unitree_api.msg import Request, Response
from unitree_inputs import LATEST, ns, request


class Drive(Node):
    def __init__(self, test):
        super().__init__('inframe_unitree_drive')
        self.pub=self.create_publisher(Request,'/api/sport/request',2)
        self.create_subscription(Response,'/api/sport/response',self.response,LATEST)
        self.inputs={}
        self.create_subscription(Odometry,'/odom',lambda m:self.inputs.update(odom=m),LATEST)
        self.create_subscription(LaserScan,'/scan',lambda m:self.inputs.update(scan=m),LATEST)
        self.create_subscription(Image,'/camera/image_rect_color',lambda m:self.inputs.update(rgb=m),LATEST)
        self.command=None
        if not test:
            self.create_subscription(Twist,'/cmd_vel',self.twist,LATEST)
        self.moving=False
        self.blocked=None
        self.stops={}
        self.last_stop=0.
        self.last_move=0.
        self.acks=0
        self.request_count=0

    def response(self,msg):
        ident=msg.header.identity
        if ident.api_id==1003 and ident.id in self.stops:
            if msg.header.status.code:
                self.blocked=f'StopMove rejected ({msg.header.status.code})'
            else:
                self.stops.clear()
                self.acks+=1

    def twist(self,m):
        v=[m.linear.x,m.linear.y,m.linear.z,m.angular.x,m.angular.y,m.angular.z]
        if not np.isfinite(v).all() or any(abs(v[i])>.001 for i in (1,2,3,4)):
            self.command=None
            return
        self.command=(time.monotonic(),min(.25,max(-.15,float(v[0]))),min(.60,max(-.60,float(v[5]))))

    def health(self):
        if self.pub.get_subscription_count()==0:return 'no sport request subscriber'
        if self.count_publishers('/api/sport/response')==0:return 'no sport response publisher'
        now=self.get_clock().now().nanoseconds
        for key in ('odom','rgb','scan'):
            msg=self.inputs.get(key)
            if msg is None or not -.10 <= (now-ns(msg.header.stamp))/1e9 <= .8:
                return f'missing/stale {key}'
        scan=self.inputs['scan']
        if sum(math.isfinite(v) and scan.range_min<=v<=scan.range_max for v in scan.ranges)<3:return 'invalid scan'
        return None

    def stop(self):
        req=request(1003,'{}')
        self.stops[req.header.identity.id]=time.monotonic()
        self.last_stop=time.monotonic()
        self.pub.publish(req)
        self.moving=False
        self.command=None

    def tick(self):
        now=time.monotonic()
        if self.stops:
            if now-min(self.stops.values())>1.8:
                self.blocked=self.blocked or 'StopMove acknowledgement timeout'
            if now-self.last_stop>.35 and len(self.stops)<6:self.stop()
            return
        issue=self.health()
        if issue and self.moving:self.blocked=issue
        expired=not self.command or now-self.command[0]>.30
        if issue or self.blocked or expired or self.command[1:]==(0.,0.):
            if self.moving:self.stop()
            return
        # Input streams can run at hundreds of Hz. Limit Sport packet rate
        # independently while still handling stale/zero commands on every tick.
        if now-self.last_move<.05:return
        self.last_move=now
        _,x,yaw=self.command
        self.pub.publish(request(1008,json.dumps(dict(x=x,y=0.,z=yaw)),no_reply=True))
        self.moving=True
        self.request_count+=1

    def wait(self,fn,timeout,description):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            rclpy.spin_once(self,timeout_sec=.03)
            if fn():return
        raise RuntimeError(description)

    def check_clear(self):
        scan=self.inputs['scan']
        vs=np.asarray(scan.ranges)
        angles=scan.angle_min+np.arange(len(vs))*scan.angle_increment
        front=vs[(abs(angles)<.40)&np.isfinite(vs)&(vs>=scan.range_min)]
        if len(front)<3 or min(front)<.85:raise RuntimeError('forward test needs visible clear space in front')

    def exercise(self):
        self.wait(lambda:self.health() is None,12,'Go2 RGB, scan, odometry or Sport service unavailable')
        if self.count_publishers('/cmd_vel') or self.count_publishers('/api/sport/request')>1:
            raise RuntimeError('run the forward test before starting Nav2 or another sport command publisher')
        self.check_clear()
        # Verify the actual StopMove reply before the first Move.
        self.stop()
        self.wait(lambda:not self.stops,.95,'Go2 did not acknowledge initial StopMove')
        start=self.inputs['odom'].pose.pose
        vel=self.inputs['odom'].twist.twist
        if math.hypot(vel.linear.x,vel.linear.y)>.03 or abs(vel.angular.z)>.08:
            raise RuntimeError('start the test with the Go2 stationary')
        q=start.orientation
        yaw=math.atan2(2*(q.w*q.z+q.x*q.y),1-2*(q.y*q.y+q.z*q.z))
        until=time.monotonic()+1.
        while time.monotonic()<until:
            if problem:=self.health():raise RuntimeError(problem)
            self.check_clear()
            self.command=(time.monotonic(),.08,0.)
            self.tick()
            rclpy.spin_once(self,timeout_sec=.03)
            time.sleep(.025)
        self.stop()
        self.wait(lambda:not self.stops,1.2,'missing final StopMove reply')
        quiet_from=None
        def quiet():
            nonlocal quiet_from
            if problem:=self.health():raise RuntimeError(problem)
            od=self.inputs['odom'];t=ns(od.header.stamp)/1e9;v=od.twist.twist
            if math.hypot(v.linear.x,v.linear.y)>.035 or abs(v.angular.z)>.10:quiet_from=None
            elif quiet_from is None:quiet_from=t
            return quiet_from is not None and t-quiet_from>=.45
        self.wait(quiet,3,'odometry did not confirm standstill')
        p=self.inputs['odom'].pose.pose.position
        dx,dy=p.x-start.position.x,p.y-start.position.y
        forward=dx*math.cos(yaw)+dy*math.sin(yaw)
        lateral=-dx*math.sin(yaw)+dy*math.cos(yaw)
        if not .02<=forward<=.18 or abs(lateral)>.07:raise RuntimeError(f'unexpected measured motion: forward {forward:.3f}, lateral {lateral:.3f} m')
        print(json.dumps(dict(command_mps=.08,duration_s=1.0,forward_m=round(forward,3),lateral_m=round(lateral,3),stop_replies=self.acks,odom_still=True)),flush=True)

    def run(self):
        self.get_logger().info('Listening on /cmd_vel. Ctrl+C ends drive mode.')
        while True:
            rclpy.spin_once(self,timeout_sec=.04)
            self.tick()
            if self.blocked:raise RuntimeError(self.blocked)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=['test','drive']);a=p.parse_args()
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    def interrupt(*_):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,interrupt)
    node=Drive(a.mode=='test')
    try:
        if a.mode=='test':node.exercise()
        else:node.run()
    except KeyboardInterrupt:pass
    finally:
        try:
            if node.moving or node.stops:
                node.stop()
                node.wait(lambda:not node.stops,1.,'StopMove not acknowledged: use the physical controller')
        finally:node.destroy_node();rclpy.try_shutdown()


if __name__=='__main__':main()
