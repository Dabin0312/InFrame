"""Trinary map-server grid, metric footprint, reachable wall inspection poses."""
import heapq
import math
from pathlib import Path
import cv2
import numpy as np
import yaml
from scipy.ndimage import distance_transform_edt

def unit(a):
    return np.array([math.cos(a), math.sin(a)])

def wrap(a):
    return math.atan2(math.sin(a), math.cos(a))

class PatrolMap:
    def __init__(self, path, radius=.36):
        p = Path(path)
        cfg = yaml.safe_load(p.read_text())
        if cfg.get('mode','trinary') != 'trinary':
            raise ValueError('trinary occupancy map required')
        self.yaml_path=p
        self.image=cv2.imread(str(p.parent/cfg['image']),cv2.IMREAD_GRAYSCALE)
        if self.image is None: raise ValueError('unreadable map image')
        self.res=float(cfg['resolution']); self.origin=np.asarray(cfg['origin'], float)
        yaw=self.origin[2]
        self.rot=np.array([[math.cos(yaw),-math.sin(yaw)],[math.sin(yaw),math.cos(yaw)]])
        v=self.image[::-1].astype(float)/255
        occ=v if int(cfg.get('negate',0)) else 1-v
        self.wall=occ>cfg['occupied_thresh']
        free=occ<cfg['free_thresh']
        self.free=free
        self.safe=distance_transform_edt(np.pad(free,1))[1:-1,1:-1]*self.res>radius
    def cell(self,xy):
        x,y=np.floor(self.rot.T@(np.asarray(xy)-self.origin[:2])/self.res).astype(int)
        return int(y),int(x)
    def point(self,cell):
        y,x=cell
        return self.origin[:2]+self.rot@((np.array([x,y])+.5)*self.res)
    def valid(self,c):
        y,x=c
        return 0<=y<self.safe.shape[0] and 0<=x<self.safe.shape[1]
    def clear(self,xy):
        c=self.cell(xy);return self.valid(c) and self.safe[c]
    def wall_hit(self,xy,yaw,limit=4):
        for dist in np.arange(self.res/2,limit,self.res/2):
            p=xy+unit(yaw)*dist;c=self.cell(p)
            if not self.valid(c):return None
            if self.wall[c]:return p
            if not self.free[c]:return None
        return None
    def segment(self,a,b):
        return all(self.clear(v) for v in np.linspace(a,b,2+int(np.linalg.norm(b-a)/(.4*self.res))))
    def path(self,a,b):
        a,b=np.asarray(a),np.asarray(b)
        if not(self.clear(a) and self.clear(b)):return []
        if self.segment(a,b):return [b]
        s,t=self.cell(a),self.cell(b); queue=[(0,s)]; parent={s:None};g={s:0}
        while queue:
            _,c=heapq.heappop(queue)
            if c==t:break
            for dy,dx in ((-1,0),(1,0),(0,-1),(0,1)):
                n=(c[0]+dy,c[1]+dx)
                if not self.valid(n) or not self.safe[n] or g[c]+1>=g.get(n,float('inf')):continue
                g[n]=g[c]+1;parent[n]=c;heapq.heappush(queue,(g[n]+abs(n[0]-t[0])+abs(n[1]-t[1]),n))
        if t not in parent:return []
        chain=[];c=t
        while c!=s:chain.append(self.point(c));c=parent[c]
        chain.reverse();chain.append(b);out=[];cur=a
        while chain:
            i=len(chain)-1
            while i>0 and not self.segment(cur,chain[i]):i-=1
            cur=chain[i];out.append(cur);chain=chain[i+1:]
        return out
    def stations(self,start):
        # Only connected, mapped free floor; unknown cells never count as observed walls.
        _,labels=cv2.connectedComponents(self.safe.astype('uint8'),connectivity=4)
        if not self.clear(start):raise ValueError('initial pose outside footprint-safe map')
        connected=labels==labels[self.cell(start)]
        step=max(1,round(.65/self.res));poses=[]
        ys,xs=np.where(connected)
        for y in range(min(ys),max(ys)+1,step):
            for x in range(min(xs),max(xs)+1,step):
                if not connected[y,x]:continue
                point=self.point((y,x))
                for k in range(4):
                    yaw=self.origin[2]+k*math.pi/2;hit=self.wall_hit(point,yaw,1.95)
                    if hit is None or not 1.10<=np.linalg.norm(hit-point)<=1.85:continue
                    if any(abs(wrap(yaw-a))<.1 and np.linalg.norm(hit-h)<.58 for _,a,h in poses):continue
                    poses.append((point,yaw,hit))
        pos=np.array(start);heading=0;ordered=[]
        while poses:
            i=min(range(len(poses)),key=lambda j:np.linalg.norm(poses[j][0]-pos)+.42*abs(wrap(poses[j][1]-heading)))
            pos,heading,_=poses.pop(i);ordered.append((pos,heading))
        return ordered
