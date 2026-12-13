"""Inspect normalized hardware streams without publishing a motion request."""
import argparse
import json
import math
from pathlib import Path
import time
import cv2
import numpy as np
import rclpy
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image, CameraInfo, LaserScan, CompressedImage
from nav_msgs.msg import Odometry
from tf2_ros import Buffer, TransformListener
from patrol_ros import unpack_rgb


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('folder',type=Path);a=p.parse_args()
    a.folder.mkdir(parents=True,exist_ok=False)
    rclpy.init();n=rclpy.create_node('inframe_unitree_check')
    rows={};last={};images={};samples={};times={}
    def accept(key,m):
        t=m.header.stamp.sec+m.header.stamp.nanosec/1e9
        if t<=times.get(key,0):return
        times[key]=t;last[key]=m
        rows[key]=rows.get(key,0)+1
        if key=='rgb':
            images[key]=unpack_rgb(m)
        elif key=='raw':
            im=cv2.imdecode(np.frombuffer(m.data,dtype=np.uint8),cv2.IMREAD_COLOR)
            if im is not None:images[key]=im
    topics=[('rgb',Image,'/camera/image_rect_color'),('raw',CompressedImage,'/inframe/camera_jpeg'),('info',CameraInfo,'/camera/camera_info'),('odom',Odometry,'/odom'),('scan',LaserScan,'/scan')]
    # Callback signature has one argument so rclpy does not interpret key as MessageInfo.
    def callback(key):
        def inner(m):accept(key,m)
        return inner
    buf=Buffer();listener=TransformListener(buf,n)
    for k,typ,t in topics:n.create_subscription(typ,t,callback(k),qos_profile_sensor_data)
    try:
        start=time.monotonic()
        while time.monotonic()-start<7:rclpy.spin_once(n,timeout_sec=.08)
        now=n.get_clock().now().nanoseconds/1e9
        for key,typ,topic in topics:
            samples[key]={'topic':topic,'frames':rows.get(key,0),'fresh':key in times and -.1<=now-times[key]<.8}
        tf_ok=all(buf.can_transform(parent,child,rclpy.time.Time()) for parent,child in [('odom','base_link'),('base_link','inframe_scan'),('base_link','inframe_camera_optical')])
        scan=last.get('scan');num=0
        if scan is not None:
            vals=np.asarray(scan.ranges);angles=scan.angle_min+np.arange(len(vals))*scan.angle_increment
            mask=np.isfinite(vals)&(vals>=scan.range_min)&(vals<=scan.range_max);num=int(mask.sum())
            xy=np.stack([np.sin(angles)*-1,np.cos(angles)*-1],axis=1)[mask]*vals[mask,None]*40+256
            img=np.full((512,512,3),255,np.uint8)
            for x,y in xy.astype(int):cv2.circle(img,(int(x),int(y)),2,(0,100,70),-1)
            cv2.arrowedLine(img,(256,256),(256,230),(0,0,180),2)
            cv2.imwrite(str(a.folder/'scan-top.png'),img)
        for k,im in images.items():cv2.imwrite(str(a.folder/(k+'.jpg')),im)
        result=dict(received=samples,tf=tf_ok,finite_scan_bins=num,
                    ready=all(samples[k]['fresh'] and samples[k]['frames']>=3 for k in ('rgb','raw','info','odom','scan')) and len(images)==2 and tf_ok and num>=3)
        (a.folder/'check.json').write_text(json.dumps(result,indent=2))
        print(json.dumps(result),flush=True)
        return 0 if result['ready'] else 2
    finally:n.destroy_node();rclpy.try_shutdown()


if __name__=='__main__':raise SystemExit(main())
