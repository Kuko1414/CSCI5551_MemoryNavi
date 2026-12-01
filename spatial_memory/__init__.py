"""Shared spatial data interfaces for the agent and ROS."""
from .frames import FrameStore, frame_metadata, project_depth, project_frame
from .snapshot import Snapshot

__all__ = ['FrameStore', 'frame_metadata', 'project_depth', 'project_frame', 'Snapshot']
