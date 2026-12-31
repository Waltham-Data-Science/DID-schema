"""Tests for `tools/regen_binding_strengths.py` -- the derived `strength` column.

WHY THIS FILE EXISTS
--------------------
`strength` was stored twice: on the field's `constraints.binding`, and again on
`entity_field_bindings` in the registry. The three pairs AGREED, and nothing
compared them, so they agreed by coincidence. The team's call is that THE FIELD
IS AUTHORITATIVE; the registry's copy is now a DERIVED column.

A derived column is only worth the name if three things are true, and each is
pinned here by MUTATION -- break it, watch the named test go red, revert:

  * a change to the FIELD moves the registry
        test_a_change_to_the_field_moves_the_registry_column
  * a hand-edited REGISTRY strength fails --check rather than standing
        test_a_hand_edited_registry_strength_fails_check
  * a binding with NO strength is an ERROR, not a silent default
        test_a_binding_with_no_strength_is_an_error_not_a_default
        test_every_binding_in_the_built_tree_declares_a_strength

Most tests build a MINIMAL synthetic tree in tmp_path rather than reading the
live one. That is deliberate and it is the same reasoning
`check_binding_governance.strength_agreement` records: a test that can only read
the live files cannot check a rule about rows nobody has written yet -- and
every failure mode here is a row or a field that does not exist in the tree
today. The live tree is asserted separately, where the question really is about
the tree.
"""

import importlib.util
import json
import os
from pathlib import Path

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(REPO_ROOT, "tools")
VETA = os.path.join(REPO_ROOT, "schemas", "did_v2")
LIVE_REGISTRY = os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json")


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(name,
                                                  os.path.join(TOOLS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


rbs = _load_tool("regen_binding_strengths")
cbg = _load_tool("check_binding_governance")


# ---------------------------------------------------------------------------
# a minimal synthetic tree
# ---------------------------------------------------------------------------

def _field(name, binding=None, subfields=None):
    f = {"name": name, "type": "ontology_term", "constraints": {}}
    if binding is not None:
        f["constraints"]["binding"] = binding
    if subfields:
        f["fields"] = subfields
    return f


def _make_tree(tmp_path, classes, registry):
    """Write a V_eta-shaped scratch tree. Returns (veta_root, registry_path)."""
    veta = tmp_path / "schemas" / "did_v2"
    veta.mkdir(parents=True)
    (veta.parent / "registry").mkdir()
    for cls_name, fields in classes.items():
        doc = {"document_class": {"class_name": cls_name, "class_version": 1,
                                  "superclasses": []},
               "fields": fields}
        (veta / (cls_name + ".json")).write_text(
            json.dumps(doc, indent=4) + "\n")
    reg_path = veta.parent / "registry" / "binding_registry_meta.json"
    reg_path.write_text(json.dumps(registry, indent=4) + "\n")
    return str(veta), str(reg_path)


def _run(veta, reg_path, check=False):
    lines = []
    rc, detail = rbs.run(veta=veta, registry_path=reg_path, check=check,
                         out=lines.append)
    return rc, "\n".join(lines), detail


def _rows(reg_path, list_name="entity_field_bindings"):
    return json.loads(Path(reg_path).read_text())[list_name]


_ONE_CLASS = {"demo": [_field("f", {"vocabulary": "openMINDS",
                                    "term_set": "DemoSet",
                                    "strength": "required"})]}


def _registry(rows=None, **extra):
    reg = {"$id": "scratch",
           "subject_statement_bindings": [],
           "relation_bindings": [],
           "entity_field_bindings": rows if rows is not None else [
               {"class": "demo", "field": "f", "vocabulary": "openMINDS",
                "term_set": "DemoSet", "closed": True}]}
    reg.update(extra)
    return reg


# ---------------------------------------------------------------------------
# 1. the derivation itself
# ---------------------------------------------------------------------------

def test_the_column_is_derived_from_the_field_not_from_the_registry(tmp_path):
    """A registry row that states no strength acquires the FIELD's."""
    veta, reg = _make_tree(tmp_path, _ONE_CLASS, _registry())
    assert "strength" not in _rows(reg)[0], "fixture already had the answer in it"

    rc, out, _ = _run(veta, reg)

    assert rc == 0, out
    rows = _rows(reg)
    assert len(rows) == 1
    assert rows[0]["strength"] == "required"
    assert "DENOMINATOR: 1 bound field declaration(s) read" in out


def test_a_change_to_the_field_moves_the_registry_column(tmp_path):
    """MUTATION PROPERTY 1. The field is the only place the value comes from.

    Written as one test over TWO states rather than two tests, because the
    claim is about the DIFFERENCE: a generator that hardcoded `required` would
    pass the first half on its own.
    """
    veta, reg = _make_tree(tmp_path, _ONE_CLASS, _registry())
    rc, out, _ = _run(veta, reg)
    assert rc == 0, out
    first = _rows(reg)[0]["strength"]

    cls_path = os.path.join(veta, "demo.json")
    doc = json.loads(Path(cls_path).read_text())
    doc["fields"][0]["constraints"]["binding"]["strength"] = "preferred"
    Path(cls_path).write_text(json.dumps(doc, indent=4) + "\n")

    rc, out, _ = _run(veta, reg)
    assert rc == 0, out
    second = _rows(reg)[0]["strength"]

    assert (first, second) == ("required", "preferred"), (
        f"the registry column did not follow the field: {first!r} -> {second!r}")


def test_regeneration_is_idempotent(tmp_path):
    veta, reg = _make_tree(tmp_path, _ONE_CLASS, _registry())
    _run(veta, reg)
    once = Path(reg).read_text()
    rc, out, _ = _run(veta, reg)
    assert rc == 0, out
    assert Path(reg).read_text() == once, "a second run changed the file"
    assert "UNCHANGED" in out


# ---------------------------------------------------------------------------
# 2. the checker: a hand-edited registry must not stand
# ---------------------------------------------------------------------------

def test_a_hand_edited_registry_strength_fails_check(tmp_path):
    """MUTATION PROPERTY 2. This is the only thing standing between the two
    stored copies and a silent divergence, so it is asserted on the EXIT CODE
    and on the message naming both sides."""
    veta, reg = _make_tree(tmp_path, _ONE_CLASS, _registry(rows=[
        {"class": "demo", "field": "f", "vocabulary": "openMINDS",
         "term_set": "DemoSet", "closed": True, "strength": "preferred"}]))

    rc, out, detail = _run(veta, reg, check=True)

    assert rc == 1, out
    assert detail["stale"] is True
    assert len(detail["disagreements"]) == 1
    d = detail["disagreements"][0]
    assert (d["registry_says"], d["field_says"]) == ("preferred", "required")
    assert "the FIELD says 'required'" in out
    assert "STALE" in out


def test_check_writes_nothing_even_when_it_fails(tmp_path):
    veta, reg = _make_tree(tmp_path, _ONE_CLASS, _registry(rows=[
        {"class": "demo", "field": "f", "vocabulary": "openMINDS",
         "term_set": "DemoSet", "closed": True, "strength": "preferred"}]))
    before = Path(reg).read_text()

    rc, _out, _ = _run(veta, reg, check=True)

    assert rc == 1
    assert Path(reg).read_text() == before, "--check modified the registry"


def test_the_live_registry_column_is_up_to_date():
    """The composed `--check` gates.py runs, run again here so a stale column
    fails pytest on its own and not only through the driver."""
    rc, out, detail = _run(VETA, LIVE_REGISTRY, check=True)
    assert rc == 0, out
    assert detail["disagreements"] == []


# ---------------------------------------------------------------------------
# 3. a binding with no strength -- ERROR, not a default
# ---------------------------------------------------------------------------

def test_a_binding_with_no_strength_is_an_error_not_a_default(tmp_path):
    """MUTATION PROPERTY 3, the row scope.

    The decision recorded in the tool: there is NO default. `preferred` would
    make an ungoverned field read as governed; `required` would arm a gate
    nobody has measured. Absence means the author did not say.
    """
    veta, reg = _make_tree(
        tmp_path,
        {"demo": [_field("f", {"vocabulary": "openMINDS", "term_set": "DemoSet"})]},
        _registry())
    before = Path(reg).read_text()

    rc, out, detail = _run(veta, reg)

    assert rc == 1, out
    assert len(detail["errors"]) == 1
    assert "declares NO strength" in out
    assert "There is no default" in out
    assert Path(reg).read_text() == before, "a failed derivation still wrote the file"
    assert "strength" not in _rows(reg)[0]


def test_every_binding_in_the_built_tree_declares_a_strength():
    """MUTATION PROPERTY 3, the TREE scope -- and the reason it is separate.

    The generator can only refuse rows the registry catalogues, which is 3 of
    the bound declarations. The others have no registry row at all, so a
    strength-less binding could arrive there without a word. This asserts the
    rule where it actually has to hold.

    THE FLOOR MOVED 14 -> 13 ON 2026-08-11, AND IT MOVED DOWN, WHICH IS THE
    DIRECTION THIS ASSERTION EXISTS TO CATCH -- so the reason is written here
    rather than the number quietly edited. #65 increment 3a deleted
    `epoch_relative_reference`, and its `epoch_clock` was one of the 14: a
    `char` bound to NDI's nine clocktypes. The declaration did not lose its
    strength, it left with its class. The surviving epoch carrier
    (`epoch_bounded_reference.epoch_clock`) is pinned by
    `test_veta.py::test_retiring_epoch_clock_fields_untouched_by_67`, so the
    binding that mattered is still asserted somewhere.
    """
    index, den = rbs.bound_fields(VETA)
    assert den["bound_field_declarations"] == len(index)
    # 13 -> 12 on 2026-09-25: `epoch_bounded_reference.epoch_clock` left with its
    # class (#65 increment 3b deleted it).
    assert len(index) >= 12, (
        f'only {len(index)} bound declarations found -- the sweep stopped descending, and a shrinking denominator is how this check goes quietly vacuous')
    assert den["bound_field_declarations_nested"] >= 2, (
        "the two nested bindings on relative_time_reference.value are not being "
        "reached; a top-level-only sweep would call the tree consistent")
    missing = sorted(k for k, v in index.items()
                     if v["binding"].get("strength") is None)
    assert missing == [], (
        f"binding(s) with no strength: {missing}. There is no default -- declare one.")


# ---------------------------------------------------------------------------
# 4. the rules about rows the derivation cannot reach
# ---------------------------------------------------------------------------

def test_a_registry_row_naming_no_field_may_not_state_a_strength(tmp_path):
    """31 of the 34 normative rows name no field. A strength there is an
    authority statement nothing can agree with or contradict."""
    reg_doc = _registry(rows=[])
    reg_doc["relation_bindings"] = [
        {"relation": {"node": "", "name": "part_of"},
         "class": "directed_relation", "strength": "required"}]
    veta, reg = _make_tree(tmp_path, _ONE_CLASS, reg_doc)

    rc, out, detail = _run(veta, reg)

    assert rc == 1, out
    assert len(detail["errors"]) == 1
    assert "names no field" in out


def test_a_registry_row_naming_a_field_with_no_binding_is_an_error(tmp_path):
    """The registry is a catalogue of REAL bindings. A row for a field that
    declares none has nothing to derive from, and inventing `null` for it would
    make the catalogue disagree with the schema silently."""
    veta, reg = _make_tree(tmp_path, {"demo": [_field("f")]}, _registry())

    rc, out, detail = _run(veta, reg)

    assert rc == 1, out
    assert len(detail["errors"]) == 1
    assert "declares no constraints.binding" in out


def test_the_generator_never_adds_removes_or_reorders_a_row(tmp_path):
    """Membership of the catalogue is a DECISION (operating rule 4). This tool
    fills one column and must not be able to change what is catalogued."""
    rows = [
        {"class": "demo", "field": "f", "vocabulary": "openMINDS",
         "term_set": "DemoSet", "closed": True, "notes": "keep me"},
        {"class": "demo", "field": "g", "vocabulary": "openMINDS",
         "term_set": "OtherSet", "closed": False},
    ]
    classes = {"demo": [
        _field("f", {"vocabulary": "openMINDS", "term_set": "DemoSet",
                     "strength": "required"}),
        _field("g", {"vocabulary": "openMINDS", "term_set": "OtherSet",
                     "strength": "preferred"}),
    ]}
    veta, reg = _make_tree(tmp_path, classes, _registry(rows=rows))
    before = json.loads(Path(reg).read_text())

    rc, out, _ = _run(veta, reg)
    assert rc == 0, out
    after = json.loads(Path(reg).read_text())

    assert list(after) == list(before), "a top-level key was added or removed"
    assert len(after["entity_field_bindings"]) == 2
    for i, row in enumerate(after["entity_field_bindings"]):
        original = before["entity_field_bindings"][i]
        assert row["class"] == original["class"]
        assert row["field"] == original["field"]
        assert {k: v for k, v in row.items() if k != "strength"} == original
    assert [r["strength"] for r in after["entity_field_bindings"]] == \
        ["required", "preferred"]


def test_a_nested_binding_is_reachable_by_its_dotted_path(tmp_path):
    """Two of the fourteen live bindings are nested one level down. If the
    index keyed them by bare name they would collide with a top-level field of
    the same name and the wrong strength would be derived."""
    classes = {"demo": [
        _field("value", None, subfields=[
            _field("relation", {"root": "owl_time_interval", "values": ["a"],
                                "strength": "required"})]),
    ]}
    veta, reg = _make_tree(tmp_path, classes, _registry(rows=[
        {"class": "demo", "field": "value.relation", "closed": False}]))

    rc, out, _ = _run(veta, reg)

    assert rc == 0, out
    assert len(_rows(reg)) == 1
    assert _rows(reg)[0]["strength"] == "required"


# ---------------------------------------------------------------------------
# 6. the live tree's denominators, stated so a shrinking sweep is visible
# ---------------------------------------------------------------------------

def test_the_live_derivation_reports_its_denominator_first():
    lines = []
    rc, _detail = rbs.run(veta=VETA, registry_path=LIVE_REGISTRY, check=True,
                          out=lines.append)
    assert rc == 0
    assert lines[0].startswith("DENOMINATOR: "), lines[0]
    reg = json.loads(Path(LIVE_REGISTRY).read_text())
    total = sum(len(reg[k]) for k in rbs.REGISTRY_LISTS)
    # subject_statement_bindings 6 (was 5 until 2026-09-22, when #120 added the
    # `gene expression` -> spatial_gene_expression_pyramid row), relation_bindings
    # 29, entity_field_bindings 3, binding_examples 4. relation_bindings moved 26 -> 29
    # with #73 audit 2 D5 (2026-09-29): `observes` dropped, the two gene-mapping rows
    # and the first two undirected rows (paired_with, same_as) added. 29 -> 30 on
    # 2026-09-30 (jess): `instance_of` (an instrument subject -> its product);
    # 30 -> 31 the same day: `awarded_to` (an award -> its recipient).
    # 2026-10-08 (signed, did_v2_entity_composition_plan.md): subject_statement 6 ->
    # 11 (five bound fields of merged entities -- dataset accessibility, ethics
    # assessment, experimental approach; study factors, design -- became variable-keyed
    # term-assertion rows), relation 31 -> 30 (-stored_at, -hosted_by, -has_homepage,
    # +sold_by, +recorded_by), entity_field 3 -> 1 (entity.type), + entity_type 19.
    # relation 30 -> 32 on 2026-10-15 (jess): `developed_by` (software -> its
    # developer) and `hosted_by` again, now dataset -> its host; 32 -> 33 the same
    # day: `distributed_as` (a strain -> the product it is distributed as).
    # 33 -> 34 on 2026-10-20 (did_v2_relation_inheritance_plan.md, a proposal built
    # ahead of signature): `included_in`, a record filed under a record.
    # 69 -> 65 on 2026-10-21 (Jess Haley): the 4 illustrative `binding_examples`
    # rows deleted. 65 -> 66 the same day (Jess Haley): subject_statement 11 -> 12,
    # `culture type` (EMPTY:0000357), the kind of a culture entity.
    # 66 -> 65 the same day (Jess Haley, value sets): subject_statement 12 -> 11,
    # the `study design` (OBI:0500000) row dropped; `ethics assessment` is
    # replaced in place by `ethics jurisdiction` (EMPTY:0000359).
    # 65 -> 62 on 2026-10-22 (Jess Haley, tenet audit): relation 34 -> 31,
    # recorded_by ([epoch to system link]), measured_distance_to ([distance]),
    # aliquot_of and passage_of ([vocabulary nodes] K5) retired, and the
    # `clock_alignment` row added ([clock alignment relation bound]).
    # 62 -> 64 on 2026-10-26 (Jess Haley, did_v2_go_forward_class_audit.md
    # [dataset form terms], [census terms] T2): subject_statement 11 -> 13,
    # `Technique` (NCIT:C16847) and `Scientific Data Type` (NCIT:C175886).
    # 64 -> 69 on 2026-10-29 (Jess Haley [allowed units are source units]): the
    # new `unit_bindings` list, five rows (time, position, X/Y/Z-Coordinate).
    # 69 -> 71 on 2026-11-01 (Jess Haley [undirected relation widened]): relation
    # 31 -> 33, undirected rows for the two gene mappings (a symmetric mapping).
    # 71 -> 72 on 2026-11-01 (Jess Haley [probe wiring is a relation], [wiring
    # relation term]): relation_bindings 33 -> 34, `connected to` RO:0002170.
    # 72 -> 79 on 2026-12-10 (Jess Haley [dataset-level documents have no
    # session membership]): the new `session_less_kinds` list, seven rows.
    # 79 -> 80 on 2026-12-11 (Jess Haley [every subject states its session],
    # [every rig states its session]): relation_bindings 34 -> 35,
    # `participates in` RO:0000056.
    # 80 -> 81 on 2026-12-11 (Jess Haley [migration record restored]):
    # session_less_kinds 7 -> 8, class `migration`.
    # 81 -> 82 on 2026-12-11 (Jess Haley [relations place by link and by
    # containment]): session_less_kinds 8 -> 9, entity type protocol.
    # 82 -> 84 on 2026-12-11 (Jess Haley [epoch file format variable],
    # [format values are the best term from any vocabulary], [clock alignment
    # terms]): subject_statement_bindings 13 -> 14, `epoch file format`;
    # relation_bindings 35 -> 36, `temporally aligned with` between two rigs.
    # 84 -> 85 on 2026-12-11 (Jess Haley [stimulus marker signal terms]):
    # `stimulus marker signal`, a subject_statement_bindings row.
    # 85 -> 87 on 2026-12-18 (Jess Haley [alternatives are ranked
    # relations]): relation_bindings 36 -> 38, `alternative for` EMPTY:0000593
    # and `excluded from` EMPTY:0000594.
    # 87 -> 88 on 2026-12-22 (Jess Haley [time places statements,
    # participation places entities]): relation_bindings 38 -> 39, a study's
    # `has participant` RO:0000057.
    # 88 -> 89 on 2026-12-22 (Jess Haley [anti-aliased decimation is a
    # reduction]): unit_bindings 5 -> 6, Filter Cutoff Frequency NCIT:C94895
    # (hertz, kilohertz), a pyramid level's anti-alias cutoff condition.
    # 89 -> 94 on 2026-12-22 (Jess Haley [terms for the library's comparison
    # examples]): subject_statement_bindings 15 -> 18, `eye movement`
    # NBO:0000444, `turning behavior` GO:0035178 and `angular velocity`
    # PATO:0001413; unit_bindings 6 -> 8, angular velocity (Degrees Per
    # Second) and neural firing rate wikidata:Q71762818 (hertz).
    # 94 -> 96 on 2026-12-23: subject_statement_bindings 18 -> 20, the rows
    # the code already writes: `Stimulus` NCIT:C41210 on the presentation's
    # manipulation, value kind item ([presentation and control pairing
    # variables], did_v2_go_forward_class_audit.md; TEAM-SIGN-OFF [method],
    # did_v2_method_plan.md), and `neural firing rate` wikidata:Q71762818 on
    # the tuning calculators, value kind tuning_curve ([response variable],
    # [response variable nodes], did_v2_data_body_model_plan.md).
    # 96 -> 98 the same day: subject_statement_bindings 20 -> 22, `dF/F`
    # EMPTY:0000397 on the same tuning calculators ([dF/F as variable],
    # did_v2_data_body_model_plan.md) and `Ordinal Position` NCIT:C46126 on the
    # control-pairing calculation, value kind count ([presentation and control
    # pairing variables]).
    # 98 -> 102 on 2026-12-23 (Jess Haley [the pyramid reduction terms],
    # did-schema#628): the new `condition_bindings` list, four rows
    # (statistic, filter type, filter order, Filter Cutoff Frequency).
    # 102 -> 103 on 2026-12-23 (Jess Haley, 2026-12-22 [a study is on the
    # dataset-level list]): session_less_kinds 9 -> 10, entity type Study
    # NCIT:C63536.
    # 103 -> 104 on 2026-12-26 (Jess Haley [shared variables are split by
    # measurement], did_v2_go_forward_class_audit.md; did-schema#644):
    # subject_statement_bindings 22 -> 23, `neural response` EMPTY:0000398, the
    # first row whose class/value-kind pairs are listed in `shapes`.
    # 104 -> 105 on 2026-12-27 (Jess Haley [rig file kinds state their role],
    # did_v2_go_forward_class_audit.md; did-schema#653): condition_bindings
    # 4 -> 5, `epoch file role` EMPTY:0000600 on a rig's file format assertion.
    # 105 -> 106 on 2026-12-30 (Jess Haley [a p-value is a fraction],
    # did_v2_go_forward_class_audit.md): subject_statement_bindings 23 -> 24,
    # `p-value` OBI:0000175 on a calculation, value kind fraction.
    # 106 -> 108 on 2026-12-31 (Jess Haley [presentation setup and events
    # placed] (b), did_v2_go_forward_class_audit.md): subject_statement_bindings
    # 24 -> 26, `display frame time` EMPTY:0000581 and `display refresh time`
    # EMPTY:0000582, observations about the stimulator, value kind time.
    assert total == 108, f'registry row count moved: {total}'
    assert f'{total} row(s)' in lines[0]


@pytest.mark.parametrize("list_name,expected", [
    # subject_statement_bindings moved 5 -> 6 on 2026-09-22 when #120 added
    # `gene expression` -> spatial_gene_expression_pyramid (TEAM-SIGN-OFF
    # [spatial_transcriptomics_family], option A on the #70 candidates comment).
    ("subject_statement_bindings", 26),   # 6 -> 11, 2026-10-08 (see above); 11 -> 12, 2026-10-21: `culture type`; 12 -> 11 the same day: `study design` dropped; 11 -> 13, 2026-10-26: technique and data type ([dataset form terms]); 13 -> 14, 2026-12-11: `epoch file format` ([epoch file format variable]); 14 -> 15, 2026-12-11: `stimulus marker signal` ([stimulus marker signal terms]); 15 -> 18, 2026-12-22: `eye movement`, `turning behavior`, `angular velocity` ([terms for the library's comparison examples]); 18 -> 20, 2026-12-23: `Stimulus` ([presentation and control pairing variables]) and `neural firing rate` ([response variable nodes]); 20 -> 22, 2026-12-23: `dF/F` ([dF/F as variable]) and `Ordinal Position` ([presentation and control pairing variables]); 22 -> 23, 2026-12-26: `neural response`, a `shapes` row ([shared variables are split by measurement]); 23 -> 24, 2026-12-30: `p-value` ([a p-value is a fraction]); 24 -> 26, 2026-12-31: `display frame time`, `display refresh time` ([presentation setup and events placed] (b))
    # 26 -> 29, #73 audit 2 D5: -observes, +2 gene mappings, +2 undirected rows.
    # 29 -> 30 on 2026-09-30 (jess): `instance_of`; 30 -> 31: `awarded_to`.
    ("relation_bindings", 39),            # 31 -> 30, 2026-10-08; 30 -> 33, 2026-10-15; 33 -> 34, 2026-10-20; 34 -> 31, 2026-10-22 (-4 retired, +clock_alignment); 31 -> 33, 2026-11-01 (+2 undirected gene mappings, [undirected relation widened]); 33 -> 34, 2026-11-01 (+`connected to` RO:0002170, [probe wiring is a relation], [wiring relation term]); 34 -> 35, 2026-12-11 (+`participates in` RO:0000056, [every subject states its session], [every rig states its session]); 35 -> 36, 2026-12-11: `temporally aligned with` between rigs ([clock alignment terms]); 36 -> 38, 2026-12-18: `alternative for`, `excluded from` ([alternatives are ranked relations]); 38 -> 39, 2026-12-22: `has participant` RO:0000057 ([time places statements, participation places entities])
    ("entity_field_bindings", 1),         # 3 -> 1: only entity.type, 2026-10-08
    ("entity_type_bindings", 19),         # new 2026-10-08
    ("condition_bindings", 5),            # new 2026-12-23 ([the pyramid reduction terms], did-schema#628): statistic, filter type, filter order, Filter Cutoff Frequency; 4 -> 5, 2026-12-27: `epoch file role` ([rig file kinds state their role], did-schema#653)
    ("session_less_kinds", 10),           # new 2026-12-10 ([dataset-level documents have no session membership]), 7 rows; 7 -> 8, 2026-12-11: class `migration` ([migration record restored]); 8 -> 9, 2026-12-11: protocol ([relations place by link and by containment]); 9 -> 10, 2026-12-23: Study ([a study is on the dataset-level list], Jess Haley, 2026-12-22)
])
def test_the_live_registry_lists_have_the_sizes_the_record_claims(list_name,
                                                                  expected):
    reg = json.loads(Path(LIVE_REGISTRY).read_text())
    assert len(reg[list_name]) == expected


def test_only_the_rows_that_name_a_field_carry_a_strength_in_the_live_registry():
    reg = json.loads(Path(LIVE_REGISTRY).read_text())
    with_strength, naming_a_field = [], []
    for list_name in rbs.REGISTRY_LISTS:
        for i, row in enumerate(reg[list_name]):
            if "strength" in row:
                with_strength.append((list_name, i))
            if row.get("class") and row.get("field"):
                naming_a_field.append((list_name, i))
    assert len(naming_a_field) == 1, naming_a_field   # entity.type, 2026-10-08
    assert with_strength == naming_a_field
