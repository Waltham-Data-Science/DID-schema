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
    ereg, _ = FNC.load_registry(root, FNC.EDGE_REGISTRY_NAME)
    return FNC.census(classes, reg, ereg), n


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
    # a name only retiring classes declare needs no row (Jess Haley, 2026-12-11
    # [field meanings batch 3] (2): the `clock` row leaves with
    # clock_alignment_configuration)
    assert r["rows"] + len(r["retiring_only_without_row"]) == c["names"]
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

def _decided(aspects, text_kind=None):
    row = {"decided": {a: {"tag": t, "what": "x"} for a, t in aspects.items()},
           "decision": [f"Decided by Jess Haley, 2026-12-01 [{t}] (doc)"
                        for t in sorted(set(aspects.values()))]}
    if text_kind:
        row["text_kind"] = text_kind
    row["status"] = FNC.row_status(row)
    return row


def _never_resolves(document, tag):
    return {"resolved": False}


def test_targets_and_text_kinds_are_reported_with_what_they_rest_on():
    rows = {
        "a": {"type": "char", "target_name": "ab",
              **_decided({"name": "t1", "text_kind": "t2"}, text_kind="file_pattern")},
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


def test_a_status_names_the_decided_aspects_and_lists_the_rest_as_proposed():
    """Operating rule 4: a status says which aspects a line decided, with its tag,
    and which no line decided; it never reads as more decided than `decided`."""
    assert FNC.row_status({"type": "char"}) == "Proposed (not decided)"
    row = _decided({"meaning": "field meanings batch 2"})
    assert row["status"] == ("Decided: meaning ([field meanings batch 2]); "
                             "Proposed (not decided): name, type")
    both = _decided({"name": "b3", "meaning": "b3"})
    assert both["status"] == "Decided: name ([b3]), meaning ([b3]); Proposed (not decided): type"
    kinded = _decided({"name": "r"}, text_kind="hash")
    assert kinded["status"] == ("Decided: name ([r]); "
                                "Proposed (not decided): meaning, text_kind, type")
    full = _decided({"name": "a", "meaning": "b", "type": "c"})
    assert full["status"] == "Decided: name ([a]), meaning ([b]), type ([c])"
    # a status that claims an aspect `decided` does not hold, or the old
    # summary form, is reported
    over = dict(row, status="Decided: name ([field meanings batch 2]), meaning "
                            "([field meanings batch 2]); Proposed (not decided): type")
    old = dict(row, status="Decided in part (see `decided`); the rest Proposed (not decided)")
    r = FNC.target_check({"over": over, "old": old, "ok": row}, resolve=_never_resolves)
    assert r["status_mismatch"] == ["old", "over"]


def test_the_live_registry_holds_no_row_for_mock_once_demo_retires():
    """[field meanings batch 3] (2): the `mock` row leaves the field-name registry
    when `demo` retires; `demo` is in retiring/ ([demo class retires; v1 demo
    deferred]) and is the only class declaring `mock`."""
    with open(os.path.join(REPO, "schemas", "registry", FNC.REGISTRY_NAME)) as fh:
        rows = json.load(fh)["names"]
    assert "mock" not in rows
    c, _ = _census(REPO)
    assert "mock" in c["registry"]["retiring_only_without_row"]


def test_a_retiring_only_text_kind_needs_no_row_but_stays_in_the_closed_set(tmp_path):
    """[field meanings batch 4a] (1) (Jess Haley, 2026-12-15): rows that only
    retiring/ classes declare leave the registry, as [field meanings batch 3]
    (2) has a row leave when its class retires. E5 then has no row to compare
    a retiring class's `text_kind` with; it still holds that text_kind to the
    closed set, and still compares every other declaration with its row."""
    t = _base_tree()
    t["retiring/old.json"] = _cls("old", [dict(_field("pat", "string"), text_kind="file_pattern"),
                                         dict(_field("bad", "string"), text_kind="regex")],
                                  ["base"])
    t["method.json"]["fields"].append(dict(_field("cls"), text_kind="code_class"))
    rows = {"cls": {"type": "char", "meaning": "x", "text_kind": "file_path"}}
    c, _ = _census(_tree(tmp_path, t, {"names": rows}))
    got = {(x["class"], x["name"]) for x in c["text_kind_mismatch"]}
    assert got == {("old", "bad"), ("method", "cls")}
    assert {"pat", "bad"} <= set(c["registry"]["retiring_only_without_row"])


def test_the_live_registry_records_targets_only_where_a_resolving_decision_names_them():
    with open(os.path.join(REPO, "schemas", "registry", FNC.REGISTRY_NAME)) as fh:
        rows = json.load(fh)["names"]
    r = FNC.target_check(rows)
    assert r["decided_tags"] > 0
    assert r["tags_resolved"] == r["decided_tags"], r["tags_unresolved"]
    assert (r["undecided_target"], r["undecided_text_kind"], r["unknown_text_kinds"],
            r["uncited"], r["unknown_aspects"], r["status_mismatch"]) == ([],) * 6


def test_the_decided_renames_are_built_into_the_class_files():
    """On the flat-switch branch (did-schema #414) the decided renames are built
    ([field renames for consistency], [timestamps, entity_type and text_kind],
    [document_creation_timestamp], Jess Haley, 2026-12-01): each row keyed by
    its new name lists the old names in `renamed_from`, the tree declares the
    new name and no class file declares an old one."""
    with open(os.path.join(REPO, "schemas", "registry", FNC.REGISTRY_NAME)) as fh:
        rows = json.load(fh)["names"]
    c, _ = _census(REPO)
    renamed = {n: r["renamed_from"] for n, r in rows.items() if r.get("renamed_from")}
    assert renamed, "no renamed row was read"
    # No rename is held. `acquisition_reader.reader_string -> format` was held
    # (its row kept `target_name`) until [field meanings batch 4a] (Jess Haley,
    # 2026-12-15) removed the row: `acquisition_reader` retires and the reader's
    # format is an assertion about the rig ([DAQ setup is statements about the
    # rig]). A row with a `target_name` is a rename recorded and not built.
    held = set()
    assert sorted(n for n, r in rows.items() if r.get("target_name")) == sorted(held), \
        "a rename is recorded, not built"
    old = {o for olds in renamed.values() for o in olds}
    assert sorted(old & set(c["decls"])) == []
    assert sorted(set(renamed) - set(c["decls"])) == []


# --------------------------------------------------------------------------
# the edge registry (Decided by Jess Haley, 2026-12-02 [edge names get a
# registry], did_v2_go_forward_class_audit.md): report-only
# --------------------------------------------------------------------------

def _edge(name, target):
    return {"name": name, "mustBeNonEmpty": False, "documentation": "x",
            "must_refer_to_document_class": target}


def _edge_tree():
    t = _base_tree()
    t["base.json"]["depends_on"] = [_edge("session_id", "entity")]
    t["method.json"]["depends_on"] = [_edge("parent_id", "method"),
                                      _edge("entity_id", "entity")]
    t["statement.json"]["depends_on"] = [_edge("entity_id", "entity"),
                                         _edge("value_id", "value")]
    return t


def _write_edge_registry(root, rows):
    p = os.path.join(root, "schemas", "registry", FNC.EDGE_REGISTRY_NAME)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as fh:
        json.dump({"names": rows}, fh)


def _row(targets, status="Proposed (not decided)", meaning="m"):
    return {"classes": sorted(targets), "must_refer_to": targets,
            "meaning": meaning, "status": status}


def test_the_edge_registry_is_checked_against_the_tree(tmp_path):
    root = _tree(tmp_path, _edge_tree())
    _write_edge_registry(root, {
        "session_id": _row({"base": ["entity"]}),
        # a target the tree does not declare
        "parent_id": _row({"method": ["entity"]}),
        # a class the tree does not declare it on
        "entity_id": _row({"method": ["entity"], "statement": ["entity"],
                           "observation": ["entity"]}, meaning=""),
        "gone_id": _row({"base": ["base"]}),
    })
    c, _ = _census(root)
    e = c["edge_registry"]
    assert c["edge_names"] == 4 and c["edge_declarations"] == 5
    assert e["rows"] == 4
    assert e["missing"] == ["value_id"]
    assert e["stale"] == ["gone_id"]
    assert [(m["name"], m["what"]) for m in e["mismatched"]] == [
        ("entity_id", "classes"), ("entity_id", "targets on observation"),
        ("parent_id", "targets on method")]
    assert e["no_meaning"] == ["entity_id"]


def test_a_multi_target_edge_is_compared_as_a_set(tmp_path):
    t = _edge_tree()
    t["method.json"]["depends_on"] = [_edge("parent_id", "value, entity,method")]
    root = _tree(tmp_path, t)
    _write_edge_registry(root, {
        "session_id": _row({"base": ["entity"]}),
        "parent_id": _row({"method": ["entity", "method", "value"]}),
        "entity_id": _row({"statement": ["entity"]}),
        "value_id": _row({"statement": ["value"]}),
    })
    c, _ = _census(root)
    assert c["edge_decls"]["parent_id"] == {"method": ["entity", "method", "value"]}
    assert c["edge_registry"]["mismatched"] == []


def test_an_edge_named_like_a_field_is_reported_by_the_edge_registry(tmp_path):
    t = _edge_tree()
    t["method.json"]["depends_on"].append(_edge("notes", "base"))
    root = _tree(tmp_path, t)
    _write_edge_registry(root, {})
    c, _ = _census(root)
    assert c["edge_registry"]["field_names"] == ["notes"]
    assert c["edge_registry"]["missing"] == ["entity_id", "notes", "parent_id",
                                             "session_id", "value_id"]


def test_an_edge_row_decided_without_a_resolving_cited_line_is_reported():
    edecls = {"parent_id": {"method": ["method"]}, "relatum_id": {"r": ["entity"]},
              "x_id": {"m": ["base"]}}
    part = "Decided in part (see `decided`); the rest Proposed (not decided)"
    rows = {
        "parent_id": {**_row({"method": ["method"]}, status=part),
                      "decided": {"meaning": {"tag": "t1", "what": "x"}},
                      "decision": ["Decided by Jess Haley, 2026-12-01 [t1] (doc)"]},
        "relatum_id": {**_row({"r": ["entity"]}, status=part),
                       "decided": {"colour": {"tag": "t2", "what": "x"}},
                       "decision": []},
        # decided aspects claimed under a Proposed status
        "x_id": {**_row({"m": ["base"]}), "decided": {"name": {"tag": "t1", "what": "x"}},
                 "decision": ["Decided by Jess Haley, 2026-12-01 [t1] (doc)"]},
    }
    e = FNC.edge_registry_check(edecls, set(), {"names": rows},
                                resolve=lambda doc, tag: {"resolved": tag == "t1"})
    assert e["decided_rows"] == ["parent_id", "relatum_id", "x_id"]
    assert e["uncited"] == [("relatum_id", "colour")]
    assert e["unknown_aspects"] == [("relatum_id", "colour")]
    assert e["status_mismatch"] == ["x_id"]
    assert (e["decided_tags"], e["tags_resolved"], e["tags_unresolved"]) == (2, 1, ["t2"])


def test_a_missing_edge_registry_is_not_read_never_clean(tmp_path):
    root = _tree(tmp_path, _edge_tree())
    out = subprocess.run([sys.executable, TOOL, "--root", root],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 0
    assert out.stdout.splitlines()[0].startswith("DENOMINATOR: 8 class file(s) read")
    assert "edge-name registry: NOT READ" in out.stdout
    assert "EDGE REGISTRY: NOT READ" in out.stdout
    assert "4 tree edge name(s), none compared" in out.stdout


def _independent_edge_walk():
    edges = {}
    files = glob.glob(os.path.join(REPO, "schemas", "did_v2", "**", "*.json"), recursive=True)
    for p in files:
        with open(p) as fh:
            j = json.load(fh)
        for e in j.get("depends_on") or []:
            t = sorted(x.strip() for x in e["must_refer_to_document_class"].split(","))
            edges.setdefault(e["name"], {})[j["document_class"]["class_name"]] = t
    return edges


def _live_edge_rows():
    with open(os.path.join(REPO, "schemas", "registry", FNC.EDGE_REGISTRY_NAME)) as fh:
        return json.load(fh)["names"]


def test_the_live_edge_registry_has_one_row_per_tree_edge_with_its_targets():
    edges = _independent_edge_walk()
    assert len(edges) > 0
    rows = _live_edge_rows()
    assert sorted(rows) == sorted(edges)
    for n, row in rows.items():
        assert row["classes"] == sorted(edges[n]), n
        assert row["must_refer_to"] == edges[n], n
        assert row["meaning"].strip(), n
    c, _ = _census(REPO)
    e = c["edge_registry"]
    assert e is not None, "schemas/registry/did_v2_edge_names.json was not read"
    assert c["edge_names"] == len(edges)
    assert (e["missing"], e["stale"], e["mismatched"]) == ([], [], [])


def test_only_the_edge_rows_a_decision_names_are_decided():
    """Operating rule 4: [parent_id has one meaning] and [relatum_id kept] are the
    only decisions naming an edge row; every other row stays Proposed."""
    rows = _live_edge_rows()
    decided = sorted(n for n, r in rows.items() if r["status"] != "Proposed (not decided)")
    assert decided == ["parent_id", "relatum_id"]
    assert {a: x["tag"] for a, x in rows["parent_id"]["decided"].items()} == {
        "name": "parent_id has one meaning", "meaning": "parent_id has one meaning"}
    assert {a: x["tag"] for a, x in rows["relatum_id"]["decided"].items()} == {
        "name": "relatum_id kept"}
    for n in decided:
        assert all("Decided by" in line for line in rows[n]["decision"]), n
    e = FNC.edge_registry_check(_independent_edge_walk(), set(), {"names": rows})
    assert e["tags_resolved"] == e["decided_tags"] == 2, e["tags_unresolved"]
    assert (e["uncited"], e["unknown_aspects"], e["status_mismatch"]) == ([], [], [])


def test_the_live_run_reports_the_edge_registry_after_its_denominator():
    out = subprocess.run([sys.executable, TOOL], capture_output=True, text=True,
                         check=False, cwd=REPO)
    assert out.returncode == 0
    lines = out.stdout.splitlines()
    n = len(_independent_edge_walk())
    assert f"edge names {n} (" in lines[1]
    assert any(line.startswith(f"EDGE REGISTRY: {n} row(s) against {n} tree edge name(s)")
               for line in lines)


def test_the_text_kind_closed_set_is_the_meta_schema_enum_without_code_class():
    """`text_kind`'s allowed values in the meta-schema and the census's closed
    set are one list, and `code_class` is in neither: it marked only
    `probe_map_class`, which left with its retiring class ([field meanings
    batch 4a]), and T22 stores no code class name ([tenets T21 and T22])."""
    with open(os.path.join(REPO, "schemas", "registry", "did_schema_meta.json")) as fh:
        meta = json.load(fh)
    enums = []

    def walk(x):
        if isinstance(x, dict):
            if isinstance(x.get("text_kind"), dict) and "enum" in x["text_kind"]:
                enums.append(x["text_kind"]["enum"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(meta)
    assert len(enums) == 1, enums
    assert tuple(enums[0]) == FNC.TEXT_KINDS
    assert "code_class" not in FNC.TEXT_KINDS


# ---------------------------------------------------------------------------
# nested slots and entry shapes (Jess Haley, 2026-12-27 [one consistency
# batch] D3, did_v2_go_forward_class_audit.md)
# ---------------------------------------------------------------------------

def _entry_tree():
    t = _base_tree()
    t["statement.json"] = _cls("statement", [
        _field("notes"),
        _field("conditions", "structure", fields=[
            _field("variable", "ontology_term"), _field("numeric", "matrix"),
            _field("term", "ontology_term")])],
        ["base"], abstract=True, value_kind={"root": "value", "count": 1})
    t["value/mass.json"] = _cls("mass", [_field("mass", "mass", fields=[
        _field("grams", "double"), _field("source_numeric", "double"),
        _field("statistics", "structure", fields=[
            _field("variable", "ontology_term"), _field("numeric", "double")])])],
        ["value"])
    return t


def _shapes(**over):
    shapes = {
        "condition entry": {"slots": ["variable", "numeric", "term"],
                            "declared_at": ["*.conditions", "*.statistics"]},
        "kind cell": {"slots": ["source_numeric", "statistics"],
                      "declared_at": ["<kind cell>"]},
    }
    shapes.update(over)
    return {"names": {}, "entry_shapes": {"shapes": shapes}}


def test_nested_slots_with_two_types_are_reported_not_failed(tmp_path):
    root = _tree(tmp_path, _entry_tree(), _shapes())
    c, _ = _census(root)
    # `numeric`: matrix on the condition, double on the statistic
    assert set(c["nested"]["multi_type"]["numeric"]) == {"matrix", "double"}, c["nested"]
    assert c["nested"]["declarations"] > 0
    assert not [v for v in FNC.violations(c) if "numeric" in v]


def test_the_entry_shapes_cover_their_declarations(tmp_path):
    root = _tree(tmp_path, _entry_tree(), _shapes())
    c, _ = _census(root)
    es = c["entry_shapes"]
    assert es["shapes"]["condition entry"]["declarations"] == 2, es
    assert es["shapes"]["kind cell"]["declarations"] == 1, es
    assert es["canonical_slots"] == {"mass.mass": ["grams"]}, es
    assert not [v for v in FNC.violations(c) if v.startswith("E6")]


def test_a_covered_declaration_with_a_slot_its_shape_lacks_fails(tmp_path):
    shapes = _shapes(**{"condition entry": {"slots": ["variable", "numeric"],
                                            "declared_at": ["*.conditions"]}})
    shapes["entry_shapes"]["shapes"]["condition entry"]["declared_at"].append("*.statistics")
    root = _tree(tmp_path, _entry_tree(), shapes)
    v = FNC.violations(_census(root)[0])
    assert any(x.startswith("E6 statement.conditions") and "term" in x for x in v), v


def test_a_declaration_two_shapes_cover_fails(tmp_path):
    shapes = _shapes(**{"fit entry": {"slots": ["variable", "numeric"],
                                      "declared_at": ["mass.mass.statistics"]}})
    root = _tree(tmp_path, _entry_tree(), shapes)
    v = FNC.violations(_census(root)[0])
    assert any("covered by two entry shapes" in x for x in v), v


def test_a_pattern_covering_nothing_fails(tmp_path):
    shapes = _shapes(**{"covariate entry": {"slots": ["variable"],
                                            "declared_at": ["data.covariates"]}})
    root = _tree(tmp_path, _entry_tree(), shapes)
    v = FNC.violations(_census(root)[0])
    assert any("pattern `data.covariates` covers no declaration" in x for x in v), v


def test_no_entry_shapes_is_not_measured_never_clean(tmp_path):
    root = _tree(tmp_path, _entry_tree(), {"names": {}})
    c, _ = _census(root)
    assert c["entry_shapes"] is None
    lines = []
    FNC.report(c, 1, None, out=lines.append)
    assert any(x.startswith("ENTRY SHAPES: NOT MEASURED") for x in lines), lines


def test_the_live_registry_names_four_entry_shapes_covering_every_entry():
    c, _ = _census(REPO)
    es = c["entry_shapes"]
    assert sorted(es["shapes"]) == ["condition entry", "covariate entry", "fit entry",
                                    "kind cell"]
    assert all(x["declarations"] > 0 for x in es["shapes"].values()), es["shapes"]
    assert es["uncovered_entries"] == [], es["uncovered_entries"]
    assert not [v for v in FNC.violations(c) if v.startswith("E6")]


def test_every_live_entry_term_is_bound_keyed_by_variable():
    """[one consistency batch] D3: the entry `term` slot is bound
    `keyed_by: variable` in every condition and covariate entry."""
    classes, _ = FNC.load_classes(REPO)
    nested = {p: f for _cn, p, f in FNC.nested_decls(classes)}
    for cn in classes:
        for f in FNC.fields_of(classes, cn):
            nested.setdefault(f"{cn}.{f['name']}", f)
    entries = [p for p, f in nested.items()
               if {"variable", "term"} <= {k["name"] for k in f.get("fields") or []}]
    assert len(entries) >= 10, entries
    for p in entries:
        term = next(k for k in nested[p]["fields"] if k["name"] == "term")
        assert (term.get("constraints") or {}).get("binding", {}).get("keyed_by") == "variable", p
