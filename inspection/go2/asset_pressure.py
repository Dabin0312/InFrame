"""Bind frozen v9's landmarks to one extinguisher and verify both cues in native pixels."""
from pathlib import Path
import sys
import cv2
import numpy as np

KIT = Path(__file__).resolve().parent
sys.path.append(str(KIT/'v9'/'src'))
from body import ExtinguisherDetector
from captured_pressure import CapturedPressureReader
from pressure_disposition import interpret


def held(reason, **context):
    return dict(state='unreadable', box=None, points=[], reason=reason,
                pressure_reader='v9-asset', inspection=interpret('unreadable'), **context)


def window(shape, box):
    h, w = shape[:2]
    x, y, X, Y = box[:4]
    bw, bh = X-x, Y-y
    return [max(0, int(x-.18*bw)), max(0, int(y-.15*bh)),
            min(w, int(X+.18*bw+1)), min(h, int(y+.62*bh+1))]


def shoulder(image, box, points):
    """A close-up without a whole body needs visible red vessel below the dial, outside its face."""
    h, w = image.shape[:2]
    x, y, X, Y = box
    size = min(X-x, Y-y)
    if size < .08*min(w,h):
        return False
    p,_,lo,hi=np.asarray(points,dtype=float)
    radius=(np.linalg.norm(lo-p)+np.linalg.norm(hi-p))*.5
    if radius<.12*size or radius>.64*size:return False
    # Loose detection rectangles often include the tank itself. Estimate the dial edge
    # from the inner scale and sample the shoulder beyond the rim, on the uncropped image.
    cx,cy=p; top=max(0,int(cy+1.58*radius))
    crop = image[top:min(h,int(cy+2.8*radius)), max(0,int(cx-1.7*radius)):min(w,int(cx+1.7*radius))]
    if crop.size == 0 or crop.shape[0] < .10*size:
        return False
    b,g,r = np.moveaxis(crop.astype(np.float32),2,0)
    red = (r > 55) & (r > 1.40*g) & (r > 1.25*b)
    return float(red.mean()) >= .09


def joint_pixels(image, points, box):
    """Look for actual scale pigment and a supported distal needle along the proposed landmarks."""
    x,y,X,Y=box
    pts=np.asarray(points,dtype=float)
    if pts.shape!=(4,2) or not np.isfinite(pts).all():return None
    side=min(X-x,Y-y)
    if side<34 or np.any(pts < [x,y]) or np.any(pts >= [X,Y]):return None
    p,t,a,b=pts-[x,y]
    length=np.linalg.norm(t-p)
    if length < .12*side or np.linalg.norm(a-b)<2:return None
    roi=image[y:Y,x:X].astype('float32');B,G,R=np.moveaxis(roi,2,0)
    yy,xx=np.indices(G.shape); dx=xx-p[0];dy=yy-p[1]
    r=np.hypot(dx,dy)
    mid=(a+b)/2-p
    if np.linalg.norm(mid)<1:return None
    tip=(t-p)/length
    project=dx*tip[0]+dy*tip[1]; across=np.abs(dy*tip[0]-dx*tip[1])
    # Permit foreshortening and small landmark uncertainty at the arc ends.
    arc_radius=(np.linalg.norm(a-p)+np.linalg.norm(b-p))*.5
    cos=(dx*mid[0]+dy*mid[1])/(np.maximum(r,1)*np.linalg.norm(mid))
    green=(G>R+3)&(G>B+2)&(G>24)
    band=green & (cos>.81) & (r>.69*arc_radius) & (r<1.29*arc_radius)
    arc_n=int(band.sum())
    gray=cv2.cvtColor(roi,cv2.COLOR_BGR2GRAY)
    step=max(2.,side*.023)
    perp=np.array([-tip[1],tip[0]])
    def sample(at):
        xx=np.rint(at[:,0]).astype(int).clip(0,gray.shape[1]-1)
        yy=np.rint(at[:,1]).astype(int).clip(0,gray.shape[0]-1)
        return gray[yy,xx]
    # Dark or light strokes are supported only when both flanks differ in the same direction.
    ts=np.linspace(.45,1.04,32); base=p+ts[:,None]*length*tip
    shaft=np.zeros(32,dtype=bool)
    for off in (-.018,0.,.018):
        loc=base+perp*(off*side)
        c=sample(loc); l=sample(loc-perp*step); rr=sample(loc+perp*step)
        shaft |= np.maximum(np.minimum(l-c,rr-c),np.minimum(c-l,c-rr))>8
    warm=(G>B+10)&(R>B+17)&(G>.65*R)&(G>35)
    def pigment(lo,hi):
        strip=(project>=lo*length)&(project<=hi*length)&(across<max(2,side*.026))
        return float(np.mean(warm[strip])) if strip.any() else 0.
    inner=max(float(shaft[:18].mean()),min(1.,pigment(.45,.78)*3))
    outer=max(float(shaft[18:].mean()),min(1.,pigment(.78,1.04)*3))
    return {'band_pixels':arc_n, 'band_supported':bool(arc_n>=max(5,.00013*side**2)),
            'shaft_fraction':round(inner,3),'tip_fraction':round(outer,3),
            'needle_supported':bool(min(inner,outer)>=.30)}


class AssetPressureReader:
    def __init__(self, weights, device='cpu', base=None, detector=None):
        self.base=base or CapturedPressureReader(weights,device,'v9')
        self.body=detector or ExtinguisherDetector(Path(weights)/'extinguisher.onnx')

    def inspect(self, image, body=None):
        if body is None:
            candidates=self.body.boxes(image)
            if len(candidates)>1:
                return held('ambiguous_asset')
            body=candidates[0] if candidates else None
        origin=np.array([0,0]); h,w=image.shape[:2]
        roi=[0,0,w,h]; source='closeup_vessel'
        if body is not None:
            source='tracked_valve';roi=window(image.shape,body)
            x,y,X,Y=roi;origin=np.array([x,y])
            if min(X-x,Y-y)<34:return held('valve_too_small',search_window=roi,anchor=source)
        x,y,X,Y=roi
        raw=self.base.inspect(image[y:Y,x:X]);box=raw.get('box')
        ctx=dict(search_window=roi,anchor=source)
        if raw['state'] not in ('inside','outside') or not box:
            return held('no_joint_reading',**ctx)
        box=np.rint(np.asarray(box)+np.tile(origin,2)).astype(int).tolist()
        if not(x<=box[0]<box[2]<=X and y<=box[1]<box[3]<=Y):
            return held('dial_outside_asset',**ctx)
        pts=np.asarray(raw.get('points',[]),dtype=float)
        if pts.shape!=(4,2):return held('missing_landmarks',**ctx)
        pts=(pts+origin).tolist()
        if body is None and not shoulder(image,box,pts):
            return held('no_vessel_support',**ctx)
        quality=joint_pixels(image,pts,box)
        if not quality or not(quality['band_supported'] and quality['needle_supported']):
            return held('unresolved_tip_or_band',pixel_evidence=quality,**ctx)
        return dict(state=raw['state'],reason='native_shaft_tip_and_arc',box=box,points=pts,
                    pressure_reader='v9-asset',inspection=interpret(raw['state']),method=raw.get('method'),
                    pixel_evidence=quality,**ctx)
