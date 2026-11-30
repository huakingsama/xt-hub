#!/bin/bash
# 相机模式切换：both | rgb | depth | ir
M="$1"
source /opt/ros/melodic/setup.bash
source /home/xtrobot/catkin_ws/devel/setup.bash
cd /home/xtrobot

stop_all() {
  pkill -9 -f 'rgb_pu[b].py' 2>/dev/null
  pkill -9 -f 'depth_colo[r].py' 2>/dev/null
  pkill -9 -f 'cam_serve[r].py' 2>/dev/null
  pkill -9 -f 'camera_nodelet_manage[r]' 2>/dev/null
  pkill -9 -f 'astra_camera_no[d]e' 2>/dev/null
  sleep 1
}
lowres() {
  rosparam set /camera/driver/depth_width 320 2>/dev/null
  rosparam set /camera/driver/depth_height 240 2>/dev/null
  rosparam set /camera/driver/depth_fps 15 2>/dev/null
  rosparam set /camera/driver/color_width 320 2>/dev/null
  rosparam set /camera/driver/color_height 240 2>/dev/null
  rosparam set /camera/driver/color_fps 15 2>/dev/null
}
start_astra() {
  lowres
  setsid nohup roslaunch astra_launch astra.launch > /tmp/astra.log 2>&1 &
  sleep 7
}
start_rgb()   { setsid nohup python rgb_pub.py   > /tmp/rgb_pub.log 2>&1 & }
start_depth() { setsid nohup python depth_color.py > /tmp/depth_color.log 2>&1 & }
start_cam()   { setsid nohup python cam_server.py > /tmp/cam_server.log 2>&1 & }

stop_all
case "$M" in
  both)  start_astra; start_rgb; start_depth; start_cam ;;
  rgb)   start_rgb; start_cam ;;
  depth) start_astra; start_depth; start_cam ;;
  ir)    rosparam set /camera/driver/enable_ir true 2>/dev/null
         start_astra; start_cam ;;
  *) echo "usage: camera_mode.sh both|rgb|depth|ir"; exit 2 ;;
esac
echo "$M" > /tmp/cam_mode
sleep 4
echo "mode=$M"
for t in /rgb_view /camera/depth/image_raw /camera/ir/image; do
  echo -n "$t "; timeout 3 rostopic hz $t 2>/dev/null | grep -m1 average || echo "-"
done
ss -lnt 2>/dev/null | grep -q ':8090' && echo CAM_RUNNING_OK || echo CAM_FAILED
