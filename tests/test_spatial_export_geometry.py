"""Compound PROTO geometry must not depend on unsupported internal getPose."""
import numpy as np
import pytest
pytest.importorskip('cv2')
from room_memory.spatial_export import object_collision_vertices,quaternion
from spatial_memory.frames import pose_matrix


class Field:
    def __init__(self,value):self.value=value
    def getSFNode(self):return self.value
    def getCount(self):return len(self.value)
    def getMFNode(self,i):return self.value[i]
    def getSFVec3f(self):return self.value
    def getSFRotation(self):return self.value


class Node:
    def __init__(self,kind,**fields):self.kind=kind;self.fields={k:Field(v) for k,v in fields.items()}
    def isProto(self):return False
    def getBaseTypeName(self):return self.kind
    def getField(self,name):return self.fields.get(name)


def test_compound_geometry_includes_child_solids_and_joint_endpoints():
    box=Node('Box',size=[2.,4.,6.])
    first=Node('Solid',translation=[1.,0.,0.],boundingObject=box)
    second=Node('Solid',translation=[-3.,0.,0.],boundingObject=Node('Box',size=[2.,2.,2.]))
    root=Node('Solid',translation=[99.,0.,0.],children=[first,Node('HingeJoint',endPoint=second)])
    points,unsupported=object_collision_vertices(root)
    assert not unsupported
    assert points.min(axis=0)==pytest.approx([-4.,-2.,-3.])
    assert points.max(axis=0)==pytest.approx([2.,2.,3.])


def test_quaternion_preserves_rotation_near_pi():
    q=[0.,0.,1.,0.];matrix=pose_matrix([0,0,0],q)
    reconstructed=pose_matrix([0,0,0],quaternion(matrix))
    assert reconstructed==pytest.approx(matrix)
