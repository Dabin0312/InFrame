"""Single-photo browser reader. Inputs are RGB pixels; outputs refer to the displayed image."""
import json

import cv2
import numpy as np

from view_pair import DialReference, view_evidence
from dial import read_crop
from face_geometry import read_amber
from native_pigment import radial_read
from silver_sector import silver_read
from rim_pointer import rim_read
from web_pose import inspect_region

SIZE = 512
net = cv2.dnn.readNetFromONNX("dial-detector.onnx")


def locate(image):
    height, width = image.shape[:2]
    scale = SIZE / max(width, height)
    w, h = round(width * scale), round(height * scale)
    x, y = (SIZE - w) // 2, (SIZE - h) // 2
    padded = np.full((SIZE, SIZE, 3), 114, np.uint8)
    padded[y:y+h, x:x+w] = cv2.resize(image, (w, h))
    net.setInput(cv2.dnn.blobFromImage(padded, 1/255., swapRB=True))
    rows = net.forward()[0].T
    rows = rows[rows[:, 4] >= .35]
    if not len(rows):
        return []
    corners = rows[:, :4].copy()
    corners[:, :2] -= corners[:, 2:] / 2
    keep = cv2.dnn.NMSBoxes(corners.tolist(), rows[:, 4].tolist(), .35, .45)
    boxes = []
    for index in np.asarray(keep).reshape(-1):
        left, top, bw, bh = corners[index]
        box = np.rint((np.array([left, top, left+bw, top+bh]) - [x,y,x,y])/scale).astype(int)
        boxes.append((np.clip(box, [0,0,0,0], [width,height,width,height]).tolist(), float(rows[index,4])))
    return boxes


def inspect_bgr(image):
    boxes = locate(image)
    if not boxes:
        return dict(state="unreadable", reason="no_dial")
    if len(boxes) > 1:
        return dict(state="unreadable", reason="multiple", boxes=[box for box,_ in boxes])
    box, confidence = boxes[0]
    result = inspect_box(image, box, confidence)
    if result["state"] == "unreadable":
        result["quality"] = view_evidence(image, box)
    return result


def inspect_box(image, box, confidence):
    x,y,X,Y = box
    wh = np.array([X-x,Y-y])
    if min(wh) < 40:
        return dict(state="unreadable", reason="small", box=box)
    if min(wh) / max(wh) < .62:
        return dict(state="unreadable", reason="oblique", box=box)
    crop=image[y:Y,x:X]
    candidates=[]
    # Each branch must measure the pointer and the manufacturer's marked sector.
    for read in (silver_read,radial_read):
        candidate=read(image,box)
        if candidate:
            candidates.append((candidate['state'],candidate['points'],candidate['method']))
    rim = rim_read(image, box)
    if rim and rim['state'] in ('inside', 'outside'):
        candidates.append((rim['state'], rim['points'], 'rim'))
    amber=read_amber(crop,[48,48])
    if amber.get('state') in ('inside','outside') and abs(amber['margin'])>=4 and amber['shaft_lead']>.24:
        points=np.asarray(amber['points'])*wh+[x,y]
        candidates.append((amber['state'],points.tolist(),'amber'))
    dark=read_crop(crop)
    if dark['state']!='unreadable':
        px,py=dark['pivot']
        if .26<px<.74 and .36<py<.81:
            points=np.asarray([dark['pivot'],dark['tip']])*wh+[x,y]
            candidates.append((dark['state'],points.tolist(),'photometric'))
    pose = inspect_region(image, box, confidence)
    if pose['state'] in ('inside','outside'):
        # Require measured ink/shaft evidence for a standalone field reading.
        if pose['reason'] in ('measured_shaft_and_sector','amber_tip_inside_observed_band',
                              'amber_tip_outside_observed_band','dark_pointer_inside_green'):
            candidates.append((pose['state'],pose['points'],'landmarks'))
        elif any(c[0] != pose['state'] for c in candidates):
            return dict(state="unreadable",reason="conflict",box=box)
    if len({c[0] for c in candidates})>1:
        return dict(state="unreadable",reason="conflict",box=box)
    if not candidates:
        return dict(state="unreadable",reason="unclear",box=box)
    state,points,method=candidates[0]
    return dict(state=state,reason=method,box=box,points=points)


def inspect_rgba(buffer, width, height):
    rgba=np.frombuffer(buffer.to_py(),dtype=np.uint8).reshape(height,width,4)
    return json.dumps(inspect_bgr(cv2.cvtColor(rgba,cv2.COLOR_RGBA2BGR)))

def revisit_rgba(buffer, width, height, previous_json, reference_buffer, ref_w, ref_h, reference_json):
    previous, reference = json.loads(previous_json), json.loads(reference_json)
    if previous['reason'] not in ('no_dial', 'small', 'unclear', 'oblique', 'multiple') or not reference.get('points'):
        return 'null'
    def bgr(buf, w, h):
        return cv2.cvtColor(np.frombuffer(buf.to_py(), dtype=np.uint8).reshape(h,w,4), cv2.COLOR_RGBA2BGR)
    target = bgr(buffer, width, height)
    match = DialReference(bgr(reference_buffer, ref_w, ref_h), reference).locate(target)
    if not match or match['inliers'] < 12 or match['residual'] > 2:
        return 'null'
    prior_boxes = previous.get('boxes') or ([previous['box']] if previous.get('box') else [])
    if prior_boxes:
        a,b,A,B = match['box']
        def overlap_ratio(box):
            x,y,X,Y = box
            overlap = max(0,min(X,A)-max(x,a))*max(0,min(Y,B)-max(y,b))
            union = (X-x)*(Y-y) + (A-a)*(B-b) - overlap
            return overlap / max(union, 1)
        if sum(overlap_ratio(box) >= .35 for box in prior_boxes) != 1:
            return 'null'
    # Only the box is transferred. Measure needle and both band ends in the held image itself.
    fresh = inspect_box(target, match['box'], .5)
    if fresh['state'] == 'unreadable' or len(fresh.get('points', [])) != 4:
        return 'null'
    return json.dumps(dict(fresh, registered=True, inliers=match['inliers']))
