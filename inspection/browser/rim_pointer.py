"""Verify a brass tip against the visible outer ink on a red-faced gauge."""
import cv2
import numpy as np


def rim_read(image, box):
    if not box:
        return None
    x, y, right, bottom = map(int, box)
    patch = image[max(0, y):bottom, max(0, x):right]
    if patch.size == 0:
        return None
    h, w = patch.shape[:2]
    if min(h, w) < 38 or min(h,w) / max(h,w) < .72:
        return None
    b, g, r = cv2.split(patch.astype(np.float32))
    red = (r - g > 14) & (r - b > 14)
    green = (g - r > 3) & (g - b > 2)
    # The face rim locates the dial centre even if the hub detector
    # drifts along the needle. Limit the search to a native gauge proposal.
    circle = cv2.HoughCircles(cv2.cvtColor(patch,cv2.COLOR_BGR2GRAY),
        cv2.HOUGH_GRADIENT,1, max(4, min(h,w)//10),param1=68,param2=22,
        minRadius=int(.34*min(w,h)),maxRadius=int(.53*min(w,h)))
    if circle is None:
        return None
    centers=[(cx,cy,rad) for cx,cy,rad in circle[0]
             if abs(cx-w/2)<.12*w and abs(cy-h/2)<.12*h]
    if not centers:
        return None
    cx,cy,rad=min(centers,key=lambda c: np.hypot(c[0]-w/2,c[1]-h/2))
    angles=np.deg2rad(np.arange(360))[:,None]
    radius=np.linspace(.26,1,70)[None,:]
    ix=np.rint(cx+np.cos(angles)*rad*radius).astype(int).clip(0,w-1)
    iy=np.rint(cy+np.sin(angles)*rad*radius).astype(int).clip(0,h-1)
    # Find the coloured annulus, excluding the outer metallic housing.
    cover=red[iy,ix].mean(0)
    annulus=(radius.ravel()>.55)&(cover>.43)
    indices=np.flatnonzero(annulus)
    if len(indices)<9:
        return None
    ann=indices[indices>=indices[-1]-13]
    if len(ann)<7:
        return None
    smooth=lambda v:sum(np.roll(v,i) for i in (-2,-1,0,1,2))/5
    support=smooth(green[iy[:,ann],ix[:,ann]].mean(1))
    marked=support>=max(.2,support.max()*.33)
    peak=int(np.argmax(support))
    if support[peak]<.53:
        return None
    lo=hi=peak
    while peak-lo<75 and marked[(lo-1)%360]:lo-=1
    while hi-peak<75 and marked[(hi+1)%360]:hi+=1
    if not 7<=hi-lo<=65 or np.count_nonzero(marked)>hi-lo+19:
        return None
    # Brass is brighter/yellower than the surrounding printed red and green ink.
    gold=(r-b>14)&(g-b>10)&(r>=g-2)&(r-g<1.8*(g-b))&(r>85)
    shaft=(radius.ravel()>.30)&(radius.ravel()<radius[0,ann[-1]]-.075)
    strength=smooth(gold[iy[:,shaft],ix[:,shaft]].mean(1))
    tip_angle=int(strength.argmax())
    circular=lambda a:(a+180)%360-180
    far=np.abs(circular(np.arange(360)-tip_angle))>24
    if strength[tip_angle]<.49 or strength[tip_angle]-strength[far].max()<.20:
        return None
    ids=np.flatnonzero((np.abs(circular(np.arange(360)-tip_angle))<=15)&(strength>strength[tip_angle]*.73))
    tip_angle=float(tip_angle+np.average(circular(ids-tip_angle),weights=strength[ids]))
    best=int(round(tip_angle))%360
    gold_r=np.flatnonzero(gold[iy[best],ix[best]]&shaft)
    if not len(gold_r):
        return None
    margin=(hi-lo)/2-abs(circular(tip_angle-(hi+lo)/2))
    # At least a couple of independent native pixels between the
    # needle ray and scale boundary before assigning a pressure class.
    ink_radius=float(rad*radius[0,int(np.median(ann))])
    clearance=float(np.sin(np.deg2rad(min(abs(margin),90)))*ink_radius)
    state="unreadable" if clearance<2.0 else ("inside" if margin>0 else "outside")
    def point(angle,rho):
        a=np.deg2rad(angle)
        return [round(float(x+cx+rho*np.cos(a)),2),round(float(y+cy+rho*np.sin(a)),2)]
    return dict(state=state,reason='brass_tip_and_outer_print',box=list(map(int,box)),
                points=[point(0,0),point(tip_angle,float(rad*radius[0,gold_r[-1]])),point(lo,ink_radius),point(hi,ink_radius)],
                clearance_px=round(clearance,2),margin_deg=round(float(margin),2))
