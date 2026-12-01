from room_memory.geometry import filter_scan


def test_scan_filter_preserves_supported_near_obstacles():
    assert min(filter_scan([1.,1.,.15,1.,1.]))==1.
    assert min(filter_scan([1.,.15,.15,.15,1.]))==.15
    assert min(filter_scan([float('nan'),1.,1.,1.,1.]))==1.
