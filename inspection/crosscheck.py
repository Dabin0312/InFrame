"""Optional second reader for inconclusive red-face dials. Input is one BGR photograph."""
from pathlib import Path
import sys
import cv2
import numpy as np
from PIL import Image, ImageOps
import torch

PROMPT = ("Look at the physical needle TIP of this fire extinguisher pressure gauge and its green printed band. "
          "Follow the tip from the pivot. Where is the tip? Reply with exactly one word: INSIDE if it points into "
          "the green sector, OUTSIDE if it points outside the green sector, UNREADABLE if the gauge or the markings "
          "cannot be seen clearly.")

class QwenReader:
    def __init__(self, checkpoint):
        from transformers import Qwen2VLForConditionalGeneration, AutoProcessor
        self.model = Qwen2VLForConditionalGeneration.from_pretrained(str(checkpoint), torch_dtype=torch.float16, attn_implementation='sdpa').cuda().eval()
        self.processor = AutoProcessor.from_pretrained(str(checkpoint), max_pixels=448*448)
        self.prompt = self.processor.apply_chat_template([{'role':'user','content':[{'type':'image'},{'type':'text','text':PROMPT}]}], tokenize=False, add_generation_prompt=True)

    @torch.inference_mode()
    def vote(self, bgr, box):
        img = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        if box:
            x,y,X,Y = box
            pad = int(.07*max(X-x,Y-y))
            img = img.crop((max(0,x-pad),max(0,y-pad),min(img.width,X+pad),min(img.height,Y+pad)))
        img.thumbnail((448,448))
        inputs = self.processor(text=[self.prompt]*2,images=[img,ImageOps.mirror(img)],padding=True,return_tensors='pt').to('cuda')
        tokens = self.model.generate(**inputs,do_sample=False,max_new_tokens=9)
        replies = self.processor.batch_decode(tokens[:,inputs.input_ids.shape[1]:],skip_special_tokens=True)
        words = [v.lower().strip().strip('.').strip() for v in replies]
        state = words[0] if words[0]==words[1] and words[0] in ('inside','outside') else 'unreadable'
        return {'reply':replies,'state':state}

class CrosscheckReader:
    def __init__(self, release, qwen_checkpoint, device='cuda'):
        release=Path(release).resolve()
        sys.path[:0]=[str(release/'src'),str(release/'pressure-v3/code')]
        from captured_pressure import CapturedPressureReader
        self.base=CapturedPressureReader(release/'weights',device,'v9')
        self.dial_root=release/'pressure-v3/model'
        self.qwen_checkpoint=qwen_checkpoint
        self.network=self.qwen=None

    def margins(self,bgr,box,full=True):
        from foundation import GaugeFeatures
        if self.network is None:
            self.network=GaugeFeatures(self.dial_root,device='cpu')
            self.head=self.network.load_landmarks(self.dial_root/'dial-head-final.pt')
        x,y,X,Y=box
        h,w=bgr.shape[:2]
        evidence=[]
        for pad in ((0,.05,.10) if full else (0,)):
            p=round(pad*max(X-x,Y-y))
            roi=bgr[max(0,y-p):min(h,Y+p),max(0,x-p):min(w,X+p)]
            height,width=roi.shape[:2]
            for mirror in ((False,True) if full else (False,)):
                for angle in ((0,-12,12) if full else (0,)):
                    matrix=cv2.getRotationMatrix2D(((width-1)/2,(height-1)/2), angle, 1)
                    view=cv2.warpAffine(roi,matrix,(width,height),borderMode=cv2.BORDER_REPLICATE)
                    if mirror:view=cv2.flip(view,1)
                    arr=np.array(Image.fromarray(cv2.cvtColor(view,cv2.COLOR_BGR2RGB)).resize((512,512),Image.Resampling.LANCZOS))
                    pixels=torch.from_numpy(arr).permute(2,0,1)[None].float()/127.5-1
                    with torch.inference_mode():
                        features=self.network.encoder(pixel_values=pixels).last_hidden_state
                        pts=self.network.landmark_positions(self.head(features.half().float()))[0]*[width,height]
                    vec=pts[1:]-pts[0]
                    tip,lo,hi=np.arctan2(vec[:,1],vec[:,0])
                    wrap=lambda a:(a+np.pi)%(2*np.pi)-np.pi
                    half=wrap(hi-lo)/2
                    margin=float(np.degrees(abs(half)-abs(wrap(tip-lo-half))))
                    evidence.append(margin)
        return evidence

    def external(self,image,box):
        if self.qwen is None:self.qwen=QwenReader(self.qwen_checkpoint)
        return self.qwen.vote(image,box)

    def resolve(self,image,base,review=None):
        from pressure_disposition import interpret
        from evidence_view import view_evidence
        result=dict(base,pressure_reader='v9-crosscheck',original_state=base['state'])
        box=base.get('box')
        if base['state']!='unreadable' or base.get('reason')!='tip_and_ink_disagree' or not box:return result
        q=view_evidence(image,box)
        result['preview']=q
        if q['size']<48 or q['band']<.6 or q['needle']<.35 or q['joint']<.32 or q['glare']>.15:return result
        margins=self.margins(image,box)
        result['margins_deg']=margins
        if margins[0]>=-8 or sum(m<0 for m in margins)<12:return result
        review=self.external(image,box) if review is None else review
        result['external_review']=review
        if review['state']=='outside':
            result.update(state='outside',reason='outside_crosschecked',method='landmark_consensus_and_qwen',inspection=interpret('outside'))
            result.pop('retake_reason',None)
        return result

    def inspect(self,image):
        return self.resolve(image,self.base.inspect(image))
