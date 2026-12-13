"""Four paired methods, one native photo. Input here contains no reference labels."""
import hashlib,json,sys
from pathlib import Path
import cv2,torch
sys.path.insert(0,'/experiment/dial23')
from ring_reader import RingReader
from ogr_adapter import PublishedPointer
r=RingReader(Path('/work/inframe-ovsegdt/inspection-release'),Path('/experiment/model'))
torch.set_num_threads(3);cv2.setNumThreads(1)
ogr=PublishedPointer(Path("/work/inframe-ovsegdt/inspection-release"))
casefile=Path(sys.argv[1]);outpath=Path(sys.argv[2]);out=[]
for case in json.loads(casefile.read_text()):
    f=Path(case['image']);assert hashlib.sha256(f.read_bytes()).hexdigest()==case['sha256']
    image=cv2.imread(str(f));assert image is not None
    final,first,previous=r.inspect_all(image);box=final.get('box')
    review=r.external(image,box)
    margins=r.margins(image,box,full=False) if box else []
    head=('inside' if margins[0]>=0 else 'outside') if margins else 'unreadable'
    out.append(dict(id=case['id'],box=box,head=head,margin=margins,qwen2=review,qwen2_full=r.external(image,None) if box else review,
                    specialist=ogr.inspect(image,box),first=first['state'],before=previous['state'],before_reason=previous.get('reason'),final=final['state'],reason=final.get('reason'),
                    evidence=final.get('evidence'),tile=final.get('tile')))
    outpath.write_text(json.dumps(out,indent=2));print(case['id'],previous['state'],final['state'],flush=True)
