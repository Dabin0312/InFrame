import hashlib,cv2,numpy as np,json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
root=Path('/work/inframe-ovsegdt/inspection-release')
photos=list(Path('images').glob('*'))
suffixes=('.png','.jpg','.jpeg','.webp','.jpx')
patterns=('pressure-v*/originals','pressure-v7/confirm-frames','pressure-v7/unseen','pressure-v7/school-audit','pressure-v8/frames','pressure-field','active-inspection/real-views','active-inspection/labs','active-inspection/field','active-inspection/second-field','retake-study/originals','evidence/public','evidence/holdout')
paths={p for pattern in patterns for d in root.glob(pattern) for p in d.rglob('*') if p.suffix.lower() in suffixes}
paths.update(Path('/experiment/paired/images').glob('*'))
paths.update(Path("/experiment/dial23/field/images").glob("*")); paths.update(Path("/experiment/dial23/unseen/images").glob("*"))
for row in json.loads((root/'active-inspection/development-crops.json').read_text()):paths.add(root/row['image'])
def feat(p):
 im=cv2.imread(str(p),0)
 if im is None:return None
 im=cv2.resize(im,None,fx=400/max(im.shape),fy=400/max(im.shape));kp,desc=cv2.SIFT_create(nfeatures=500).detectAndCompute(im,None)
 return np.array([x.pt for x in kp]),desc
cv2.setNumThreads(1); prior={hashlib.sha256(p.read_bytes()).hexdigest():p for p in sorted(paths) if p.is_file()};keep=list(prior.values())+photos
with ThreadPoolExecutor(6) as ex:features=dict(zip(keep,ex.map(feat,keep)))
def compare(p):
 a,aa=features[p];found=[]
 for other,ft in features.items():
  if other==p or ft is None:continue
  b,bb=ft
  if aa is None or bb is None or len(bb)<2:continue
  matches=[m[0] for m in cv2.BFMatcher().knnMatch(aa,bb,k=2) if len(m)==2 and m[0].distance<.71*m[1].distance]
  reverse={m[0].queryIdx:m[0].trainIdx for m in cv2.BFMatcher().knnMatch(bb,aa,k=2) if len(m)==2 and m[0].distance<.76*m[1].distance} if len(matches)>=14 else {}
  matches=[m for m in matches if reverse.get(m.trainIdx)==m.queryIdx]
  if len(matches)<14:continue
  h,ok=cv2.estimateAffinePartial2D(a[[m.queryIdx for m in matches]],b[[m.trainIdx for m in matches]],ransacReprojThreshold=3)
  if h is not None and ok.sum()>=14:found.append([int(ok.sum()),str(other)])
 return {'exact':str(prior.get(hashlib.sha256(p.read_bytes()).hexdigest(),'')),'matches':sorted(found,reverse=True)[:10]}
res={'archive_images':len(prior),'matches':{p.name:compare(p) for p in photos}}
Path('field-dedup.json').write_text(json.dumps(res,indent=2));print(res)
