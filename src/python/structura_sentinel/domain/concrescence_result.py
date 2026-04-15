"""
concrescence_result.py — ConcrescenceResult dataclass.

Carries the output of the Concrescence Operator for a single region-occasion.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ConcrescenceResult:
    """
    Result of applying the Concrescence Operator to one region at one timestep.

    Fields
    ------
    region_id : str
        The region this result belongs to.
    concrescence : float
        C(R,t,μ) in [0,1].  Multiplicative combination of channel scores.
        One failing channel drags the total down hard.
    strain : float
        1 - concrescence.
    rupture_tendency : float
        σ(a·Strain + b·ΔStrain + c·Crit(R)) — probability-like value in [0,1].
    components : Dict[str, float]
        Per-channel fractional-memory scores that fed into the product:
        {"topological": T̃, "physical": P̃, "historical": H, "mode": M}
    weights : Dict[str, float]
        Channel weights used in the exponent: wT, wP, wH, wM.
    criticality_boost : float
        Additional strain boost applied due to criticality class of the region.
    diagnostics : Dict[str, object]
        Free-form diagnostic data (history lengths, kernel values, etc.).
    """

    region_id: str
    concrescence: float
    strain: float
    rupture_tendency: float
    components: Dict[str, float] = field(default_factory=dict)
    weights: Dict[str, float] = field(default_factory=dict)
    criticality_boost: float = 0.0
    diagnostics: Dict[str, object] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "region_id": self.region_id,
            "concrescence": round(self.concrescence, 4),
            "strain": round(self.strain, 4),
            "rupture_tendency": round(self.rupture_tendency, 4),
            "components": {k: round(v, 4) for k, v in self.components.items()},
            "weights": self.weights,
            "criticality_boost": round(self.criticality_boost, 4),
            "diagnostics": self.diagnostics,
        }
