"""tools/field_name_census.py: the flat-layout field-name census (did-schema #414).

Each collision kind is planted in a temporary tree and must be found; the live
tree is read with its denominator checked against an independent walk, so an
instrument that read nothing cannot pass.
"""
import glob
import json
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(REPO, "tools", "field_name_census.py")
sys.path.insert(0, os.path.join(REPO, "tools"))
import field_name_census as FNC  # noqa: E402


def _field(name, typ="char", required=False, fields=None, constraints=None):
    f = {"name": name, "type": typ, "mustBeNonEmpty": required,
         "mustBeScalar": True, "constraints": constraints or {}, "ontology": None}
    if fields is not None:
        f["fields"] = fields
    return f


def _cls(name, fields=(), supers=(), abstract=False, value_kind=None, edges=()):
    dc = {"class_name": name, "class_version": "1.0.0",
          "superclasses": [{"class_name": s} for s in supers]}
    if abstract:
        dc["abstract"] = True
    if value_kind:
        dc["value_kind"] = value_kind
    return {"document_class": dc, "fields": list(fields), "file": [],
            "depends_on": [{"name": e} for e in edges]}


def _tree(tmp, classes, registry=None):
    """classes: {relative path under did_v2: class json}."""
    for rel, j in classes.items():
        p = os.path.join(tmp, "schemas", "did_v2", rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            json.dump(j, fh)
    if registry is not None:
        p = os.path.join(tmp, "schemas", "registry", FNC.REGISTRY_NAME)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w") as fh:
            json.dump(registry, fh)
    return str(tmp)


def _base_tree():
    return {
        "base.json": _cls("base", [_field("id", "did_uid", True)]),
        "entity.json": _cls("entity", [_field("name"), _field("type", "ontology_term")], ["base"]),
        "method.json": _cls("method", [_field("name")], ["base"]),
        "statement.json": _cls("statement", [_field("notes")], ["base"],
                               abstract=True, value_kind={"root": "value", "count": 1}),
        "observation.json": _cls("observation", [], ["statement"]),
        "value/value.json": _cls("value", [_field("data_type")], ["base"], abstract=True),
        "value/mass.json": _cls("mass", [_field("value", "mass", fields=[
            _field("grams", "double"), _field("count", "integer")])], ["value"]),
        "value/dose.json": _cls("dose", [_field("value", "structure", fields=[
            _field("count", "count")])], ["value"]),
    }


def _census(root):
    classes, n = FNC.load_classes(root)
    reg, _ = FNC.load_registry(root)
    return FNC.census(classes, reg), n


def test_a_clean_shared_name_is_not_a_collision(tmp_path):
    c, n = _census(_tree(tmp_path, _base_tree()))
    assert n == 8 and c["classes"] == 8
    assert c["multi_class_names"] == ["name", "value"]
    assert c["collisions"] == []


def test_a_name_with_two_types_is_a_type_collision(tmp_path):
    t = _base_tree()
    t["method.json"] = _cls("method", [_field("name", "ontology_term")], ["base"])
    c, _ = _census(_tree(tmp_path, t))
    assert [(x["name"], x["kind"]) for x in c["collisions"]] == [("name", FNC.TYPE)]


def test_one_type_with_different_slots_is_a_shape_collision(tmp_path):
    t = _base_tree()
    t["entity.json"]["fields"].append(_field("method", "structure", fields=[_field("term")]))
    t["method.json"]["fields"].append(_field("method", "structure", fields=[_field("recipe")]))
    c, _ = _census(_tree(tmp_path, t))
    assert [(x["name"], x["kind"]) for x in c["collisions"]] == [("method", FNC.SHAPE)]


def test_a_required_ness_difference_is_a_constraint_collision(tmp_path):
    t = _base_tree()
    t["method.json"] = _cls("method", [_field("name", required=True)], ["base"])
    c, _ = _census(_tree(tmp_path, t))
    assert [(x["name"], x["kind"]) for x in c["collisions"]] == [("name", FNC.CONSTRAINT)]
    assert "mustBeNonEmpty" in c["collisions"][0]["detail"]


def test_a_field_named_like_an_envelope_key_is_reserved(tmp_path):
    t = _base_tree()
    t["method.json"]["fields"].append(_field("files", "string"))
    c, _ = _census(_tree(tmp_path, t))
    assert c["reserved"] == [{"name": "files", "classes": ["method"]}]


def test_value_is_compared_per_kind_and_reported_outside_one(tmp_path):
    t = _base_tree()
    t["demo.json"] = _cls("demo", [_field("value", "double")], ["base"])
    c, _ = _census(_tree(tmp_path, t))
    assert not [x for x in c["collisions"] if x["name"] == "value"]
    assert c["kinds"] == ["dose", "mass"]
    assert c["role_outside_kinds"] == ["demo"]
    assert c["slot_type_conflicts"] == {"value.count": {"count": ["dose"], "integer": ["mass"]}}


def test_a_name_a_direction_and_a_kind_both_declare_is_an_overlap(tmp_path):
    t = _base_tree()
    t["value/mass.json"]["fields"].append(_field("notes"))
    c, _ = _census(_tree(tmp_path, t))
    assert c["directions"] == ["observation", "statement"]
    assert {"direction": "observation", "kind": "mass", "name": "notes"} in c["overlaps"]
    assert len(c["overlaps"]) == 2


def test_an_edge_named_like_a_field_is_reported(tmp_path):
    t = _base_tree()
    t["method.json"]["depends_on"] = [{"name": "type"}]
    c, _ = _census(_tree(tmp_path, t))
    assert c["edge_field_names"] == ["type"]


def test_a_field_named_like_a_class_is_listed(tmp_path):
    t = _base_tree()
    t["entity.json"]["fields"].append(_field("method", "structure"))
    c, _ = _census(_tree(tmp_path, t))
    assert c["class_field_names"] == ["method", "value"]


def test_the_registry_is_checked_against_the_tree(tmp_path):
    reg = {"names": {"id": {"type": "did_uid"}, "name": {"type": "ontology_term"},
                     "gone": {"type": "char"}, "value": {"type": "per value kind"},
                     "type": {"type": "ontology_term", "open": "Proposed (not decided): x"}}}
    c, _ = _census(_tree(tmp_path, _base_tree(), reg))
    r = c["registry"]
    assert r["rows"] == 5
    assert r["missing"] == ["data_type", "notes"]
    assert r["stale"] == ["gone"]
    assert r["mismatched"] == [{"name": "name", "registry": "ontology_term", "tree": ["char"]}]
    assert r["open"] == ["type"]


def test_a_missing_registry_is_not_read_never_clean(tmp_path):
    root = _tree(tmp_path, _base_tree())
    out = subprocess.run([sys.executable, TOOL, "--root", root],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 0
    assert out.stdout.splitlines()[0].startswith("DENOMINATOR: 8 class file(s) read")
    assert "field-name registry: NOT READ" in out.stdout
    assert "REGISTRY AGAINST THE TREE" not in out.stdout


def test_an_unreadable_class_file_stops_the_census(tmp_path):
    root = _tree(tmp_path, _base_tree())
    with open(os.path.join(root, "schemas", "did_v2", "broken.json"), "w") as fh:
        fh.write("{not json")
    out = subprocess.run([sys.executable, TOOL, "--root", root],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 2
    assert "CENSUS NOT TAKEN" in out.stdout


def test_an_empty_tree_stops_the_census(tmp_path):
    os.makedirs(os.path.join(tmp_path, "schemas", "did_v2"))
    out = subprocess.run([sys.executable, TOOL, "--root", str(tmp_path)],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 2
    assert "0 class files read" in out.stdout


def _independent_walk():
    names, decls = set(), 0
    files = glob.glob(os.path.join(REPO, "schemas", "did_v2", "**", "*.json"), recursive=True)
    for p in files:
        with open(p) as fh:
            for f in json.load(fh).get("fields") or []:
                names.add(f["name"])
                decls += 1
    return len(files), names, decls


def test_the_live_census_reads_the_whole_tree():
    files, names, decls = _independent_walk()
    assert files > 0 and decls > 0
    c, n = _census(REPO)
    assert n == files
    assert c["names"] == len(names)
    assert c["declarations"] == decls


def test_the_live_registry_has_one_row_per_tree_name():
    c, _ = _census(REPO)
    r = c["registry"]
    assert r is not None, "schemas/registry/did_v2_field_names.json was not read"
    assert r["rows"] == c["names"]
    assert (r["missing"], r["stale"], r["mismatched"]) == ([], [], [])


def test_no_live_registry_row_claims_a_decision_it_does_not_cite():
    """Operating rule 4: a row is decided only when it cites its decision line."""
    with open(os.path.join(REPO, "schemas", "registry", FNC.REGISTRY_NAME)) as fh:
        rows = json.load(fh)["names"]
    assert len(rows) > 0
    decided_without_line = [n for n, r in rows.items()
                            if r.get("status") != "Proposed (not decided)"
                            and "Decided by" not in str(r.get("decision", ""))]
    assert decided_without_line == []


@pytest.mark.parametrize("flag", ["--classes"])
def test_the_live_run_prints_its_denominator_first(flag):
    out = subprocess.run([sys.executable, TOOL, flag], capture_output=True, text=True,
                         check=False, cwd=REPO)
    assert out.returncode == 0
    first = out.stdout.splitlines()[0]
    files, _, _ = _independent_walk()
    assert first.startswith(f"DENOMINATOR: {files} class file(s) read")
    assert "FLATTENED FIELD LIST PER CLASS" in out.stdout


# --------------------------------------------------------------------------
# recorded targets (did-schema #414 step 2): report-only
# --------------------------------------------------------------------------

def _decided(aspects):
    return {"status": "Decided in part (see `decided`); the rest Proposed (not decided)",
            "decided": {a: {"tag": t, "what": "x"} for a, t in aspects.items()},
            "decision": [f"Decided by Jess Haley, 2026-12-01 [{t}] (doc)"
                         for t in sorted(set(aspects.values()))]}


def _never_resolves(document, tag):
    return {"resolved": False}


def test_targets_and_text_kinds_are_reported_with_what_they_rest_on():
    rows = {
        "a": {"type": "char", "target_name": "ab", "text_kind": "file_pattern",
              **_decided({"name": "t1", "text_kind": "t2"})},
        "b": {"type": "char", "target_name": "ab", **_decided({"name": "t1"})},
        "c": {"type": "char", "target_name": "d", "text_kind": "regex",
              "status": "Proposed (not decided)"},
        "d": {"type": "char", "status": "Proposed (not decided)"},
    }
    r = FNC.target_check(rows, resolve=lambda doc, tag: {"resolved": tag == "t1"})
    assert r["targets"] == {"a": "ab", "b": "ab", "c": "d"}
    assert r["shared_targets"] == {"ab": ["a", "b"]}
    assert r["target_is_row"] == [("c", "d")]
    assert r["unknown_text_kinds"] == ["c"]
    # a target or text kind no decision stands behind is reported (rule 4)
    assert r["undecided_target"] == ["c"]
    assert r["undecided_text_kind"] == ["c"]
    assert (r["decided_tags"], r["tags_resolved"], r["tags_unresolved"]) == (2, 1, ["t2"])


def test_a_decided_aspect_not_cited_or_a_status_that_disagrees_is_reported():
    rows = {"a": {"type": "char", **_decided({"name": "t1"})},
            "b": {"type": "char", "status": "Proposed (not decided)",
                  "decided": {"colour": {"tag": "t1", "what": "x"}}}}
    rows["a"]["decision"] = []
    r = FNC.target_check(rows, resolve=_never_resolves)
    assert r["uncited"] == [("a", "name"), ("b", "colour")]
    assert r["unknown_aspects"] == [("b", "colour")]
    assert r["status_mismatch"] == ["b"]
    assert r["tags_resolved"] == 0


def test_the_live_registry_records_targets_only_where_a_resolving_decision_names_them():
    with open(os.path.join(REPO, "schemas", "registry", FNC.REGISTRY_NAME)) as fh:
        rows = json.load(fh)["names"]
    r = FNC.target_check(rows)
    assert r["decided_tags"] > 0
    assert r["tags_resolved"] == r["decided_tags"], r["tags_unresolved"]
    assert (r["undecided_target"], r["undecided_text_kind"], r["unknown_text_kinds"],
            r["uncited"], r["unknown_aspects"], r["status_mismatch"]) == ([],) * 6


def test_recorded_targets_are_not_built_into_the_class_files():
    """Step 2 records target names only: the renames land siblings first, so no
    class file may declare a target name a row records for another name."""
    with open(os.path.join(REPO, "schemas", "registry", FNC.REGISTRY_NAME)) as fh:
        rows = json.load(fh)["names"]
    c, _ = _census(REPO)
    targets = {t for n, r in rows.items() for t in [r.get("target_name")] if t}
    new_names = targets - set(rows)
    assert new_names, "no recorded target names were read"
    assert sorted(new_names & set(c["decls"])) == []
