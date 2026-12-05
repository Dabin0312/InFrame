"""Native-pixel coloured pointer branch from InFrame v9 pigment_inspection.py."""
import numpy as np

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

