from setuptools import setup

setup(name='room_memory', version='0.1.0', packages=['room_memory'],
      data_files=[('share/ament_index/resource_index/packages',['resource/room_memory']),
                  ('share/room_memory',['package.xml'])],
      install_requires=['setuptools'], zip_safe=True,
      maintainer='MemoryNavi course team', maintainer_email='wan04036@umn.edu',
      description='Selective room memory course prototype', license='Apache-2.0',
      entry_points={'console_scripts':[
          'sim_bridge = room_memory.sim_bridge:main',
          'apf_controller = room_memory.apf_controller:main',
          'relative_motion_controller = room_memory.relative_motion_controller:main',
          'memory_server = room_memory.memory_server:main',
          'task_server = room_memory.task_server:main',
          'navigate = room_memory.cli:main']})
