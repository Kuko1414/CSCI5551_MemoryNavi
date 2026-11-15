FROM ros:humble-ros-base-jammy

ARG WEBOTS_VERSION=R2025a
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates curl \
    ros-humble-navigation2 ros-humble-nav2-bringup \
    ros-humble-nav2-collision-monitor ros-humble-rmw-cyclonedds-cpp \
    ros-humble-webots-ros2-driver \
    python3-colcon-common-extensions python3-opencv python3-numpy \
    python3-yaml python3-requests python3-jsonschema python3-pytest python3-dotenv \
    libgl1-mesa-dri libglx-mesa0 mesa-utils xvfb xauth \
    && curl -fL --retry 3 \
       "https://github.com/cyberbotics/webots/releases/download/${WEBOTS_VERSION}/webots_2025a_amd64.deb" \
       -o /tmp/webots.deb \
    && apt-get install -y --no-install-recommends /tmp/webots.deb \
    && rm -f /tmp/webots.deb && rm -rf /var/lib/apt/lists/*

# The Linux installer keeps official PROTOs/textures in a separate asset cache.
RUN curl -fL --retry 3 \
      "https://github.com/cyberbotics/webots/releases/download/${WEBOTS_VERSION}/assets-${WEBOTS_VERSION}.zip" \
      -o /tmp/webots-assets.zip \
    && sha256sum /tmp/webots-assets.zip > /usr/local/share/webots-assets.sha256 \
    && mkdir -p /root/.cache/Cyberbotics/Webots/assets \
    && python3 -m zipfile -e /tmp/webots-assets.zip /root/.cache/Cyberbotics/Webots/assets \
    && rm /tmp/webots-assets.zip

ENV WEBOTS_HOME=/usr/local/webots \
    ROS_DOMAIN_ID=55 ROS_LOCALHOST_ONLY=1 \
    RMW_IMPLEMENTATION=rmw_cyclonedds_cpp \
    CYCLONEDDS_URI=file:///project/configs/cyclonedds.xml \
    WEBOTS_CONTROLLER_URL=tcp://127.0.0.1:1235/room_robot \
    ROOM_MEMORY_HOST_ROOT=/project PYTHONUNBUFFERED=1 \
    PYTHONPATH=/usr/local/webots/lib/controller/python \
    QT_X11_NO_MITSHM=1

WORKDIR /project
COPY ros2_ws/src /project/ros2_ws/src
COPY spatial_memory /project/spatial_memory
RUN . /opt/ros/humble/setup.sh && \
    colcon build --base-paths ros2_ws/src --build-base /opt/room_memory/build \
      --install-base /opt/room_memory/install \
      --cmake-args -DPython3_EXECUTABLE=/usr/bin/python3
COPY assets /project/assets
COPY configs /project/configs
COPY memory /project/memory
COPY evaluation /project/evaluation
COPY clients /project/clients
COPY scripts /project/scripts
COPY agent/tools /project/agent/tools
COPY docker/sim-entrypoint.sh docker/run-simulation.sh /usr/local/bin/
RUN sed -i 's/\r$//' /usr/local/bin/sim-entrypoint.sh /usr/local/bin/run-simulation.sh \
    && chmod +x /usr/local/bin/sim-entrypoint.sh /usr/local/bin/run-simulation.sh

ENTRYPOINT ["/usr/local/bin/sim-entrypoint.sh"]
CMD ["/usr/local/bin/run-simulation.sh"]
