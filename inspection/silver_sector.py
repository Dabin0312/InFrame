"""Read a metallic pointer crossing a printed yellow or red sector of a tricolour dial."""
import cv2
import numpy as np

def sample_face(image, x, y, radius):
    degrees=np.arange(-180,180,2)
    theta=np.deg2rad(degrees)[:,None]
    rr=radius*np.linspace(.42,.74,17)
    xx=np.float32(x+rr*np.cos(theta)); yy=np.float32(y+rr*np.sin(theta))
    data=cv2.remap(image,xx,yy,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE).astype(float)
    blue,green,red=np.moveaxis(data,2,0)
    yellow=(np.minimum(red,green)-blue>23)&(np.abs(red-green)<48)
    scarlet=(red-np.maximum(blue,green)>38)
    band=(green-red>12)&(green-blue>5)
    def arc(mask):
        return mask.mean(1)>.64
    zones=[arc(a) for a in [yellow,band,scarlet]]
    if not all(minimum<=z.sum()<=maximum for z,minimum,maximum in zip(zones,[14,3,14],[75,24,75])):return None
    means=[]
    for z in zones:
        vec=np.exp(1j*theta[:,0][z]).mean()
        if abs(vec)<.82:return None
        means.append(float(np.degrees(np.angle(vec))))
    def delta(a,b):return (np.asarray(a)-b+180)%360-180
    bounds=np.percentile(delta(degrees[zones[1]],means[1]),[0,100])+means[1]
    sides=delta([means[0],means[2]],means[1])
    if sides[0]*sides[1]>=0 or np.max(abs(sides))>94:return None
    light=.35*red+.55*green+.1*blue
    wings=5
    # A radial shaft has coherent local contrast on both flanks, over several radii;
    # a sector boundary is a one-sided colour change.
    l,r=np.roll(light,wings,axis=0),np.roll(light,-wings,axis=0)
    contrast=np.minimum(l-light,r-light)
    dark=np.percentile(contrast,30,axis=1)
    pallor=np.minimum(np.roll(green-blue,wings,axis=0)-(green-blue),np.roll(green-blue,-wings,axis=0)-(green-blue))
    neutral=np.percentile(pallor,30,axis=1)
    candidates=[]
    for z in (zones[0],zones[2]):
        flanks=np.roll(z,wings)&np.roll(z,-wings)
        score=np.where(flanks,dark,-100.)
        for idx in np.flatnonzero((score>=12)&(neutral>=9)):
            if (abs(delta(degrees[idx],bounds)).min()<12 or abs(delta(degrees[idx],means[1]))<max(abs(bounds-means[1]))) :continue
            if score[idx] >= np.max(score[(idx+np.arange(-2,3))%len(score)]):
                candidates.append((score[idx],idx))
    if not candidates:return None
    candidates.sort(reverse=True)
    top,idx=candidates[0]
    if any(abs(delta(degrees[j],degrees[idx]))>15 and val>.65*top for val,j in candidates[1:]):return None
    # Continuous pigment beyond both sides, and native shaft pixels cannot be specular white.
    if np.mean(light[idx]>238)>.12:return None
    return float(degrees[idx]),bounds,round(float(top),2)

def silver_read(image,box):
    x,y,X,Y=map(int,box);h,w=image.shape[:2];x=max(0,x);y=max(0,y);X=min(w,X);Y=min(h,Y)
    r=min(X-x,Y-y)
    if r<72:return None
    crop=image[y:Y,x:X];shrink=min(1.,240/r);small=cv2.resize(crop,None,fx=shrink,fy=shrink,interpolation=cv2.INTER_AREA) if shrink<1 else crop
    side=min(small.shape[:2]);circles=cv2.HoughCircles(cv2.cvtColor(small,cv2.COLOR_BGR2GRAY),cv2.HOUGH_GRADIENT,1,side*.4,param1=85,param2=25,minRadius=int(side*.32),maxRadius=int(side*.54))
    if circles is None:return None
    candidates=[]
    for a,b,rad in circles[0]:
        if np.hypot(a-small.shape[1]/2,b-small.shape[0]/2)>side*.16:continue
        a,b,rad=a/shrink+x,b/shrink+y,rad/shrink
        values=[sample_face(image,a+dx*rad,b+dy*rad,rad) for dx,dy in [(0,0),(-.025,0),(.025,0),(0,-.025),(0,.025)]]
        if not values[0] or sum(v is not None for v in values)<4:continue
        deg,arc,signal=values[0]
        if any(abs((v[0]-deg+180)%360-180)>9 or np.max(abs((v[1]-arc+180)%360-180))>9 for v in values if v):continue
        def pt(angle,rr):
            return [round(float(a+rr*np.cos(np.deg2rad(angle))),2),round(float(b+rr*np.sin(np.deg2rad(angle))),2)]
        candidates.append(dict(state='outside',reason='silver_shaft_on_coloured_sector',method='silver_sector',route='native_silver',box=[x,y,X,Y],points=[pt(deg,0),pt(deg,.72*rad),pt(arc[0],.68*rad),pt(arc[1],.68*rad)],shaft_contrast=signal))
    return candidates[0] if len(candidates)==1 else None
