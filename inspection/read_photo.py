"""Read indicated pressure on one or more photographs using the frozen native-resolution reader."""
import argparse,json
from pathlib import Path
import cv2,torch
from ring_reader import RingReader

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release',type=Path,required=True,help='Directory containing src/, pressure-v3/ and weights/')
    parser.add_argument('--qwen',type=Path,required=True,help='Local Qwen2-VL-2B-Instruct checkpoint')
    parser.add_argument('photos',nargs='+',type=Path)
    args=parser.parse_args()
    torch.set_num_threads(3);cv2.setNumThreads(1)
    reader=RingReader(args.release,args.qwen)
    for photo in args.photos:
        frame=cv2.imread(str(photo))
        if frame is None:parser.error('Cannot decode '+str(photo))
        result=reader.inspect(frame)
        print(json.dumps({'file':photo.name,'state':result['state'],'reason':result.get('reason'),'box':result.get('box'),'evidence':result.get('evidence'),'pressure_reader':result['pressure_reader'],'action':result['inspection']['action']},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
