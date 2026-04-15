import sys
import os

# Ensure root directory is first so we don't pick up src/python/structura_sentinel/validation
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT_DIR in sys.path:
    sys.path.remove(ROOT_DIR)
sys.path.insert(0, ROOT_DIR)

import io
import pytest
from validation.nasa.loader import CMAPSSLoader
from validation.nasa.schema import EngineTrajectory, EngineCycleRecord

def test_load_cmapss_mocked_data():
    """Test loading a tiny string payload representing 3 lines of FD001 data."""
    # 3 lines of FD001 data (space-separated, with potential trailing spaces)
    mock_data = (
        "1 1 -0.0007 -0.0004 100.0 518.67 641.82 1589.70 1400.60 14.62 21.61 554.36 "
        "2388.06 9046.19 1.30 47.47 521.66 2388.02 8138.62 8.4195 0.03 392 2388 100.00 39.06 23.4190   \n"
        "1 2 0.0019 -0.0003 100.0 518.67 642.15 1591.82 1403.14 14.62 21.61 553.75 "
        "2388.04 9044.07 1.30 47.49 522.28 2388.07 8131.49 8.4318 0.03 392 2388 100.00 39.00 23.4236 \n"
        "2 1 -0.0043 0.0003 100.0 518.67 642.35 1587.99 1404.20 14.62 21.61 554.26 "
        "2388.08 9052.94 1.30 47.27 522.42 2388.03 8133.23 8.4178 0.03 390 2388 100.00 38.95 23.3442 \n"
    )
    buffer = io.StringIO(mock_data)
    
    trajectories = CMAPSSLoader.load_trajectories(buffer)
    
    # Assert correct number of EngineTrajectory objects
    assert len(trajectories) == 2, "Should create exactly 2 EngineTrajectory objects for unit 1 and unit 2."
    
    assert trajectories[0].unit == 1
    # Assert internal records list lengths
    assert len(trajectories[0].records) == 2, "Unit 1 should have 2 records."
    
    assert trajectories[1].unit == 2
    assert len(trajectories[1].records) == 1, "Unit 2 should have 1 record."
    
    # Check that mappings correctly instantiated EngineCycleRecord objects
    record1 = trajectories[0].records[0]
    assert isinstance(record1, EngineCycleRecord)
    assert record1.unit == 1
    assert record1.cycle == 1
    assert record1.setting_1 == -0.0007
    assert record1.sensor_1 == 518.67
    assert record1.sensor_21 == 23.4190
