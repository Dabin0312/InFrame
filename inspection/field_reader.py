"""Pressure referral using a native-resolution dial and visible pointer evidence."""
from pathlib import Path
import cv2
import numpy as np
from tipcheck import TipReader

def tile_starts(length, size):
    return list(dict.fromkeys(list(range(0, max(1, length-size+1), size//2))+[max(0,length-size)]))

def overlapping_dial(image, model):
    from tiled_pressure import iou
    h,w=image.shape[:2]
    if max(h,w)<900: return None
    size=min(h,w,640)
    if size<192:return None
    positions=[(x,y) for y in tile_starts(h,size) for x in tile_starts(w,size)]
    groups=[]
    for start in range(0,len(positions),6):
        pos=positions[start:start+6]
        predictions=model.loc.predict([image[y:y+size,x:x+size] for x,y in pos], device=model.device,imgsz=640,conf=.30,verbose=False)
        for item,(x,y) in zip(predictions,pos):
            for coords,score in zip(item.boxes.xyxy.cpu().numpy(),item.boxes.conf.tolist()):
                l,t,r,b=coords
                if min(l,t,size-r,size-b)<2 or min(r-l,b-t)<40 or min(r-l,b-t)/max(r-l,b-t)<.68:continue
                box=np.rint(coords+[x,y,x,y]).astype(int).tolist()
                group=next((g for g in groups if iou(g['box'],box)>.5),None)
                if group is None:
                    group={'box':box,'origins':set(),'score':0};groups.append(group)
                group['origins'].add((x,y))
                if score>group['score']:group.update(box=box,score=float(score))
    for g in sorted(groups,key=lambda a:-a['score']):
        if g['score']>=.55 and len(g['origins'])>=2:
            return {'box':g['box'],'score':g['score'],'windows':len(g['origins'])}
    return None

def weak_ink(crop):
    """Two distinct native pigments must lie on distinct rays in a near-neutral face."""
    h,w=crop.shape[:2];side=min(w,h)
    if side<48:return {}
    b,g,r=cv2.split(crop.astype('float32'))
    yy,xx=np.indices((h,w)); evidence=[]
    for cx,cy in ((.5,.52),(.48,.52),(.52,.52),(.5,.50),(.5,.54)):
        dx=xx-cx*w;dy=yy-cy*h;rad=np.hypot(dx,dy)/side
        ring=(rad>.17)&(rad<.40)
        if np.mean((np.maximum.reduce([b,g,r])-np.minimum.reduce([b,g,r]))[ring])>55:return {}
        green=(g-r>4)&(g-b>0)&ring
        warm=(r-b>14)&(g-b>7)&(r>=g-1)&ring
        def directions(mask):
            # Bridge a single sampling gap, but measure angles only on original pixels.
            m=cv2.morphologyEx(mask.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((3,3),np.uint8))
            n,labels,stats,_=cv2.connectedComponentsWithStats(m)
            clusters=[]
            for idx in range(1,n):
                hit=mask&(labels==idx)
                if hit.sum()<max(5,.0008*side**2) or np.ptp(rad[hit])<.026:continue
                vec=np.arctan2(dy[hit],dx[hit]);mean=np.mean(np.exp(1j*vec))
                if abs(mean)<.98:continue
                angles=np.percentile(np.rad2deg(np.angle(np.exp(1j*(vec-np.angle(mean))))),[10,90])+np.rad2deg(np.angle(mean))
                clusters.append(angles)
            return clusters
        offsets=[]
        for ink in directions(green):
            for needle in directions(warm):
                offset=((needle.mean()-ink.mean()+180)%360)-180
                gap=abs(offset)-.5*(np.ptp(ink)+np.ptp(needle))
                if .5<gap<18:offsets.append(round(float(gap),2))
        if len(offsets)==1:evidence.append(offsets[0])
    return {'separation_deg':evidence} if len(evidence)>=4 else {}

def printed_sector(crop, points):
    """Verify a dark shaft and two printed warning sectors bordering the indicated sector."""
    h,w=crop.shape[:2]; s=min(h,w)
    if s<70:return {}
    pivot,tip,lo,hi=np.array(points,float)
    shaft=tip-pivot;length=np.linalg.norm(shaft)
    if length<.18*s:return {}
    ray=shaft/length;side=np.array([-ray[1],ray[0]])
    b,g,r=cv2.split(crop.astype('float32')); gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY).astype(float)
    def profile(field,t,across):
        xy=pivot+np.asarray(t)[:,None]*ray+across*side
        x,y=np.rint(xy).astype(int).T
        return field[y.clip(0,h-1),x.clip(0,w-1)]
    ts=length*np.linspace(.26,.73,18)
    contrast=np.minimum(profile(gray,ts,.05*s),profile(gray,ts,-.05*s))-profile(gray,ts,0)
    if np.median(contrast)<16:return {}
    red=r-.5*(g+b)
    yy,xx=np.indices(gray.shape);v=np.stack([xx-pivot[0],yy-pivot[1]],-1)
    along=v@ray;across=v@side
    scale_radius=np.mean(np.linalg.norm(np.array([lo,hi])-pivot,axis=1))
    ring=(along>scale_radius*.94)&(along<scale_radius*1.09)
    left=ring&(across<-.09*s)&(across>-.20*s)
    right=ring&(across>.09*s)&(across<.20*s)
    center=ring&(abs(across)<.035*s)
    if min(left.sum(),right.sum(),center.sum())<6:return {}
    flank=min(np.percentile(red[left],70),np.percentile(red[right],70))
    gap=flank-np.median(red[center])
    if flank<20 or gap<14:return {}
    # Correct local colour cast on the white face before accepting a dim green sector.
    neutral=(along>.22*scale_radius)&(along<.64*scale_radius)&(abs(across)>.07*s)&(abs(across)<.22*s)
    if neutral.sum()<12:return {}
    base=np.percentile(np.stack([r[neutral],g[neutral],b[neutral]]),70,axis=1)
    rr,gg,bb=r/max(1,base[0]),g/max(1,base[1]),b/max(1,base[2])
    green=(gg>rr*1.03)&(gg>bb*1.03)
    if green[center].mean()<.20:return {}
    return {'shaft_contrast':round(float(np.median(contrast)),1),'flank_redness':round(float(flank),1),'sector_contrast':round(float(gap),1)}

class FieldReader(TipReader):
    def __init__(self,release,checkpoint,device='cuda'):
        super().__init__(release,checkpoint,device)
        self.pose=self.base.model.legacy.model.primary.base.pipeline.v2
    def inspect_case(self,image):
        from pressure_disposition import interpret
        prior=self.base.inspect(image)
        prev=self.refine(image,self.resolve(image,prior))
        out=dict(prev,pressure_reader='v9-native-field')
        if out['state']!='unreadable':return out,prev
        found=None;box=out.get('box')
        if not box:
            found=overlapping_dial(image,self.pose)
            if not found:return out,prev
            box=found['box'];out.update(box=box,tile=found)
        x,y,X,Y=box;roi=image[y:Y,x:X]
        pose=self.pose.inspect_region(image,box,found['score'] if found else out.get('det_conf',1))
        if found and pose.get('points') and pose.get('tip_scatter',99)<3 and pose.get('margin_q',[-1])[0]>2:
            optics=printed_sector(roi,np.array(pose['points'])-[x,y])
            if optics:
                out.update(state='inside',reason='stable_pose_between_printed_warning_sectors',evidence=optics,points=pose['points'])
        if out['state']=='unreadable' and out.get('reason') in ('pointer_or_band_uncertain','dial_not_found'):
            optics=weak_ink(roi)
            if optics:
                margins=self.margins(image,box)
                if margins[0]<-3 and sum(v<0 for v in margins)>=12:
                    review=self.external(image,box)
                    if review['state']=='outside':
                        out.update(state='outside',reason='visible_separated_ink_and_two_readers',evidence=optics,external_review=review)
        out['inspection']=interpret(out['state'])
        if out['state']!='unreadable':out.pop('retake_reason',None)
        return out,prev
    def inspect(self,image):return self.inspect_case(image)[0]
