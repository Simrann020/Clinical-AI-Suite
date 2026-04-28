from __future__ import annotations

import re
from typing import Dict, List


KNOWN_MUTATIONS = [
    # Lung cancer
    "EGFR", "ALK", "ROS1", "MET", "RET", "KRAS", "BRAF", "NTRK1", "NTRK2", "NTRK3",
    # Breast / gynecologic
    "BRCA1", "BRCA2", "HER2", "ERBB2", "PIK3CA", "PTEN",
    # Colorectal / GI
    "APC", "MLH1", "MSH2", "MSH6", "PMS2",
    # Pan-cancer
    "TP53", "STK11", "KEAP1", "NF1", "NF2", "ATM", "CDKN2A", "RB1", "VHL",
    # Hematologic
    "FLT3", "IDH1", "IDH2", "NPM1", "JAK2", "BCR", "ABL1",
    # FGFR family
    "FGFR1", "FGFR2", "FGFR3", "FGFR4",
    # Other targeted
    "CDK4", "CDK6", "MDM2", "NOTCH1", "SMAD4", "ARID1A",
]

_MUTATION_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(m) for m in KNOWN_MUTATIONS) + r")\b",
    re.IGNORECASE,
)
_ECOG_PATTERN = re.compile(r"\bECOG\s*[:=]?\s*([0-4])\b", re.IGNORECASE)


def extract_entities(clinical_notes: str) -> Dict[str, List[str]]:
    """
    Lightweight stand-in for BioBERT NER.
    Can be replaced by a transformer model without changing agent contracts.
    """
    text = clinical_notes or ""
    found_mutations = sorted({m.upper() for m in _MUTATION_PATTERN.findall(text)})
    ecog_matches = _ECOG_PATTERN.findall(text)
    return {
        "mutations": found_mutations,
        "ecog": ecog_matches[:1],
    }
