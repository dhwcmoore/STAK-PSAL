"""
occasion_builder.py — Builds ActualOccasion instances from a raw data bundle.

The *bundle* is a flat dict mapping tag → value (float or bool).
The *tag_map* is the dict from tag_map.json["tags"].

Each tag that appears in the tag_map and has a value in the bundle becomes
one ActualOccasion.  Tags absent from the bundle are silently skipped.

Public API
----------
build_occasions(bundle, tag_map, mode, timestamp) -> List[ActualOccasion]
"""

from typing import Any, Dict, List, Optional

from occasion import ActualOccasion


def build_occasions(
    bundle: Dict[str, Any],
    tag_map: Dict[str, Any],
    mode: str,
    timestamp: Optional[Any] = None,
) -> List[ActualOccasion]:
    """
    Convert a raw sensor bundle into ActualOccasion objects.

    Parameters
    ----------
    bundle : dict
        {tag_id: value} — raw sensor readings for one timestep.
    tag_map : dict
        Contents of tag_map.json["tags"]: {tag_id: tag_meta_dict}.
    mode : str
        Current operating mode string (e.g. "steady_state").
    timestamp : any, optional
        Timestamp for the occasion (datetime, int, float, or None).

    Returns
    -------
    List of ActualOccasion, one per matched tag.
    """
    occasions: List[ActualOccasion] = []

    for tag_id, value in bundle.items():
        meta = tag_map.get(tag_id)
        if meta is None:
            # Tag not in map — skip silently; unknown tags are not occasions
            continue

        # Quality: mark as "ok" unless value is None
        quality = "ok" if value is not None else "missing"

        occasion = ActualOccasion(
            tag=tag_id,
            node_id=meta.get("component_id", tag_id),
            region_id=meta.get("region_id", ""),
            semantic_type=meta.get("semantic_type", ""),
            timestamp=timestamp,
            value=value,
            mode=mode,
            quality=quality,
            provenance="ingestion",
        )
        occasions.append(occasion)

    return occasions


def occasions_for_region(
    occasions: List[ActualOccasion],
    region_id: str,
) -> List[ActualOccasion]:
    """Filter a list of occasions to those belonging to region_id."""
    return [o for o in occasions if o.region_id == region_id]


def bundle_from_occasions(occasions: List[ActualOccasion]) -> Dict[str, Any]:
    """
    Reconstruct a flat {node_id: value} dict from a list of occasions.
    Used by coherence evaluators that expect a node-keyed dict.
    """
    return {o.node_id: o.value for o in occasions if o.quality == "ok"}
