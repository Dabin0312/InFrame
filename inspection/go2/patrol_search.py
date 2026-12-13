"""A full-frame body proposal for navigation. Pressure decisions use the unchanged v9 weights."""
from pathlib import Path
import cv2
import numpy as np
import torch
from PIL import Image
from transformers import AutoProcessor,AutoModelForZeroShotObjectDetection

class SearchDetector:
    def __init__(self,body,weights):
        self.body=body
        self.processor=AutoProcessor.from_pretrained(weights,local_files_only=True)
        self.model=AutoModelForZeroShotObjectDetection.from_pretrained(weights,local_files_only=True).eval()
    def boxes(self,image):
        boxes=self.body.boxes(image)
        if boxes:return boxes,'body_onnx'
        h,w=image.shape[:2]
        im=Image.fromarray(cv2.cvtColor(cv2.resize(image,(960,round(h*960/w))),cv2.COLOR_BGR2RGB))
        batch=self.processor(images=im,text='a fire extinguisher.',return_tensors='pt',size={'shortest_edge':480,'longest_edge':850})
        with torch.inference_mode():out=self.model(**batch)
        res=self.processor.post_process_grounded_object_detection(out,batch.input_ids,box_threshold=.65,text_threshold=.22,target_sizes=[(h,w)])[0]
        boxes=[]
        for b,s in zip(res['boxes'].tolist(),res['scores'].tolist()):
            # Cropped slivers along a frame edge are re-observed at the next wall scan.
            if min(b[2]-b[0],b[3]-b[1])<.025*min(h,w):continue
            boxes.append([*b,s])
        return boxes,'grounding_dino'
