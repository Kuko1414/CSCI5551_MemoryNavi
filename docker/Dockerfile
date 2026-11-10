ARG BASE_IMAGE=memorynavi:humble-uv-20260812
FROM ${BASE_IMAGE}
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ros-humble-navigation2 ros-humble-nav2-bringup \
    ros-humble-nav2-collision-monitor ros-humble-rmw-cyclonedds-cpp \
    python3-opencv python3-yaml python3-requests python3-pytest \
    python3-jsonschema python3-colcon-common-extensions \
    && rm -rf /var/lib/apt/lists/*
COPY docker/entrypoint.sh /usr/local/bin/room-memory-entrypoint
RUN chmod +x /usr/local/bin/room-memory-entrypoint
ENV ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1 \
    RMW_IMPLEMENTATION=rmw_cyclonedds_cpp WEBOTS_HOME=/opt/ros/humble \
    PYTHONUNBUFFERED=1
WORKDIR /project
ENTRYPOINT ["/usr/local/bin/room-memory-entrypoint"]
CMD ["sleep", "infinity"]
