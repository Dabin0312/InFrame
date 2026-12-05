"""Recover a coloured pointer only when its direction and printed range survive native-pixel checks."""
import cv2
import numpy as np
from evidence_view import EvidenceReader, next_views
from pressure_disposition import interpret

def circular_delta(a, b):
    return (a - b + 180) % 360 - 180

def radial_read(image, box):
    x, y, X, Y = map(int, box)
    side = min(X - x, Y - y)
    h, w = image.shape[:2]
    if side < 40 or min(x,y) < 0 or X>w or Y>h or side/max(X-x,Y-y)<.7:
        return None
    crop=image[y:Y,x:X]; b,g,r=np.moveaxis(crop.astype('float32'),2,0)
    # The red vessel and neutral reflections cannot satisfy either two-channel pigment test.
    yellow=np.minimum(g-b,r-b)-.5*np.maximum(0,r-g)
    green=np.minimum(g-r,g-b)
    yy,xx=np.indices(g.shape)
    solutions=[]
    for dx,dy in ((0,0),(-.04,0),(.04,0),(0,-.04),(0,.04)):
        cx=(X-x-1)*(.5+dx);cy=(Y-y-1)*(.5+dy)
        radius=np.hypot(xx-cx,yy-cy)/side
        ang=np.degrees(np.arctan2(yy-cy,xx-cx))
        ink=(green>8)&(radius>=.23)&(radius<=.44)
        head=(yellow>16)&(g>=.74*r)&(radius>.15)&(radius<.40)
        if ink.sum()<max(9,.002*side**2) or head.sum()<max(6,.0017*side**2):continue
        def centroid(mask):
            weights=np.exp(1j*np.deg2rad(ang[mask]))
            return np.degrees(np.angle(weights.mean())),abs(weights.mean())
        scale,scale_agree=centroid(ink);tip,tip_agree=centroid(head)
        if min(scale_agree,tip_agree)<.94:continue
        lower,upper=np.percentile(circular_delta(ang[ink],scale),[6,94])
        width=upper-lower
        if not 7<=width<=60:continue
        # Warm pigment must continue inward along the same shaft. Reject coloured printing.
        shaft=(radius>=.09)&(radius<=.23)&(abs(circular_delta(ang,tip))<15)
        if np.count_nonzero((yellow>10)&shaft)<max(3,.13*shaft.sum()):continue
        deviations=circular_delta(ang[head],scale)
        margin=max(lower-np.percentile(deviations,92),np.percentile(deviations,8)-upper)
        if not 10<margin<105:continue
        def point(theta,dist):
            rad=np.deg2rad(theta);return [round(float(x+cx+dist*np.cos(rad)),2),round(float(y+cy+dist*np.sin(rad)),2)]
        solutions.append((tip,scale,dict(points=[point(tip,0),point(tip,np.percentile(radius[head],88)*side),point(scale+lower,.34*side),point(scale+upper,.34*side)],margin_deg=round(float(margin),2),ink_pixels=int(ink.sum()),tip_pixels=int(head.sum()))))
    if len(solutions)<4:return None
    for index in (0,1):
        if max(abs(circular_delta(s[index],solutions[0][index])) for s in solutions)>14:return None
    return dict(solutions[0][2],state='outside',box=list(map(int,box)),reason='native_shaft_separated_from_printed_arc',method='native_pigments',route='native_pigments')

def valve_search_window(image):
    b,g,r=np.moveaxis(image.astype(np.float32),2,0)
    red=((r>1.5*g)&(r>1.3*b)&(r>60)).astype(np.uint8)
    h,w=red.shape
    _,_,regions,_=cv2.connectedComponentsWithStats(red)
    candidates=[]
    for x,y,bw,bh,n in regions[1:]:
        if n<.035*h*w or bh<bw*.75 or n<.28*bw*bh:continue
        px=x+.5*bw
        candidates.append((int(n),[max(0,int(px-.52*bw)),max(0,int(y-.62*bw)),min(w,int(px+.52*bw)),min(h,int(y+.21*bw))]))
    if len(candidates)!=1:return None
    return candidates[0][1]

def assess_original(image,prior):
    result=dict(prior)
    if prior['state']=='unreadable':
        box=prior.get('box')
        if not box or prior.get('det_conf',1)<.35:
            issue='relocate_valve'
        else:
            measurement=radial_read(image,box)
            if not measurement:
                from silver_sector import silver_read
                measurement=silver_read(image,box)
            if measurement:
                result=measurement
                issue=None
            else:
                issue='resolve_scale_and_tip'
        if issue:
            result['retake_reason']=issue
            if issue=='relocate_valve':
                window=valve_search_window(image)
                if window:
                    result['retake_window']=window
    return dict(result,pressure_reader='v9',inspection=interpret(result['state']))

class PigmentReader(EvidenceReader):
    def inspect(self,image):
        return assess_original(image,super().inspect(image))

def propose(stations):
    if not stations:return []
    angle,q=stations[-1]; issue=q.get('retake_reason')
    if not issue:return next_views(stations)
    front=q.get('front',angle);e=q.get('evidence',{})
    if issue=='relocate_valve':
        return [(front,.56),(front+18,.56),(front-18,.56)]+next_views(stations)
    side=-e.get('glare_side',0) or 1
    return [(front+side*16,.54),(front-side*16,.54),(front,.54)]+next_views(stations)

def motion(quality,result,previous):
    issue=result.get('retake_reason')
    if issue=='relocate_valve':return 'recenter_valve'
    if issue=='resolve_scale_and_tip':
        return 'lateral' if quality['size']>=60 or quality['glare_side'] else 'approach'
    return previous
