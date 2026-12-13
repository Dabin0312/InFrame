"""Interactive two-position pressure inspection. No motion or notification transport."""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
RUNTIME = HERE / 'v9'


def timestamp():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def write_json(path, data):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf8')
    tmp.replace(path)


def guidance(reading, im):
    from evidence_view import view_evidence
    quality = view_evidence(im, reading.get('box'))
    if reading.get('reason')=='unresolved_tip_or_band':
        return '밸브를 중앙에 두고 좌우로 이동해 바늘 끝과 녹색 띠가 동시에 보이게 촬영하세요.'
    if reading.get('retake_reason') == 'relocate_valve' or not quality['size'] or quality['size'] < 45:
        return '계기와 높이를 맞추고 밸브 정면으로 접근해 테두리 전체를 크게 담으세요.'
    if quality['glare_side']:
        side = '왼쪽' if quality['glare_side'] > 0 else '오른쪽'
        return f'{side}으로 약 15도 이동해 반사가 바늘 끝과 녹색 띠에서 벗어나는지 확인하세요.'
    return '소화기는 그대로 두고 카메라 위치를 좌우로 약 15도 바꿔 바늘 끝과 녹색 띠를 함께 담으세요.'


def compare(a, b):
    import cv2
    import numpy as np
    thumbs = [cv2.resize(i, (48, 48), interpolation=cv2.INTER_AREA).astype('float32') for i in (a, b)]
    diff = thumbs[0] - thumbs[1]
    return float(np.abs(diff - np.median(diff, axis=(0, 1))).mean()) < 3


def decision(states, repeated):
    if repeated:
        return 'review', '같은 사진이거나 시점 변화가 너무 작습니다.'
    if states == ['inside', 'inside']:
        return 'inside', '두 시점 모두 표시 범위 안 · 점검 기록'
    if states == ['outside', 'outside']:
        return 'outside', '두 시점 모두 표시 범위 밖 · 담당자 현장 확인 필요'
    return 'review', '판독 근거 부족 또는 두 시점 불일치 · 재점검 필요'



def pair_evidence(views, frames):
    """Stop at matching readable images from different capture stations; quarantine contradictions."""
    good=[i for i,v in enumerate(views) if v['reading']['state'] in ('inside','outside')]
    if len({views[i]['reading']['state'] for i in good})>1:
        return 'review', '시점 간 판독 불일치 · 재점검 필요', [], True
    for pos,i in enumerate(good):
        for j in good[:pos]:
            if views[i].get('position_group',views[i]['station'])!=views[j].get('position_group',views[j]['station']) and not compare(frames[i],frames[j]):
                final,detail=decision([views[j]['reading']['state'],views[i]['reading']['state']],False)
                return final,detail,[j,i],True
    return 'review','바늘 끝과 표시 띠를 확인한 서로 다른 두 시점이 필요합니다.',[],False

def save_evidence(out, im, result):
    import cv2
    import numpy as np
    (out/'dial.png').unlink(missing_ok=True)
    view = im.copy()
    box = result.get('box')
    if box and len(box) == 4:
        x, y, X, Y = map(int, box)
        cv2.rectangle(view, (x, y), (X, Y), (110, 145, 24), 2)
        pts = np.rint(result.get('points', [])).astype(int)
        if result['state'] in ('inside', 'outside') and pts.ndim == 2 and len(pts) >= 2:
            cv2.line(view, tuple(pts[0]), tuple(pts[1]), (0, 162, 255), 2)
            for point in pts[2:4]:
                cv2.circle(view, tuple(point), 3, (155, 249, 38), -1)
        patch = view[max(0,y):Y,max(0,x):X]
        if patch.size and not cv2.imwrite(str(out/'dial.png'), patch):
            raise OSError('계기 확대 저장 실패')
    if not cv2.imwrite(str(out/'evidence.jpg'),view):
        raise OSError('근거 사진 저장 실패')


def report(folder, record):
    esc = html.escape
    fields_link='<p><a href="fields.html">압력계와 내용연한 보기</a></p>' if (folder/'fields.html').is_file() else ''
    cards = []
    chosen=set(record.get('selected_views',[]))
    for i,row in enumerate(record['views']):
        key = row['station']
        state = {'inside':'표시 범위 안', 'outside':'표시 범위 밖','unreadable':'보류'}.get(row['reading']['state'],'보류')
        zoom = f'<img class="zoom" src="{key}/dial.png" alt="계기 확대">' if (folder/key/'dial.png').exists() else ''
        cards.append(f'<article><h2>{esc(row["name"])} · {state}{" · 최종 근거" if i in chosen else ""}</h2><a href="{key}/original.png"><img src="{key}/evidence.jpg" alt="판독 근거 · 클릭하면 원본"></a>{zoom}<p>{esc(row["reading"].get("reason",""))}</p></article>')
    (folder/'report.html').write_text('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Go2 압력 점검</title><style>body{font:16px system-ui;max-width:1000px;margin:3% auto;padding:16px;color:#183934}main{display:grid;gap:15px;grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr))}img{max-width:100%;max-height:330px}.zoom{display:block;max-width:150px}h2{font-size:18px}p{overflow-wrap:anywhere}</style><h1>'+esc(record['asset'])+' · 압력 점검</h1>'+fields_link+'<p>'+esc(record['detail'])+'</p><main>'+''.join(cards)+'</main><p>'+(esc(record['views'][-1]['guidance']) if not chosen else '')+'</p></html>', encoding='utf8')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    src=p.add_mutually_exclusive_group(required=True)
    src.add_argument('--iface', help='SDK 전방 카메라용 유선 인터페이스')
    src.add_argument('--rgb-topic',help='ROS Image 또는 CompressedImage 토픽')
    src.add_argument('--images',nargs='+',type=Path,metavar='PHOTO')
    p.add_argument('--max-views',type=int,default=6,help='현장 재촬영을 포함한 최대 위치 수')
    p.add_argument('--asset',required=True,help='두 사진에 공통인 현장 기기 ID')
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--resume',action='store_true',help='저장한 첫 시점에 이어 두 번째만 촬영')
    p.add_argument('--device',default='cpu',choices=('cpu','cuda'))
    p.add_argument('--ros-python',default='/usr/bin/python3')
    p.add_argument('--sdk-python',default=sys.executable)
    p.add_argument('--sdk-domain',type=int,default=0,help='Unitree 카메라 서비스 DDS 도메인')
    p.add_argument('--runtime',type=Path,default=RUNTIME)
    args=p.parse_args()
    import cv2
    import numpy as np
    runtime=args.runtime.resolve()
    sys.path.insert(0,str(runtime/'src'))
    from asset_pressure import AssetPressureReader
    if args.max_views<2:
        p.error('서로 다른 위치의 사진이 최소 두 장 필요합니다.')
    reader=AssetPressureReader(runtime/'weights',args.device)
    mode='files' if args.images else ('sdk' if args.iface else 'ros')
    record=dict(asset=args.asset, mode=mode, reader='v9-asset', created_utc=timestamp(), commands_sent=0,
                final='pending',detail='두 시점 촬영 전',views=[])
    frames=[]
    if args.resume:
        record=json.loads((args.out/'inspection.json').read_text())
        if record['asset']!=args.asset or record['mode']!=mode or record['reader'] not in ('v9','v9-asset') or record['final']!='pending':
            raise ValueError('동일 기기·입력 방식의 미완료 세션을 지정하세요.')
        for i,row in enumerate(record['views']):
            folder=args.out/row['station']
            raw=(folder/'original.bin').read_bytes()
            if hashlib.sha256(raw).hexdigest()!=row['sha256'] or (args.images and (i>=len(args.images) or args.images[i].read_bytes()!=raw)):
                raise ValueError('저장된 원본 불일치')
            im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
            if record['reader']=='v9':
                row['reading']=reader.inspect(im);row['guidance']=guidance(row['reading'],im)
                write_json(folder/'reading.json',row);save_evidence(folder,im,row['reading'])
            frames.append(im)
        record['reader']='v9-asset'
        if record['views']:print(record['views'][-1]['guidance'],flush=True)
    else:
        args.out.mkdir(parents=True,exist_ok=False)
        write_json(args.out/'inspection.json',record)
    limit=len(args.images) if args.images else args.max_views
    if len(frames)>=limit:raise ValueError('이어 촬영할 위치를 한 곳 이상 추가하세요.')
    for i in range(len(frames),limit):
        key=('first','second')[i] if i<2 else f'view-{i+1}'
        name=f'시점 {i+1}'
        folder=args.out/key
        if args.resume and folder.exists():
            folder.rename(args.out/(key+'-interrupted-'+str(time.time_ns())))
        folder.mkdir()
        raw_path=folder/'original.bin'
        if args.images:
            raw_path.write_bytes(args.images[i].read_bytes())
            write_json(folder/'source.json',{'mode':'file','name':args.images[i].name,'read_utc':timestamp()})
        else:
            input(f'[{args.asset} · {name}] 같은 기기의 표찰과 촬영 위치를 확인한 뒤 Enter: ')
            cmd=([args.sdk_python,str(HERE/'snap_sdk.py'),'--domain',str(args.sdk_domain),args.iface] if args.iface else
                 [args.ros_python,str(HERE/'sensors.py'),'snap',args.rgb_topic])
            subprocess.run(cmd+[str(raw_path)],check=True,timeout=40)
        raw=raw_path.read_bytes()
        im=cv2.imdecode(np.frombuffer(raw,np.uint8),cv2.IMREAD_COLOR)
        if im is None: raise ValueError(f'{name}: 영상 바이트 디코딩 실패. 원본은 {raw_path}')
        if not cv2.imwrite(str(folder/'original.png'),im):raise OSError('원본 PNG 저장 실패')
        start=time.monotonic()
        reading=reader.inspect(im)
        row=dict(station=key,name=name,sha256=hashlib.sha256(raw).hexdigest(),shape=list(im.shape),
                 read_seconds=round(time.monotonic()-start,3),reading=reading,guidance=guidance(reading,im))
        write_json(folder/'reading.json',row)
        save_evidence(folder,im,reading)
        record['views'].append(row);frames.append(im)
        final,detail,chosen,done=pair_evidence(record['views'],frames)
        record.update(final=final if done or i+1==limit else 'pending',detail=detail,selected_views=chosen)
        if limit==1:
            from inspection_station import station_decision,measure
            status,chosen,reason=station_decision([dict(reading=reading,geometry=measure(im,reading),time=0.,frame_hash=row['sha256'])])
            detail='한 장에서 압력 표시를 확인했습니다.' if chosen else '압력 표시를 확정할 근거가 부족합니다.'
            record.update(final=status,detail=detail,selected_views=chosen)
        if i==1:record['similar_views']=compare(frames[0],frames[1])
        write_json(args.out/'inspection.json',record); report(args.out,record)
        if done:break
        print(row['guidance'],flush=True)
    from inspection_fields import write_fields
    inputs=[(v['station']+'/original.png',v['reading']) for v in record['views']]
    write_fields(args.out,record['asset'],record['final'],inputs)
    report(args.out,record)
    print(record['detail'],'결과: '+str(args.out/'report.html'),sep='\n')

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,subprocess.SubprocessError,EOFError,KeyboardInterrupt) as exc:
        sys.exit(f'점검 중단 · 이미 저장된 원본은 유지됩니다. {exc}')
