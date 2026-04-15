from dataclasses import dataclass, field
from typing import List
from enum import Enum

class CMAPSSColumn(str, Enum):
    """Definitive list of the 26 column names in the standard NASA C-MAPSS format."""
    UNIT = "unit"
    CYCLE = "cycle"
    SETTING_1 = "setting_1"
    SETTING_2 = "setting_2"
    SETTING_3 = "setting_3"
    SENSOR_1 = "sensor_1"
    SENSOR_2 = "sensor_2"
    SENSOR_3 = "sensor_3"
    SENSOR_4 = "sensor_4"
    SENSOR_5 = "sensor_5"
    SENSOR_6 = "sensor_6"
    SENSOR_7 = "sensor_7"
    SENSOR_8 = "sensor_8"
    SENSOR_9 = "sensor_9"
    SENSOR_10 = "sensor_10"
    SENSOR_11 = "sensor_11"
    SENSOR_12 = "sensor_12"
    SENSOR_13 = "sensor_13"
    SENSOR_14 = "sensor_14"
    SENSOR_15 = "sensor_15"
    SENSOR_16 = "sensor_16"
    SENSOR_17 = "sensor_17"
    SENSOR_18 = "sensor_18"
    SENSOR_19 = "sensor_19"
    SENSOR_20 = "sensor_20"
    SENSOR_21 = "sensor_21"

    @classmethod
    def all_columns(cls) -> List[str]:
        return [c.value for c in cls]

@dataclass
class EngineCycleRecord:
    """Represents a single raw row of C-MAPSS data."""
    unit: int
    cycle: int
    setting_1: float
    setting_2: float
    setting_3: float
    sensor_1: float
    sensor_2: float
    sensor_3: float
    sensor_4: float
    sensor_5: float
    sensor_6: float
    sensor_7: float
    sensor_8: float
    sensor_9: float
    sensor_10: float
    sensor_11: float
    sensor_12: float
    sensor_13: float
    sensor_14: float
    sensor_15: float
    sensor_16: float
    sensor_17: float
    sensor_18: float
    sensor_19: float
    sensor_20: float
    sensor_21: float

@dataclass
class EngineTrajectory:
    """A sequence of EngineCycleRecords for a single unit."""
    unit: int
    records: List[EngineCycleRecord] = field(default_factory=list)

@dataclass
class EngineWindow:
    """A processed, sliding window of data ready for analysis."""
    unit: int
    window_end_cycle: int
    data: List[List[float]]  # Sliding window of features

@dataclass
class RULLabel:
    """Remaining Useful Life truth value."""
    unit: int
    cycle: int
    rul: float
