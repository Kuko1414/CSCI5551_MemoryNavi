"""Calculate local motion from actual poses and Nav2 footprint/costmap data."""
import json
import math


DIRECTION_ANGLES = dict(front=0, front_left=45, left=90, back_left=135,
                        back=180, back_right=-135, right=-90, front_right=-45)
XY_TOLERANCE_M = .03
YAW_TOLERANCE_RAD = .05
# One monitoring period, one local costmap publish period and one control period.
REACTION_TIME_S = .1+1/5+1/15
MIN_SPEED_M_S = .05
MAX_STEP_M = .6
MIN_STEP_M = .15
STOP_CLEARANCE_M = .15
SLOW_CLEARANCE_M = .30
RELEASE_CLEARANCE_M = .22


def local_target(pose, direction, distance):
    """Compute a relative target only; Nav2 decides whether it is reachable."""
    distance_m = min(distance, MAX_STEP_M)
    bearing = pose[2]+math.radians(DIRECTION_ANGLES[direction])
    return dict(direction=direction,reverse=direction == 'back',
                requested_distance_m=distance,planned_distance_m=distance_m,
                target=[pose[0]+distance_m*math.cos(bearing),
                        pose[1]+distance_m*math.sin(bearing)],
                feasible=None,collision_checked=False,reason='delegated_to_nav2',
                limited_by_step=distance_m < distance)


class MotionGeometry:
    def __init__(self, pose, collision_cost, resolution=.05, clearance_at=None,
                 footprint_radius=.231, deceleration=.5, angular_deceleration=1.,reaction_time=REACTION_TIME_S):
        self.pose = list(pose)
        self.collision_cost = collision_cost
        self.step = resolution / 2
        self.clearance_at = clearance_at
        self.radius = footprint_radius
        self.deceleration = deceleration
        self.angular_deceleration = angular_deceleration
        self.angular_limit = .4
        self.reaction_time = reaction_time
        self.base_margin = (resolution/math.sqrt(2)+XY_TOLERANCE_M
                            +2*self.radius*math.sin(YAW_TOLERANCE_RAD/2))
        self.close = lambda: None

    def margin(self, linear=0., angular=0., tracking_error=0.):
        speed, turn = abs(linear), abs(angular)
        braking = speed*self.reaction_time+speed*speed/(2*self.deceleration)
        angle = turn*self.reaction_time+turn*turn/(2*self.angular_deceleration)
        return self.base_margin+tracking_error+braking+2*self.radius*math.sin(min(angle,math.pi)/2)

    def budget(self, linear=0.):
        return dict(xy_tolerance_m=XY_TOLERANCE_M,yaw_tolerance_rad=YAW_TOLERANCE_RAD,
                    base_margin_m=self.base_margin,reaction_time_s=self.reaction_time,
                    deceleration_m_s2=self.deceleration,required_margin_m=self.stop_margin(linear),
                    stop_clearance_m=STOP_CLEARANCE_M,slow_clearance_m=SLOW_CLEARANCE_M,
                    release_clearance_m=RELEASE_CLEARANCE_M)

    def stop_margin(self, linear=0., angular=0., tracking_error=0.):
        return max(STOP_CLEARANCE_M,self.margin(linear,angular,tracking_error))

    def clearance(self, pose):
        """Distance from the padded body to the nearest occupied cell centre."""
        if self.clearance_at is not None:
            return self.clearance_at(pose)
        # Injectable collision field used by geometry-only callers/tests.
        for margin in [i*.01 for i in range(51)]:
            if not 0 <= self.collision_cost(pose, margin) < 254:
                return max(0.,margin-.01)
        return .5

    def speed_limit(self, clearance, requested, angular=0., tracking_error=0.):
        if clearance <= self.stop_margin(angular=angular,tracking_error=tracking_error):
            return 0.
        available = clearance-self.margin(angular=angular,tracking_error=tracking_error)
        if available <= 0:
            return 0.
        braking_limit = self.deceleration*(math.sqrt(self.reaction_time**2+2*available/self.deceleration)-self.reaction_time)
        near_limit = .1 if clearance < SLOW_CLEARANCE_M else requested
        return min(requested, near_limit, braking_limit)

    def clear(self, pose, margin=True):
        padding = self.margin() if margin is True else float(margin)
        cost = self.collision_cost(pose, padding)
        return 0 <= cost < 254

    def rotation_clear(self, pose, target_yaw, angular=None):
        delta = math.atan2(math.sin(target_yaw-pose[2]), math.cos(target_yaw-pose[2]))
        count = max(1, math.ceil(abs(delta)/.05))
        turn_speed = (self.angular_limit if angular is None else angular) if abs(delta) > YAW_TOLERANCE_RAD else 0.
        return all(self.clear([*pose[:2], pose[2]+delta*i/count], self.stop_margin(angular=turn_speed))
                   for i in range(count+1))

    def translation_clear(self, start, target, yaw, margin=True):
        count = max(1, math.ceil(math.dist(start[:2], target[:2])/self.step))
        return all(self.clear([start[0]+(target[0]-start[0])*i/count,
                               start[1]+(target[1]-start[1])*i/count, yaw], margin)
                   for i in range(count+1))

    def reverse_clearance(self, pose, limit=MAX_STEP_M+STOP_CLEARANCE_M):
        """Free rear sweep length; a close obstacle in front cannot block escape."""
        distance = 0.
        for i in range(math.ceil(limit/self.step)+1):
            d = min(i*self.step,limit)
            p = [pose[0]-d*math.cos(pose[2]),pose[1]-d*math.sin(pose[2]),pose[2]]
            if not self.clear(p,margin=False):
                break
            distance = d
        return distance

    def local_goal(self, direction, distance):
        reverse = direction == 'back'
        result = dict(direction=direction, reverse=reverse, requested_distance_m=distance,
                      planned_distance_m=0., target=self.pose[:2], feasible=False)
        if not self.clear(self.pose, margin=False):
            return {**result, 'reason': 'current_footprint_in_collision'}
        if not reverse and self.clearance(self.pose) <= self.stop_margin(MIN_SPEED_M_S):
            return {**result, 'reason': 'clearance_low'}
        bearing = self.pose[2]+math.radians(DIRECTION_ANGLES[direction])
        heading = self.pose[2] if reverse else bearing
        if not reverse and not self.rotation_clear(self.pose, heading):
            return {**result, 'reason': 'rotation_space_blocked'}
        limit = min(distance, MAX_STEP_M)
        if reverse:
            limit = min(limit,max(0.,self.reverse_clearance(self.pose)-self.stop_margin(MIN_SPEED_M_S)))
        travelled = 0.
        for i in range(1, math.ceil(limit/self.step)+1):
            d = min(i*self.step, limit)
            pose = [self.pose[0]+d*math.cos(bearing), self.pose[1]+d*math.sin(bearing), heading]
            # Reverse can leave the extra maneuver buffer; the actual padded
            # footprint still has to stay clear throughout the complete segment.
            if not self.clear(pose, margin=False if reverse else self.stop_margin(MIN_SPEED_M_S)):
                break
            travelled = d
        if travelled < MIN_STEP_M:
            return {**result, 'reason': 'insufficient_translation_clearance'}
        return {**result, 'feasible': True, 'reason': 'computed',
                'planned_distance_m': travelled,
                'limited_by_geometry': travelled < distance-1e-6,
                'target': [self.pose[0]+travelled*math.cos(bearing),
                           self.pose[1]+travelled*math.sin(bearing)]}

    def options(self, distance=MAX_STEP_M):
        return {name: self.local_goal(name, distance) for name in DIRECTION_ANGLES}

    def path_samples(self, points):
        previous = self.pose
        for point in points:
            if math.dist(previous[:2], point[:2]) < .01:
                continue
            yaw = math.atan2(point[1]-previous[1], point[0]-previous[0])
            count = max(1, math.ceil(math.dist(previous[:2],point[:2])/self.step))
            for i in range(count+1):
                yield [previous[0]+(point[0]-previous[0])*i/count,
                       previous[1]+(point[1]-previous[1])*i/count,yaw]
            previous = [*point[:2], yaw]

    def path_clear(self, points, goal_yaw=None):
        previous = self.pose
        for pose in self.path_samples(points):
            if not self.rotation_clear(previous,pose[2]) or not self.clear(pose,self.stop_margin(MIN_SPEED_M_S)):
                return False
            previous = pose
        return goal_yaw is None or self.rotation_clear(previous, goal_yaw)

    def path_speed(self, points, requested):
        return min(self.speed_limit(self.clearance(pose), requested)
                   for pose in [self.pose,*self.path_samples(points)])

    def maneuverable(self, pose):
        return (self.rotation_clear(pose,pose[2]+math.pi/2)
                and self.rotation_clear(pose,pose[2]-math.pi/2))

    def retreat_goal(self, poses):
        start = self.pose
        if not self.clear(start,margin=False):
            return None
        initial_clearance = self.clearance(start)
        def candidate(distance, reference=None):
            target = [start[0]-distance*math.cos(start[2]),start[1]-distance*math.sin(start[2]),start[2]]
            if (self.clearance(target) < RELEASE_CLEARANCE_M+XY_TOLERANCE_M
                    or not self.maneuverable(target)
                    or self.reverse_clearance(target,STOP_CLEARANCE_M) < STOP_CLEARANCE_M):
                return None
            count = max(1,math.ceil(distance/self.step))
            segment = [[start[0]+(target[0]-start[0])*i/count,
                        start[1]+(target[1]-start[1])*i/count,start[2]] for i in range(count+1)]
            if all(self.clear(p,margin=False) and self.clearance(p)+.001 >= min(initial_clearance,STOP_CLEARANCE_M) for p in segment):
                return dict(target=target[:2],distance_m=distance,reference_pose=reference,
                            source='history' if reference is not None else 'computed_back',
                            linear=MIN_SPEED_M_S,release_clearance_m=RELEASE_CLEARANCE_M)
            return None
        for prior in reversed(poses):
            dx,dy = prior[0]-start[0],prior[1]-start[1]
            distance = -dx*math.cos(start[2])-dy*math.sin(start[2])
            lateral = abs(-dx*math.sin(start[2])+dy*math.cos(start[2]))
            if not MIN_STEP_M <= distance <= MAX_STEP_M or lateral > XY_TOLERANCE_M:
                continue
            result = candidate(distance,prior)
            if result is not None:
                return result
        for i in range(math.ceil(MIN_STEP_M/self.step),math.floor(MAX_STEP_M/self.step)+1):
            result = candidate(i*self.step)
            if result is not None:
                return result
        return None


def read_motion_geometry(client, pose, live=False):
    """Read native global/local costmaps and the configured robot footprint."""
    from geometry_msgs.msg import Point32, Polygon
    from nav2_msgs.msg import Costmap
    from nav2_simple_commander.costmap_2d import PyCostmap2D
    from nav2_simple_commander.footprint_collision_checker import FootprintCollisionChecker
    from rcl_interfaces.srv import GetParameters
    from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy
    from rclpy.task import Future
    from types import SimpleNamespace as S
    import numpy as np

    maps = {}
    ready = Future()
    def receive(name, message):
        maps[name] = message
        if len(maps) == 2 and not ready.done():
            ready.set_result(True)
    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.RELIABLE,
                     durability=DurabilityPolicy.TRANSIENT_LOCAL)
    subscriptions = [client.create_subscription(Costmap, f'/{name}_costmap/costmap_raw',
                     lambda msg, name=name: receive(name, msg), qos) for name in ['global', 'local']]
    try:
        client.wait(ready, 8.)
    finally:
        if not live:
            for subscription in subscriptions:
                client.destroy_subscription(subscription)
    remote = client.create_client(GetParameters, '/local_costmap/local_costmap/get_parameters')
    params = client.service(remote, GetParameters.Request(names=['footprint', 'footprint_padding','publish_frequency'])).values
    client.destroy_client(remote)
    vertices = json.loads(params[0].string_value)
    half_x = max(abs(p[0]) for p in vertices)+params[1].double_value
    half_y = max(abs(p[1]) for p in vertices)+params[1].double_value
    def polygon(margin):
        x, y = half_x+margin, half_y+margin
        return Polygon(points=[Point32(x=float(a), y=float(b))
                               for a, b in [(-x,-y),(x,-y),(x,y),(-x,y)]])
    checkers = {}
    occupied = {}
    versions = {}
    def refresh(name):
        message = maps[name]
        if versions.get(name) is message:
            return
        meta = message.metadata
        grid = S(info=S(width=meta.size_x, height=meta.size_y, resolution=meta.resolution,
                        origin=meta.origin), header=message.header, data=message.data)
        checker = FootprintCollisionChecker()
        checker.setCostmap(PyCostmap2D(grid))
        checkers[name] = checker
        cells = np.asarray(message.data,dtype=np.uint8).reshape(meta.size_y,meta.size_x)
        yy,xx = np.nonzero(cells >= 254)
        occupied[name] = (meta.origin.position.x+(xx+.5)*meta.resolution,
                          meta.origin.position.y+(yy+.5)*meta.resolution)
        versions[name] = message
    def active_maps(p, margin):
        names = ['global']
        meta = maps['local'].metadata
        radius = math.hypot(half_x+margin, half_y+margin)
        if (meta.origin.position.x+radius <= p[0] < meta.origin.position.x+meta.size_x*meta.resolution-radius
                and meta.origin.position.y+radius <= p[1] < meta.origin.position.y+meta.size_y*meta.resolution-radius):
            names.append('local')
        return names
    def clearance(p):
        distances = []
        cosine,sine = math.cos(p[2]),math.sin(p[2])
        for name in active_maps(p,0.):
            refresh(name)
            xx,yy = occupied[name]
            dx,dy = xx-p[0],yy-p[1]
            bx,by = np.abs(cosine*dx+sine*dy),np.abs(-sine*dx+cosine*dy)
            if len(xx):
                distances.append(float(np.hypot(np.maximum(bx-half_x,0.),np.maximum(by-half_y,0.)).min()))
            if name == 'global':
                meta = maps[name].metadata
                ex,ey = abs(cosine)*half_x+abs(sine)*half_y,abs(sine)*half_x+abs(cosine)*half_y
                distances.extend([p[0]-ex-meta.origin.position.x,p[1]-ey-meta.origin.position.y,
                    meta.origin.position.x+meta.size_x*meta.resolution-p[0]-ex,
                    meta.origin.position.y+meta.size_y*meta.resolution-p[1]-ey])
        return max(0.,min(distances))
    def cost(p, margin):
        values = []
        for name in active_maps(p,margin):
            refresh(name)
            values.append(checkers[name].footprintCostAtPose(*p,polygon(0.)))
        if margin and clearance(p) < margin:
            return 254
        return 255 if any(v < 0 for v in values) else max(values)
    limits = client.create_client(GetParameters,'/velocity_smoother/get_parameters')
    values = client.service(limits,GetParameters.Request(names=['max_decel'])).values[0].double_array_value
    client.destroy_client(limits)
    control = client.create_client(GetParameters,'/controller_server/get_parameters')
    frequency = client.service(control,GetParameters.Request(names=['controller_frequency'])).values[0].double_value
    client.destroy_client(control)
    geometry = MotionGeometry(pose,cost,min(msg.metadata.resolution for msg in maps.values()),
                              clearance,math.hypot(half_x,half_y),abs(values[0]),abs(values[2]),
                              .1+1/params[2].double_value+1/frequency)
    spin_limits = client.create_client(GetParameters,'/behavior_server/get_parameters')
    spin_values = client.service(spin_limits,GetParameters.Request(names=['max_rotational_vel','rotational_acc_lim'])).values
    geometry.spin_angular_limit = spin_values[0].double_value
    geometry.spin_angular_deceleration = spin_values[1].double_value
    client.destroy_client(spin_limits)
    if live:
        geometry.close = lambda: [client.destroy_subscription(s) for s in subscriptions]
    return geometry


def compute_path(client, start, target):
    from geometry_msgs.msg import PoseStamped
    from nav2_msgs.action import ComputePathToPose
    from rclpy.action import ActionClient

    action = ActionClient(client, ComputePathToPose, '/compute_path_to_pose')
    try:
        action.wait_for_server(timeout_sec=5.)
        goal = ComputePathToPose.Goal()
        goal.goal = PoseStamped()
        goal.goal.header.frame_id = 'map'
        goal.goal.header.stamp = client.get_clock().now().to_msg()
        goal.goal.pose.position.x, goal.goal.pose.position.y = map(float, target)
        yaw = math.atan2(target[1]-start[1], target[0]-start[0])
        goal.goal.pose.orientation.z, goal.goal.pose.orientation.w = math.sin(yaw/2), math.cos(yaw/2)
        goal.use_start = True
        goal.start = PoseStamped()
        goal.start.header = goal.goal.header
        goal.start.pose.position.x, goal.start.pose.position.y = map(float, start[:2])
        goal.start.pose.orientation.z = math.sin(start[2]/2)
        goal.start.pose.orientation.w = math.cos(start[2]/2)
        goal.planner_id = 'GridBased'
        handle = client.wait(action.send_goal_async(goal), 5.)
        result = client.wait(handle.get_result_async(), 10.)
        if result.status != 4:
            return []
        return [[p.pose.position.x, p.pose.position.y] for p in result.result.path.poses]
    finally:
        action.destroy()
