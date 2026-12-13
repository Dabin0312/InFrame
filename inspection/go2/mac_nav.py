"""Run the existing ROS backend in the Mac ROS interpreter; vision keeps its pinned runtime."""
import argparse
import json
import os
import select
import socket
import subprocess
import sys
from multiprocessing.connection import Connection
from pathlib import Path
from types import SimpleNamespace

import numpy as np

METHODS = {"pose", "ground_ray", "goto", "still", "rgb", "mark", "clock", "interval", "summary", "stop"}


def send(conn, value):
    conn.send_bytes(json.dumps(value, allow_nan=False).encode("utf-8"))


def receive(conn):
    value = json.loads(conn.recv_bytes())
    if "error" in value:
        raise RuntimeError(value["error"])
    return value["result"]


class MacNavCamera:
    def __init__(self, args):
        left, right = socket.socketpair()
        self.conn = Connection(left.detach())
        env = os.environ.copy()
        if "INFRAME_ROS_PYTHONPATH" in env:
            env["PYTHONPATH"] = env["INFRAME_ROS_PYTHONPATH"]
        try:
            self.process = subprocess.Popen(
                [args.ros_python, str(Path(__file__).resolve()), str(right.fileno())],
                pass_fds=(right.fileno(),), start_new_session=True, env=env,
            )
        except BaseException:
            self.conn.close()
            raise
        finally:
            right.close()
        try:
            config = {k: getattr(args, k) for k in
                      ("rgb_topic", "camera_info", "scan_topic", "odom_topic", "base_frame", "radius")}
            config["map"] = str(args.map)
            send(self.conn, config)
            self.hfov = receive(self.conn)
        except BaseException:
            self.close()
            raise

    def _call(self, name, *args):
        if self.conn.closed:
            raise RuntimeError("Mac ROS backend disconnected")
        try:
            send(self.conn, [name, args])
            value = receive(self.conn)
            if name == "rgb":
                return np.frombuffer(self.conn.recv_bytes(), dtype=np.uint8).reshape(value).copy()
            if name in ("pose", "ground_ray"):
                return np.asarray(value[0], dtype=float), value[1]
            return value
        except (KeyboardInterrupt, EOFError, OSError):
            self.close()
            raise

    def goto(self, point, heading):
        return self._call("goto", np.asarray(point).tolist(), float(heading))

    def __getattr__(self, name):
        if name not in METHODS:
            raise AttributeError(name)
        return lambda *args: self._call(name, *args)

    def stop(self):
        if not self.conn.closed:
            self._call("stop")

    def close(self):
        self.conn.close()
        # The worker cancels an active goal on EOF (including loss of the vision process).
        try:
            self.process.wait(timeout=9)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            self.process.wait(timeout=4)


def worker(fd):
    from patrol_map import PatrolMap
    from patrol_ros import NavCamera

    conn = Connection(fd)
    # Used only to detect peer closure while blocked in NavigateToPose.
    with socket.socket(fileno=os.dup(fd)) as monitor, conn:
        backend = None
        try:
            cfg = SimpleNamespace(**json.loads(conn.recv_bytes()))
            backend = NavCamera(cfg, PatrolMap(cfg.map, cfg.radius))
            original_watch = backend.watch

            def watch_connection():
                if select.select([monitor], [], [], 0)[0] and not monitor.recv(1, socket.MSG_PEEK):
                    raise ConnectionError("vision process disconnected")
                original_watch()

            backend.watch = watch_connection
            send(conn, {"result": backend.hfov})
            while True:
                name, args = json.loads(conn.recv_bytes())
                if name not in METHODS:
                    raise ValueError("unsupported navigation operation")
                if name == "goto":
                    args[0] = np.asarray(args[0], dtype=float)
                try:
                    result = getattr(backend, name)(*args)
                    if name == "rgb":
                        send(conn, {"result": list(result.shape)})
                        conn.send_bytes(result.tobytes())
                    else:
                        if name in ("pose", "ground_ray"):
                            result = [result[0].tolist(), result[1]]
                        send(conn, {"result": result})
                except Exception as exc:
                    send(conn, {"error": f"{type(exc).__name__}: {exc}"})
        except (EOFError, BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            send(conn, {"error": f"{type(exc).__name__}: {exc}"})
        finally:
            if backend is not None:
                backend.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("fd", type=int)
    worker(parser.parse_args().fd)
