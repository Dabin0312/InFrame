"""Register a patrol start and installed extinguishers on a specific Nav2 map."""
import argparse
import base64
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path

import cv2
import numpy as np
import yaml

from asset_registry import FINISH_MODES, BODY_DISTANCE, BODY_OFFSETS, PHOTO_VIEWS, load_registry, wall_view
from patrol_map import PatrolMap


def metadata(grid):
    config = yaml.safe_load(grid.yaml_path.read_text())
    image = grid.yaml_path.parent / config['image']
    return dict(image_sha256=hashlib.sha256(image.read_bytes()).hexdigest(),
                origin=grid.origin.tolist(), resolution=grid.res, negate=int(config.get('negate', 0)),
                occupied_thresh=config['occupied_thresh'], free_thresh=config['free_thresh'])


def edit(grid, output):
    params = dict(map=metadata(grid), width=grid.image.shape[1], height=grid.image.shape[0])
    template = Path(__file__).with_name('register-map.html').read_text()
    _, image = cv2.imencode('.png', grid.image)
    html = template.replace('__MAP_CONFIG__', json.dumps(params)).replace('__MAP_PNG__', base64.b64encode(image).decode())
    with output.open('x', encoding='utf8') as f:
        f.write(html)


def checked_point(grid, xy):
    point = np.asarray(xy, dtype=float)
    if point.shape != (2,) or not np.isfinite(point).all() or not grid.valid(grid.cell(point)):
        raise ValueError('지도를 벗어난 좌표입니다.')
    return point


def visible(grid, floor, mount):
    # The extinguisher may occupy the final wall cell. Check the open sight line up to it.
    distance = np.linalg.norm(mount - floor)
    direction = (mount - floor) / distance
    for along in np.arange(0, distance - max(.12, 2*grid.res), grid.res/2):
        cell = grid.cell(floor + along*direction)
        if not grid.valid(cell) or not grid.free[cell]:
            return False
    return True


def visit(grid, current, asset):
    def options(origin, candidates):
        for distance, offset in candidates:
            xy = wall_view(asset, distance, offset)
            path = grid.path(origin, xy)
            if path and visible(grid, xy, asset['xy']):
                yield xy, path
    for body, first_leg in options(current, [(BODY_DISTANCE, offset) for offset in BODY_OFFSETS]):
        for photo, second_leg in options(body, PHOTO_VIEWS):
            return body, photo, first_leg + second_leg
    raise ValueError(f"{asset['id']} · 본체 확인과 근접 촬영을 이어 갈 수 없습니다. 설치점과 바라보는 방향을 확인하세요.")


def draw_plan(grid, route, assets, output):
    scale = max(1, min(5, 1600/max(grid.image.shape)))
    height, width = grid.image.shape
    backdrop = np.full((*grid.image.shape, 3), (203,210,214), np.uint8)
    backdrop[grid.free[::-1]] = (249,251,250)
    backdrop[grid.wall[::-1]] = (54,62,64)
    canvas = cv2.resize(backdrop, (round(width*scale), round(height*scale)), interpolation=cv2.INTER_NEAREST)
    def pixel(xy):
        y, x = grid.cell(xy)
        return round((x+.5)*scale), round((height-y-.5)*scale)
    for path, color in [(route['outbound_xy'], (129,112,3)), (route['return_xy'], (149,78,121))]:
        if not path:continue
        cv2.polylines(canvas, [np.array([pixel(v) for v in path], np.int32)], False, color, 2, cv2.LINE_AA)
    for item in route['visits']:
        cv2.circle(canvas, pixel(item['photo_xy']), 5, (129,112,3), -1, cv2.LINE_AA)
    def label(pos, name, color):
        x,y=pixel(pos)
        cv2.circle(canvas, (x,y), 6, color, -1, cv2.LINE_AA)
        y = max(20, min(canvas.shape[0]-10,y-10))
        x = max(2,min(canvas.shape[1]-cv2.getTextSize(name,0,.55,1)[0][0]-3,x+5))
        cv2.putText(canvas,name,(x,y),0,.55,(255,255,255),3,cv2.LINE_AA)
        cv2.putText(canvas,name,(x,y),0,.55,color,1,cv2.LINE_AA)
    label(route['start']['xy_m'],'START',(129,112,3))
    for asset in assets:
        label(asset['xy'],asset['id'],(42,75,177))
    if not cv2.imwrite(str(output), canvas):
        raise OSError('route image could not be written')


def finish(grid, survey_path, destination, finish_at="return-start"):
    if finish_at not in FINISH_MODES:raise ValueError("unknown finish_at")
    survey = json.loads(survey_path.read_text())
    signature = metadata(grid)
    if survey.get('version') != 1 or survey.get('map') != signature:
        raise ValueError('다른 지도에서 저장한 등록 파일입니다.')
    start = survey['start']
    current = checked_point(grid, start['xy_m'])
    if not grid.clear(current) or not math.isfinite(float(start['yaw_deg'])):
        raise ValueError('출발 위치는 로봇이 설 수 있는 바닥이어야 합니다.')
    for row in survey['assets']:
        checked_point(grid, row['xy_m'])
        if not isinstance(row.get('location'), str) or not row['location'].strip():
            raise ValueError('기기 장소명을 입력하세요.')
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        site=Path(temp)/'site';site.mkdir()
        cfg=yaml.safe_load(grid.yaml_path.read_text())
        source=grid.yaml_path.parent/cfg['image']
        cfg['image']='corridor'+source.suffix.lower()
        shutil.copyfile(source, site/cfg['image'])
        (site/'corridor.yaml').write_text(yaml.safe_dump(cfg,sort_keys=False))
        registry=site/'assets.yaml'
        registry.write_text(yaml.safe_dump(dict(map=signature,finish_at=finish_at,assets=survey['assets']),allow_unicode=True,sort_keys=False))
        assets=load_registry(registry,grid)
        outbound=[current.tolist()];visits=[]
        for asset in assets:
            body,photo,path=visit(grid,current,asset)
            outbound.extend(p.tolist() for p in path)
            visits.append(dict(id=asset['id'],body_xy=body.tolist(),photo_xy=photo.tolist()))
            current=photo
        back=[]
        if finish_at=='return-start':
            return_path=grid.path(current,start['xy_m'])
            if not return_path:
                raise ValueError('출발점으로 돌아올 수 없습니다.')
            back=[current.tolist()]+[v.tolist() for v in return_path]
        length=sum(math.dist(a,b) for path in (outbound,back) for a,b in zip(path,path[1:]))
        route=dict(kind='planned_static_map',finish_at=finish_at,start=start,visits=visits,outbound_xy=outbound,return_xy=back,
                   distance_m=round(length,2))
        (site/'route.json').write_text(json.dumps(route,indent=2,ensure_ascii=False))
        shutil.copyfile(survey_path,site/'survey.json')
        draw_plan(grid,route,assets,site/'route.png')
        site.rename(destination)
        print(f"{len(assets)}대 접근·촬영 정적 경로 ({finish_at}) {length:.2f} m · {destination}")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='action',required=True)
    for name in ('edit','finish'):
        cmd=sub.add_parser(name);cmd.add_argument('map',type=Path)
        if name=='finish':
            cmd.add_argument('survey',type=Path)
            cmd.add_argument('--finish-at',choices=FINISH_MODES,default='return-start')
        cmd.add_argument('output',type=Path)
    a=p.parse_args()
    if a.output.exists():p.error('기존 파일이 있습니다. 새 출력 경로를 사용하세요.')
    grid=PatrolMap(a.map)
    if a.action=='edit':edit(grid,a.output)
    else:finish(grid,a.survey,a.output,a.finish_at)
if __name__=='__main__':main()
