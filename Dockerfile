FROM ros:humble-ros-base-jammy

RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ros-humble-navigation2 ros-humble-nav2-bringup ros-humble-nav2-simple-commander \
    ros-humble-rmw-cyclonedds-cpp python3-colcon-common-extensions \
    python3-numpy python3-opencv && rm -rf /var/lib/apt/lists/*

WORKDIR /ros_ws
COPY src/ros2 src
RUN . /opt/ros/humble/setup.sh && colcon build

ENV WEBOTS_HOME=/opt/webots ROS_DOMAIN_ID=82 ROS_LOCALHOST_ONLY=1 \
    RMW_IMPLEMENTATION=rmw_cyclonedds_cpp CYCLONEDDS_URI=file:///project/config/cyclonedds.xml \
    PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/room-memory-entrypoint
WORKDIR /project
ENTRYPOINT ["/usr/local/bin/room-memory-entrypoint"]
CMD ["sleep", "infinity"]
