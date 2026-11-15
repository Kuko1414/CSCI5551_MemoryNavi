"""Earlier geometric supervisor, temporarily disconnected from the Agno tools.

Kept for the recorded distance-feedback prototype; active tools delegate to Nav2.
"""
import json
import math
from pathlib import Path
import time

if __package__:
    from .motion_geometry import MIN_SPEED_M_S, XY_TOLERANCE_M, RELEASE_CLEARANCE_M
else:
    from motion_geometry import MIN_SPEED_M_S, XY_TOLERANCE_M, RELEASE_CLEARANCE_M


TRAIL_PATH = Path('/tmp/room-memory/agno-motion-trail.json')


class MotionTrail:
    def __init__(self, path, episode, stamp_ns):
        self.path = Path(path)
        stored = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.poses = stored.get('poses', []) if stored.get('episode') == episode and stored.get('stamp_ns',0) <= stamp_ns else []
        self.episode, self.stamp_ns = episode, stamp_ns

    def record(self, pose, geometry, stamp_ns):
        self.stamp_ns = stamp_ns
        if geometry.maneuverable(pose) and (not self.poses or math.dist(self.poses[-1][:2],pose[:2]) >= .05):
            self.poses.append(list(pose))
            self.poses = self.poses[-256:]

    def save(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.path.write_text(json.dumps(dict(episode=self.episode,stamp_ns=self.stamp_ns,poses=self.poses)))


def path_distance(pose, points):
    distances = []
    for a,b in zip(points,points[1:]):
        dx,dy = b[0]-a[0],b[1]-a[1]
        length2 = dx*dx+dy*dy
        t = max(0.,min(1.,((pose[0]-a[0])*dx+(pose[1]-a[1])*dy)/length2)) if length2 else 0.
        distances.append(math.hypot(pose[0]-a[0]-t*dx,pose[1]-a[1]-t*dy))
    return min(distances) if distances else math.dist(pose[:2],points[0][:2])


class MotionWatch:
    def __init__(self, geometry, trail, points, requested_speed, set_speed, stop_action, reverse=False):
        self.geometry, self.trail = geometry, trail
        self.points, self.requested_speed = points, requested_speed
        self.set_speed = set_speed
        self.stop_action, self.reverse = stop_action, reverse
        self.state = None
        self.last_check = 0.
        self.speed = requested_speed
        self.trigger = None
        self.minimum_clearance = math.inf
        self.maximum_tracking_error = 0.
        self.sample_count = 0
        self.feedback = []

    def update(self, pose, linear, angular, stamp_ns):
        self.state = (list(pose),float(linear),float(angular),stamp_ns)

    def __call__(self):
        if self.trigger is not None:
            return True
        now = time.monotonic()
        if self.state is None or now-self.last_check < .1:
            return False
        self.last_check = now
        pose,linear,angular,stamp = self.state
        clearance = (self.geometry.reverse_clearance(pose) if self.reverse
                     else self.geometry.clearance(pose))
        error = path_distance(pose,self.points)
        needed = self.geometry.stop_margin(linear,angular,error)
        self.minimum_clearance = min(self.minimum_clearance,clearance)
        self.maximum_tracking_error = max(self.maximum_tracking_error,error)
        self.sample_count += 1
        if self.trail is not None:
            self.trail.record(pose,self.geometry,stamp)
        reason = None
        if not self.geometry.clear(pose,margin=False):
            reason = 'current_footprint_in_collision'
        speed = self.geometry.speed_limit(clearance,self.requested_speed,angular,error)
        if reason or clearance <= needed or (self.requested_speed > 0 and speed < MIN_SPEED_M_S):
            self.trigger = dict(reason=reason or 'clearance_low',pose=pose,clearance_m=clearance,
                                required_margin_m=needed,tracking_error_m=error,
                                observed_velocity=dict(linear=linear,angular=angular))
            self.stop_action()
            self.speed = 0.
            self.feedback.append(dict(action='stop',**self.trigger,
                                      commanded_velocity=dict(linear=0.,angular=0.)))
            return True
        if speed < self.speed-.005:
            self.set_speed(speed)
            self.speed = speed
            self.feedback.append(dict(action='slow',clearance_m=clearance,
                                      required_margin_m=needed,linear_limit_m_s=speed))
        return False

    def summary(self):
        return dict(trigger=self.trigger,minimum_clearance_m=None if math.isinf(self.minimum_clearance) else self.minimum_clearance,
                    maximum_tracking_error_m=self.maximum_tracking_error,
                    effective_linear_limit=self.speed,samples=self.sample_count,
                    clearance_basis='rear_swept_path' if self.reverse else 'padded_body_to_cell_centres',
                    feedback=self.feedback)


def watch_odometry(client, watch):
    from nav_msgs.msg import Odometry
    from room_memory.ros_client import pose_xyyaw

    def receive(message):
        stamp = message.header.stamp
        watch.update(pose_xyyaw(message.pose.pose),message.twist.twist.linear.x,
                     message.twist.twist.angular.z,stamp.sec*1_000_000_000+stamp.nanosec)
    return client.create_subscription(Odometry,'/odom',receive,10)


def observation_stamp(observation):
    stamp = observation.pose.header.stamp
    return stamp.sec*1_000_000_000+stamp.nanosec


def run_watched(client, geometry, trail, path, linear, set_speed, run_action, reverse=False):
    from room_memory.ros_client import OperationCancelled

    watch = MotionWatch(geometry,trail,path,linear,set_speed,client.stop,reverse)
    subscription = watch_odometry(client,watch)
    try:
        try:
            result = run_action(watch)
        except OperationCancelled:
            if watch.trigger is None:
                raise
            result = dict(status=6,arrived=False,reason=watch.trigger['reason'])
        return {**result,'execution':watch.summary()}
    finally:
        client.destroy_subscription(subscription)


def navigate_watched(client, geometry, trail, path, goal, linear, tree, set_speed):
    return run_watched(client,geometry,trail,path,linear,set_speed,
                       lambda watch:client.navigate(goal,behavior_tree=tree,cancelled=watch))


def retreat_once(client, geometry, trail, reverse_action):
    from room_memory.ros_client import pose_xyyaw

    observation = client.observe()
    geometry.pose = pose_xyyaw(observation.pose)
    target = geometry.retreat_goal(trail.poses)
    if target is None:
        return dict(attempted=False,reason='no_clear_reverse_segment',
                    clearance_m=geometry.clearance(geometry.pose),
                    commanded_velocity=dict(linear=0.,angular=0.))
    result = reverse_action(client,target['distance_m'],target['linear'])
    final = client.await_stationary(client.get_clock().now().nanoseconds)
    pose = pose_xyyaw(final.pose)
    geometry.pose = pose
    trail.record(pose,geometry,observation_stamp(final))
    clearance = geometry.clearance(pose)
    released = geometry.clear(pose,margin=False) and clearance >= RELEASE_CLEARANCE_M and geometry.maneuverable(pose)
    return dict(attempted=True,**target,status=result['status'],
                arrived=result['status'] == 4 and math.dist(pose[:2],target['target']) <= XY_TOLERANCE_M,
                space_restored=released,clearance_m=clearance,
                reverse_commanded_velocity=dict(linear=-target['linear'],angular=0.),
                final_velocity=dict(linear=final.velocity.linear.x,angular=final.velocity.angular.z),
                execution=result.get('execution'),pose=pose,observation_id=final.observation_id)
