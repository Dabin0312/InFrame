"""Show the photographed gauge and explicitly labelled service-life date for one asset."""
import calendar
from datetime import date, datetime
from functools import lru_cache
from html import escape
from pathlib import Path
import json
import re
from urllib.parse import quote

import cv2
import numpy as np
from photo import write_json

HERE = Path(__file__).resolve().parent
HEADINGS = ('내용연한','내용연수만료','사용기한','유효기한','교체기한','유효기간만료','expirationdate','expirydate','useby')
DATE = re.compile(r'(?<!\d)((?:19|20|21)\d{2})(?:년|[./-])(\d{1,2})(?:(?:월|[./-])(\d{1,2})일?|월)?(?!\d)')
PRESSURE = {'inside':'표시 범위 안','outside':'표시 범위 밖','review':'판독 보류','pending':'판독 보류'}
LIFE = {'current':'표기 기한 이내','expired':'표기 기한 경과','unreadable':'판독 보류','conflict':'사진 간 표기 불일치'}


@lru_cache(maxsize=1)
def ocr():
    from rapidocr import RapidOCR, LangRec, OCRVersion
    return RapidOCR(params={'Rec.lang_type':LangRec.KOREAN,'Rec.ocr_version':OCRVersion.PPOCRV5,
        'Rec.model_path':str(HERE/'label-model/korean_PP-OCRv5_rec_mobile.onnx'),
        'EngineConfig.onnxruntime.intra_op_num_threads':2,'EngineConfig.onnxruntime.inter_op_num_threads':1})


@lru_cache(maxsize=1)
def dial_locator():
    from ultralytics import YOLO
    return YOLO(str(HERE/'v9/weights/pressure-dial.pt'))


def clean(text):
    return re.sub(r'\s+', '',text).lower()


def marked(text):
    return any(k in clean(text) for k in HEADINGS)


def date_in(text):
    hits=list(DATE.finditer(clean(text)))
    if len(hits)!=1:return None
    year,month,day=hits[0].groups()
    try:
        value=date(int(year),int(month),int(day or '1'))
    except ValueError:return None
    return value.isoformat() if day else value.strftime('%Y-%m')


def is_elapsed(value, today):
    if len(value)==7:
        year,month=map(int,value.split('-'))
        end=date(year,month,calendar.monthrange(year,month)[1])
    else:end=date.fromisoformat(value)
    return today>end


def textlines(image):
    out=ocr()(image,use_det=True,use_cls=True,use_rec=True)
    if getattr(out,'boxes',None) is None:return []
    return [(s,float(score),np.asarray(box).round().astype(int)) for s,score,box in zip(out.txts,out.scores,out.boxes)]


def paper_views(im):
    # Undo the vertical bow of a light printed sheet wrapped around a cylinder.
    hsv=cv2.cvtColor(im,cv2.COLOR_BGR2HSV)
    white=((hsv[:,:,1]<72)&(hsv[:,:,2]>120)).astype('uint8')
    white=cv2.morphologyEx(white,cv2.MORPH_CLOSE,np.ones((13,13),'uint8'))
    contours,_=cv2.findContours(white,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    for contour in sorted(contours,key=cv2.contourArea,reverse=True)[:5]:
        x,y,width,height=cv2.boundingRect(contour)
        if width<max(.8*height,90) or height<35:continue
        mask=np.zeros((height,width),np.uint8)
        cv2.drawContours(mask,[(contour-[x,y]).astype('int32')],-1,1,-1)
        top=mask.argmax(0);bottom=height-1-mask[::-1].argmax(0)
        good=np.where((bottom-top)>.43*height)[0]
        if len(good)<60:continue
        xs=np.arange(good[0],good[-1]+1)
        top=np.interp(xs,good,top[good]);bottom=np.interp(xs,good,bottom[good])
        h=int(np.median(bottom-top))
        row,col=np.mgrid[:h,:len(xs)]
        source_y=y+top+row*(bottom-top)/max(1,h-1)
        yield cv2.remap(im,(x+xs[0]+col).astype('float32'),source_y.astype('float32'),cv2.INTER_LINEAR)


def upright_heading(im, polygon):
    """Read the detected header in its photographed orientation above an upright date."""
    pts=np.asarray(polygon,dtype=np.float32)
    width=round(max(np.linalg.norm(pts[0]-pts[1]),np.linalg.norm(pts[3]-pts[2])))
    height=round(max(np.linalg.norm(pts[0]-pts[3]),np.linalg.norm(pts[1]-pts[2])))
    if width<10 or height<8:return None
    dest=np.float32([[0,0],[width-1,0],[width-1,height-1],[0,height-1]])
    patch=cv2.warpPerspective(im,cv2.getPerspectiveTransform(pts,dest),(width,height))
    result=ocr()(patch,use_det=False,use_cls=False)
    if result.txts and result.scores[0]>=.95 and clean(result.txts[0]) in HEADINGS:
        return result.txts[0]
    return None


def printed_dates(im):
    rows=textlines(im);found=[]
    for text,score,polygon in rows:
        value=date_in(text)
        if not value or score<.85 or any(k in clean(text) for k in ('제조','제작','manufactur')):continue
        x,y=polygon.min(0);right,bottom=polygon.max(0)
        w,h=right-x,bottom-y
        if min(w,h)<5:continue
        boxes=[polygon];heading=text if marked(text) else None
        if not heading:
            # A heading immediately above or on the same line to the left.
            for title,confidence,q in rows:
                if date_in(title):continue
                a,b=q.min(0);c,d=q.max(0)
                above=(min(c,right)-max(a,x)>.35*min(w,c-a) and -.22*h<=y-d<=1.25*h)
                left=(min(d,bottom)-max(b,y)>.35*min(h,d-b) and -.1*w<=x-c<=.65*w)
                if above or left:
                    label=title if confidence>=.83 and marked(title) else None
                    if label is None and confidence<.83:label=upright_heading(im,q)
                    if label:
                        boxes.append(q);heading=label;break
        if not heading:
            # Widely spaced headings sometimes get fragmented by the text detector.
            x0=max(0,int(x+.13*w));x1=min(im.shape[1],int(right-.13*w))
            y0=max(0,int(y-1.15*h));y1=min(im.shape[0],int(y+.06*h))
            if x1>x0 and y1-y0>=9:
                rec=ocr()(im[y0:y1,x0:x1],use_det=False,use_cls=False)
                if rec.txts and rec.scores[0]>=.88 and clean(rec.txts[0]).strip('‘’“”\'".,') in HEADINGS:
                    heading=rec.txts[0];boxes.append(np.array([[x0,y0],[x1,y1]]))
        if heading:
            points=np.concatenate(boxes)
            a,b=np.maximum(points.min(0)-4,0);c,d=points.max(0)+5
            found.append((value,heading,text,im[b:d,a:c].copy()))
    return found


def read_label(image):
    h,w=image.shape[:2];factor=min(1.,1720/max(h,w))
    im=cv2.resize(image,None,fx=factor,fy=factor,interpolation=cv2.INTER_AREA) if factor<1 else image
    found=printed_dates(im)
    if not found:
        for view in paper_views(im):
            found.extend(printed_dates(view))
    return found


def gauge_crop(image,reading):
    box=reading.get('box')
    if not box:
        out=dial_locator().predict(image,imgsz=640,device='cpu',conf=.45,verbose=False)[0]
        if len(out.boxes)!=1:return None
        box=out.boxes.xyxy[0].tolist()
    x,y,X,Y=np.rint(box).astype(int);h,w=image.shape[:2]
    px=max(3,int(.035*(X-x)));py=max(3,int(.035*(Y-y)))
    patch=image[max(0,y-py):min(h,Y+py),max(0,x-px):min(w,X+px)]
    return patch.copy() if patch.size else None


def outcome(pressure,life):
    if pressure=='outside' or life=='expired':return 'outside'
    return 'inside' if pressure=='inside' and life=='current' else 'review'


def write_fields(folder, asset, pressure, inputs, today=None):
    """inputs are (path below folder, pressure reading) for the same confirmed device."""
    today=today or date.today();folder=Path(folder);observed={};dial=None;date_source=None
    for source,reading in inputs:
        if reading.get('reason') in ('ambiguous_asset','unmatched_gauge'):continue
        im=cv2.imread(str(folder/source))
        if im is None:raise OSError(str(folder/source))
        if dial is None:
            patch=gauge_crop(im,reading)
            if patch is not None:
                if not cv2.imwrite(str(folder/'gauge-view.jpg'),patch):raise OSError('gauge-view.jpg')
                dial=source
        for value,heading,text,patch in read_label(im):
            if value not in observed:
                filename='label-'+value+'.png'
                if not cv2.imwrite(str(folder/filename),patch):raise OSError(filename)
                observed[value]=dict(value=value,heading=heading,text=text,source=source,image=filename)
    values=list(observed)
    life='unreadable'
    if len(values)>1:life='conflict'
    elif values:life='expired' if is_elapsed(values[0],today) else 'current'
    status=outcome(pressure,life)
    fields=dict(asset=asset,as_of=today.isoformat(),pressure=pressure,gauge_source=dial,
                expiry_state=life,dates=list(observed.values()),queue=status,alert=status=='outside')
    write_json(folder/'inspection-fields.json',fields)
    parts=[f'<h2>압력계 · {PRESSURE.get(pressure,"판독 보류")}</h2>']
    if dial:parts.append(f'<a href="{escape(quote(dial),quote=True)}"><img src="gauge-view.jpg" alt="압력계 원본 확대"></a>')
    parts.append(f'<h2>내용연한 · {LIFE[life]}</h2>')
    for record in observed.values():
        parts.append(f'<p>{record["value"]}</p><a href="{escape(quote(record["source"]),quote=True)}"><img src="{record["image"]}" alt="내용연한 표기"></a>')
    if not values:parts.append('<p>내용연한 문구와 날짜가 함께 보이도록 본체 라벨을 촬영하세요.</p>')
    (folder/'fields.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>소화기 점검 근거</title><style>body{font:16px/1.6 system-ui;max-width:760px;margin:32px auto;padding:0 16px;color:#193e38}img{max-width:100%;max-height:300px}h2{font-size:20px;margin-top:1.5em}</style><h1>'+escape(asset)+'</h1>'+''.join(parts)+'</html>')
    return fields


def from_round(folder,record,context=None):
    group=record['stations'];paths=[]
    for group_rows in group:
        if not group_rows:continue
        row=next((r for r in group_rows if r['path'] in record['evidence']),group_rows[0])
        paths.append((row['path']+'/original.png',row['reading']))
    if context:paths.append((context,{}))
    day=datetime.fromisoformat(record['recorded_utc']).astimezone().date()
    return write_fields(folder,record['asset'],record['status'],paths,day)
