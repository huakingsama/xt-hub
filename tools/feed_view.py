#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PC/服务器端：收车上的 sensor_feed 流，拼体素地图并出 PNG。
   只依赖 numpy + Pillow。用法：
     python feed_view.py --host 192.168.110.44            # 实时，每 0.5s 出 feed_view.png
     python feed_view.py --demo                          # 无车时自测（合成数据）"""
import argparse, math, os, socket, struct, sys, time
import numpy as np
from PIL import Image, ImageDraw

MAGIC = b"XTSF"
VOX = 0.05
SIZE_M = 20.0


def recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise IOError("closed")
        buf += chunk
    return buf


def parse(pk):
    if pk[:4] != MAGIC:
        raise ValueError("bad magic")
    ver = pk[4]
    ts, px, py, pz, pth, npts = struct.unpack("<IddddI", pk[8:8 + 4 + 8 * 4 + 4])
    off = 8 + 4 + 32 + 4
    pts = np.frombuffer(pk[off:off + npts * 12], dtype="<f4").reshape(npts, 3) if npts else np.zeros((0, 3), "f4")
    off += npts * 12
    (nscan,) = struct.unpack("<I", pk[off:off + 4])
    off += 4
    scan = np.frombuffer(pk[off:off + nscan * 8], dtype="<f4").reshape(nscan, 2) if nscan else np.zeros((0, 2), "f4")
    return dict(ts=ts, pose=(px, py, pz, pth), pts=pts, scan=scan)


def render(vox, scan_pts, pose, path, size=800):
    img = Image.new("RGB", (size, size), (18, 20, 26))
    d = ImageDraw.Draw(img)
    half = SIZE_M / 2.0
    sc = size / SIZE_M

    def xy(x, y):
        return (size / 2 + x * sc, size / 2 - y * sc)

    for gx in range(-10, 11, 5):
        d.line([xy(gx, -half), xy(gx, half)], fill=(38, 42, 52))
        d.line([xy(-half, gx), xy(half, gx)], fill=(38, 42, 52))

    pts = np.array(list(vox.keys()), dtype="f4") if vox else np.zeros((0, 3), "f4")
    if len(pts):
        z = pts[:, 2]
        zc = np.clip((z - z.min()) / max(float(np.ptp(z)), 0.5), 0, 1)
        for (x, y, _zz), c in zip(pts, zc):
            r = int(60 + 195 * c); g = int(90 + 80 * (1 - c)); b = int(220 - 120 * c)
            px_, py_ = xy(x, y)
            d.rectangle([px_ - 1, py_ - 1, px_ + 1, py_ + 1], fill=(r, g, b))
    for a, r in scan_pts:
        d.line([xy(0, 0), xy(math.cos(a) * r, math.sin(a) * r)], fill=(255, 168, 60))
    px_, py_ = xy(pose[0], pose[1])
    d.ellipse([px_ - 5, py_ - 5, px_ + 5, py_ + 5], fill=(90, 220, 255))
    d.line([xy(pose[0], pose[1]), xy(pose[0] + 0.6 * math.cos(pose[3]), pose[1] + 0.6 * math.sin(pose[3]))],
           fill=(90, 220, 255), width=2)
    d.text((10, 8), "pts=%d voxels=%d  scan=%d  pose=(%.2f,%.2f)" % (len(pts), len(vox), len(scan_pts),
                                                                     pose[0], pose[1]), fill=(200, 210, 225))
    img.save(path)


def demo_packet(t):
    """无车自测：造一个 6x4 房间 + 绕圈位姿"""
    ang = t * 0.6
    px, py = 1.0 * math.cos(t * 0.3), 0.6 * math.sin(t * 0.3)
    pts = []
    for i in range(400):
        a = 2 * math.pi * i / 400.0
        rr = 3.0 + 0.2 * math.sin(5 * a)
        pts.append((rr * math.cos(a), rr * math.sin(a), 0.4 + 0.2 * math.cos(3 * a)))
    scan = [(ang + 2 * math.pi * i / 360.0, 3.2) for i in range(0, 360, 3)]
    return dict(ts=t, pose=(px, py, 0.0, ang), pts=np.array(pts, "f4"), scan=np.array(scan, "f4"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.110.44")
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--out", default="feed_view.png")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--frames", type=int, default=0, help="收多少帧后退出（0=一直跑）")
    a = ap.parse_args()

    vox = {}
    t0 = time.time()
    n = 0
    if a.demo:
        while a.frames == 0 or n < a.frames:
            t = time.time() - t0
            p = demo_packet(t)
            for x, y, z in p["pts"]:
                vox[(round(x / VOX), round(y / VOX), round(z / VOX))] = 1
            render(vox, p["scan"], p["pose"], a.out)
            n += 1
            if a.frames and n >= a.frames:
                break
            time.sleep(0.3)
        print("demo done: %d frames -> %s" % (n, a.out))
        return

    s = socket.create_connection((a.host, a.port), timeout=6)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print("connected %s:%d" % (a.host, a.port))
    last = 0.0
    while True:
        (ln,) = struct.unpack("<I", recv_exact(s, 4))
        pk = recv_exact(s, ln)
        p = parse(pk)
        for x, y, z in p["pts"]:
            vox[(round(float(x) / VOX), round(float(y) / VOX), round(float(z) / VOX))] = 1
        n += 1
        if time.time() - last > 0.5:
            render(vox, p["scan"], p["pose"], a.out)
            last = time.time()
            print("frame %d  pts=%d  voxels=%d" % (n, len(p["pts"]), len(vox)))
        if a.frames and n >= a.frames:
            break
    render(vox, p["scan"], p["pose"], a.out)


if __name__ == "__main__":
    main()
