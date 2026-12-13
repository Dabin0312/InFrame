"""Unattended mapped corridor inspection. The backend supplies localization, RGB and navigation."""
import argparse, json, math, os, time
from pathlib import Path
import cv2
import numpy as np
from patrol_map import PatrolMap, unit, wrap
from asset_registry import FINISH_MODES, registry_finish
from rounds_board import write_board
from photo import write_json

class TimedReader:
    def __init__(self,reader):
        self.reader=reader;self.seconds=0.;self.count=0
    def inspect(self,image):
        start=time.perf_counter()
        try:return self.reader.inspect(image)
        finally:self.seconds+=time.perf_counter()-start;self.count+=1

def mission(backend, grid, reader, output, started, hfov, assets, max_views=6, finish_at="return-start"):
    from rounds import inspect_round
    from patrol_search import SearchDetector
    from photo import timestamp
    from asset_registry import wall_view, BODY_DISTANCE, BODY_OFFSETS, PHOTO_VIEWS
    if not assets or finish_at not in FINISH_MODES:raise ValueError('expected a nonempty asset roster and a valid finish mode')
    if not 1<=max_views<=8 or not 20<hfov<160:raise ValueError('invalid inspection configuration')
    folder=Path(output);folder.mkdir(parents=True,exist_ok=False)
    records=folder/'records';records.mkdir();write_board(records)
    search=SearchDetector(reader.body,Path(__file__).parent/'patrol-model')
    timed=TimedReader(reader);events=[];visits=[];scan_seconds=0.; scans=0
    start,initial_yaw=backend.pose();start=start.copy()
    def event(name,**data):
        item=dict(event=name,wall_s=round(time.perf_counter()-started,3),clock_s=round(backend.clock(),3),**data)
        events.append(item)
        with (folder/'events.jsonl').open('a') as f:f.write(json.dumps(item,ensure_ascii=False)+'\n')
        backend.mark(name)
    def observed_point(im,box,asset):
        u,v=(box[0]+box[2])/2,(box[1]+box[3])/2
        if hasattr(backend,'ground_ray'):origin,bearing=backend.ground_ray(u,v)
        else:
            xy,a=backend.pose();origin=xy+.27*unit(a)
            h,w=im.shape[:2];f=w/(2*math.tan(math.radians(hfov/2)));pitch=math.radians(20)
            bearing=a-math.atan2((u-w/2)/f,math.cos(pitch)+(v-h/2)/f*math.sin(pitch))
        n=unit(asset['heading']);ray=unit(bearing);den=ray@n
        if den<.25:return None
        depth=((asset['xy']-origin)@n)/den
        if not .10<depth<4:return None
        hit=origin+depth*ray
        candidates=[a for a in assets if np.linalg.norm(a['xy']-hit)<.40]
        return hit if len(candidates)==1 and candidates[0]['id']==asset['id'] else None
    event('patrol_start',finish_at=finish_at,registry=[a['id'] for a in assets],startup_s=round(time.perf_counter()-started,3))
    finished=False;end_pose=None
    try:
        for asset in assets:
            aid=asset['id'];pos=asset['xy'];yaw=asset['heading']; normal=unit(yaw);side=unit(yaw+math.pi/2)
            t0=time.perf_counter();c0=backend.clock();est=None;scanned=0;used=[];last_image=None
            event('visit_start',asset=aid,registered_xy=pos.tolist(),location=asset['location'])
            for lateral in BODY_OFFSETS:
                waypoint=wall_view(asset,BODY_DISTANCE,lateral)
                if not grid.path(backend.pose()[0],waypoint):continue
                backend.goto(waypoint,yaw);backend.still()
                im=backend.rgb();last_image=im;scans+=1;scanned+=1
                t=time.perf_counter();boxes,method=search.boxes(im);scan_seconds+=time.perf_counter()-t
                matches=[(b,hit) for b in boxes if (hit:=observed_point(im,b,asset)) is not None]
                event('asset_check',asset=aid,detections=len(boxes),matched=len(matches))
                if len(matches)==1:
                    box,est=matches[0]
                    event('body_detected',asset=aid,detector=method,box=list(map(float,box)),estimate=est.tolist())
                    cv2.imwrite(str(folder/(aid+'-detection.jpg')),im);break
            dest=records/aid
            if est is None:
                dest.mkdir()
                if last_image is not None:cv2.imwrite(str(dest/'last-observation.jpg'),last_image)
                decision=dict(asset=aid,location=asset['location'],recorded_utc=timestamp(),scope='indicated_pressure',
                              status='review',alert=False,reason='registered_not_seen' if scanned else 'no_reachable_view',
                              observation='last-observation.jpg' if last_image is not None else None,stations=[],evidence=[])
                write_json(dest/'round.json',decision)
            else:
                class AssetReader:
                    def inspect(self,im):
                        result=timed.inspect(im)
                        if result.get('box') and observed_point(im,result['box'],asset) is None:
                            return dict(state='unreadable',reason='unmatched_gauge',points=[],box=None)
                        return result
                def stations():
                    for reach,lat in PHOTO_VIEWS:
                        if len(used)>=max_views:break
                        p=est-reach*normal+lat*side
                        if not grid.path(backend.pose()[0],p):continue
                        heading=math.atan2((est-p)[1],(est-p)[0]);backend.goto(p,heading);backend.still()
                        used.append(p.tolist());event('capture' if len(used)==1 else 'retake',asset=aid,xy=p.tolist())
                        def frames():
                            for j in range(5 if len(used)<=2 else 3):
                                if j:backend.interval()
                                yield backend.clock(),backend.rgb()
                        yield frames()
                decision=inspect_round(AssetReader(),aid,asset['location'],stations(),dest)
                if not used:
                    decision['reason']='no_reachable_view';write_json(dest/'round.json',decision)
            from inspection_fields import from_round
            context=None
            if est is not None:
                x,y,X,Y=np.rint(box[:4]).astype(int)
                body_crop=last_image[max(0,y):min(last_image.shape[0],Y),max(0,x):min(last_image.shape[1],X)]
                if body_crop.size:
                    if not cv2.imwrite(str(dest/'registered-body.jpg'),body_crop):raise OSError('registered-body.jpg')
                    context='registered-body.jpg'
            fields=from_round(dest,decision,context)
            write_board(records)
            row=dict(asset=aid,registered_xy=pos.tolist(),estimated_xy=est.tolist() if est is not None else None,
                     state=decision['status'],reason=decision['reason'],expiry_state=fields['expiry_state'],queue=fields['queue'],alert=fields['alert'],body_checks=scanned,
                     stations=len(used),poses=used,frames=sum(map(len,decision['stations'])),
                     decision_s=round(time.perf_counter()-t0,3),visit_clock_s=round(backend.clock()-c0,3))
            visits.append(row);event('inbox_updated',**row)
        if finish_at=='return-start':
            backend.goto(start,initial_yaw)
        backend.stop()
        backend.still()
        xy,angle=backend.pose()
        end_pose=dict(xy_m=xy.tolist(),yaw_rad=float(angle))
        if finish_at=='return-start':
            event('return_complete',pose=end_pose)
        elif visits[-1]['body_checks']==0:
            event('last_asset_unreachable',asset=visits[-1]['asset'],pose=end_pose)
            raise RuntimeError('Final asset has no reachable observation point; stopped at current position')
        else:
            event('last_asset_stopped',asset=visits[-1]['asset'],pose=end_pose)
        finished=True
    finally:
        backend.stop()
        write_json(folder/'mission.json',dict(mode='registered_periodic_inspection',completed=finished,finish_at=finish_at,final_pose=end_pose,elapsed_s=round(time.perf_counter()-started,3),
             clock_s=round(backend.clock(),3),max_views=max_views,reader_s=round(timed.seconds,3),read_frames=timed.count,
             scan_detector_s=round(scan_seconds,3),scans=scans,planned_assets=len(assets),visits=visits,telemetry=backend.summary(),events=events))
    return visits

def main():
    p=argparse.ArgumentParser();p.add_argument('--map',required=True,type=Path);p.add_argument('--registry',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--rgb-topic',default='/camera/image_raw');p.add_argument('--camera-info',default='/camera/camera_info')
    p.add_argument('--scan-topic',default='/scan');p.add_argument('--odom-topic',default='/odom');p.add_argument('--base-frame',default='base_link');p.add_argument('--device',choices=['cpu','cuda','mps'],default='cpu')
    p.add_argument('--preflight',action='store_true',help='verify live inputs without sending a navigation goal');p.add_argument('--max-views',type=int,default=6);p.add_argument('--radius',type=float,default=.36)
    p.add_argument('--finish-at',choices=FINISH_MODES,help='override the endpoint saved in the site registry')
    p.add_argument('--ros-python',help='native ROS interpreter when vision runs in a separate environment')
    args=p.parse_args(); started=time.perf_counter()
    from asset_registry import load_registry,wall_view,BODY_DISTANCE,BODY_OFFSETS
    grid=PatrolMap(args.map,args.radius);assets=load_registry(args.registry,grid)
    finish_at=args.finish_at or registry_finish(args.registry)
    if args.ros_python:
        from mac_nav import MacNavCamera
        backend=MacNavCamera(args)
    else:
        from patrol_ros import NavCamera
        backend=NavCamera(args,grid)
    try:
        if args.preflight:
            unreachable=[a["id"] for a in assets if not any(grid.path(backend.pose()[0],wall_view(a,BODY_DISTANCE,lat)) for lat in BODY_OFFSETS)]
            print(json.dumps(dict(assets=len(assets),visit_order=[a['id'] for a in assets],finish_at=finish_at,unreachable=unreachable,hfov=backend.hfov)))
            if unreachable:raise ValueError("등록 기기의 관찰 위치에 접근할 수 없습니다")
            return
        from asset_pressure import AssetPressureReader
        import torch
        from ultralytics.utils import torch_utils
        torch_utils.NUM_THREADS=1;torch.set_num_threads(1);cv2.setNumThreads(1)
        reader=AssetPressureReader(Path(__file__).parent/'v9/weights',args.device)
        mission(backend,grid,reader,args.out,started,backend.hfov,assets,args.max_views,finish_at)
    finally:backend.close()

if __name__=='__main__':main()
