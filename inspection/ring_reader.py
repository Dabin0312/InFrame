"""Reacquire yellow annular dials from the original RGB after a referral."""
import cv2
import numpy as np
from field_reader import FieldReader

def difference(a,b):
    return (a-b+180)%360-180

def ring_proposals(image):
    hsv=cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
    h,s,v=cv2.split(hsv)
    mask=((h>=13)&(h<=39)&(s>55)&(v>45)).astype('uint8')
    _,_,regions,_=cv2.connectedComponentsWithStats(mask)
    H,W=mask.shape
    for x,y,w,d,area in regions[1:]:
        if min(w,d)<30 or min(w,d)/max(w,d)<.72 or not .25<area/(w*d)<.84:continue
        if max(w,d)>min(H,W)*.88:continue
        yy,xx=np.indices((d,w));rad=np.hypot((xx+.5)/w-.5,(yy+.5)/d-.5)
        ink=mask[y:y+d,x:x+w]
        if ink[(rad>.30)&(rad<.44)].mean()<.48 or ink[rad<.15].mean()>.25:continue
        pad=round(.08*max(w,d))
        yield (int(x),int(y),int(w),int(d)),[max(0,int(x-pad)),max(0,int(y-pad)),min(W,int(x+w+pad)),min(H,int(y+d+pad))]

def read_ring(image,region):
    x,y,w,h=region
    face=image[y:y+h,x:x+w]
    b,g,r=cv2.split(face.astype('float32'))
    yy,xx=np.indices((h,w));margins=[];directions=[];border_votes=[]
    for offx,offy in [(0,0),(-.018,0),(.018,0),(0,-.018),(0,.018)]:
        dx=(xx+.5)/w-.5-offx;dy=(yy+.5)/h-.5-offy
        rad=np.hypot(dx,dy);ang=np.rad2deg(np.arctan2(dy,dx))
        green=(g>r*1.12+2)&(g>b*1.08+2)&(rad>.31)&(rad<.48)
        arrow=(r>1.45*g+8)&(r>1.4*b+8)&(rad>.20)&(rad<.49)
        def component(mask):
            n,lab,stats,_=cv2.connectedComponentsWithStats(mask.astype('uint8'))
            if n<2:return None
            k=1+np.argmax(stats[1:,cv2.CC_STAT_AREA]);m=lab==k
            if m.sum()<max(6,w*h*.0009):return None
            return m
        # A red pointer can occlude the middle of the printed green arc.
        am=component(arrow)
        if am is None or green.sum()<max(9,w*h*.0013):continue
        if np.ptp(rad[am])<.075:continue
        far=am&(rad>=np.percentile(rad[am],85))
        tipvec=np.exp(1j*np.deg2rad(ang[far])).mean()
        inkvec=np.exp(1j*np.deg2rad(ang[green])).mean()
        if min(abs(tipvec),abs(inkvec))<.955:continue
        tip=np.degrees(np.angle(tipvec));arc=np.degrees(np.angle(inkvec))
        lo,hi=np.percentile(difference(ang[green],arc),[4,96])
        if not 7<(hi-lo)<55:continue
        # Read the printed limits on both sides. A red pointer may cover much of
        # the green ink. The dark printed border must survive outside the pointer.
        sectors=np.arange(-42,43,dtype=float)
        radii=np.array([.38,.40,.42,.44,.46,.48])
        theta=np.deg2rad(arc+sectors)
        sx=np.rint((.5+offx+radii[:,None]*np.cos(theta))*w-.5).astype(int).clip(0,w-1)
        sy=np.rint((.5+offy+radii[:,None]*np.sin(theta))*h-.5).astype(int).clip(0,h-1)
        R,G,B=r[sy,sx],g[sy,sx],b[sy,sx]
        paper=(np.minimum(R,G)>B*1.35+7)&(G>.69*R)&(G>43)
        green_samples=(G>R*1.12+2)&(G>B*1.08+2)
        dark=(np.maximum.reduce([R,G,B])<53)&(R<G*2.0+3)
        center=len(sectors)//2
        white=paper.mean(axis=0)>.56
        left=np.flatnonzero(white[:center-1]&white[1:center])
        right=np.flatnonzero(white[center:-1]&white[center+1:])
        if not len(left) or not len(right):continue
        l=int(left[-1]+2);u=int(center+right[0]-1)
        width=sectors[u]-sectors[l]
        if not 9<=width<=42 or green_samples[:,l:u+1].mean()<.14:continue
        a=difference(tip,arc);i=int(np.argmin(abs(sectors-a)))
        # At least one non-pointer dark or green column between tip and each limit.
        corroborated=(green_samples|dark).mean(axis=0)>=.5
        if not l<i<u:continue
        border_votes.append(bool(corroborated[l:i].any() and corroborated[i+1:u+1].any()))
        margins.append(round(float(min(a-sectors[l],sectors[u]-a)),2));directions.append(tip)
    if len(margins)!=5 or not border_votes[0] or sum(border_votes)<2 or np.ptp(difference(np.array(directions),directions[0]))>8:return None
    state='inside' if min(margins)>2 else None
    if state:return dict(state=state,margins=margins,border_views=sum(border_votes),tip_angle=round(float(directions[0]),2))

class RingReader(FieldReader):
    def inspect_all(self,image):
        from pressure_disposition import interpret
        first,base=super().inspect_case(image)
        if first['state']!='unreadable':return first,first,base
        evidence=[]
        for region,box in ring_proposals(image):
            prior_box=first.get('box')
            if prior_box:
                x,y,X,Y=prior_box;cx=(box[0]+box[2])/2;cy=(box[1]+box[3])/2
                if not (x-(X-x)*.15<=cx<=X+(X-x)*.15 and y-(Y-y)<=cy<=Y):continue
            read=read_ring(image,region)
            if read:
                pose=self.pose.inspect_region(image,box,1)
                if pose.get('tip_scatter',99)<4 and pose.get('green_support',0)>.30 and pose.get('margin_q',[-1])[0]>0:
                    read['pose_margin_q']=pose['margin_q'];evidence.append((read,box))
        if len(evidence)!=1:return first,first,base
        read,box=evidence[0]
        out=dict(first,pressure_reader='v9-ring-field',state=read['state'],box=box,reason='red_pointer_relative_to_visible_green_sector',evidence=read,inspection=interpret(read['state']))
        out.pop('retake_reason',None)
        return out,first,base
    def inspect(self,image):return self.inspect_all(image)[0]
