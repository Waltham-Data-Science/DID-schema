"""#32 -- binding governance (T8): the CI gate for tools/check_binding_governance.py.

Two jobs, and the second exists because of a lesson this project has already
paid for twice:

  1. RATCHET the live tree. Every binding-governance count may fall freely and
     may not grow. This runs in the existing pytest job, so no workflow edit is
     needed for the gate to be real.

  2. DRIVE THE TOOL THROUGH A SYNTHETIC TREE with known defects. "A test written
     from the same premise as the code cannot catch the code" (CLAUDE.md) --
     asserting the tool's numbers against the very tree the numbers were read
     from proves only that the tool is deterministic. So each finding class is
     also exercised on a fixture built by hand, where the right answer is known
     independently of what the tool says.

None of these tests DECIDES anything. They assert that a fact stated twice
agrees with itself, and that no count silently grows. Which vocabulary a field
binds to, and whether the field or the registry is authoritative, are team calls
(operating rule 4).
"""

import copy
import importlib.util
import json
import os
from pathlib import Path

import pytest
from _class_count import CLASS_COUNT  # the derived denominator (2026-11-03)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VETA = os.path.join(REPO_ROOT, "schemas", "did_v2")


def _load_tool(name):
    """Load tools/<name>.py by PATH -- `tools/` has no __init__.py."""
    path = os.path.join(REPO_ROOT, "tools", name + ".py")
    spec = importlib.util.spec_from_file_location("_bind_tool_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOOL = _load_tool("check_binding_governance")
LIVE = TOOL.run(VETA)


# ---------------------------------------------------------------------------
# 1. the live tree
# ---------------------------------------------------------------------------

def test_the_sweep_actually_read_something():
    """DENOMINATOR FIRST (operating rule 5). `silentLoss` printed "0 empty
    edges" for two days while reading nothing; every count below would read as
    clean under the same failure."""
    d = LIVE["denominator"]
    assert d["schema_files"] >= CLASS_COUNT, (CLASS_COUNT, d)  # derived (tests/_class_count.py); was `> 100` until [handed-on are v1 as written], 2026-11-03
    assert d["field_declarations"] > 500, d
    assert d["bound_fields"] > 0, (
        "zero bound fields -- the walker stopped descending, which is NOT a "
        "clean result")
    assert d["registry_rows_normative"] > 0, d


def test_no_binding_governance_count_has_grown():
    """The ratchet. Lower a baseline freely; raising one is a deliberate act
    that has to be written down in the tool with its reason."""
    assert TOOL.BASELINES, "no baselines -- this test would verify nothing"
    grown = {k: (LIVE["findings"][k]["count"], b)
             for k, b in TOOL.BASELINES.items()
             if LIVE["findings"][k]["count"] > b}
    assert not grown, (
        f"binding-governance counts grew: {grown}. Either fix the declaration, "
        "or raise the baseline in tools/check_binding_governance.py and say why.")


def test_b5_scans_every_registry_row_not_just_the_three_it_can_pair():
    """DENOMINATOR, and the reason this test exists at all.

    Until #32 increment 2, B5 iterated `entity_field_bindings` alone and
    reported `pairs_checked: 3`. Three is a true count of the pairs; it is also
    3 of 38 rows, and the other 35 were not clean -- they were UNVISITED. The
    difference is invisible from a count of zero disagreements, which is this
    project's defining failure ("0 empty edges" while reading nothing).

    So assert the sweep's reach against the registry file itself, read
    independently here rather than taken from the tool.
    """
    reg = json.loads(Path(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json")).read_text())
    total_rows = sum(len(v) for v in reg.values() if isinstance(v, list))
    f = LIVE["findings"]["B5_strength_stored_twice"]
    assert f["registry_rows_scanned"] == total_rows, (
        f"B5 scanned {f['registry_rows_scanned']} of {total_rows} registry rows")
    assert f["registry_lists_scanned"] == len(TOOL.REGISTRY_LISTS)
    assert f["bound_fields_scanned"] == LIVE["denominator"]["bound_fields"]


def test_strength_never_disagrees_between_field_and_registry():
    """The one INVARIANT the team has already decided (2026-08-10): strength is
    authoritative ON THE FIELD, and where the registry also states one the two
    must agree. Before this, three `dataset` facts were stored twice and agreed
    by coincidence.

    This is the tool's own path to the same conclusion that
    test_veta.py::test_field_and_registry_strengths_agree reaches by reading the
    files directly -- deliberately, so a bug in the tool's indexing cannot make
    the check silently vacuous.
    """
    f = LIVE["findings"]["B5_strength_stored_twice"]
    assert f["pairs_checked"] > 0, (
        "no field/registry strength pairs -- this check verified nothing")
    assert f["count"] == 0, f["detail"]


def test_every_finding_reports_a_denominator():
    """An instrument must say how many things it inspected (operating rule 5).
    A finding that reports only a count cannot distinguish "found nothing" from
    "looked at nothing"."""
    findings = LIVE["findings"]
    assert findings, "no findings block -- nothing to check"
    for key, f in findings.items():
        assert "count" in f, key
        others = set(f) - {"count"}
        assert others, f"{key} reports a count with no denominator or detail"


# ---------------------------------------------------------------------------
# 2. the synthetic tree -- each finding class proved on a fixture whose right
#    answer is known independently of the tool
# ---------------------------------------------------------------------------

def _minimal_class(name, fields):
    return {
        "document_class": {"class_name": name, "class_version": "1.0.0",
                           "superclasses": []},
        "depends_on": [], "file": [], "fields": fields,
    }


def _field(name, ftype, binding=None, sub=None):
    f = {"name": name, "type": ftype, "queryable": True, "constraints": {}}
    if binding is not None:
        f["constraints"]["binding"] = binding
    if sub is not None:
        f["fields"] = sub
    return f


@pytest.fixture
def synthetic(tmp_path):
    """A hand-built V_eta with EXACTLY ONE defect of each kind.

    Known answers, by construction:
      B1  one undeclared key use          (`invented_key` on alpha.a)
      B3  one disagreeing value_set       (`vs_x`: {p,q} vs {p,q,r})
      B4  one shape mismatch              (ontology_term field, bare strings)
      B5  one strength disagreement       (field preferred, registry required)
      B6  four uncatalogued bound fields  (5 bound, 1 catalogued)
      B8  one unregistered prefix         (`ZZZ:1` in a registry row)
    """
    root = tmp_path / "schemas" / "did_v2"
    root.mkdir(parents=True)
    (root.parent / "registry").mkdir()

    meta = {"$defs": {"field_definition": {"properties": {"constraints": {
        "type": "object",
        "properties": {"binding": {"type": "object", "properties": {
            "keyed_by": {}, "expansion": {}, "strength": {}, "values": {},
            "vocabulary": {}, "term_set": {}, "root": {},
        }}},
    }}}}}
    (root.parent / "registry" / "did_schema_meta.json").write_text(json.dumps(meta))

    (root.parent / "registry" / "CURIE_lookups_meta.json").write_text(json.dumps(
        {"prefixes": {"uberon": {"uri_base": "x"}}}))

    registry = {
        "subject_statement_bindings": [
            {"variable": {"node": "", "name": "species"}, "class": "term_assertion",
             "ontology": "UBERON", "root_node": "UBERON:1"},
            {"variable": {"node": "", "name": "odd"}, "class": "term_assertion",
             "ontology": "ZZZ", "root_node": "ZZZ:1"},
        ],
        "relation_bindings": [],
        "entity_field_bindings": [
            {"class": "gamma", "field": "g", "vocabulary": "openMINDS",
             "term_set": "T", "strength": "required"},
        ],
        "controlled_vocabularies": {"openMINDS": {"version": None}},
    }
    (root.parent / "registry" / "binding_registry_meta.json").write_text(json.dumps(registry))

    def write(n, d):
        (root / (n + ".json")).write_text(json.dumps(d))
    write("alpha", _minimal_class("alpha", [
        _field("a", "ontology_term",
               {"strength": "required", "root": "vs_x", "invented_key": 1,
                "values": [{"node": "", "name": "p"}, {"node": "", "name": "q"}]}),
    ]))
    write("beta", _minimal_class("beta", [
        _field("b", "ontology_term",
               {"strength": "required", "root": "vs_x",
                "values": [{"node": "", "name": "p"}, {"node": "", "name": "q"},
                           {"node": "", "name": "r"}]}),
    ]))
    write("delta", _minimal_class("delta", [
        _field("d", "ontology_term",
               {"strength": "required", "root": "vs_y", "values": ["bare", "strings"]}),
    ]))
    write("gamma", _minimal_class("gamma", [
        _field("g", "ontology_term",
               {"strength": "preferred", "vocabulary": "openMINDS", "term_set": "T"}),
    ]))
    write("nested", _minimal_class("nested", [
        _field("outer", "structure", sub=[
            _field("inner", "ontology_term", {"strength": "preferred"}),
        ]),
    ]))
    return str(root)


def test_synthetic_inventory_finds_the_nested_field(synthetic):
    """A binding on a SUB-FIELD must be found. `relative_time_reference.value.clock`
    and `.value.relation` are two of the fourteen live bindings and both are
    nested one level down -- a walker that only read top-level fields would
    report 12 and look tidy."""
    r = TOOL.run(synthetic)
    names = {(i["class"], i["field"]) for i in r["inventory"]}
    assert ("nested", "outer.inner") in names, sorted(names)
    assert r["denominator"]["bound_fields"] == 5, r["inventory"]


def test_synthetic_b1_undeclared_key(synthetic):
    f = TOOL.run(synthetic)["findings"]["B1_undeclared_binding_keys"]
    assert f["count"] == 1, f
    assert f["distinct_keys"] == ["invented_key"], f


def test_synthetic_b3_value_set_disagreement(synthetic):
    f = TOOL.run(synthetic)["findings"]["B3_value_set_definitions_disagree"]
    assert f["sets_inspected"] == 2, f          # vs_x and vs_y
    assert f["count"] == 1 and "vs_x" in f["detail"], f


def test_synthetic_value_set_catalogue_is_derived_and_shows_drift(synthetic):
    """The catalogue is READ BACK from the inline declarations because no
    central catalogue of `root:`-named value_sets is stored anywhere. It is a
    report, not a source of truth -- and it is the only way to see that one name
    carries two different member lists."""
    cat = TOOL.run(synthetic)["value_set_catalogue"]
    assert set(cat) == {"vs_x", "vs_y", "T"}, cat
    assert cat["vs_x"]["n_definitions"] == 2, cat["vs_x"]
    assert len(cat["vs_x"]["carriers"]) == 2, cat["vs_x"]
    assert cat["T"]["n_definitions"] == 0, (
        "an openMINDS term_set names a library rather than enumerating it, so "
        "it contributes carriers but no inline definition")


def test_synthetic_b4_shape_mismatch(synthetic):
    f = TOOL.run(synthetic)["findings"]["B4_value_shape_vs_field_type"]
    assert f["count"] == 1, f
    assert f["detail"][0]["class"] == "delta", f


def test_synthetic_b5_strength_disagreement_is_caught(synthetic):
    """The registry says `required`, the field says `preferred`. Nothing in the
    repository compared them until 2026-08-10, and the three live pairs agreed
    by coincidence."""
    f = TOOL.run(synthetic)["findings"]["B5_strength_stored_twice"]
    assert f["pairs_checked"] == 1, f
    assert f["count"] == 1, f
    assert f["detail"][0]["field_strength"] == "preferred", f
    assert f["detail"][0]["registry_strength"] == "required", f


def test_synthetic_b6_uncatalogued(synthetic):
    f = TOOL.run(synthetic)["findings"]["B6_bound_fields_not_in_registry"]
    assert f["of_bound_fields"] == 5 and f["count"] == 4, f


def test_synthetic_b7_leaf_selection_gap(synthetic):
    """The jQuantityLeaf case. Both normative rows bind to `term_assertion`.
    A strict registry lookup for a
    dimensional leaf therefore resolves NOTHING -- which is why DID-matlab
    shipped a keyword-table stand-in."""
    f = TOOL.run(synthetic)["findings"]["B7_d9_leaf_selection_gap"]
    assert f["normative_rows"] == 2, f
    assert f["normative_dimensional_rows"] == 0, f
    assert f["count"] == 1, f


def test_synthetic_b7_counts_a_shaped_row_under_each_shape(synthetic):
    """A row that lists its class/value-kind pairs in `shapes` (Jess Haley,
    2026-12-26 [shared variables are split by measurement]) is counted under
    each shape's class, and is one normative row."""
    path = Path(synthetic).parent / "registry" / "binding_registry_meta.json"
    reg = json.loads(path.read_text())
    reg["subject_statement_bindings"].append(
        {"variable": {"node": "EMPTY:0000398", "name": "neural response"},
         "shapes": [{"class": "calculation", "value_kind": "harmonic_component"},
                    {"class": ["tuning_curve_calculation", "contrast_tuning_calculation"],
                     "value_kind": "tuning_curve"}]})
    path.write_text(json.dumps(reg))
    f = TOOL.run(synthetic)["findings"]["B7_d9_leaf_selection_gap"]
    assert f["normative_rows"] == 3, f
    assert f["normative_dimensional_rows"] == 1, f
    assert f["count"] == 0, f
    assert f["normative_rows_by_target_class"] == {
        "term_assertion": 2, "calculation": 1,
        "tuning_curve_calculation | contrast_tuning_calculation": 1}, f


def test_synthetic_b8_unregistered_prefix(synthetic):
    """The `time:` repair, generalised: a CURIE whose prefix expands to nothing
    is a binding that LOOKS governed and is not."""
    f = TOOL.run(synthetic)["findings"]["B8_unregistered_curie_prefixes"]
    assert "UBERON" in f["prefixes_seen"] and "ZZZ" in f["prefixes_seen"], f
    assert f["unregistered_case_insensitive"] == ["ZZZ"], f
    assert "UBERON" in f["unregistered_case_sensitive"], (
        "the registered key is lowercase `uberon` and the CURIE is `UBERON:`; "
        "the case-sensitive reading is still reported beside the signed one")
    # the synthetic entry has no `spelling`, so it is spelled `uberon` and
    # `UBERON:` is registered but not written the way the registry spells it
    assert f["registered_but_not_written_as_spelling"] == ["UBERON"], f


def test_b8_reads_spelling_and_synonyms(tmp_path):
    """Signed 2026-10-19 (did_v2_prefix_spelling_plan.md): a reader matches a
    prefix by key, spelling or synonym, ignoring case. `PMID:` is registered
    (a synonym and the spelling of `pubmed`), `WBStrain:` is registered (the
    legacy rewrite on `wormbase`), and only `ZZZ:` is not."""
    root = tmp_path / "schemas" / "did_v2"
    root.mkdir(parents=True)
    (root.parent / "registry").mkdir()
    (root.parent / "registry" / "did_schema_meta.json").write_text(json.dumps({"$defs": {
        "field_definition": {"properties": {"constraints": {"properties": {}}}}}}))
    (root.parent / "registry" / "CURIE_lookups_meta.json").write_text(json.dumps({"prefixes": {
        "pubmed": {"uri_base": "x", "spelling": "PMID", "synonyms": ["pmid"]},
        "wormbase": {"uri_base": "y", "spelling": "WormBase", "synonyms": [],
                     "legacy_rewrite": {"legacy_prefix": "WBStrain",
                                        "id_prefix": "WBStrain"}}}}))
    (root.parent / "registry" / "binding_registry_meta.json").write_text(json.dumps({
        "subject_statement_bindings": [
            {"variable": {"node": "", "name": n}, "class": "term_assertion",
             "root_node": node}
            for n, node in (("a", "PMID:1"), ("b", "WBStrain:00004246"),
                            ("c", "wormbase:WBStrain1"), ("d", "ZZZ:1"))]}))
    f = TOOL.run(root)["findings"]["B8_unregistered_curie_prefixes"]
    assert f["unregistered_case_insensitive"] == ["ZZZ"], f
    assert f["registered_but_not_written_as_spelling"] == ["WBStrain", "wormbase"], f


def test_synthetic_b9_counts_what_a_validator_could_not_resolve(synthetic):
    f = TOOL.run(synthetic)["findings"]["B9_unenforceable_as_declared"]
    kinds = {e["class"] for e in f["detail"]}
    assert "gamma" in kinds, f     # openMINDS version is null
    assert "nested" in kinds, f    # strength-only, no admissible set
    assert f["count"] == 2, f


# ---------------------------------------------------------------------------
# 3. B5 both ways, on registry shapes that do not exist in the tree yet
#
#    strength_agreement() is a pure function of (rows, registry) precisely so
#    these can be written. A test that can only read the live files cannot check
#    a rule about a row nobody has written -- and "nobody has written one yet"
#    is the state every one of these guards.
# ---------------------------------------------------------------------------

def _row(cls, field, **binding):
    return {"class": cls, "field": field, "tier": "stable",
            "type": "ontology_term", "binding": binding}


def test_b5_catches_a_strength_in_a_list_it_never_used_to_read():
    """A `strength` added to a `subject_statement_bindings` row. The old B5 read
    `entity_field_bindings` only, so this row -- a second copy of an
    authoritative fact -- would have been stored, ignored, and reported as part
    of a clean sweep."""
    rows = [_row("statement", "variable", strength="preferred")]
    reg = {"subject_statement_bindings": [
        {"variable": {"node": "", "name": "species"}, "class": "term_assertion",
         "strength": "required"}]}
    f = TOOL.strength_agreement(rows, reg)
    assert f["registry_rows_scanned"] == 1, f
    assert f["registry_rows_stating_a_strength"] == 1, f
    assert f["count"] == 1, f
    assert "names no field" in f["detail"][0]["why"], f


def test_b5_pairs_a_non_entity_row_that_does_name_a_field():
    """Resolution is by WHAT THE ROW NAMES, not by which list it sits in. No row
    outside `entity_field_bindings` names a class+field today; if one ever does,
    it is compared from the first commit rather than the first incident."""
    rows = [_row("dataset", "accessibility", strength="required")]
    reg = {"subject_statement_bindings": [
        {"class": "dataset", "field": "accessibility", "strength": "preferred"}]}
    f = TOOL.strength_agreement(rows, reg)
    assert f["pairs_checked"] == 1, f
    assert f["count"] == 1 and f["detail"][0]["why"] == "the two stored copies differ", f
    assert f["detail"][0]["list"] == "subject_statement_bindings", f


def test_b5_agreeing_copies_are_not_a_finding():
    """The team's call is that the registry must AGREE, not that it must stay
    silent. A check that flagged every second copy would push people to delete
    the catalogue rather than keep it true."""
    rows = [_row("dataset", "accessibility", strength="required")]
    reg = {"entity_field_bindings": [
        {"class": "dataset", "field": "accessibility", "strength": "required"}]}
    f = TOOL.strength_agreement(rows, reg)
    assert f["pairs_checked"] == 1 and f["count"] == 0, f


def test_b5_reports_the_field_side_too():
    """A field carrying a binding that NO registry row of any list resolves to.
    Fine under the team's call -- the field is authoritative -- and reported,
    because it is the population that would silently grow a second copy."""
    rows = [_row("statement", "variable", strength="preferred"),
            _row("dataset", "accessibility", strength="required")]
    reg = {"entity_field_bindings": [
        {"class": "dataset", "field": "accessibility", "strength": "required"}]}
    f = TOOL.strength_agreement(rows, reg)
    assert f["bound_fields_stating_a_strength"] == 2, f
    assert [(x["class"], x["field"]) for x in f["bound_fields_with_no_registry_row"]] \
        == [("statement", "variable")], f
    assert f["count"] == 0, "an uncatalogued field is not a disagreement"


def test_b5_still_catches_a_registry_row_naming_a_field_with_no_binding():
    """The pre-existing arm, kept: the registry claiming authority over a field
    that declares no binding at all."""
    f = TOOL.strength_agreement([], {"entity_field_bindings": [
        {"class": "ghost", "field": "g", "strength": "required"}]})
    assert f["count"] == 1 and f["pairs_checked"] == 0, f
    assert "declares no binding" in f["detail"][0]["why"], f


# ---------------------------------------------------------------------------
# 4. the cross-repo lock
# ---------------------------------------------------------------------------

DIDM = os.environ.get("DID_MATLAB",
                      os.path.join(os.path.dirname(REPO_ROOT), "DID-matlab"))
CACHE_M = os.path.join(DIDM, "src", "did", "+did2", "+schema", "cache.m")


def test_the_curie_grammar_is_identical_in_cache_m():
    """`node_form: curie` is DECLARED here and ENFORCED in DID-matlab, so the
    CURIE grammar is one rule implemented twice, in two languages, in two
    repositories. That is exactly the shape of the `did_clocktype` drift B3
    exists to catch -- one name, two member lists -- one repo further out, and
    nothing would notice: the schema side would report a field as governed while
    the validator applied a different grammar to it.

    The lock is a string comparison, so it survives neither side being run.
    SKIPPED when DID-matlab is not checked out beside this repo (the pytest job
    does not always have it), which is a real hole and is why the assertion also
    fails loudly if the file is present but the marker line has moved.
    """
    if not os.path.exists(CACHE_M):
        pytest.skip(f"DID-matlab not checked out at {DIDM}")
    src = Path(CACHE_M).read_text()
    hits = [ln.split("=", 1)[1].strip().rstrip(";").strip()
            for ln in src.splitlines()
            if ln.strip().startswith("pattern = '^[A-Za-z]")]
    assert len(hits) == 1, (
        "expected exactly one CURIE pattern literal in cache.m, found "
        f"{len(hits)} -- if isCurieToken was renamed or reshaped, update this "
        "lock rather than deleting it")
    matlab_literal = hits[0][1:-1]            # strip the single quotes
    assert matlab_literal == TOOL.CURIE_PATTERN, (
        "the CURIE grammar has drifted between the repositories:\n"
        f"  DID-schema: {TOOL.CURIE_PATTERN}\n"
        f"  cache.m   : {matlab_literal}")


def test_the_three_pivot_fields_declare_a_checkable_shape():
    """#32 increment 2. Increment 1 left `{strength: preferred}` -- a binding
    with nothing behind it, which B9 counted as unenforceable and was right to.
    `node_form: curie` is the part of "a resolvable term reference" that needs
    no ontology; MEMBERSHIP still does, and is out of scope (NDIC.txt moved to
    VH-Lab/ndi-ontology-matlab, 2c19bf24c)."""
    # `interaction.method` became the block `method: {term, parameters}` on
    # 2026-10-21 (did_v2_method_plan.md); the bound term is now `method.term`.
    # `purpose.purpose` left with its class ([purpose retires], Jess Haley,
    # 2026-12-11, did_v2_go_forward_class_audit.md).
    want = {("statement", "variable"),
            ("interaction", "method.term")}
    got = {(i["class"], i["field"]): i for i in LIVE["inventory"]}
    assert want <= set(got), sorted(got)
    for key in want:
        assert got[key]["shape"] == "node_form", got[key]
        # statement.variable is `required` since Jess Haley's decision of
        # 2026-12-01 (did_v2_go_forward_class_audit.md [every variable binding
        # required]); `method.term` is not a variable and stays `preferred`.
        want_strength = "required" if key == ("statement", "variable") else "preferred"
        assert got[key]["strength"] == want_strength, (got[key], want_strength)
    unenforceable = {(e["class"], e["field"])
                     for e in LIVE["findings"]["B9_unenforceable_as_declared"]["detail"]}
    assert not (want & unenforceable), (
        "a node_form binding IS checkable without an ontology, so B9 must stop "
        "counting these three")


def test_tool_reports_failure_when_it_reads_nothing(tmp_path, synthetic):
    """A sweep over an empty tree must NOT look like a clean result. Removing
    every bound field leaves the walker with nothing to find, and the counts all
    go to zero -- the exact shape of the `silentLoss` failure."""
    import shutil
    empty = str(tmp_path / "empty" / "schemas" / "did_v2")
    shutil.copytree(os.path.dirname(str(synthetic)), os.path.dirname(empty))
    for fn in os.listdir(empty):
        p = os.path.join(empty, fn)
        d = json.loads(Path(p).read_text())
        if "document_class" not in d:
            continue
        stripped = copy.deepcopy(d)

        def drop(flds):
            for x in flds or []:
                x.get("constraints", {}).pop("binding", None)
                drop(x.get("fields"))
        drop(stripped["fields"])
        with open(p, "w") as fh:
            json.dump(stripped, fh)
    r = TOOL.run(empty)
    assert r["denominator"]["bound_fields"] == 0
    # Every FIELD-derived count collapses to zero and the ratchet is satisfied:
    # total failure and a clean sweep are indistinguishable from the counts
    # alone. That is the `silentLoss` failure, and the zero-denominator guard is
    # what separates them -- so assert the guard fires, not the counts.
    for key in ("B1_undeclared_binding_keys", "B3_value_set_definitions_disagree",
                "B4_value_shape_vs_field_type", "B6_bound_fields_not_in_registry",
                "B9_unenforceable_as_declared"):
        assert r["findings"][key]["count"] == 0, (key, r["findings"][key])
    # The ratchets that cross-reference the registry rather than the fields
    # can still fire (B5 notices that a catalogued field no longer declares a
    # binding). Most of the six ratchets say nothing at all, which is why the
    # guard cannot be left to them. (Six since 2026-11-01: B6 became report
    # only, [binding catalogue gap reports only], and is not a ratchet.)
    silent = [k for k, b in TOOL.BASELINES.items()
              if r["findings"][k]["count"] <= b]
    assert len(silent) >= 4, silent
    assert "B6_bound_fields_not_in_registry" not in TOOL.BASELINES
    assert "B6_bound_fields_not_in_registry" in TOOL.REPORT_ONLY

    import subprocess
    import sys
    proc = subprocess.run(
        [sys.executable, os.path.join(REPO_ROOT, "tools",
                                      "check_binding_governance.py"),
         "--veta", empty, "--enforce"],
        capture_output=True, text=True, check=False)
    assert proc.returncode == 2, (proc.returncode, proc.stderr)
    assert "read nothing" in proc.stderr, proc.stderr
