from typing import List
from validation.nasa.schema import EngineTrajectory, RULLabel, EngineWindow, EngineCycleRecord

class CMAPSSPreprocessor:
    """Preprocessor for NASA C-MAPSS dataset."""
    
    @staticmethod
    def calculate_rul(trajectory: EngineTrajectory) -> List[RULLabel]:
        """
        Calculates Remaining Useful Life (RUL) for a training trajectory.
        Assumes the engine runs to failure at the last cycle.
        """
        if not trajectory.records:
            return []
            
        total_cycles = max(record.cycle for record in trajectory.records)
        
        rul_labels = []
        for record in trajectory.records:
            rul = float(total_cycles - record.cycle)
            rul_labels.append(RULLabel(unit=trajectory.unit, cycle=record.cycle, rul=rul))
            
        return rul_labels

    @staticmethod
    def create_windows(trajectory: EngineTrajectory, window_size: int) -> List[EngineWindow]:
        """
        Creates sliding windows of size window_size from the trajectory.
        """
        if len(trajectory.records) < window_size:
            return []
            
        # Sort records by cycle just to be safe
        records = sorted(trajectory.records, key=lambda r: r.cycle)
        
        windows = []
        for i in range(len(records) - window_size + 1):
            window_records = records[i : i + window_size]
            window_end_cycle = window_records[-1].cycle
            
            data = []
            for record in window_records:
                # Extract features: setting 1-3, sensor 1-21
                features = [
                    record.setting_1, record.setting_2, record.setting_3,
                    record.sensor_1, record.sensor_2, record.sensor_3, record.sensor_4,
                    record.sensor_5, record.sensor_6, record.sensor_7, record.sensor_8,
                    record.sensor_9, record.sensor_10, record.sensor_11, record.sensor_12,
                    record.sensor_13, record.sensor_14, record.sensor_15, record.sensor_16,
                    record.sensor_17, record.sensor_18, record.sensor_19, record.sensor_20,
                    record.sensor_21
                ]
                data.append(features)
                
            windows.append(EngineWindow(
                unit=trajectory.unit,
                window_end_cycle=window_end_cycle,
                data=data
            ))
            
        return windows
