"""Read transforms and compound collision vertices from live Webots nodes."""
import math

import numpy as np


def field(node, name):
    if node.isProto():
        return node.getBaseNodeField(name)
    return node.getField(name)


def local_transform(node):
    matrix = np.eye(4)
    translation = field(node, 'translation')
    if translation:
        matrix[:3, 3] = translation.getSFVec3f()
    rotation = field(node, 'rotation')
    if rotation:
        values = rotation.getSFRotation()
        axis = np.asarray(values[:3], dtype=float)
        norm = np.linalg.norm(axis)
        if norm:
            x, y, z = axis / norm
            skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
            angle = values[3]
            matrix[:3, :3] = np.eye(3) + math.sin(angle) * skew + (1 - math.cos(angle)) * (skew @ skew)
    scale = field(node, 'scale')
    if scale:
        matrix[:3, :3] = matrix[:3, :3] @ np.diag(scale.getSFVec3f())
    return matrix


def geometry_vertices(node):
    kind = node.getBaseTypeName()
    if kind == 'Box':
        x, y, z = np.asarray(field(node, 'size').getSFVec3f()) / 2
        return np.array([[a, b, c] for a in (-x, x) for b in (-y, y) for c in (-z, z)])
    if kind in ('Cylinder', 'Capsule', 'Sphere'):
        radius = field(node, 'radius').getSFFloat()
        height = field(node, 'height').getSFFloat() if kind != 'Sphere' else 0.
        half = height / 2 + (radius if kind in ('Capsule', 'Sphere') else 0.)
        return np.array([[radius * math.cos(a), radius * math.sin(a), z]
                         for a in np.linspace(0, 2 * math.pi, 24, endpoint=False)
                         for z in (-half, half)])
    if kind == 'Plane':
        x, y = np.asarray(field(node, 'size').getSFVec2f()) / 2
        return np.array([[-x, -y, 0], [x, -y, 0], [x, y, 0], [-x, y, 0]])
    if kind in ('IndexedFaceSet', 'IndexedLineSet'):
        coord = field(node, 'coord').getSFNode()
        points = field(coord, 'point')
        return np.array([points.getMFVec3f(i) for i in range(points.getCount())])
    return None


def local_vertices(node, matrix, unsupported):
    if node is None:
        return np.empty((0, 3))
    kind = node.getBaseTypeName()
    if kind in ('Pose', 'Transform', 'Solid', 'Robot'):
        matrix = matrix @ local_transform(node)
    if kind == 'Shape':
        return local_vertices(field(node, 'geometry').getSFNode(), matrix, unsupported)
    children = field(node, 'children')
    if children:
        pieces = [local_vertices(children.getMFNode(i), matrix, unsupported)
                  for i in range(children.getCount())]
        return np.concatenate(pieces) if pieces else np.empty((0, 3))
    vertices = geometry_vertices(node)
    if vertices is None:
        unsupported.append(kind)
        return np.empty((0, 3))
    if not len(vertices):
        return np.empty((0, 3))
    return vertices @ matrix[:3, :3].T + matrix[:3, 3]


def quaternion(matrix):
    """Convert rotation to xyzw, including rotations near pi."""
    r = np.asarray(matrix)[:3, :3]
    values, vectors = np.linalg.eigh(np.array([
        [r[0, 0] - r[1, 1] - r[2, 2], r[1, 0] + r[0, 1], r[2, 0] + r[0, 2], r[2, 1] - r[1, 2]],
        [r[1, 0] + r[0, 1], r[1, 1] - r[0, 0] - r[2, 2], r[2, 1] + r[1, 2], r[0, 2] - r[2, 0]],
        [r[2, 0] + r[0, 2], r[2, 1] + r[1, 2], r[2, 2] - r[0, 0] - r[1, 1], r[1, 0] - r[0, 1]],
        [r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1], np.trace(r)],
    ]))
    q = vectors[:, np.argmax(values)]
    return (q if q[3] >= 0 else -q).tolist()


def object_collision_vertices(node):
    """Collect each child solid or joint collider in the object's coordinate frame."""
    parts, unsupported = [], []

    def visit(current, matrix, is_root=False):
        if current is None:
            return
        kind = current.getBaseTypeName()
        if not is_root and kind in ('Solid', 'Robot', 'Pose', 'Transform'):
            matrix = matrix @ local_transform(current)
        if kind in ('Solid', 'Robot'):
            collider = field(current, 'boundingObject')
            if collider:
                vertices = local_vertices(collider.getSFNode(), matrix, unsupported)
                if len(vertices):
                    parts.append(vertices)
        children = field(current, 'children')
        if children:
            for index in range(children.getCount()):
                visit(children.getMFNode(index), matrix)
        endpoint = field(current, 'endPoint')
        if endpoint:
            visit(endpoint.getSFNode(), matrix)

    visit(node, np.eye(4), is_root=True)
    return (np.concatenate(parts) if parts else np.empty((0, 3))), unsupported
