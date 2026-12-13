"""Adapt the authors' published, frozen pointer head to a pressure-range decision.
The original model predicts the ends of the entire scale, not the green band.
"""
import cv2
import numpy as np
from pathlib import Path

class PublishedPointer:
    def __init__(self,root):
        from foundation import GaugeFeatures
        self.net=GaugeFeatures(root/'pressure-v3/model',device='cpu')
        self.net.heads=[]
    def inspect(self,image,box):
        if not box:return 'unreadable'
        x,y,X,Y=box
        if min(X-x,Y-y)<20:return 'unreadable'
        boxes,marks,_=self.net.measure(image,box)
        yy,xx=np.indices((Y-y,X-x))
        b,g,r=cv2.split(image[y:Y,x:X].astype(float))
        votes=[]
        for bounds,points in zip(boxes,marks):
            l,t,L,T=bounds
            pivot,tip=points[2:4]*[L-l,T-t]+[l-x,t-y]
            dx=xx-pivot[0];dy=yy-pivot[1];radius=np.hypot(dx,dy)
            length=np.linalg.norm(tip-pivot)
            if length<.12*min(X-x,Y-y):continue
            green=(g>r*1.08+2)&(g>b*1.04+2)&(radius>.55*length)&(radius<1.65*length)
            if green.sum()<max(5,.0008*green.size):continue
            directions=np.arctan2(dy[green],dx[green]);mean=np.exp(1j*directions).mean()
            if abs(mean)<.88:continue
            rel=np.rad2deg(np.angle(np.exp(1j*(directions-np.angle(mean)))))
            lo,hi=np.percentile(rel,[5,95])
            if not 4<hi-lo<100:continue
            theta=np.arctan2(*(tip-pivot)[::-1])
            a=np.degrees(np.angle(np.exp(1j*(theta-np.angle(mean)))))
            votes.append('inside' if lo<=a<=hi else 'outside')
        for k in ('inside','outside'):
            if votes.count(k)>=3:return k
        return 'unreadable'
