FROM csci5551-simulation:humble-r2025a
COPY ros2_ws/src/room_memory/room_memory/sim_bridge.py /opt/room_memory/install/room_memory/lib/python3.10/site-packages/room_memory/sim_bridge.py
COPY configs/nav2.yaml /project/configs/nav2.yaml
COPY scripts/configure_nav2.py /project/scripts/configure_nav2.py
COPY scripts/configure_native_nav2.py /project/scripts/configure_native_nav2.py
COPY scripts/native_navigation.launch.py /project/scripts/native_navigation.launch.py
COPY configs/navigate_body.xml /project/configs/navigate_body.xml
COPY ros2_ws/src/room_memory_bringup/launch/navigation.launch.py /opt/room_memory/install/room_memory_bringup/share/room_memory_bringup/launch/navigation.launch.py
COPY docker/run-native-ros.sh /usr/local/bin/run-native-ros.sh
COPY scripts/native_controller_forward.py /usr/local/bin/forward-controller.py
COPY agent/tools /project/agent/tools
RUN python3 /project/scripts/configure_native_nav2.py \
    && sed -i 's/\r$//' /usr/local/bin/run-native-ros.sh \
    && chmod +x /usr/local/bin/run-native-ros.sh
CMD ["/usr/local/bin/run-native-ros.sh"]
