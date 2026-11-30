#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""车端：只采集、只转发，不做任何计算。
   订阅 /scan + /camera/depth/points，用 tf 转到 map 系后打二进制包发出去。
   端口 8095，多客户端可同时看。"""
import rospy, tf, struct, socket, threading, time, math
from sensor_msgs.msg import LaserScan, PointCloud2
import sensor_msgs.point_cloud2 as pc2

VER_MAGIC = b"XTSF"
VER = 1
PORT = 8095
MAX_PTS = 1500            # 每帧最多发的深度点数（带宽就是钱）
SEND_HZ = 10.0
MAX_RANGE = 6.0

state = {"pts": [], "scan": [], "pose": (0.0, 0.0, 0.0, 0.0)}
lock = threading.Lock()
tf_listener = None


def tf_pose():
    try:
        tf_listener.waitForTransform("map", "base_footprint", rospy.Time(0), rospy.Duration(0.2))
        (t, q) = tf_listener.lookupTransform("map", "base_footprint", rospy.Time(0))
        rpy = tf.transformations.euler_from_quaternion(q)
        return (t[0], t[1], t[2], rpy[2])
    except Exception:
        return (0.0, 0.0, 0.0, 0.0)


def transform(px, py, pz, pose):
    # 只做平面旋转 + 平移（车在地面上跑，够用）
    c, s = math.cos(pose[3]), math.sin(pose[3])
    return (pose[0] + c * px - s * py, pose[1] + s * px + c * py, pose[2] + pz)


def on_cloud(msg):
    try:
        pts = []
        n = 0
        step = int(max(1, msg.width * msg.height // (MAX_PTS * 2)))
        pose = tf_pose()
        for p in pc2.read_points(msg, field_names=("x", "y", "z"), skip_nans=True):
            n += 1
            if n % step:
                continue
            x, y, z = p[0], p[1], p[2]
            if not (0.2 < z < MAX_RANGE and abs(x) < MAX_RANGE and abs(y) < MAX_RANGE):
                continue
            pts.append(transform(x, y, z, pose))
            if len(pts) >= MAX_PTS:
                break
        with lock:
            state["pts"] = pts
            state["pose"] = pose
    except Exception as e:
        rospy.logwarn("cloud: %s" % e)


def on_scan(msg):
    try:
        pose = tf_pose()
        out = []
        for i, r in enumerate(msg.ranges):
            if r != r or r <= 0.05 or r > 12.0:
                continue
            a = msg.angle_min + i * msg.angle_increment + pose[3]
            out.append((a, r))
        with lock:
            state["scan"] = out
    except Exception as e:
        rospy.logwarn("scan: %s" % e)


def build_packet():
    with lock:
        pts = list(state["pts"])
        scan = list(state["scan"])
        pose = state["pose"]
    head = struct.pack("<4sB3xIddddI", VER_MAGIC, VER, time.time(),
                       pose[0], pose[1], pose[2], pose[3], len(pts))
    body = struct.pack("<%df" % (len(pts) * 3), *[v for p in pts for v in p]) if pts else b""
    tail = struct.pack("<I", len(scan))
    sbody = struct.pack("<%df" % (len(scan) * 2), *[v for s in scan for v in s]) if scan else b""
    return head + body + tail + sbody


def client(sock, addr):
    rospy.loginfo("feed client %s" % (addr,))
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    try:
        while True:
            pk = build_packet()
            sock.sendall(struct.pack("<I", len(pk)) + pk)
            time.sleep(1.0 / SEND_HZ)
    except Exception:
        pass
    finally:
        try:
            sock.close()
        except Exception:
            pass
    rospy.loginfo("feed client gone %s" % (addr,))


def server():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("0.0.0.0", PORT))
    s.listen(8)
    rospy.loginfo("sensor_feed listening :%d" % PORT)
    while not rospy.is_shutdown():
        c, a = s.accept()
        t = threading.Thread(target=client, args=(c, a))
        t.daemon = True
        t.start()


if __name__ == "__main__":
    rospy.init_node("sensor_feed", anonymous=True)
    tf_listener = tf.TransformListener()
    rospy.Subscriber("/scan", LaserScan, on_scan, queue_size=1)
    rospy.Subscriber("/camera/depth/points", PointCloud2, on_cloud, queue_size=1)
    t = threading.Thread(target=server)
    t.daemon = True
    t.start()
    rospy.spin()
