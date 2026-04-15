import sys
import os

# Ensure root directory is first so we don't pick up src/python/structura_sentinel/validation
ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
if ROOT_DIR in sys.path:
    sys.path.remove(ROOT_DIR)
sys.path.insert(0, ROOT_DIR)

import pytest
from validation.nasa.schema import EngineTrajectory, EngineCycleRecord
from validation.nasa.preprocess import CMAPSSPreprocessor

@pytest.fixture
def dummy_trajectory():
    """Create a synthetic EngineTrajectory in memory with exactly 5 cycles of dummy data."""
    records = []
    for i in range(1, 6):
        record = EngineCycleRecord(
            unit=1,
            cycle=i,
            setting_1=0.1 * i, setting_2=0.2 * i, setting_3=100.0,
            sensor_1=1.0, sensor_2=2.0, sensor_3=3.0, sensor_4=4.0, sensor_5=5.0,
            sensor_6=6.0, sensor_7=7.0, sensor_8=8.0, sensor_9=9.0, sensor_10=10.0,
            sensor_11=11.0, sensor_12=12.0, sensor_13=13.0, sensor_14=14.0, sensor_15=15.0,
            sensor_16=16.0, sensor_17=17.0, sensor_18=18.0, sensor_19=19.0, sensor_20=20.0,
            sensor_21=21.0
        )
        records.append(record)
    return EngineTrajectory(unit=1, records=records)

def test_calculate_rul(dummy_trajectory):
    """Test the RUL calculation."""
    rul_labels = CMAPSSPreprocessor.calculate_rul(dummy_trajectory)
    
    assert len(rul_labels) == 5, "Should calculate RUL for 5 cycles"
    
    # First cycle RUL = Total (5) - 1 = 4
    assert rul_labels[0].cycle == 1
    assert rul_labels[0].rul == 4.0, "First cycle RUL should be 4.0"
    
    # Last cycle RUL = Total (5) - 5 = 0
    assert rul_labels[-1].cycle == 5
    assert rul_labels[-1].rul == 0.0, "Last cycle RUL should be 0.0"

def test_create_windows(dummy_trajectory):
    """Test the windowing function with a window_size of 3."""
    windows = CMAPSSPreprocessor.create_windows(dummy_trajectory, window_size=3)
    
    # 5 cycles, window_size=3 -> exactly 3 windows (1-3, 2-4, 3-5)
    assert len(windows) == 3, "Should create exactly 3 EngineWindow objects"
    
    # Check that their window_end_cycle values align correctly with the original records
    assert windows[0].window_end_cycle == 3
    assert windows[1].window_end_cycle == 4
    assert windows[2].window_end_cycle == 5
    
    # Sanity check data payload size for the first window
    # It should have 3 rows (cycles) and 24 columns (3 settings + 21 sensors)
    assert len(windows[0].data) == 3
    assert len(windows[0].data[0]) == 24
