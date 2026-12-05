"""Camera-quality preview and housing registration from the InFrame v8/v9 inspection pipeline."""
import math
import cv2
import numpy as np

def view_evidence(image, box):
    """A cheap preview, independent of the pressure class and any future RGB."""
    missing = dict(joint=0., band=0., needle=0., glare=0., glare_side=0, size=0)
    if not box:
        return missing
    x, y, X, Y = map(int, box)
    roi = image[max(y, 0):Y, max(x, 0):X]
    if roi.size == 0 or min(roi.shape[:2]) < 9:
        return missing
    h, w = roi.shape[:2]
    # Cap preview resolution. All length scores still use native pixels.
    small = cv2.resize(roi,(96,96),interpolation=cv2.INTER_AREA if min(w,h)>96 else cv2.INTER_LINEAR)
    b,g,r = cv2.split(small.astype(np.float32))
    yy,xx = np.indices(g.shape)
    dist = np.hypot(xx-47.5,yy-47.5)
    annulus = (dist>19)&(dist<44)
    green = (g>r+3)&(g>b+2)&(g>32)&annulus
    band = min(1.,green.sum()/100.)
    gray = cv2.cvtColor(small,cv2.COLOR_BGR2GRAY)
    angles=np.linspace(0,2*np.pi,120,endpoint=False)[:,None]
    radii=np.arange(11,37)[None,:]
    u=47.5+np.cos(angles)*radii;v=47.5+np.sin(angles)*radii
    def sample(a,x,y):
        return a[np.rint(y).astype(int).clip(0,95),np.rint(x).astype(int).clip(0,95)]
    mid=sample(gray.astype(float),u,v)
    a=sample(gray.astype(float),u+3*np.sin(angles),v-3*np.cos(angles))
    c=sample(gray.astype(float),u-3*np.sin(angles),v+3*np.cos(angles))
    stroke=np.maximum(np.minimum(a-mid,c-mid),np.minimum(mid-a,mid-c))
    warm=(r-b>17)&(g-b>7)&(r-g<1.9*(g-b))&(r>70)
    lines=(stroke>8)|sample(warm,u,v)
    # Require a persistent shaft and a supported distal segment in the same direction.
    needle=float(np.max(np.minimum(lines[:,:18].mean(1),lines[:,15:].mean(1))))
    glare=(np.minimum.reduce([b,g,r])>242)&annulus
    glare_amount=glare.sum()/annulus.sum()
    side=int(np.sign(np.median(xx[glare])-47.5)) if glare_amount>.10 else 0
    sharp=min(1.,math.sqrt(cv2.Laplacian(gray,cv2.CV_32F).var())/19.)
    joint=min(band,needle)*sharp*(1-glare_amount)*min(1.,min(h,w)/63)*min(h,w)/max(h,w)
    return dict(joint=round(float(joint),4),band=round(float(band),3),needle=round(needle,3),
                glare=round(float(glare_amount),3),glare_side=side,size=min(h,w))


def keypoints(gray, cap=4500):
    return cv2.SIFT_create(nfeatures=cap,contrastThreshold=.018).detectAndCompute(gray,None)

class DialReference:
    def __init__(self, image, reading):
        x,y,X,Y=reading['box'];size=max(X-x,Y-y)
        self.box=[x,y,X,Y]
        xa,ya=max(0,int(x-size)),max(0,int(y-size));xb,yb=min(image.shape[1],int(X+size)),min(image.shape[0],int(Y+size))
        self.gray=cv2.cvtColor(image[ya:yb,xa:xb],cv2.COLOR_BGR2GRAY)
        kp,ds=keypoints(self.gray,1600)
        self.kp=np.array([k.pt for k in kp],np.float32).reshape(-1,2)+[xa,ya];self.ds=ds
        if ds is not None:
            # Register casing and surroundings. Feature patches centred on the
            # moving pointer must not vote for instrument identity.
            pivot,tip=np.float32(reading['points'][:2]);axis=tip-pivot
            frac=np.clip(((self.kp-pivot)@axis)/max(1,float(axis@axis)),0,1)
            keep=np.linalg.norm(self.kp-pivot-frac[:,None]*axis,axis=1)>size*.07
            self.kp,self.ds=self.kp[keep],self.ds[keep]

    def locate(self,image):
        g=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
        points,desc=keypoints(g)
        if self.ds is None or len(self.ds)<8 or desc is None or len(desc)<2:return None
        dest=np.array([k.pt for k in points],np.float32)
        matches=[a for a,b in cv2.BFMatcher().knnMatch(self.ds,desc,k=2) if a.distance<.73*b.distance]
        if len(matches)<8:return None
        a=np.float32([self.kp[m.queryIdx] for m in matches]);b=np.float32([dest[m.trainIdx] for m in matches])
        H,inliers=cv2.findHomography(a,b,cv2.RANSAC,2.8,maxIters=1800)
        if H is None or int(inliers.sum())<8:return None
        x,y,X,Y=self.box;size=min(X-x,Y-y)
        good=a[inliers.ravel().astype(bool)]
        if np.min(np.ptp(good,axis=0))<size*.40:return None
        corners=np.float32([[x,y],[X,y],[X,Y],[x,Y]])
        warp=lambda pts:cv2.perspectiveTransform(np.float32(pts)[None],H)[0]
        outline=warp(corners)
        if not cv2.isContourConvex(outline) or cv2.contourArea(outline,oriented=True)<=0:return None
        sides=np.linalg.norm(outline-np.roll(outline,1,axis=0),axis=1)
        if sides.min()<24 or sides.max()>size*3.1 or sides.max()>sides.min()*2.1:return None
        if np.any(outline<0) or np.any(outline>np.array([image.shape[1]-1,image.shape[0]-1])):return None
        fit=warp(a)[inliers.ravel().astype(bool)]-b[inliers.ravel().astype(bool)]
        lower=outline.min(0);upper=outline.max(0)
        return dict(box=np.r_[np.floor(lower),np.ceil(upper)].astype(int).tolist(),H=H,inliers=int(inliers.sum()),residual=float(np.median(np.linalg.norm(fit,axis=1))))


