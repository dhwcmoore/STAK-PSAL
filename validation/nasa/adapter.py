import sys
import os

# Try various import paths for ActualOccasion (referred to as Occasion)
try:
    from src.python.structura_sentinel.domain.occasion import ActualOccasion as Occasion
except ImportError:
    try:
        from structura_sentinel.domain.occasion import ActualOccasion as Occasion
    except ImportError:
        try:
            from domain.occasion import ActualOccasion as Occasion
        except ImportError:
            from occasion import ActualOccasion as Occasion

from validation.nasa.schema import EngineWindow

class CMAPSSAdapter:
    """Adapter to convert CMAPSS domain objects to Core Occasion objects."""

    @staticmethod
    def window_to_occasion(window: EngineWindow) -> Occasion:
        """
        Converts an EngineWindow into an Occasion.
        
        The operational settings and sensor values are mapped into the payload
        dictionary (Occasion's 'value' attribute), prefixed with 'cmapss_'.
        The window_end_cycle is used as the timestamp.
        """
        # The indices in window.data correspond to:
        # 0..2: setting_1 to setting_3
        # 3..23: sensor_1 to sensor_21
        
        payload = {}
        
        # Extract features across the window
        # We store them as a list of values per feature
        payload['cmapss_setting_1'] = [row[0] for row in window.data]
        payload['cmapss_setting_2'] = [row[1] for row in window.data]
        payload['cmapss_setting_3'] = [row[2] for row in window.data]
        
        for i in range(1, 22):
            payload[f'cmapss_sensor_{i}'] = [row[2 + i] for row in window.data]
            
        # Create the Occasion
        # Map fields to reasonable values for the CMAPSS dataset context
        occasion = Occasion(
            tag=f"cmapss_engine_{window.unit}",
            node_id=f"engine_{window.unit}",
            region_id="nasa_cmapss",
            semantic_type="engine_trajectory_window",
            timestamp=str(window.window_end_cycle),
            value=payload,
            mode="operational",
            quality={"status": "good"},
            provenance={"source": "cmapss_dataset"}
        )
        
        return occasion
