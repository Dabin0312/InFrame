import json,sys
from pathlib import Path
from PIL import Image,ImageOps
from mlx_vlm import load,generate
from mlx_vlm.prompt_utils import apply_chat_template
from mlx_vlm.utils import load_config
from tempfile import TemporaryDirectory
p=Path(__file__).resolve().parents[1];root=p.parent.parent
checkpoint=str(p/'qwen3-mlx')
model,processor=load(checkpoint);config=load_config(checkpoint)
prompt=("Look at the physical needle TIP of this fire extinguisher pressure gauge and its green printed band. "
        "Follow the tip from the pivot. Where is the tip? Reply with exactly one word: INSIDE if it points into "
        "the green sector, OUTSIDE if it points outside the green sector, UNREADABLE if the gauge or the markings "
        "cannot be seen clearly.")
chat=apply_chat_template(processor,config,prompt,num_images=1)
def get_votes(im,d):
    replies=[]
    for j,view in enumerate((im,ImageOps.mirror(im))):
        f=Path(d)/('g%d.png'%j);view.save(f)
        reply=generate(model,processor,prompt=chat,image=[str(f)],temperature=0,max_tokens=9,verbose=False).text.strip().lower().strip('.')
        replies.append(reply)
    return dict(reply=replies,state=replies[0] if replies[0]==replies[1] and replies[0] in ('inside','outside') else 'unreadable')
rows=json.loads(Path(sys.argv[1]).read_text())
out=[]
with TemporaryDirectory() as scratch:
 for row in rows:
    im=ImageOps.exif_transpose(Image.open(root/row['local'])).convert('RGB')
    # Match OpenCV EXIF orientation, integer crop and 7% padding in Qwen2.
    box=row.get('box');whole=im.copy();whole.thumbnail((448,448))
    if box:
        x,y,X,Y=box;pad=int(.07*max(X-x,Y-y));im=im.crop((max(0,x-pad),max(0,y-pad),min(im.width,X+pad),min(im.height,Y+pad)))
    im.thumbnail((448,448))
    result=get_votes(im,scratch)
    out.append(dict(id=row['id'],roi=result,full=get_votes(whole,scratch) if box else result))
    Path(sys.argv[2]).write_text(json.dumps(out,indent=2));print(row['id'],out[-1],flush=True)
