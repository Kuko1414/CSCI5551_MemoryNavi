cmake_minimum_required(VERSION 3.8)
project(room_memory_interfaces)
find_package(ament_cmake REQUIRED)
find_package(rosidl_default_generators REQUIRED)
find_package(geometry_msgs REQUIRED)
find_package(sensor_msgs REQUIRED)
rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/RelativeGoal.msg"
  "srv/Observation.srv" "srv/ResetEpisode.srv" "srv/QueryMemory.srv" "srv/LoadWorld.srv"
  "action/RunNavigationTask.action"
  DEPENDENCIES geometry_msgs sensor_msgs)
ament_export_dependencies(rosidl_default_runtime)
ament_package()
