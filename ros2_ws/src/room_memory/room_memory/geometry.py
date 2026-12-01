"""Laser processing shared by ROS sensor consumers."""
import numpy as np


def filter_scan(ranges):
    """Circular 3-ray median removes isolated depth-edge spikes; retain raw scan."""
    values=np.asarray(ranges,dtype=float)
    values=np.where(np.isfinite(values)&(values>=.05),values,np.inf)
    return np.median(np.stack([np.roll(values,1),values,np.roll(values,-1)]),axis=0).tolist()
