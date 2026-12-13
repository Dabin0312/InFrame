"""Export original Go2 videohub samples from a rosbag2 SQLite recording to timed MP4."""
import argparse
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

from rclpy.serialization import deserialize_message
from sensor_msgs.msg import CompressedImage
import yaml


def export(bag, output):
    if output.suffix.lower() != '.mp4' or output.exists():
        raise ValueError('choose a new .mp4 output file')
    metadata = yaml.safe_load((bag / 'metadata.yaml').read_text())['rosbag2_bagfile_information']
    if metadata['storage_identifier'] != 'sqlite3':
        raise ValueError('expected a rosbag recorded with SQLite3 storage')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        temp = Path(directory)
        manifest = temp / 'frames.ffconcat'
        last = None
        first = None
        previous_name = None
        count = 0
        with manifest.open('w') as listing:
            listing.write('ffconcat version 1.0\n')
            for relative in metadata['relative_file_paths']:
                path = (bag / relative).resolve()
                with sqlite3.connect(path.as_uri() + '?mode=ro', uri=True) as db:
                    sql = """SELECT m.data FROM messages m JOIN topics t ON m.topic_id=t.id
                             WHERE t.name='/inframe/camera_jpeg' AND t.type='sensor_msgs/msg/CompressedImage'
                             ORDER BY m.timestamp, m.id"""
                    for (cdr,) in db.execute(sql):
                        msg = deserialize_message(cdr, CompressedImage)
                        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9
                        if last is not None and stamp <= last:
                            raise ValueError('camera timestamps did not increase; inspect the original bag')
                        if msg.format not in ('jpeg','png'):
                            raise ValueError('unexpected original frame format')
                        name = f'{count:08d}.{msg.format}'
                        (temp / name).write_bytes(bytes(msg.data))
                        if last is not None:
                            listing.write(f"file '{previous_name}'\noption framerate 1000\nduration {stamp-last:.6f}\n")
                        else:
                            first = stamp
                        count += 1
                        previous_name, last = name, stamp
            if count < 2:
                raise ValueError('at least two /inframe/camera_jpeg frames required')
            listing.write(f"file '{previous_name}'\noption framerate 1000\n")
        movie = temp / 'rgb.mp4'
        subprocess.run(['ffmpeg','-v','error','-nostdin','-f','concat','-safe','0','-i',str(manifest),
                        '-fps_mode','vfr','-c:v','libx264','-pix_fmt','yuv420p','-movflags','+faststart',
                        str(movie)], check=True)
        os.link(movie,output)
    print(f'{count} frames · first-to-last {last-first:.3f} s · {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('bag',type=Path)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    export(args.bag,args.output)
