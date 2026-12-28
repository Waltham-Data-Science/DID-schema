"""`formulation.formulation_type` (did_v2_study_plan.md): what kind of mixture a recipe is.

`formulation.type` until [three renames finished] (Jess Haley, 2026-12-28,
did_v2_go_forward_class_audit.md), as `entity.type` became `entity_type`.
"""
import json
from pathlib import Path

VALUE = Path(__file__).resolve().parent.parent / "schemas/did_v2/value"


def test_a_formulation_can_say_what_kind_of_mixture_it_is():
    with (VALUE / "formulation.json").open() as f:
        d = json.load(f)
    # one payload field (T14), the cell named for its kind ([a quantity cell
    # is named for its kind], Jess Haley, 2026-12-02)
    assert [x["name"] for x in d["fields"]] == ["formulation"], "one payload field (T14)"
    sub = {x["name"]: x for x in d["fields"][0]["fields"]}
    assert "type" not in sub, "renamed formulation_type ([three renames finished])"
    t = sub["formulation_type"]
    assert t["type"] == "ontology_term"
    assert t["mustBeNonEmpty"] is False
    assert t["constraints"] == {"binding": {"strength": "preferred", "node_form": "curie"}}
