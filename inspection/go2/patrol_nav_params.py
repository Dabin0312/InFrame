"""Derive a Humble Nav2 profile from the installed release's parameters."""
import argparse,os,yaml
from pathlib import Path

def configure(cfg,base,scan,odom,odom_frame="odom"):
    params=lambda name:cfg[name]['ros__parameters']
    params('amcl').update(base_frame_id=base,scan_topic=scan,odom_frame_id=odom_frame)
    params('bt_navigator').update(robot_base_frame=base,odom_topic=odom)
    c=params('controller_server');c['odom_topic']=odom
    c['general_goal_checker'].update(xy_goal_tolerance=.10,yaw_goal_tolerance=.08)
    # RotateToGoal must keep translating until the tighter inspection goal is reached.
    c['FollowPath'].update(max_vel_x=.25,max_speed_xy=.25,max_vel_theta=.6,min_speed_theta=0.0,
                           xy_goal_tolerance=c['general_goal_checker']['xy_goal_tolerance'],
                           trans_stopped_velocity=.05)
    params('behavior_server').update(global_frame=odom_frame,robot_base_frame=base,max_rotational_vel=.6,min_rotational_vel=.15)
    params('velocity_smoother').update(max_velocity=[.25,0.,.60],min_velocity=[-.15,0.,-.60],velocity_timeout=.35,odom_topic=odom)
    for name in ('local_costmap','global_costmap'):
        v=cfg[name][name]['ros__parameters'];v.update(robot_base_frame=base,robot_radius=.36)
        if name=='local_costmap':v['global_frame']=odom_frame
        for layer in v.values():
            if isinstance(layer,dict) and isinstance(layer.get('scan'),dict):layer['scan']['topic']=scan
    return cfg
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('template',type=Path);p.add_argument('dest',type=Path);a=p.parse_args()
    a.dest.write_text(yaml.safe_dump(configure(yaml.safe_load(a.template.read_text()),os.getenv('BASE_FRAME','base_link'),os.getenv('SCAN_TOPIC','/scan'),os.getenv('ODOM_TOPIC','/odom'),os.getenv('ODOM_FRAME','odom')),sort_keys=False))
