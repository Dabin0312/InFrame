"""Convert Go2 EDU sport state, raw L1 cloud and videohub replies to patrol topics."""
import argparse
import math
import signal
import time
from pathlib import Path

import cv2
import numpy as np
import rclpy
import yaml
from builtin_interfaces.msg import Time
from geometry_msgs.msg import TransformStamped, PoseStamped
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions
from rclpy.qos import QoSProfile, ReliabilityPolicy
from scipy.spatial.transform import Rotation
from sensor_msgs.msg import CameraInfo, CompressedImage, Image, LaserScan, PointCloud2
from tf2_ros import TransformBroadcaster, StaticTransformBroadcaster
from unitree_api.msg import Request, Response
from unitree_go.msg import SportModeState

from mapping_input import ns, project_cloud

ROOT = Path(__file__).resolve().parent
LATEST = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)


def request(api, parameter='', no_reply=False):
    msg = Request()
    msg.header.identity.id = time.monotonic_ns()
    msg.header.identity.api_id = api
    msg.header.policy.noreply = no_reply
    msg.parameter = parameter
    return msg


def stamped(nanoseconds):
    sec, nanosec = divmod(int(nanoseconds), 10**9)
    return Time(sec=sec, nanosec=nanosec)


class SourceClock:
    """Preserve sensor time deltas for a device clock with a different epoch."""
    def __init__(self):
        self.offset = None
        self.previous = 0

    def convert(self, raw, now):
        if raw <= self.previous:
            raise ValueError('missing, repeated or backwards source timestamp')
        if self.offset is None:
            self.offset = 0 if abs(raw-now) < 2_000_000_000 else now-raw
        corrected = raw + self.offset
        if not -100_000_000 <= now-corrected <= 650_000_000:
            raise ValueError('source timestamp stale or clock offset changed')
        self.previous = raw
        return stamped(corrected)


def transform(parent, child, xyz, rotation, stamp):
    msg = TransformStamped()
    msg.header.frame_id, msg.child_frame_id, msg.header.stamp = parent, child, stamp
    t, q = msg.transform.translation, msg.transform.rotation
    t.x, t.y, t.z = map(float, xyz)
    q.x, q.y, q.z, q.w = map(float, rotation.as_quat())
    return msg


class Rectifier:
    def __init__(self, path):
        c = yaml.safe_load(Path(path).read_text())
        self.size = (int(c['image_width']), int(c['image_height']))
        k = np.array(c['camera_matrix']['data'], dtype=float).reshape(3, 3)
        p = np.array(c['projection_matrix']['data'], dtype=float).reshape(3, 4)
        r = np.array(c['rectification_matrix']['data'], dtype=float).reshape(3, 3)
        d = np.asarray(c['distortion_coefficients']['data'], dtype=float)
        if (not all(np.isfinite(a).all() for a in (k,p,r,d)) or not np.allclose(k[2],[0,0,1])
                or not np.allclose(p[2],[0,0,1,0]) or min(k[0,0], k[1,1], p[0,0], p[1,1])<=0
                or not np.allclose(r,np.eye(3)) or not np.allclose(p[:,3],0)):
            raise ValueError('invalid monocular intrinsics; supply calibration for the live camera')
        if c['distortion_model'] == 'equidistant':
            make = cv2.fisheye.initUndistortRectifyMap
        elif c['distortion_model'] in ('plumb_bob', 'rational_polynomial'):
            make = cv2.initUndistortRectifyMap
        else:
            raise ValueError('unsupported distortion model')
        self.maps = make(k, d, r, p[:,:3], self.size, cv2.CV_32FC1)
        self.p = p

    def publish(self, im, header, image_pub, info_pub):
        if im.shape[1::-1] != self.size:
            raise ValueError(f'RGB {im.shape[1::-1]}, calibration {self.size}; set --camera-yaml')
        im = cv2.remap(im, *self.maps, cv2.INTER_LINEAR)
        image = Image()
        image.header, image.width, image.height = header, *self.size
        image.encoding, image.step, image.data = 'bgr8', im.shape[1]*3, im.tobytes()
        info = CameraInfo()
        info.header, info.width, info.height = header, *self.size
        info.distortion_model, info.d = 'plumb_bob', [0.]*5
        info.k, info.p, info.r = self.p[:,:3].flatten().tolist(), self.p.flatten().tolist(), np.eye(3).flatten().tolist()
        info_pub.publish(info)
        image_pub.publish(image)


class Inputs(Node):
    def __init__(self, a):
        super().__init__('inframe_unitree_inputs')
        self.a = a
        self.rectifier = Rectifier(a.camera_yaml) if a.camera_yaml else None
        self.pose_clock, self.cloud_clock = SourceClock(), SourceClock()
        self.warned = {}
        self.last_pose = None
        self.pending = None
        self.scan_pub = self.create_publisher(LaserScan, '/scan', 5)
        self.odom_pub = self.create_publisher(Odometry, '/odom', 10)
        self.jpeg = self.create_publisher(CompressedImage,'/inframe/camera_jpeg',LATEST)
        self.raw = self.create_publisher(Image, '/inframe/camera_raw', LATEST)
        self.image = self.create_publisher(Image, '/camera/image_rect_color', LATEST)
        self.info = self.create_publisher(CameraInfo, '/camera/camera_info', LATEST)
        self.video = self.create_publisher(Request, '/api/videohub/request', 2)
        self.create_subscription(Response, '/api/videohub/response', self.picture, LATEST)
        self.create_subscription(PointCloud2, a.cloud, self.cloud, LATEST)
        if a.pose_topic:
            self.create_subscription(PoseStamped, a.pose_topic, self.lidar_pose, LATEST)
        else:
            self.create_subscription(SportModeState, a.state, self.pose, LATEST)
        self.tf, self.fixed = TransformBroadcaster(self), StaticTransformBroadcaster(self)
        self.mount = np.eye(4)
        self.mount[:3,:3] = Rotation.from_euler('xyz', a.lidar_mount[3:]).as_matrix()
        self.mount[:3,3] = a.lidar_mount[:3]
        self.fixed.sendTransform([
            transform('base_link','inframe_scan', self.mount[:3,3], Rotation.identity(), self.get_clock().now().to_msg()),
            transform('base_link','inframe_camera_optical', a.camera_mount[:3], Rotation.from_euler('xyz', a.camera_mount[3:]), self.get_clock().now().to_msg())])
        self.create_timer(.14, self.ask)

    def warn(self, reason):
        if time.monotonic()-self.warned.get(reason, -math.inf)>4:
            self.get_logger().warning(reason)
            self.warned[reason] = time.monotonic()

    def ask(self):
        if self.pending and time.monotonic()-self.pending[1]<.60:
            return
        if self.pending:
            self.warn('videohub 1001 timed out')
        req = request(1001)
        self.pending = (req.header.identity.id, time.monotonic(), self.get_clock().now().to_msg())
        self.video.publish(req)

    def picture(self, msg):
        ident = msg.header.identity
        if not self.pending or (ident.api_id, ident.id) != (1001, self.pending[0]):
            return
        _, sent, stamp = self.pending
        self.pending = None
        if msg.header.status.code or time.monotonic()-sent>.60 or not msg.binary:
            self.warn(f'camera reply unusable, service code {msg.header.status.code}')
            return
        payload = memoryview(msg.binary).cast('B').tobytes()
        if payload.startswith(bytes.fromhex('ffd8')):
            encoding = 'jpeg'
        elif payload.startswith(bytes.fromhex('89504e470d0a1a0a')):
            encoding = 'png'
        else:
            self.warn('videohub reply is not JPEG or PNG')
            return
        im = cv2.imdecode(np.frombuffer(payload, dtype=np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            self.warn('camera reply did not contain a decodable image')
            return
        raw = Image()
        raw.header.frame_id, raw.header.stamp = 'inframe_camera_optical', stamp
        raw.height, raw.width = im.shape[:2]
        if self.raw.get_subscription_count():
            raw.encoding, raw.step, raw.data = 'bgr8', im.shape[1]*3, im.tobytes()
            self.raw.publish(raw)
        jpeg = CompressedImage()
        jpeg.header, jpeg.format, jpeg.data = raw.header, encoding, payload
        self.jpeg.publish(jpeg)
        try:
            size = im.shape[1::-1]
            if not self.a.camera_yaml and (self.rectifier is None or self.rectifier.size != size):
                profiles = {(1280,720):'front_camera_720.yaml',(1920,1080):'front_camera_1080_pinhole.yaml'}
                if size not in profiles:
                    raise ValueError(f'raw RGB {size}; no matching profile, supply --camera-yaml')
                self.rectifier = Rectifier(ROOT/'vendor/go2-front-calibration'/profiles[size])
                self.get_logger().info(f'Using reference {profiles[size]}; verify against this camera')
            self.rectifier.publish(im, raw.header, self.image, self.info)
        except ValueError as e:
            self.warn(str(e))

    def pose(self, msg):
        if msg.error_code:
            self.warn('Go2 reported a nonzero sport error')
            return
        self.base_pose(msg.position, np.array(msg.imu_state.quaternion)[[1,2,3,0]], ns(msg.stamp))

    def lidar_pose(self, msg):
        if msg.header.frame_id.strip('/') != self.a.pose_parent:
            self.warn('unexpected lidar pose parent frame')
            return
        p,q = msg.pose.position,msg.pose.orientation
        self.base_pose([p.x,p.y,p.z], [q.x,q.y,q.z,q.w], ns(msg.header.stamp))

    def base_pose(self, xyz, q, device_stamp):
        xy = np.array(xyz, dtype=float)
        try:
            if not np.isfinite(xy).all() or not .97 <= np.linalg.norm(q) <= 1.03:
                raise ValueError('invalid sport state or IMU quaternion')
            stamp = self.pose_clock.convert(device_stamp, self.get_clock().now().nanoseconds)
        except ValueError as e:
            self.warn(str(e))
            return
        rot = Rotation.from_quat(q)
        t = ns(stamp) / 1e9
        prev, self.last_pose = self.last_pose, (t,xy,rot)
        # Derive body-frame velocities from observed pose regardless of firmware velocity convention.
        if prev is None or not .0001 < t-prev[0] <= .75:
            return
        dt = t-prev[0]
        v = rot.inv().apply((xy-prev[1])/dt)
        w = (prev[2].inv()*rot).as_rotvec()/dt
        if np.linalg.norm(v)>4 or np.linalg.norm(w)>8:
            self.warn('sport odometry discontinuity')
            return
        tf = transform('odom','base_link',xy,rot,stamp)
        od = Odometry()
        od.header, od.child_frame_id = tf.header, 'base_link'
        p = od.pose.pose.position
        p.x,p.y,p.z = map(float, xy)
        od.pose.pose.orientation = tf.transform.rotation
        twist = od.twist.twist
        twist.linear.x,twist.linear.y,twist.linear.z = map(float,v)
        twist.angular.x,twist.angular.y,twist.angular.z = map(float,w)
        self.odom_pub.publish(od)
        self.tf.sendTransform(tf)

    def cloud(self, msg):
        if msg.header.frame_id.strip('/') != self.a.lidar_frame:
            self.warn(f'expected raw {self.a.lidar_frame}, received {msg.header.frame_id}')
            return
        try:
            stamp = self.cloud_clock.convert(ns(msg.header.stamp),self.get_clock().now().nanoseconds)
            scan = project_cloud(msg, self.mount, self.a.height)
            if np.isfinite(scan.ranges).sum()<3:
                raise ValueError('no usable obstacle slice; check lidar mount, height and cloud')
        except (ValueError,TypeError,BufferError,OverflowError) as e:
            self.warn(str(e))
            return
        scan.header.frame_id, scan.header.stamp = 'inframe_scan',stamp
        self.scan_pub.publish(scan)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--state',default='/sportmodestate')
    p.add_argument('--pose-topic',help='alternative verified base pose in a fixed local frame')
    p.add_argument('--pose-parent',default='odom')
    p.add_argument('--cloud',default='/utlidar/cloud')
    p.add_argument('--lidar-frame',default='utlidar_lidar')
    p.add_argument('--height',nargs=2,type=float,default=(-.15,.45),metavar=('MIN','MAX'))
    p.add_argument('--lidar-mount',nargs=6,type=float,default=(.28945,0,-.046825,0,2.8782,0))
    p.add_argument('--camera-mount',nargs=6,type=float,default=(.32715,-.00003,.04297,-math.pi/2,0,-math.pi/2))
    p.add_argument('--camera-yaml',help='measured calibration for the installed lens and stream')
    a=p.parse_args()
    if a.lidar_frame.strip('/') in ('map','odom','world','utlidar_odom') or not np.isfinite([*a.height,*a.camera_mount,*a.lidar_mount]).all() or a.height[0]>=a.height[1]:
        p.error('raw body-mounted cloud and finite extrinsics/height slice required')
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    def interrupt(*_):raise KeyboardInterrupt()
    signal.signal(signal.SIGTERM,interrupt)
    node=Inputs(a)
    try:rclpy.spin(node)
    except KeyboardInterrupt:pass
    finally:node.destroy_node();rclpy.try_shutdown()


if __name__=='__main__':main()
