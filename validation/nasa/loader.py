import io
import pandas as pd
from typing import List, Union, IO
from validation.nasa.schema import CMAPSSColumn, EngineCycleRecord, EngineTrajectory

class CMAPSSLoader:
    """Loader for NASA C-MAPSS dataset."""
    
    @staticmethod
    def load_trajectories(file_or_buffer: Union[str, IO[str]]) -> List[EngineTrajectory]:
        """
        Parses a C-MAPSS data file into a list of EngineTrajectory objects.
        
        Args:
            file_or_buffer: A path to a file or a string buffer containing the raw space-separated text.
            
        Returns:
            A list of EngineTrajectory, grouped by unit.
        """
        columns = CMAPSSColumn.all_columns()
        
        # We use sep=r'\s+' to handle spaces. 
        # C-MAPSS often has trailing spaces which can cause pandas to infer extra columns.
        # So we only take the first len(columns) columns.
        df = pd.read_csv(
            file_or_buffer,
            sep=r'\s+',
            header=None,
            names=columns,
            usecols=range(len(columns)),
            engine='python'
        )
        
        trajectories = []
        for unit, group in df.groupby('unit', sort=False):
            records = []
            for _, row in group.iterrows():
                # Extract dictionary of the row and map to EngineCycleRecord
                row_dict = row.to_dict()
                # Ensure int types for unit and cycle
                row_dict['unit'] = int(row_dict['unit'])
                row_dict['cycle'] = int(row_dict['cycle'])
                
                record = EngineCycleRecord(**row_dict)
                records.append(record)
                
            trajectory = EngineTrajectory(unit=int(unit), records=records)
            trajectories.append(trajectory)
            
        return trajectories
