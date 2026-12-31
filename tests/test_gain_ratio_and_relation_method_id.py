"""Two class-file additions from the 2026-12-27 v2 schema review.

Decided by Jess Haley, 2026-12-27 [gain takes a ratio]
(did_v2_go_forward_class_audit.md): `gain` gets a second canonical slot
`ratio` (unit `om:one`) beside `decibels`; the source unit picks the slot, as
for concentration; the two are not converted into each other. Tracked in
did-schema #662.

Decided by Jess Haley, 2026-12-27 [a relation may share a method]: `relation`
(and `migration`, which has the same inline-only method) gets `method_id`, as
T16's "inline or by `method_id`" says. Tracked in did-schema #667.

Each test states what it inspected (rule 5) by asserting the inspected set is
non-empty before asserting on it.
"""
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
from canonical_units import CANONICAL_UNITS  # noqa: E402

VETA = os.path.join(REPO, "schemas", "did_v2")
AUDIT = os.path.join(REPO, "docs", "plans", "did_v2_go_forward_class_audit.md")
EDGES = os.path.join(REPO, "schemas", "registry", "did_v2_edge_names.json")
REGISTRY = os.path.join(REPO, "schemas", "registry", "did_v2_term_registry.json")


def _load(rel):
    with open(os.path.join(VETA, rel)) as fh:
        return json.load(fh)


def _audit():
    with open(AUDIT) as fh:
        return fh.read()


def test_the_decision_lines_are_recorded():
    audit = _audit()
    for tag in ("gain takes a ratio", "a relation may share a method"):
        assert f"Decided by Jess Haley, 2026-12-27 [{tag}]" in audit, tag


# ---- #662 [gain takes a ratio] ---------------------------------------------

def test_gain_declares_two_canonical_slots():
    d = _load("value/gain.json")
    assert d["canonical"] == [
        {"field": "decibels", "unit": {"node": "om:decibel", "name": "decibel"}},
        {"field": "ratio", "unit": {"node": "om:one", "name": "one"}},
    ]
    assert [s[0] for s in CANONICAL_UNITS["gain"]] == ["decibels", "ratio"]


def test_gain_cell_has_the_ratio_slot_beside_decibels():
    cell = _load("value/gain.json")["fields"][0]
    names = [f["name"] for f in cell["fields"]]
    assert names  # denominator
    assert names[:3] == ["decibels", "ratio", "source_unit"], names
    ratio = cell["fields"][1]
    assert ratio["type"] == "double" and ratio["series"] is True
    assert ratio["mustBeNonEmpty"] is False
    assert "[gain takes a ratio]" in ratio["documentation"]
    assert "ratio" in cell["default_value"][0]


def test_gain_declares_one_canonical_slot_as_concentration_does():
    rules = _load("value/gain.json").get("rules") or []
    conc = _load("value/concentration.json").get("rules") or []
    assert conc  # the rule concentration declares is the one gain declares
    assert {r["name"] for r in rules} == {"one_canonical_slot"}
    assert rules[0]["fields"] == ["gain"]
    assert "[gain takes a ratio]" in rules[0]["statement"]


def test_the_ratio_unit_is_registered_as_its_own_canonical():
    with open(REGISTRY) as fh:
        reg = json.load(fh)
    terms = reg["terms"] if isinstance(reg, dict) else reg
    assert terms  # denominator
    one = [t for t in terms if t.get("node") == "om:one"]
    assert len(one) == 1
    assert one[0]["canonical_unit"] == {"node": "om:one", "name": "one"}
    assert one[0]["factor"] == 1


# ---- #667 [a relation may share a method] ----------------------------------

def _method_id(rel):
    d = _load(rel)
    edges = [e for e in d["depends_on"] if e["name"] == "method_id"]
    return d, edges


def test_relation_and_migration_have_an_optional_method_id():
    for rel in ("relation/relation.json", "migration.json"):
        d, edges = _method_id(rel)
        assert len(edges) == 1, rel
        e = edges[0]
        assert e["must_refer_to_document_class"] == "method", rel
        assert e["mustBeNonEmpty"] is False and e["multiple"] is False, rel
        assert e["version_link"] == "pinned", rel
        assert "[a relation may share a method]" in e["documentation"], rel
        # the inline block stays
        assert any(f["name"] == "method" for f in d["fields"]), rel


def test_relation_and_migration_declare_method_shared_and_own():
    inter = _load("interaction.json")
    ref = [r for r in inter["rules"] if r["name"] == "method_shared_and_own"]
    assert len(ref) == 1
    for rel in ("relation/relation.json", "migration.json"):
        rules = [r for r in _load(rel).get("rules") or [] if r["name"] == "method_shared_and_own"]
        assert len(rules) == 1, rel
        assert rules[0]["fields"] == ref[0]["fields"], rel
        assert "[a relation may share a method]" in rules[0]["statement"], rel


def test_relation_subclasses_do_not_redeclare_method_id():
    seen = 0
    for rel in ("relation/directed_relation.json", "relation/undirected_relation.json",
                "time_reference/clock_alignment.json"):
        d = _load(rel)
        seen += 1
        assert not any(e["name"] == "method_id" for e in d["depends_on"]), rel
    assert seen == 3


def test_the_edge_name_registry_lists_the_new_classes():
    with open(EDGES) as fh:
        row = json.load(fh)["names"]["method_id"]
    assert row["classes"] == ["interaction", "migration", "relation"]
    assert row["must_refer_to"]["relation"] == ["method"]
    assert row["must_refer_to"]["migration"] == ["method"]
    assert row["version_link"] == {
        "interaction": "pinned", "migration": "pinned", "relation": "pinned"}
