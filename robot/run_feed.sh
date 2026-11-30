#!/bin/bash
source /opt/ros/melodic/setup.bash
source /home/xtrobot/catkin_ws/devel/setup.bash
pkill -9 -f 'sensor_fee[d].py' 2>/dev/null
setsid nohup python /home/xtrobot/sensor_feed.py > /tmp/sensor_feed.log 2>&1 &
sleep 3
ss -lnt 2>/dev/null | grep -q ':8095' && echo FEED_RUNNING_OK || echo FEED_FAILED
