"""Run one extinguisher inspection using clips or SDK stationary capture folders."""
import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

import cv2
from asset_pressure import AssetPressureReader
from inspection_station import measure, station_decision
from photo import compare, save_evidence, timestamp, write_json

HERE = Path(__file__).resolve().parent


def video_window(path, start):
    clip = cv2.VideoCapture(str(path))
    try:
        fps = clip.get(cv2.CAP_PROP_FPS)
        if not math.isfinite(fps) or fps <= 0:
            raise ValueError(f'재생할 수 없는 영상 {path}')
        seen = set()
        for n in range(5):
            index = round((start + .25*n) * fps)
            if index in seen:
                continue
            seen.add(index)
            clip.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, image = clip.read()
            if not ok:
                break
            yield index/fps, image
    finally:
        clip.release()


def sdk_window(folder):
    previous = None
    start = None
    count = 0
    with (folder/'frames.jsonl').open() as manifest:
        for line in manifest:
            event = json.loads(line)
            seconds = event['host_receive_ns']/1e9
            if start is None:
                start = seconds
            if seconds - start > 1.25:
                break
            if previous is not None and seconds - previous < .15:
                continue
            image = cv2.imread(str(folder/Path(event['file']).name))
            if image is None:
                raise ValueError('SDK 프레임 해독 실패')
            yield seconds-start, image
            previous = seconds
            count += 1
            if count >= 5:
                break


def inspect_round(reader, asset, location, stations, output):
    output.mkdir(parents=True, exist_ok=False)
    record = dict(asset=asset, location=location, recorded_utc=timestamp(), status='in_progress',
                  stations=[], evidence=[], alert=False, scope='indicated_pressure')
    write_json(output/'round.json', record)
    last_reason = 'insufficient_evidence'
    prior_states = set()
    cross_view = []
    for index, frames in enumerate(stations, 1):
        readings = []
        record['stations'].append(readings)
        for time_s, rgb in frames:
            value = reader.inspect(rgb)
            geometry = measure(rgb, value)
            directory = f's{index}-f{len(readings)+1}'
            folder = output/directory
            folder.mkdir()
            if not cv2.imwrite(str(folder/'original.png'), rgb):
                raise OSError('원본 저장 실패')
            save_evidence(folder, rgb, value)
            row = dict(time=time_s, reading=value, geometry=geometry, path=directory,
                       frame_hash=hashlib.sha256(rgb.tobytes()).hexdigest())
            readings.append(row)
            if geometry.get('eligible'):
                prior_states.add(value['state'])
            state, chosen, reason = station_decision(readings)
            if len(prior_states)>1 or reason=='conflicting_frames':
                record.update(status='review',reason='conflicting_frames')
                write_json(output/'round.json', record)
                return record
            evidence = [readings[idx]['path'] for idx in chosen]
            if state == 'review' and geometry.get('eligible'):
                for previous_index, previous, previous_rgb in cross_view:
                    if previous_index < index and previous['frame_hash'] != row['frame_hash'] and not compare(previous_rgb, rgb):
                        state, reason = value['state'], 'changed_view_agreement'
                        evidence = [previous['path'], directory]
                        break
                cross_view.append((index, row, rgb))
            if state != 'review':
                record.pop('next_view', None)
                record.update(status=state, alert=(state=='outside'), reason=reason, evidence=evidence)
                write_json(output/'round.json', record)
                return record
            last_reason = reason
            write_json(output/'round.json', record)
            if reason=='ambiguous_asset':
                break
        if readings:
            from photo import guidance
            hint = ('기기 ID와 표찰을 다시 맞추고 한 대만 화면에 담으세요.'
                    if last_reason == 'ambiguous_asset' else guidance(readings[-1]['reading'], rgb))
            record['next_view'] = hint
            print(hint, flush=True)
            write_json(output/'round.json', record)
        if not readings:
            raise ValueError(f'{index}번 촬영 위치에서 프레임을 읽지 못했습니다.')
    record.update(status='review', reason=last_reason)
    write_json(output/'round.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset', required=True)
    parser.add_argument('--location', required=True)
    parser.add_argument('--out', required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--video', type=Path)
    source.add_argument('--sdk-stations', type=Path, nargs='+', help='같은 기기에서 정지해 수집한 SDK 폴더들')
    source.add_argument('--iface', help='현장에서 읽기 전용 Unitree 카메라를 사용할 인터페이스')
    parser.add_argument('--domain', type=int, default=0)
    parser.add_argument('--max-stations', type=int, default=3)
    parser.add_argument('--starts', type=float, nargs='+', help='영상 속 각 촬영 위치의 시작 시각(초)')
    parser.add_argument('--device', choices=('cpu','cuda'), default='cpu')
    args = parser.parse_args()
    if args.video:
        if not args.starts or any(not math.isfinite(t) or t<0 for t in args.starts) or any(b-a<=1 for a,b in zip(args.starts,args.starts[1:])):
            parser.error('촬영 구간은 겹치지 않도록 1초 넘게 떨어진 시작 시각을 순서대로 입력하세요.')
        stations = (video_window(args.video, t) for t in args.starts)
    elif args.iface:
        if args.starts or args.max_stations < 1:
            parser.error('SDK 현장 촬영은 양의 위치 예산을 지정하세요.')
        def live_stations():
            for idx in range(args.max_stations):
                input(f'[{args.asset}] 표찰을 확인하고 기기를 향해 정지한 뒤 Enter · 위치 {idx+1} ')
                folder = args.out/f'capture-{idx+1}'
                subprocess.run([str(HERE/'sdk-python'), str(HERE/'snap_sdk.py'), args.iface, str(folder),
                                '--domain',str(args.domain),'--sequence','--fps','4','--frames','5'],check=True,timeout=45)
                yield sdk_window(folder)
        stations=live_stations()
    else:
        if args.starts:
            parser.error('--starts는 영상 입력용입니다.')
        stations = (sdk_window(path) for path in args.sdk_stations)
    if args.device=='cpu':
        import torch
        from ultralytics.utils import torch_utils
        torch_utils.NUM_THREADS = 1
        cv2.setNumThreads(1)
        torch.set_num_threads(1)
    reader = AssetPressureReader(HERE/'v9/weights',args.device)
    result = inspect_round(reader,args.asset,args.location,stations,args.out)
    from inspection_fields import from_round
    fields=from_round(args.out,result)
    print(result['asset'], result['status'], fields['expiry_state'], args.out/'fields.html',flush=True)


if __name__=='__main__':
    main()
