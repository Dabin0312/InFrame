"""Capture Go2 RGB using the Unitree read-only video service. Optional timestamped sequence."""
import argparse
import datetime
import json
from pathlib import Path
import time

from unitree_sdk2py.core.channel import ChannelFactoryInitialize
from unitree_sdk2py.go2.video.video_client import VideoClient


def sample(client):
    for _ in range(3):
        status,data=client.GetImageSample()
        if status==0 and data:
            return bytes(data),time.time_ns()
        time.sleep(.25)
    raise RuntimeError(f'Go2 전방 영상 미수신 (SDK 코드 {status}). 유선 인터페이스와 카메라 서비스를 확인하세요.')


def sequence(client, folder, rate, limit=None):
    folder.mkdir(parents=True,exist_ok=False)
    print(f'{folder} 에 SDK RGB 연속 프레임을 저장합니다. 종료는 Ctrl+C.',flush=True)
    with (folder/'frames.jsonl').open('x',buffering=1) as manifest:
        idx=0
        try:
            while limit is None or idx<limit:
                start=time.monotonic()
                raw,received=sample(client)
                suffix='.jpg' if raw.startswith(b'\xff\xd8') else ('.png' if raw.startswith(b'\x89PNG') else '.bin')
                name=f'{idx:07d}{suffix}'
                (folder/name).write_bytes(raw)
                manifest.write(json.dumps(dict(frame=idx,file=name,host_receive_ns=received,bytes=len(raw)))+'\n')
                if idx==0:print('첫 프레임 저장 완료',flush=True)
                idx+=1
                time.sleep(max(0,1/rate-time.monotonic()+start))
        except KeyboardInterrupt:pass
    print(f'저장 프레임 {idx} · 시각 기준은 수집 PC 수신 시각')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('iface');p.add_argument('output',type=Path)
    p.add_argument('--sequence',action='store_true');p.add_argument('--fps',type=float,default=3)
    p.add_argument('--frames',type=int);p.add_argument('--domain',type=int,default=0)
    args=p.parse_args()
    if args.fps<=0:p.error('--fps must be positive')
    if args.frames is not None and (args.frames<1 or not args.sequence):p.error('--frames requires --sequence and a positive count')
    ChannelFactoryInitialize(args.domain,args.iface)
    client=VideoClient();client.SetTimeout(3);client.Init()
    if args.sequence:sequence(client,args.output,args.fps,args.frames);return
    data,received=sample(client)
    with args.output.open('xb') as f:f.write(data)
    args.output.with_name('source.json').write_text(json.dumps(dict(mode='unitree_video',interface=args.iface,
        received_utc=datetime.datetime.fromtimestamp(received/1e9,datetime.timezone.utc).isoformat(),timestamp_kind='host_receive',host_receive_ns=received)))


if __name__=='__main__':
    main()
