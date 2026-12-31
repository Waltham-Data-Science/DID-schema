"""tools/validate_v_eta.py: the JSON under schemas/did_v2 is the source (#128).

Each test plants ONE defect in a scratch copy of the tree and asserts the
validator names it. A rule that passes on the real tree and on every planted
defect is checking nothing, so the planted defects are the evidence that each
rule bites.
"""
import glob
import importlib.util
import io
import json
import math
import os
import shutil
from contextlib import redirect_stdout

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VETA = os.path.join(REPO, "schemas", "did_v2")
_spec = importlib.util.spec_from_file_location(
    "_validate_v_eta", os.path.join(REPO, "tools", "validate_v_eta.py"))
V = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(V)


def _run(veta):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = V.main(["--check", "--quiet-stamp", "--veta", str(veta)])
    return rc, buf.getvalue()


@pytest.fixture
def tree(tmp_path):
    """A scratch copy of the whole schemas/ tree; returns its did_v2 folder.
    The registers sit beside it in registry/ and generated/."""
    dst = tmp_path / "schemas"
    shutil.copytree(os.path.dirname(VETA), dst)
    return dst / "did_v2"


def _f(tree, name):
    """A file of the scratch tree by basename: a class file at any depth under
    did_v2/, or a register in registry/ or generated/."""
    for sub in ("registry", "generated"):
        if (tree.parent / sub / name).exists():
            return tree.parent / sub / name
    hits = sorted(tree.rglob(name))
    assert len(hits) == 1, (name, hits)
    return hits[0]


def _edit(path, fn):
    with open(path) as f:
        d = json.load(f)
    fn(d)
    with open(path, "w") as f:
        f.write(V.dumps(d))


def test_the_tree_in_the_repository_validates():
    rc, out = _run(VETA)
    assert out.startswith("DENOMINATOR: "), out[:200]
    assert rc == 0, out


def test_a_retired_class_name_is_refused(tree):
    src = _f(tree, "statement.json")
    d = json.loads(src.read_text())
    d["document_class"]["class_name"] = "subject_statement"
    (tree / "subject_statement.json").write_text(V.dumps(d))
    rc, out = _run(tree)
    assert rc == 1 and "subject_statement is a retired class name" in out, out


def test_an_unresolved_superclass_is_refused(tree):
    _edit(_f(tree, "statement.json"),
          lambda d: d["document_class"]["superclasses"].append(
              {"class_name": "no_such_class"}))
    rc, out = _run(tree)
    assert rc == 1 and "no_such_class" in out, out


def test_a_binding_on_a_non_term_field_is_refused(tree):
    # was base.json's first char field, `name`; V2 `base.name` is deleted
    # ([v1 name goes to the class's own name field]), so method.json's
    def fn(d):
        f = next(x for x in d["fields"] if x["type"] == "char")
        f["constraints"] = {"binding": {"strength": "preferred"}}
    _edit(_f(tree, "method.json"), fn)
    rc, out = _run(tree)
    assert rc == 1 and "is bound but typed 'char'" in out, out


def test_a_relation_without_passes_is_refused(tree):
    _edit(_f(tree, "binding_registry_meta.json"),
          lambda d: d["relation_bindings"][0].pop("passes"))
    rc, out = _run(tree)
    assert rc == 1 and "passes None" in out, out


def test_a_relation_without_the_session_placement_column_is_refused(tree):
    # [session placement is its own column] (Jess Haley, 2026-12-11): every
    # relation row says true or false, apart from `passes`
    for bad in (None, "yes"):
        def plant(d, bad=bad):
            r = d["relation_bindings"][0]
            if bad is None:
                r.pop("places_child_in_parent_sessions")
            else:
                r["places_child_in_parent_sessions"] = bad
        _edit(_f(tree, "binding_registry_meta.json"), plant)
        rc, out = _run(tree)
        assert rc == 1 and f"places_child_in_parent_sessions is {bad!r}" in out, out


def test_a_numbered_edge_is_refused(tree):
    def fn(d):
        d["depends_on"][0]["name"] = "thing_id_#"
    _edit(_f(tree, "statement.json"), fn)
    rc, out = _run(tree)
    assert rc == 1 and "is numbered (T15)" in out, out


def test_a_method_block_that_drifts_is_refused(tree):
    def fn(d):
        m = next(x for x in d["fields"] if x["name"] == "method")
        par = next(x for x in m["fields"] if x["name"] == "parameters")
        par["fields"] = [x for x in par["fields"] if x["name"] != "count"]
    _edit(_f(tree, "interaction.json"), fn)
    rc, out = _run(tree)
    assert rc == 1 and "method block shapes" in out and "entry list shapes" in out, out


def test_a_new_class_needs_a_hand_written_disposition(tree):
    d = json.loads((_f(tree, "statement.json")).read_text())
    d["document_class"]["class_name"] = "brand_new_class"
    d["document_class"]["superclasses"] = [{"class_name": "base"}]
    d["depends_on"] = []
    (tree / "brand_new_class.json").write_text(V.dumps(d))
    rc, out = _run(tree)
    assert rc == 1 and "brand_new_class needs a `disposition`" in out, out


def test_stale_relation_values_are_reported_not_fixed_in_check_mode(tree):
    _edit(_f(tree, "binding_registry_meta.json"),
          lambda d: d["relation_bindings"].append(dict(
              d["relation_bindings"][0],
              relation={"node": "", "name": "planted_relation"})))
    before = (_f(tree, "directed_relation.json")).read_text()
    rc, out = _run(tree)
    assert rc == 1 and "STALE D3 relation binding values" in out, out
    assert (_f(tree, "directed_relation.json")).read_text() == before


def test_the_tree_holds_each_family_root_in_its_folder():
    """[family roots and relation folder] (Jess Haley, 2026-10-31): each
    family's root class lives in its family folder, as time_reference does."""
    assert len(V.SP.ROOTED_FAMILIES) >= 5   # denominator
    for fam in V.SP.ROOTED_FAMILIES:
        p = V.SP.class_path(fam)
        assert p is not None, fam
        assert V.SP.family(p) == fam, (fam, p)
    for name in ("directed_relation", "undirected_relation"):
        assert V.SP.family(V.SP.class_path(name)) == "relation", name


def test_the_acquisition_classes_are_in_acquisition():
    """[acquisition folder] (Jess Haley, 2026-10-31)."""
    # acquisition_channels left 2026-11-01 ([probe wiring is a relation]);
    # acquisition_configuration, acquisition_reader, epoch_file_pattern and
    # epoch_parameter_reader retired ([DAQ setup is statements about the rig],
    # Jess Haley, 2026-12-10) and left V2 ([configuration shape removed],
    # 2026-12-15): no class file holds them. ingestion_manifest retired
    # ([files belong to the data they hold], Jess Haley, 2026-12-27;
    # did-schema#655 step 3): it is in retiring/, and acquisition/ holds no
    # class file now
    assert V.SP.family(V.SP.class_path("ingestion_manifest")) == V.SP.RETIRING
    for name in ("acquisition_configuration", "acquisition_reader",
                 "epoch_file_pattern", "epoch_parameter_reader"):
        assert V.SP.class_path(name) is None, name


def test_the_clock_alignment_classes_are_in_time_reference():
    """[clock alignment in time_reference] (Jess Haley, 2026-10-31)."""
    assert V.SP.family(V.SP.class_path("clock_alignment")) == "time_reference"
    # the configuration and policy retired ([clock alignment setup is statements
    # about the rigs], Jess Haley, 2026-12-10) and left V2 ([configuration
    # shape removed], 2026-12-15): no class file holds them
    for name in ("clock_alignment_configuration", "clock_alignment_policy"):
        assert V.SP.class_path(name) is None, name


@pytest.mark.parametrize("fam", ["value", "relation", "data_body"])
def test_a_family_root_outside_its_folder_is_refused(tree, fam):
    src = _f(tree, fam + ".json")
    shutil.move(str(src), str(tree / (fam + ".json")))
    rc, out = _run(tree)
    assert rc == 1 and f"family root {fam} is in schemas/did_v2/{fam}.json" in out, out


def test_a_hand_layout_is_refused(tree):
    p = _f(tree, "statement.json")
    p.write_text(json.dumps(json.loads(p.read_text()), indent=2) + "\n")
    rc, out = _run(tree)
    assert rc == 1 and "statement.json is not indent-4" in out, out


def test_a_closed_value_list_naming_an_unregistered_term_is_refused(tree):
    def plant(d):
        row = next(r for r in d["subject_statement_bindings"]
                   if r["variable"]["name"] == "material type")
        row["values"].append({"node": "EMPTY:0009999", "name": "a plate nobody registered"})
    _edit(_f(tree, "binding_registry_meta.json"), plant)
    rc, out = _run(tree)
    assert rc == 1 and "EMPTY:0009999 is not in the term registry" in out, out


def test_an_empty_closed_value_list_is_legal(tree):
    def plant(d):
        row = next(r for r in d["subject_statement_bindings"]
                   if r["variable"]["name"] == "culture type")
        row["values"] = []
    _edit(_f(tree, "binding_registry_meta.json"), plant)
    rc, out = _run(tree)
    assert "R15 closed value sets are registered terms" in out
    assert rc == 0 and "FAIL R15" not in out, out


def test_a_row_that_is_not_term_valued_names_no_set(tree):
    def plant(d):
        row = next(r for r in d["subject_statement_bindings"]
                   if r["variable"]["name"] == "Gene Expression")
        row["values"] = []
    _edit(_f(tree, "binding_registry_meta.json"), plant)
    rc, out = _run(tree)
    assert rc == 1 and "is term_valued false but names an admissible set" in out, out



# R23 kind_defining ([kind-defining statements], Jess Haley, 2026-12-27,
# did_v2_go_forward_class_audit.md): each refusal is planted, so the rule is
# shown able to fail.
def _plant_kind(tree, name, change):
    def plant(d):
        change(next(r for r in d["subject_statement_bindings"]
                    if r["variable"]["name"] == name))
    _edit(_f(tree, "binding_registry_meta.json"), plant)
    return _run(tree)


def test_the_old_flag_name_is_refused(tree):
    def change(r):
        r["subject_defining"] = r.pop("kind_defining")
    rc, out = _plant_kind(tree, "Species", change)
    assert rc == 1 and "binding `Species` spells `subject_defining`" in out, out


def test_a_kind_defining_row_names_a_known_entity_type(tree):
    rc, out = _plant_kind(tree, "cell type", lambda r: r.update(kind_of="cellular"))
    assert rc == 1 and "its `kind_of` 'cellular' is not an entity_type_bindings handle" in out, out


def test_a_kind_defining_row_without_kind_of_is_refused(tree):
    rc, out = _plant_kind(tree, "culture type", lambda r: r.pop("kind_of"))
    assert rc == 1 and "binding `culture type` is kind_defining but its `kind_of` None" in out, out


def test_an_unflagged_row_names_no_kind_of(tree):
    rc, out = _plant_kind(tree, "Developmental Stage", lambda r: r.update(kind_of="organism"))
    assert rc == 1 and "names `kind_of` but is not kind_defining" in out, out


def test_a_kind_is_a_term_assertion(tree):
    rc, out = _plant_kind(tree, "Developmental Stage",
                          lambda r: r.update(kind_defining=True, kind_of="tissue"))
    assert rc == 1 and "binding `Developmental Stage` is kind_defining but is not a term assertion" in out, out


def test_one_entity_type_has_one_kind_binding(tree):
    rc, out = _plant_kind(tree, "cell type", lambda r: r.update(kind_of="organism"))
    assert rc == 1 and "entity type `organism` has two kind_defining bindings" in out, out

# ------------------------------------------- rule value_inline_or_body (R16)
# data_body AMENDMENT 5 (Jess Haley, 2026-10-21, signed): a value is inline
# (its cell filled) or in data bodies (the flag true), never neither; by its
# clarification a statement may instead name a shared value document through
# `value_id`. One rule on `value` replaces the per-class required value of the
# nine classes that set it. Since 2026-12-02 [a quantity cell is named for its
# kind] the cell is the field named for the value kind, and since 2026-12-01
# [data_body flag is external] the flag is `external`, declared on `value`
# (top level in a flat document, beside the cell; 2026-12-03 [external is
# declared on value, not in the kind cell]).

# `receptive_field` left the nine on 2026-12-11 ([receptive field value retires],
# Jess Haley): it retired into `receptive_field_calculation` (tested below).
# `contrast_sensitivity` retired into `contrast_sensitivity_calculation` on
# 2026-12-16 ([contrast sensitivity is its calculator's shape], Jess Haley,
# did-schema#591); its cell, still named `contrast_sensitivity`, is declared
# there and is read there.
NINE = ("term", "datetime", "logical", "polynomial", "model_fit", "tuning_curve",
        "contrast_sensitivity", "harmonic_component")


def _value_field(name):
    """The value kind NAME's own cell: its field named for the kind, in the
    kind's file, or in `NAME_calculation`'s once the kind retired into it."""
    for fname in (name + ".json", name + "_calculation.json"):
        for dirpath, _dirs, files in os.walk(VETA):
            if fname in files:
                with open(os.path.join(dirpath, fname)) as f:
                    d = json.load(f)
                hit = next((x for x in d["fields"] if x["name"] == name), None)
                if hit is not None:
                    return hit
    raise AssertionError(name)


def test_value_declares_the_rule_and_the_nine_no_longer_require_value():
    with open(V.SP.class_path("value")) as f:
        d = json.load(f)
    rules = {r["name"]: r for r in d["rules"]}
    assert set(rules["value_inline_or_body"]["fields"]) == {V.KIND_CELL, "external", "value_id"}
    assert "data_type_when_bytes" in rules
    assert "external" in {x["name"] for x in d["fields"]}
    assert "data_body" not in {x["name"] for x in d["fields"]}
    for name in NINE:
        assert _value_field(name)["mustBeNonEmpty"] is False, name


def test_a_document_with_neither_inline_value_nor_external_is_refused():
    for doc in ({}, {"mass": {}, "external": False}, {"mass": [], "external": False},
                {"mass": {"grams": None}}):
        assert V.value_inline_or_body(doc, cell="mass"), doc
    assert V.value_inline_or_body({"term": {"node": "", "name": ""}}, cell="term")


def test_a_receptive_field_in_bodies_with_no_inline_value_passes():
    # [receptive field value retires] (Jess Haley, 2026-12-11): the empty
    # `receptive_field` kind is retired into `receptive_field_calculation`,
    # which takes `value` directly (its `external` flag) and declares no cell:
    # its result is always in data bodies
    from veta_record import RETIRED_CLASSES
    assert "receptive_field" in RETIRED_CLASSES
    with pytest.raises(AssertionError):
        _value_field("receptive_field")
    with open(V.SP.class_path("receptive_field_calculation")) as f:
        d = json.load(f)
    assert [s["class_name"] for s in d["document_class"]["superclasses"]] == ["calculation", "value"]
    assert not any(x["name"] in ("receptive_field", "receptive_field_calculation", "value")
                   for x in d["fields"])
    # a body-backed document with no cell passes; with the flag false it is refused
    assert V.value_inline_or_body({"external": True}, cell="receptive_field_calculation") == []
    assert V.value_inline_or_body({"external": False}, cell="receptive_field_calculation")
    # today's `data_body` is not the flag any more
    assert V.value_inline_or_body({"data_body": True}, cell="receptive_field_calculation")


def test_a_term_with_no_inline_value_and_no_external_is_refused():
    doc = {"document_class": {"class_name": "term"},
           "term": {"node": "", "name": ""}}
    out = V.value_inline_or_body(doc, cell="term")
    assert out and "value_inline_or_body" in out[0], out
    # and the inline-filled term passes, as does a false boolean (a value, not a blank)
    assert V.value_inline_or_body(dict(doc, term={"node": "NCBITaxon:10090",
                                                  "name": "Mus musculus"}), cell="term") == []
    assert V.value_inline_or_body({"logical": [False]}, cell="logical") == []


def test_an_unrecorded_amount_written_as_nan_counts_as_stated():
    # Jess Haley, 2026-10-21 (did_v2_go_forward_class_audit.md): an unrecorded
    # amount is written as NaN in its quantity, e.g. a dose's volume.liters.
    # NaN is a number, not a blank, so the value is stated. The text V2 writes
    # (the literal NaN, as V1 writes it) parses here to float('nan').
    doc = json.loads('{"document_class": {"class_name": "dose"}, '
                     '"dose": {"volume": {"liters": NaN, '
                     '"source_unit": {"node": "", "name": ""}}}}')
    assert math.isnan(doc["dose"]["volume"]["liters"])
    assert V.value_inline_or_body(doc, cell="dose") == []
    # the same document with the amount written as null (plain jsonencode)
    # would be refused: that is why V2 must keep the literal
    lost = json.loads(json.dumps(doc).replace("NaN", "null"))
    assert V.value_inline_or_body(lost, cell="dose")


def test_a_blank_value_that_a_reported_gap_names_passes():
    # [formulation amount needs info] (Jess Haley, 2026-10-31) and [gap accepted
    # when the report lists it] (2026-11-01, did_v2_go_forward_class_audit.md):
    # a blank value is accepted when the run's migration report lists it, or a
    # field within it, as a gap of the document -- a formulation in which no
    # ingredient states an amount. In a flat document the gap path starts at
    # the cell.
    doc = {"document_class": {"class_name": "formulation"},
           "formulation": {"ingredients": [{}, {}]}}
    gaps = [{"field": "formulation.ingredients(1).concentration",
             "reason": "the source lists this ingredient but states no amount"},
            {"field": "formulation.ingredients(2).concentration",
             "reason": "the source lists this ingredient but states no amount"}]
    assert V.value_inline_or_body(doc, gaps, cell="formulation") == []
    # the cell itself, listed whole, passes too
    assert V.value_inline_or_body(doc, [{"field": "formulation",
                                         "reason": "not stated"}], cell="formulation") == []
    # the document no longer says it: a base.needs_info entry is not read
    doc["base"] = {"needs_info": gaps}
    assert V.value_inline_or_body(doc, cell="formulation")


def test_a_blank_value_that_no_reported_gap_names_is_refused():
    doc = {"document_class": {"class_name": "formulation"},
           "formulation": {"ingredients": [{}]}}
    for gaps in (None, [],
                 [{"field": "notes", "reason": "not stated"}],
                 [{"field": "formulations", "reason": "not stated"}],
                 [{"field": "formulation.ingredients(1).concentration",
                   "reason": ""}]):
        assert V.value_inline_or_body(doc, gaps, cell="formulation"), gaps


def test_a_required_inline_value_is_refused(tree):
    def fn(d):
        next(x for x in d["fields"] if x["name"] == "term")["mustBeNonEmpty"] = True
    _edit(_f(tree, "term.json"), fn)
    rc, out = _run(tree)
    assert rc == 1 and "term.term is mustBeNonEmpty" in out, out


def test_a_kind_cell_not_named_for_its_kind_is_refused(tree):
    # [a quantity cell is named for its kind] (Jess Haley, 2026-12-02): the
    # role field `value` on a value kind is refused, as is a missing cell
    def fn(d):
        next(x for x in d["fields"] if x["name"] == "mass")["name"] = "value"
    _edit(_f(tree, "mass.json"), fn)
    rc, out = _run(tree)
    assert rc == 1 and "mass declares 0 cell(s) named `mass`" in out, out
    assert "mass declares the role field `value`" in out, out


def test_a_kind_cell_carrying_the_flag_is_refused(tree):
    # [external is declared on value, not in the kind cell] (Jess Haley,
    # 2026-12-03): every kind cell has one shape, with no data-body flag in it
    def fn(d):
        cell = next(x for x in d["fields"] if x["name"] == "mass")
        cell["fields"].append(dict(cell["fields"][-1], name="external", type="boolean"))
    _edit(_f(tree, "mass.json"), fn)
    rc, out = _run(tree)
    assert rc == 1 and "mass.mass carries the data-body flag" in out, out


def test_the_rule_missing_from_value_is_refused(tree):
    _edit(_f(tree, "value.json"),
          lambda d: d.__setitem__("rules", [r for r in d["rules"]
                                            if r["name"] != "value_inline_or_body"]))
    rc, out = _run(tree)
    assert rc == 1 and "value declares no rule 'value_inline_or_body'" in out, out


def test_a_statement_with_a_shared_value_document_passes():
    doc = {"document_class": {"class_name": "observation"}, "voltage": {},
           "depends_on": [{"name": "value_id", "document_id": "4126f0b8c2a1d3e5_c0ffee"}]}
    assert V.value_inline_or_body(doc, cell="voltage") == []
    # an EMPTY value_id edge is no value at all
    doc["depends_on"][0]["document_id"] = ""
    assert V.value_inline_or_body(doc, cell="voltage")
    # the v1-shaped edge {name, value} reads the same
    assert V.value_inline_or_body({"depends_on": [{"name": "value_id", "value": "x"}]},
                                  cell="voltage") == []


def test_data_type_is_required_only_for_plain_array_bytes():
    """Jess Haley, 2026-10-21: `data_type` only when the bytes are a plain
    array (a sampled_body, or an untyped inline array); an opaque_body's
    `format` term is the encoding, so it needs none."""
    with open(V.SP.class_path("value")) as f:
        rules = {r["name"]: r for r in json.load(f)["rules"]}
    st = rules["data_type_when_bytes"]["statement"]
    assert "sampled_body" in st and "opaque_body" in st and "`format`" in st
    assert "`data_body` true, or" not in st


# [schema folders by family] (Jess Haley, 2026-10-30): schemas/did_v2/ holds
# class files only, in the decided family folders; a retire class lives in
# retiring/; no basename repeats under schemas/ (the siblings read every
# non-class file by its basename).

# Since 2026-11-19 ([retired classes leave V2] step 3) no retire class is left
# and retiring/ is gone, so both tests below make their own: the rule still
# holds for the next class the team retires.

def test_a_retire_class_outside_retiring_is_refused(tree):
    # the stand-in class is `entity`, not `demo`: [demo class retires; v1 demo
    # deferred] (Jess Haley, 2026-12-11, did_v2_go_forward_class_audit.md)
    # moved demo.json into retiring/, so it no longer sits outside it
    def retire_entity(d):
        d["classes"]["entity"]["disposition"] = "retire"
    _edit(_f(tree, "did_v2_class_dispositions.json"), retire_entity)
    rc, out = _run(tree)
    assert rc == 1 and "entity: disposition 'retire' but its file is in" in out, out


def test_a_persist_class_in_retiring_is_refused(tree):
    src = _f(tree, "statement.json")
    (tree / "retiring").mkdir(exist_ok=True)
    src.rename(tree / "retiring" / "statement.json")
    rc, out = _run(tree)
    assert rc == 1 and "statement: disposition 'persist' but its file is in" in out, out


def test_a_folder_that_is_not_a_family_is_refused(tree):
    (tree / "stable").mkdir()
    _f(tree, "statement.json").rename(tree / "stable" / "statement.json")
    rc, out = _run(tree)
    assert rc == 1 and "unexpected directory schemas/did_v2/stable/" in out, out


def test_a_registry_inside_the_class_folder_is_refused(tree):
    (tree / "notes.md").write_text("not a class\n")
    rc, out = _run(tree)
    assert rc == 1 and "schemas/did_v2/notes.md is not a class file" in out, out


def test_a_repeated_basename_under_schemas_is_refused(tree):
    (tree.parent / "registry" / "statement.json").write_text(
        _f(tree, "statement.json").read_text())
    rc, out = _run(tree)
    assert rc == 1 and "statement.json is held by 2 files under schemas/" in out, out


def test_a_class_needs_a_disposition_row(tree):
    p = tree.parent / "registry" / "did_v2_class_dispositions.json"
    d = json.loads(p.read_text())
    del d["classes"]["statement"]
    p.write_text(json.dumps(d, indent=4, ensure_ascii=False) + "\n")
    rc, out = _run(tree)
    assert rc == 1 and "statement needs a `disposition`" in out, out


def test_in_progress_is_refused():
    """[one folder, final classes only] (Jess Haley, 2026-10-29): "No draft or in
    progress". The registry holds persist and retire only, and the validator
    refuses an `in_progress` row."""
    with open(V.SP.CLASS_DISPOSITIONS) as fh:
        d = json.load(fh)
    counts = {}
    for row in d["classes"].values():
        counts[row["disposition"]] = counts.get(row["disposition"], 0) + 1
    # denominator: one row per class file (validate_v_eta.py enforces it), so
    # derived from the tree rather than pinned at `> 100`, which the five
    # retire classes deleted by [handed-on are v1 as written] (Jess Haley,
    # 2026-11-03) took below
    class_files = 0
    for p in glob.glob(os.path.join(REPO, "schemas", "did_v2", "**", "*.json"), recursive=True):
        with open(p) as fh:
            class_files += "document_class" in json.load(fh)
    assert class_files > 0, "no class file found under schemas/did_v2"
    assert sum(counts.values()) == class_files, (counts, class_files)
    assert set(counts) <= {"persist", "retire"}, counts
    assert "in_progress" not in V.DISPOSITIONS


def test_an_in_progress_row_fails(tree):
    p = tree.parent / "registry" / "did_v2_class_dispositions.json"
    d = json.loads(p.read_text())
    d["classes"]["statement"]["disposition"] = "in_progress"
    p.write_text(json.dumps(d, indent=4, ensure_ascii=False) + "\n")
    rc, out = _run(tree)
    assert rc == 1 and "statement needs a `disposition`" in out, out


@pytest.mark.parametrize("value", ["flat", "nested", "Flat", None])
def test_a_layout_key_is_refused(tree, value):
    # [no nested v2; layout switch is temporary] (Jess Haley, 2026-12-01): the
    # switch window's key ([layout key is flat or absent], 2026-12-02) is gone,
    # so "flat" is refused too now
    _edit(_f(tree, "did_schema_meta.json"), lambda d: d.update(layout=value))
    rc, out = _run(tree)
    assert rc == 1 and "the key is gone" in out, out


def test_an_absent_layout_key_is_accepted(tree):
    _edit(_f(tree, "did_schema_meta.json"), lambda d: d.pop("layout", None))
    _, out = _run(tree)
    assert "OK   R20 the layout key is gone" in out, out


# [documents are versioned] (Jess Haley, 2026-12-18,
# did_v2_go_forward_class_audit.md): the root class carries the version, and
# the provenance edges pin the version they used (iv).

def test_the_root_class_carries_the_version_fields():
    with open(os.path.join(VETA, "document.json")) as f:
        fields = {x["name"]: x for x in json.load(f)["fields"]}
    assert fields["version"]["type"] == "integer"
    assert fields["version"]["mustBeNonEmpty"] is True
    assert fields["version"]["default_value"] == 1
    for name, typ in (("version_reason", "char"), ("version_by", "char"), ("retracted", "boolean")):
        assert fields[name]["type"] == typ
        assert fields[name]["mustBeNonEmpty"] is False


def test_the_provenance_edges_pin_their_version():
    pinned = set()
    for p in glob.glob(os.path.join(VETA, "**", "*.json"), recursive=True):
        with open(p) as f:
            d = json.load(f)
        for e in d.get("depends_on", []):
            if e.get("version_link") == "pinned":
                pinned.add((d["document_class"]["class_name"], e["name"]))
    # [both ends of a clock alignment pinned] (Jess Haley, 2026-12-28): output_id too
    assert pinned == {("calculation", "input_id"), ("clock_alignment", "input_id"),
                      ("clock_alignment", "output_id"), ("interaction", "software_id"),
                      ("interaction", "method_id"), ("method", "software_id"),
                      ("migration", "software_id"),
                      # [a relation may share a method] (Jess Haley, 2026-12-27):
                      # the shared method is pinned, as on an interaction
                      ("migration", "method_id"), ("relation", "method_id")}


def test_an_unknown_version_link_is_refused(tree):
    _edit(_f(tree, "calculation.json"),
          lambda d: d["depends_on"][0].__setitem__("version_link", "frozen"))
    rc, out = _run(tree)
    assert rc != 0 and "version_link 'frozen'" in out


def test_a_pinned_edge_the_edge_registry_does_not_list_is_refused(tree):
    _edit(_f(tree, "did_v2_edge_names.json"),
          lambda d: d["names"]["method_id"].pop("version_link"))
    rc, out = _run(tree)
    assert rc != 0 and "is not the class files' pinned edges" in out


# ---------------------------------------------------------------------------
# [one consistency batch] D5 (one blank per type) and D6 (cardinality keys
# derived one from the other), Jess Haley 2026-12-27,
# did_v2_go_forward_class_audit.md
# ---------------------------------------------------------------------------

def _first_field(d, name):
    return next(f for f in d["fields"] if f["name"] == name)


def test_a_blank_that_is_not_its_types_blank_is_refused(tree):
    _edit(_f(tree, "entity.json"),
          lambda d: _first_field(d, "name").__setitem__("blank_value", []))
    rc, out = _run(tree)
    assert rc == 1 and "entity.name (char, mustBeScalar True) blank []" in out, out


def test_a_double_blank_written_as_an_integer_is_refused(tree):
    def plant(d):
        grams = next(s for s in _first_field(d, "mass")["fields"] if s["name"] == "grams")
        grams["blank_value"] = 0
    _edit(_f(tree, "mass.json"), plant)
    rc, out = _run(tree)
    assert rc == 1 and "mass.mass.grams (double, mustBeScalar True) blank 0: one blank per type is []" in out, out


def test_a_numeric_blank_of_zero_is_refused(tree):
    # [a numeric blank is absent] (Jess Haley, 2026-12-31): a stored zero
    # always means zero, so 0.0 / 0 is never a number's blank
    def plant(d):
        grams = next(s for s in _first_field(d, "mass")["fields"] if s["name"] == "grams")
        grams["blank_value"] = 0.0
    _edit(_f(tree, "mass.json"), plant)
    _edit(_f(tree, "data_body.json"),
          lambda d: _first_field(d, "size_bytes").__setitem__("blank_value", 0))
    rc, out = _run(tree)
    assert rc == 1, out
    assert "mass.mass.grams (double, mustBeScalar True) blank 0.0: one blank per type is []" in out, out
    assert "data_body.size_bytes (integer, mustBeScalar True) blank 0: one blank per type is []" in out, out


def test_a_pending_blank_that_now_conforms_must_leave_the_list(tree):
    path = "document.version"
    assert path in V.BLANK_PENDING
    _edit(_f(tree, "document.json"),
          lambda d: _first_field(d, "version").__setitem__("blank_value", []))
    rc, out = _run(tree)
    assert rc == 1 and "document.version now has its type's blank []" in out, out


def test_a_pending_blank_naming_no_field_is_refused():
    t = V.Tree(VETA)
    n, bad = V.r21_one_blank_per_type(t, dict(V.BLANK_PENDING, **{"no_class.no_field": 0}))
    assert n > 0
    assert bad == ["BLANK_PENDING names no_class.no_field, which is no field: remove it"], bad


def test_the_canonical_blank_table():
    assert V.canonical_blank({"type": "double", "mustBeScalar": True}) == []
    assert V.canonical_blank({"type": "integer", "mustBeScalar": True}) == []
    assert V.canonical_blank({"type": "boolean", "mustBeScalar": True}) is False
    assert V.canonical_blank({"type": "double", "mustBeScalar": False}) == []
    assert V.canonical_blank({"type": "ontology_term", "mustBeScalar": False}) == V.TERM_BLANK
    assert V.canonical_blank({"type": "mass", "mustBeScalar": True}) == {}
    assert not V._same_blank(0, 0.0) and not V._same_blank(False, 0)


def test_every_edge_states_multiple():
    edges = []
    for p in glob.glob(os.path.join(VETA, "**", "*.json"), recursive=True):
        with open(p) as fh:
            edges += [(p, e) for e in json.load(fh).get("depends_on", [])]
    assert len(edges) >= 46, len(edges)    # the denominator: 46 edges on 2026-12-28
    assert [(p, e["name"]) for p, e in edges if not isinstance(e.get("multiple"), bool)] == []


def test_an_edge_without_multiple_is_refused(tree):
    _edit(_f(tree, "statement.json"),
          lambda d: d["depends_on"][0].pop("multiple"))
    rc, out = _run(tree)
    assert rc == 1 and "statement.entity_id does not state `multiple`" in out, out


def test_a_multiple_edge_without_min_count_is_refused(tree):
    def plant(d):
        e = next(x for x in d["depends_on"] if x["name"] == "item_id")
        e.pop("min_count")
    _edit(_f(tree, "item.json"), plant)
    rc, out = _run(tree)
    assert rc == 1 and "item.item_id is `multiple` and does not state both" in out, out


def test_a_list_edge_claiming_must_be_non_empty_is_refused(tree):
    # D6 (#670): a `multiple` edge's requirement is its min_count (#63), so
    # data_body.owner_id (min_count 1) claiming mustBeNonEmpty true fails
    def plant(d):
        e = next(x for x in d["depends_on"] if x["name"] == "owner_id")
        e["mustBeNonEmpty"] = True
    _edit(_f(tree, "data_body.json"), plant)
    rc, out = _run(tree)
    assert rc == 1 and "data_body.owner_id is `multiple` and states mustBeNonEmpty True" \
        in out, out


def test_a_list_edge_leaving_must_be_non_empty_unstated_is_refused(tree):
    def plant(d):
        e = next(x for x in d["depends_on"] if x["name"] == "relatum_id")
        e.pop("mustBeNonEmpty")
    _edit(_f(tree, "undirected_relation.json"), plant)
    rc, out = _run(tree)
    assert rc == 1 and "undirected_relation.relatum_id is `multiple` and states " \
        "mustBeNonEmpty None" in out, out


def test_a_single_edge_keeps_its_own_must_be_non_empty(tree):
    # a single edge's mustBeNonEmpty is its own: flipping one is not an R6 failure
    def plant(d):
        e = next(x for x in d["depends_on"] if not x.get("multiple"))
        e["mustBeNonEmpty"] = not e.get("mustBeNonEmpty", False)
    _edit(_f(tree, "statement.json"), plant)
    _rc, out = _run(tree)
    assert "R6 edge names (T15) and cardinality" in out, out
    assert "states mustBeNonEmpty" not in out, out


def test_no_cardinality_pending_list_is_left():
    # the derivation needs no exceptions: the pending list is gone
    assert not hasattr(V, "CARDINALITY_PENDING")


# R22 the shared fit entry (Decided by Jess Haley, 2026-12-29 [the shared fit
# entry], did_v2_go_forward_class_audit.md).

def _model_fit(d):
    return next(f for f in d["fields"][0]["fields"] if f["name"] == "model_fit")


def _sub(f, name):
    return next(s for s in f["fields"] if s["name"] == name)


def test_the_six_calculators_declare_the_shared_fit_entry():
    t = V.Tree(VETA)
    n, bad = V.r22_shared_fit_entry(t)
    assert n == len(V.SHARED_FIT_CALCULATORS) == 6, n
    assert bad == [], bad
    base = [f["name"] for f in t.doc("model_fit")["fields"][0]["fields"]]
    for cn in V.SHARED_FIT_CALCULATORS:
        mf = _model_fit(t.doc(cn))
        assert [f["name"] for f in mf["fields"]] == base + ["response_transform", "conditions", "metrics"], cn
        coef = _sub(mf, "coefficients")
        assert "power" in [f["name"] for f in coef["fields"]], cn


def test_contrast_sensitivity_metrics_are_under_metrics_as_matrices():
    mf = _model_fit(V.Tree(VETA).doc("contrast_sensitivity_calculation"))
    names = [f["name"] for f in mf["fields"]]
    metrics = _sub(mf, "metrics")
    want = ["sensitivity", "relative_max_gain", "half_maximum_below", "saturation_index"]
    assert [f["name"] for f in metrics["fields"]] == want
    assert all(f["type"] == "matrix" for f in metrics["fields"])
    assert not set(want) & set(names), names


def test_a_fit_entry_copy_edited_alone_is_refused(tree):
    _edit(_f(tree, "speed_tuning_calculation.json"),
          lambda d: _sub(_model_fit(d), "equation").__setitem__("documentation", "edited alone"))
    rc, out = _run(tree)
    assert rc == 1 and "speed_tuning_calculation.model_fit.equation differs from model_fit's" in out, out


def test_a_calculator_without_power_is_refused(tree):
    def drop(d):
        coef = _sub(_model_fit(d), "coefficients")
        coef["fields"] = [f for f in coef["fields"] if f["name"] != "power"]
    _edit(_f(tree, "contrast_tuning_calculation.json"), drop)
    rc, out = _run(tree)
    assert rc == 1 and "contrast_tuning_calculation.model_fit.coefficients differs from model_fit's" in out, out


def test_a_shared_addition_that_differs_is_refused(tree):
    _edit(_f(tree, "temporal_frequency_tuning_calculation.json"),
          lambda d: _sub(_model_fit(d), "conditions").__setitem__("mustBeNonEmpty", True))
    rc, out = _run(tree)
    assert rc == 1 and ("temporal_frequency_tuning_calculation.model_fit conditions differs from "
                        "contrast_sensitivity_calculation's") in out, out


def test_contrast_sensitivity_metrics_flat_again_are_refused(tree):
    def flatten(d):
        mf = _model_fit(d)
        metrics = _sub(mf, "metrics")
        mf["fields"] = [f for f in mf["fields"] if f["name"] != "metrics"] + metrics["fields"]
    _edit(_f(tree, "contrast_sensitivity_calculation.json"), flatten)
    rc, out = _run(tree)
    assert rc == 1 and "contrast_sensitivity_calculation.model_fit fields" in out, out


def test_each_calculator_keeps_its_own_metrics(tree):
    def retype(d):
        _sub(_model_fit(d), "metrics")["fields"][0]["type"] = "matrix"
        _sub(_model_fit(d), "metrics")["fields"][0]["blank_value"] = []
        _sub(_model_fit(d), "metrics")["fields"][0]["default_value"] = []
        _sub(_model_fit(d), "metrics")["fields"][0]["mustBeScalar"] = False
    _edit(_f(tree, "speed_tuning_calculation.json"), retype)
    n, bad = V.r22_shared_fit_entry(V.Tree(str(tree)))
    assert n == 6 and bad == [], bad


def test_a_seventh_model_fit_copy_is_refused(tree):
    def add(d):
        d["fields"][0]["fields"].append({**_model_fit_decl(), "name": "model_fit"})
    _edit(_f(tree, "mass.json"), add)
    _, bad = V.r22_shared_fit_entry(V.Tree(str(tree)))
    assert any(b.startswith("mass declares a model_fit field") for b in bad), bad


def _model_fit_decl():
    return _model_fit(V.Tree(VETA).doc("speed_tuning_calculation"))
