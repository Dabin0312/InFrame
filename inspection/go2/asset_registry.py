from pathlib import Path
import hashlib, math, re
import yaml
import numpy as np
from patrol_map import unit

FINISH_MODES = ("return-start", "last-asset")

def registry_finish(path):
    mode=yaml.safe_load(Path(path).read_text()).get("finish_at", "return-start")
    if mode not in FINISH_MODES:raise ValueError("unknown registry finish_at")
    return mode

BODY_DISTANCE = 1.275
BODY_OFFSETS = (-.38, 0, .38)
PHOTO_VIEWS = ((1.04,0),(.87,.32),(.87,-.32),(.78,0),(1.03,.58),(1.03,-.58),(.96,.72),(.96,-.72))

def wall_view(asset,distance,lateral):
    direction=unit(asset['heading']);return asset['xy']-distance*direction+lateral*unit(asset['heading']+math.pi/2)

def load_registry(path,grid):
    data=yaml.safe_load(Path(path).read_text())
    cfg=yaml.safe_load(grid.yaml_path.read_text())
    image=(grid.yaml_path.parent/cfg['image']).read_bytes()
    signature=data['map']
    if (signature['image_sha256']!=hashlib.sha256(image).hexdigest() or not np.allclose(signature['origin'],grid.origin) or
        not math.isclose(signature['resolution'],grid.res)):raise ValueError('asset registry belongs to a different map')
    for key in ('negate','occupied_thresh','free_thresh'):
        if key in signature and signature[key] != cfg.get(key,0):
            raise ValueError('asset registry map thresholds changed')
    assets=[];seen=set()
    for row in data['assets']:
        aid=row['id'];p=np.asarray(row['xy_m'],float);yaw=math.radians(row['view_heading_deg'])
        if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}',aid) or aid in seen or p.shape!=(2,) or not np.isfinite(p).all() or not math.isfinite(yaw):
            raise ValueError('invalid or duplicate registered asset')
        seen.add(aid);assets.append(dict(id=aid,xy=p,heading=yaw,location=str(row['location'])))
    if not assets:raise ValueError('empty asset registry')
    return assets

if __name__=='__main__':
    import argparse,csv,tempfile
    from patrol_map import PatrolMap
    parser=argparse.ArgumentParser(description='Bind a facility asset roster to its occupancy map')
    parser.add_argument('map',type=Path);parser.add_argument('csv',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args();grid=PatrolMap(args.map)
    config=yaml.safe_load(args.map.read_text())
    with args.csv.open(encoding='utf-8-sig') as f:
        rows=[dict(id=r['id'],location=r['location'],xy_m=[float(r['x_m']),float(r['y_m'])],view_heading_deg=float(r['view_heading_deg'])) for r in csv.DictReader(f)]
    signature=dict(image_sha256=hashlib.sha256((args.map.parent/config['image']).read_bytes()).hexdigest(),origin=grid.origin.tolist(),resolution=grid.res)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=args.output.parent,delete=False,encoding='utf8') as f:
        tmp=Path(f.name);yaml.safe_dump(dict(map=signature,assets=rows),f,sort_keys=False,allow_unicode=True)
    try:
        load_registry(tmp,grid);tmp.replace(args.output)
    finally:tmp.unlink(missing_ok=True)
