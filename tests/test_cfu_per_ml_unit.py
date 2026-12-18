"""Colony-forming units per millilitre is a concentration.

Decided by Jess Haley, 2026-12-16 [CFU per mL is a concentration]
(did_v2_go_forward_class_audit.md): a CFU/mL value is a concentration in the
`particles_per_liter` slot, factor 1000. The term registry's NCIT:C68902 row
therefore names that slot's canonical unit, read here from
tools/canonical_units.py rather than restated, with factor 1000
(1 CFU / 1 mL = 1000 CFU / 1 L).
"""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
from canonical_units import CANONICAL_UNITS  # noqa: E402

REGISTRY = os.path.join(REPO, "schemas", "registry", "did_v2_term_registry.json")
AUDIT = os.path.join(REPO, "docs", "plans", "did_v2_go_forward_class_audit.md")
TAG = "CFU per mL is a concentration"


def _terms():
    with open(REGISTRY) as fh:
        reg = json.load(fh)
    return reg["terms"] if isinstance(reg, dict) else reg


def test_the_decision_line_is_recorded():
    with open(AUDIT) as fh:
        audit = fh.read()
    assert f"Decided by Jess Haley, 2026-12-16 [{TAG}]" in audit


def test_cfu_per_ml_converts_into_particles_per_liter():
    terms = _terms()
    assert terms   # denominator: the registry was read
    rows = [t for t in terms if t.get("node") == "NCIT:C68902"]
    assert len(rows) == 1, len(rows)
    slot = [s for s in CANONICAL_UNITS["concentration"] if s[0] == "particles_per_liter"]
    assert len(slot) == 1
    _, unit_name, unit_node = slot[0]
    assert rows[0]["canonical_unit"] == {"node": unit_node, "name": unit_name}
    assert rows[0]["factor"] == 1000
    assert f"[{TAG}]" in rows[0]["decided"]
