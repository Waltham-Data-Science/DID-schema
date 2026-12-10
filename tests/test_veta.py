"""V_eta (Brainstorm J) schema-set integrity tests.

Validate the V_eta set on its own terms: every schema file passes the
meta-schema, index.json agrees with disk, superclass and dependency references
resolve, each class is in its family folder, and the Brainstorm-J subject
model composes (bare-identity subject, restored statement, the
subject_relation branch, the assertion genus, and the renamed
observation / manipulation direction classes).

Scope note: the leaf-tier depth (dose/formulation composites replacing the
pharmacological family, the dataseries -> data_body consolidation, and the
meta-schema `binding` formalization) is an in-progress follow-up; those tests
land with that increment.
"""
import contextlib
import io
import json
import os
import re
import sys
import warnings

import jsonschema
import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load_tool(name):
    """Load tools/<name>.py by PATH.

    `tools/` is not a package (no __init__.py) and the project installs with
    `pip install -e .`, so `import tools.<name>` happens to resolve locally --
    the repo root is on sys.path when pytest is run from it -- and raises
    ModuleNotFoundError in CI. Loading by path works in both, and does not
    depend on where pytest was invoked from.
    """
    import importlib.util
    path = os.path.join(REPO_ROOT, "tools", name + ".py")
    spec = importlib.util.spec_from_file_location("_veta_tool_" + name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
VETA = os.path.join(REPO_ROOT, "schemas", "did_v2")
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
import schema_paths as SP  # noqa: E402

# the derived class-count denominator (tests/_class_count.py, 2026-11-03)
from _class_count import CLASS_COUNT  # noqa: E402

META_FILES = {"did_schema_meta.json", "CURIE_lookups_meta.json", "ndi_reserved_keys.json",
              "binding_registry_meta.json",
              "term_registry_meta.json", "class_disposition_meta.json",
              "quantity_list_meta.json"}


def _load(path):
    with open(path) as f:
        return json.load(f)


META = _load(os.path.join(os.path.dirname(VETA), "registry", "did_schema_meta.json"))


def test_channel_wiring_is_a_relation_and_the_recording_names_its_system():
    """Jess Haley 2026-11-01 [probe wiring is a relation], [wiring relation term]
    (did_v2_go_forward_class_audit.md) REPLACES #73 item 56's shared
    `acquisition_channels` document: a probe is `connected to` (RO:0002170) its
    acquisition system by a directed_relation with one condition per channel
    type, and a recording points straight at its system. The class and its
    `acquisition_channels_id` edge are gone; there is still exactly one place
    for a probe's channels."""
    from veta_record import RETIRED_CLASSES
    si = _load(SP.class_path("interaction"))
    assert SP.class_path("acquisition_channels") is None
    assert "acquisition_channels" in RETIRED_CLASSES
    assert "channels" not in {f["name"] for f in si["fields"]}
    si_edges = {e["name"]: e for e in si["depends_on"]}
    assert "acquisition_channels_id" not in si_edges
    # the edge keeps its name; the class it names is `acquisition_configuration`
    # (Jess Haley 2026-11-19 [acquisition configuration renamed])
    assert si_edges["acquisition_system_id"]["must_refer_to_document_class"] == \
        "acquisition_configuration"
    assert si_edges["acquisition_system_id"]["mustBeNonEmpty"] is False
    dr = _load(SP.class_path("directed_relation"))
    assert "conditions" in {f["name"] for f in dr["fields"]}
    parent = next(e for e in dr["depends_on"] if e["name"] == "parent_id")
    assert "acquisition_configuration" in parent["must_refer_to_document_class"].split(",")
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    rows = [r for r in reg["relation_bindings"] if r["relation"]["node"] == "RO:0002170"]
    assert len(rows) == 1 and rows[0]["class"] == "directed_relation", rows
    # Jess Haley 2026-11-19 [acquisition system is a device entity]
    # (did_v2_standing_wiring_plan.md): the wiring names the rig's device entity;
    # the configuration parent was admitted until DID-matlab rewired (#532,
    # aa9f25b9) and NDI-matlab wrote the device (#1311, 05829899), siblings
    # first; now the device is the only parent.
    assert rows[0]["parent_types"] == ["device"] and rows[0]["timed"] is True
    assert "device" in {t["type"] for t in reg["entity_type_bindings"]}
    # [acquisition configuration renamed] (Jess Haley 2026-11-19): a move, not a copy
    assert SP.class_path("acquisition_system") is None
    rig = _load(SP.class_path("acquisition_configuration"))
    # Jess Haley 2026-10-22 [required acquisition edges]: ndi.daq.system cannot be
    # built without its reader and file pattern, so those two are required; the
    # rest stay optional (a minimal rig is a name, a reader and a file pattern)
    # ... and Jess Haley 2026-11-19 [device id required and named by the rig] (1):
    # the device it reads the files of is required too
    req = {e["name"] for e in rig["depends_on"] if e["mustBeNonEmpty"]}
    assert req == {"reader_id", "epoch_file_pattern_id", "device_id"}, req
    cac = _load(SP.class_path("clock_alignment_configuration"))
    # Jess Haley 2026-10-27 [sync configuration links its rigs]
    # (did_v2_go_forward_class_audit.md): the configuration links its two rigs
    # directly, role-named, and no longer points at `acquisition_channels`.
    cac_edges = {e["name"]: e for e in cac["depends_on"]}
    assert "acquisition_channels_id" not in cac_edges
    # Jess Haley 2026-11-19 [a rig's clock belongs to its device]: both ends
    # name the device entity; the configuration target was admitted until the
    # siblings moved (DID-matlab #532, NDI-matlab #1311).
    for name in ("input_id", "output_id"):
        assert cac_edges[name]["must_refer_to_document_class"] == "entity"
    dev = next(e for e in rig["depends_on"] if e["name"] == "device_id")
    assert dev["must_refer_to_document_class"] == "entity" and dev["mustBeNonEmpty"] is True
    assert "[acquisition system is a device entity]" in dev["documentation"]
INDEX = _load(SP.INDEX)


def _doc_files():
    """(family folder, path) for every class file under schemas/did_v2/."""
    return [(fam, p) for fam, p in SP.folder_files(VETA)
            if os.path.basename(p) not in META_FILES]


def _records():
    recs = {}
    for tier, p in _doc_files():
        d = _load(p)
        recs[d["document_class"]["class_name"]] = (tier, d)
    return recs


DOC_FILES = _doc_files()
RECORDS = _records()


@pytest.mark.parametrize("tier,path", DOC_FILES, ids=[os.path.basename(p) for _, p in DOC_FILES])
def test_file_passes_meta_schema(tier, path):
    jsonschema.validate(instance=_load(path), schema=META)


@pytest.mark.parametrize("tier,path", DOC_FILES, ids=[os.path.basename(p) for _, p in DOC_FILES])
def test_filename_matches_class_and_tier(tier, path):
    """[schema folders by family]: a folder means a family, never a tier or
    maturity, so the folder is one of the decided ones and a retire class is
    in retiring/ and nowhere else."""
    dc = _load(path)["document_class"]
    assert dc["class_name"] + ".json" == os.path.basename(path)
    assert tier in (SP.CORE,) + SP.FOLDERS, (tier, path)
    disp = {e["class_name"]: e["disposition"] for e in INDEX["schemas"]}
    assert (disp[dc["class_name"]] == "retire") == (tier == SP.RETIRING), (tier, path)


def test_index_agrees_with_disk():
    on_disk = set(RECORDS) | {f[:-5] for f in META_FILES}
    in_index = {e["class_name"] for e in INDEX["schemas"]}
    assert on_disk == in_index, f"index/disk drift: {on_disk ^ in_index}"
    assert INDEX["set_version"] == "did_v2"
    assert INDEX["based_on"] == "V_zeta"


def test_superclasses_resolve():
    # DENOMINATOR. Without it this passes when RECORDS is EMPTY -- a build that
    # produced no schemas would go green on the sweep that exists to check them
    # all. Same failure as a census reporting 0 while reading nothing.
    assert len(RECORDS) == CLASS_COUNT, f"{len(RECORDS)} schemas loaded, {CLASS_COUNT} registered"
    names = set(RECORDS)
    for name, (_, d) in RECORDS.items():
        for s in d["document_class"]["superclasses"]:
            assert s["class_name"] in names, f"{name} -> missing superclass {s['class_name']}"


def test_dependencies_resolve():
    names = set(RECORDS)
    for name, (_, d) in RECORDS.items():
        for dep in d.get("depends_on", []):
            for tok in [t for t in dep["must_refer_to_document_class"].split(",") if t]:
                assert tok in names, f"{name}.{dep['name']} -> missing class {tok}"


def _chain(name):
    out = [name]
    for s in RECORDS[name][1]["document_class"]["superclasses"]:
        out += _chain(s["class_name"])
    return out


def _flat_field_types(name):
    types = {}
    for c in reversed(_chain(name)):
        for f in RECORDS[c][1].get("fields", []):
            types[f["name"]] = f["type"]
    return types


def _flat_dep_names(name):
    deps = set()
    for c in _chain(name):
        for dep in RECORDS[c][1].get("depends_on", []):
            deps.add(dep["name"])
    return deps


# ---- Brainstorm J: subject side ----

def test_subject_is_bare_identity():
    """An entity is bare identity; what kind of thing it is, beyond its coarse
    `type`, is an assertion, not a flag.

    2026-10-08 (signed, did_v2_entity_composition_plan.md sec. 4): `subject` and
    twelve other entity classes merged into one `entity` whose fields are identity
    only. `type` carries the coarse kind the old `subject.type` carried, widened to
    every entity kind; the finer kind stays an assertion."""
    assert "subject" not in RECORDS
    fields = {f["name"] for f in RECORDS["entity"][1]["fields"]}
    # `description` became `notes` (Jess Haley, 2026-10-25, [one free-text
    # field: notes], did_v2_go_forward_class_audit.md)
    assert fields == {"type", "name", "local_identifier", "notes",
                      "global_identifier"}, fields
    # [times are linked from the time, not the epoch] (Jess Haley, 2026-12-02):
    # the entity's time_reference_id edge is dropped; a time names its entity
    # by `frame_id` (T1: entities hold identity)
    assert [d["name"] for d in RECORDS["entity"][1]["depends_on"]] == []


def test_subject_statement_restored_and_owns_variable():
    """statement is the abstract parent owning entity_id + variable."""
    assert "statement" in RECORDS
    dc = RECORDS["statement"][1]["document_class"]
    assert dc.get("abstract") is True
    assert dc["superclasses"] == [{"class_name": "base"}]
    assert _flat_field_types("statement").get("variable") == "ontology_term"
    assert "entity_id" in _flat_dep_names("statement")


def test_interaction_and_assertion_are_statement_children():
    for child in ("interaction", "assertion"):
        assert "statement" in _chain(child), f"{child} not under statement"


def test_spine_composes_onto_every_interaction():
    """Every interaction leaf inherits entity_id, variable, required time, method."""
    for name in RECORDS:
        if "interaction" not in _chain(name):
            continue
        ft, deps = _flat_field_types(name), _flat_dep_names(name)
        assert "entity_id" in deps, f"{name} missing entity_id"
        assert "time_reference_id" in deps, f"{name} missing time_reference"
        assert ft.get("variable") == "ontology_term", f"{name} missing variable"
        # `method` is the block {term, parameters} since 2026-10-21
        # (did_v2_method_plan.md); the technique is its bound `term`.
        assert ft.get("method") == "structure", f"{name} missing method"
        # #73 item 21: timing is a time covariate along a time dimension, not a
        # `sample_time` block (a time key in `keys` until 2026-10-22).
        assert "sample_time" not in ft, f"{name} still carries sample_time"
        # #73 item 60: the value's shape lives on value (with the value), so only
        # leaves -- a direction x a data type (T3) -- carry it; the abstract
        # directions do not. data_body plan AMENDMENT 6 (2026-10-22): that shape
        # is `dimensions` + `covariates`, and `keys` is gone.
        if "value" in _chain(name):
            assert ft.get("dimensions") == "structure", f"{name} missing dimensions"
            assert ft.get("covariates") == "structure", f"{name} missing covariates"
            assert "keys" not in ft, f"{name} still carries keys"


def test_path_t_removed_and_element_id_retired():
    """Path T target_structure and V_zeta's element_id are gone from the spine."""
    ft = _flat_field_types("interaction")
    assert "target_structure" not in ft
    assert "element_id" not in _flat_dep_names("interaction")


def test_instrument_id_is_optional_device_edge():
    deps = {d["name"]: d for d in RECORDS["interaction"][1]["depends_on"]}
    assert "instrument_id" in deps
    assert deps["instrument_id"]["mustBeNonEmpty"] is False
    assert deps["instrument_id"]["must_refer_to_document_class"] == "entity"


def test_derived_from_is_statement_typed_provenance():
    # #73 (2026-09-23) THE OBSERVATION / CALCULATION RULE: a statement whose
    # inputs are other statements in the dataset is a CALCULATION and records them
    # via input_id, typed to a statement leaf (NEVER an entity) --
    # the provenance inverse of directed_relation's entity->entity child/parent.
    # INVERTED, not updated: this asserted the edge on observation (the
    # "computed observation"), which the rule abolishes.
    deps = {d["name"]: d for d in RECORDS["calculation"][1]["depends_on"]}
    assert "input_id" in deps
    df = deps["input_id"]
    assert df["must_refer_to_document_class"] == "statement"
    assert df["must_refer_to_document_class"] != "entity"
    assert df["mustBeNonEmpty"] is False
    # inherited by the calculation leaves...
    assert "input_id" in _flat_dep_names("tuning_curve_calculation")
    # ...and on NO other direction: an observation comes from outside the
    # dataset, a manipulation is imposed, an assertion is declared. (The value
    # kind is a mixin since 2026-10-08, so the directions are the whole check.)
    assert "input_id" not in _flat_dep_names("observation")
    assert "input_id" not in _flat_dep_names("manipulation")
    assert "input_id" not in _flat_dep_names("assertion")


def test_direction_classes_renamed():
    # V_zeta's `observation`/`manipulation` became `subject_observation`/
    # `subject_manipulation`, and those became `observation`/`manipulation` again
    # on 2026-10-08 (statements about any entity): the names are back, the
    # `subject_` spellings are gone.
    for new in ("observation", "manipulation"):
        assert new in RECORDS
    for old in ("subject_observation", "subject_manipulation", "annotation", "group_assignment"):
        assert old not in RECORDS, f"{old} should be gone in V_eta"


def test_leaf_tier_named_by_data_type_no_scalar_prefix():
    """No `<kind>_observation` class exists: the value kind is a mixin (2026-10-08,
    signed, did_v2_entity_composition_plan.md sec. 1). Each kind a pre-#73 leaf
    named still exists as a value, under its own name (no scalar_ prefix, `time`
    not `duration`)."""
    for dim in ("mass", "temperature", "length", "time", "volume", "pressure",
                "frequency", "voltage", "current", "concentration", "count", "score",
                "intensity"):
        assert dim in RECORDS and "value" in _chain(dim), f"missing value {dim}"
        assert f"{dim}_observation" not in RECORDS, f"{dim}_observation is back"
        assert f"scalar_{dim}_observation" not in RECORDS
        # its cell is named for its kind ([a quantity cell is named for its
        # kind], Jess Haley, 2026-12-02)
        assert _flat_field_types(dim).get(dim) == dim
    assert "term_observation" not in RECORDS and "categorical_observation" not in RECORDS
    assert "scalar_observation" not in RECORDS and "scalar_manipulation" not in RECORDS


def test_subject_assertion_is_genus_with_typed_leaves():
    """Every direction takes exactly one value kind as a mixin (2026-10-08,
    PROPOSAL). The directions are concrete and declare it; the join leaves are
    gone; a named calculator already holds its kind in its own chain."""
    for direction in ("assertion", "observation", "manipulation", "calculation"):
        dc = RECORDS[direction][1]["document_class"]
        assert not dc.get("abstract"), f"{direction} must be instantiable"
        assert dc.get("value_kind") == {"root": "value", "count": 1}, direction
        assert "statement" in _chain(direction)
    for leaf in ("term_assertion", "date_assertion", "voltage_observation",
                 "voltage_calculation"):
        assert leaf not in RECORDS, f"{leaf} is back"
    # every v1 calculator keeps its named class (Jess, 2026-10-08)
    for calc in ("tuning_curve_calculation", "speed_tuning_calculation",
                 "contrast_sensitivity_calculation", "receptive_field_calculation"):
        assert calc in RECORDS, f"{calc} is a named calculator and must stay"
    assert "numeric_assertion" not in RECORDS
    # a named calculator carries its kind in its chain, so it takes no mixin
    assert "tuning_curve" in _chain("tuning_curve_calculation")


def test_relation_branch():
    # subject_relation was renamed to `relation` and generalized to entity<->entity.
    assert "subject_relation" not in RECORDS
    assert RECORDS["relation"][1]["document_class"].get("abstract") is True
    for cls, endpoints in (("directed_relation", {"child_id", "parent_id"}),
                           ("undirected_relation", {"relatum_id"})):   # entity_id until [undirected ends are relata]
        assert "relation" in _chain(cls)
        assert endpoints <= _flat_dep_names(cls), f"{cls} endpoints {endpoints}"
        assert _flat_field_types(cls).get("relation") == "ontology_term"


def test_entity_genus():
    """One concrete `entity` class with a bound `type` (2026-10-08, signed,
    did_v2_entity_composition_plan.md sec. 4)."""
    assert not RECORDS["entity"][1]["document_class"].get("abstract")
    for gone in ("subject", "person", "organization", "publication", "funding",
                 "dataset", "web_resource", "session", "epoch", "strain", "product",
                 "software", "study"):
        assert gone not in RECORDS, f"{gone} should have merged into entity"
    t = next(f for f in RECORDS["entity"][1]["fields"] if f["name"] == "type")
    names = [v["name"] for v in t["constraints"]["binding"]["values"]]
    # each type stored by its ontology label since 2026-10-22 (Jess Haley
    # [vocabulary nodes] L2): strain, dataset, session, epoch
    assert {"organism", "Organism Strain", "Data Set", "Session", "recording epoch",
            "protocol"} <= set(names)
    assert "web_resource" not in names and "web resource" not in names
    assert t["mustBeNonEmpty"] is True
    # directed_relation endpoints: entities, statements and standalone values (#73),
    # and, as a child, a method: a step of a method pipeline (Jess Haley
    # 2026-12-01 [multi-step methods are pipelines])
    dr = {d["name"]: d for d in RECORDS["directed_relation"][1]["depends_on"]}
    assert dr["child_id"]["must_refer_to_document_class"].split(",") == [
        "entity", "statement", "value", "method"], dr["child_id"]
    # ... and, as a parent only, the acquisition system a probe is wired to
    # (Jess Haley 2026-11-01 [probe wiring is a relation], `connected to`)
    assert dr["parent_id"]["must_refer_to_document_class"].split(",") == [
        "entity", "statement", "value", "acquisition_configuration"], dr["parent_id"]
    # acquisition_configuration (acquisition_system until [acquisition
    # configuration renamed]) is configuration, not an entity (sec. 8)
    assert "entity" not in _chain("acquisition_configuration")


def _local_id(cls):
    fs = {f["name"]: f for f in RECORDS[cls][1].get("fields", [])}
    return fs.get("local_identifier")


def test_local_identifier_required_on_subject_and_session_optional_elsewhere():
    """`local_identifier` lives on the one `entity` class, optional there; which
    types REQUIRE it is the type registry's job (2026-10-08, signed,
    did_v2_entity_composition_plan.md sec. 4): the physical kinds, session and
    epoch, as subject/session/epoch required it before the merge (session since
    the signed 2026-08-13 rename)."""
    f = _local_id("entity")
    assert f is not None and f["mustBeNonEmpty"] is False
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    req = {r["type"]: r["requires"] for r in reg["entity_type_bindings"]}
    # rows keyed by the stored type, the ontology label since 2026-10-22 (Jess
    # Haley [vocabulary nodes] L2): group, material, session, epoch / dataset,
    # person, funding, strain
    for t in ("organism", "Session", "recording epoch"):
        assert "local_identifier" in req[t], t
    # Jess Haley 2026-11-19 [local identifier required only where looked up]:
    # the other dataset-local kinds require `name`; `local_identifier` is optional
    for t in ("cell culture", "tissue", "cell", "Group", "device", "material entity"):
        assert req[t] == ["name"], t
    for t in ("Data Set", "Person", "publication", "Grant",
              "software", "Organism Strain"):
        assert req[t] == ["name"], t
    # Jess Haley 2026-10-27 [organization needs a name or an identifier]: an
    # organization needs `name` OR `global_identifier`, not `name` alone
    org = next(r for r in reg["entity_type_bindings"] if r["type"] == "organization")
    assert org["requires"] == [], org
    assert org["requires_one_of"] == [["name", "global_identifier"]], org
    # each configuration class with a name declares `name`; V2 `base.name` is
    # deleted (Jess Haley, [v1 name goes to the class's own name field] and
    # [base.name kept until retire classes leave], did_v2_go_forward_class_audit.md)
    for e in ("entity", "acquisition_configuration", "method"):
        names = [f["name"] for f in RECORDS[e][1]["fields"]]
        assert "name" in names, f"{e} should declare its own `name` (#73 item 54)"
        assert not {"full_name", "title", "label"} & set(names), names
    base_fields = [f["name"] for f in RECORDS["base"][1]["fields"]]
    assert base_fields, "base declares no fields -- the check would be vacuous"
    assert "name" not in base_fields, base_fields


def test_demo_family_collapsed_to_one_class():
    """REWRITTEN TWICE IN ONE DAY, and both moves are the point.

    (1) It began as `test_mock_class_dropped`, asserting `mock` should NOT exist
        because "nothing constructs it". That premise was FALSE -- NDI's
        demoNDIMock IS-A mock, and ndi.calc.example.simple sets
        numberOfSelfTests = 2 and writes those documents against a LIVE session.
        The test asserted the defect (CLAUDE.md: a test written from the same
        premise as the code cannot catch the code), so it was inverted.

    (2) Inverting it exposed that `demo_ndi_mock` carries NO FIELDS OF ITS OWN --
        its entire content is "I am a mock demo". That is a flag, not a kind of
        thing, which is the same test the time_reference collapse turned on
        (`mode` was cardinality, not a class axis). A mock voltage_observation
        would still be a voltage observation.

    So three classes collapse to one: `demo` with a `mock` boolean (named `is_mock`
    until 2026-09-24, when T13 dropped the `is_` prefix from booleans). `mock`
    and `demo_ndi_mock` cease to exist, and `demo` drops the framework's own name
    out of a class name in the framework's own schema (T13).

    OPEN, and the team's to settle: whether mock documents should be REFUSED at
    migration rather than carried flagged. If they are to be carried, the flag
    arguably belongs on `base` so ANY document is checkable -- not built that way
    for one bearer today.
    """
    assert "demo" in RECORDS
    for gone in ("mock", "demo_ndi", "demo_ndi_mock"):
        assert gone not in RECORDS, f"{gone} should have collapsed into `demo`"

    fields = {f["name"]: f for f in RECORDS["demo"][1]["fields"]}
    # `name` added 2026-11-19 by [demo keeps its name]: a demo document's v1 name
    # goes to the class's own field, not `base.name`.
    assert set(fields) == {"name", "value", "mock"}, set(fields)
    assert fields["name"]["type"] == "char"
    # Typed from the WRITER, not the template: the did_v1 template says char, but
    # ndi.calc.example.simple sets 5/10 and queries with exact_number.
    assert fields["value"]["type"] == "double"
    assert fields["mock"]["type"] == "boolean"
    assert fields["mock"]["default_value"] is False
    # The required file was dropped by V_eta -- silent file loss. It is back.
    assert [f["name"] for f in RECORDS["demo"][1].get("file", [])] == ["filename1.ext"]


def test_value_set_class_dropped():
    """value_set is dropped (Q1): orphaned + redundant with the binding registry,
    which carries the admissible-set definition inline. The registry META still
    uses value_set as a string key (see the binding-registry test below)."""
    assert "value_set" not in RECORDS


def test_timing_cadence_moved_off_time_reference():
    """time_reference.sampling removed. The cadence first moved to sample_time (D1);
    since #73 item 21 (the signed data_body sec.2) it is an ordinary time key."""
    tr_fields = {f["name"] for f in RECORDS["time_reference"][1]["fields"]}
    assert "sampling" not in tr_fields
    assert "sample_time" not in _flat_field_types("interaction")


# ---- increment 2: leaf-tier depth ----

def test_manipulation_tier_is_strict_j():
    """No delivery-method family, no escape hatch (D8); data-type-named leaves."""
    for gone in ("injection", "bath", "stimulus_bath", "pharmacological_manipulation",
                 "generic_manipulation", "generic_scalar", "generic_scalar_observation",
                 "generic_scalar_manipulation", "biological_transfer"):
        assert gone not in RECORDS, f"{gone} must be retired in strict J"
    # no join leaves: a manipulation document lists its value kind (2026-10-08)
    for leaf in ("dose_manipulation", "term_manipulation", "temperature_manipulation"):
        assert leaf not in RECORDS, f"{leaf} is back"
    assert RECORDS["manipulation"][1]["document_class"]["value_kind"]["root"] == "value"
    # composites are structure-typed value mixins
    for comp in ("dose", "formulation", "chemical"):
        assert comp in RECORDS
        assert _flat_field_types(comp).get(comp) == "structure"
    # a payload-free act is a manipulation with a bound term value
    assert _flat_field_types("term").get("term") == "ontology_term"


def test_storage_mode_on_statement():
    """INVERTED by #73 item 60 (2026-09-25): `storage_mode` is deleted. `reference` is
    `value_id` present, and "my value is in bodies" is the boolean `external` on
    value, beside the cell it describes (`data_body` until [data_body flag is
    external], Jess Haley, 2026-12-01)."""
    assert "storage_mode" not in _flat_field_types("statement")
    db = next(f for f in RECORDS["value"][1]["fields"] if f["name"] == "external")
    assert db["type"] == "boolean" and db["mustBeNonEmpty"] is False
    assert db["blank_value"] is False
    assert "value_id" in {e["name"] for e in RECORDS["statement"][1]["depends_on"]}


def test_conditions_on_statement():
    """statement carries a `conditions` list (D10 qualifiers, renamed from
    `parameters`). Since 2026-10-19 each entry is the ONE single-value entry shared
    with `method_parameters`: {variable, unit, source_unit, approximate} plus exactly
    one value form -- `term`, `numeric`, `count`, `text` or `logical` (`quantity`
    {value, source_value} and `matrix` until the numeric shape removed them).
    A condition holds ONE value, so every form but `numeric` is scalar."""
    ft = _flat_field_types("statement")
    assert ft.get("conditions") == "structure"
    assert ft.get("parameters") is None, "old `parameters` name must be gone"
    params = next(f for f in RECORDS["statement"][1]["fields"]
                  if f["name"] == "conditions")
    # a list (non-scalar), not a single struct
    assert params["mustBeScalar"] is False
    sub = {f["name"]: f for f in params["fields"]}
    # 9 -> 10 on 2026-10-22: the `logical` form (Jess Haley [logical entries]);
    # 10 -> 12 on 2026-11-17: the new numeric shape's `numeric` and `tolerance`
    # (did_v2_numeric_shape_plan.md [one shape for measured numbers], Jess Haley 2026-11-17, step 3; `quantity` and `matrix` stay until the readers drop the old
    # shape, section 9)
    # 12 -> 13 on 2026-11-19: `source_numeric`, type `number_or_text` ([source
    # numeric is number or text], Jess Haley 2026-11-19, DID-matlab ded029f4 #510)
    # 13 -> 11 on 2026-11-21: `quantity` and `matrix` removed, the old shape (plan
    # section 9 step 4, after DID-matlab #511 and NDI-matlab #1283 refused it)
    assert len(sub) == 11, f"read {len(sub)} entry field(s): {sorted(sub)}"
    assert sub["numeric"]["type"] == "matrix" and sub["numeric"]["mustBeScalar"] is False
    assert sub["source_numeric"]["type"] == "number_or_text"
    assert sub["source_numeric"]["mustBeScalar"] is True
    assert sub["source_numeric"]["mustBeNonEmpty"] is False
    assert [x["name"] for x in sub["tolerance"]["fields"]] == ["minus", "plus"]
    assert sub["logical"]["type"] == "boolean" and sub["logical"]["mustBeScalar"] is True
    assert sub["variable"]["type"] == "ontology_term"
    assert sub["term"]["type"] == "ontology_term"
    assert sub["count"]["type"] == "integer" and sub["text"]["type"] == "char"
    for form in ("term", "count", "text", "logical"):
        assert sub[form]["mustBeScalar"] is True, f"a condition holds ONE {form}"
    # the old shape is gone: `numeric` holds one number or one N-D array
    # (data_body AMENDMENT 4's `matrix`), `source_numeric` what the source wrote
    for gone in ("quantity", "matrix"):
        assert gone not in sub, gone
    assert sub["numeric"]["blank_value"] == []


def test_conditions_and_method_parameters_are_one_entry():
    """2026-10-19 (Jess): conditions and method parameters are the SAME entry, at
    every mount, and a key is that entry holding n positions (`term`, `numeric`).
    Since 2026-10-21 the method parameters are `method.parameters` (one `method`
    block, did_v2_method_plan.md), and `relation` carries them too."""
    shapes = {}
    for cls, fld in (("statement", "conditions"), ("data_body", "conditions"),
                     ("interaction", "method.parameters"),
                     ("method", "parameters"),
                     ("relation", "method.parameters"),
                     ("clock_alignment_configuration", "method.parameters")):
        fields = RECORDS[cls][1]["fields"]
        for part in fld.split("."):
            f = next(x for x in fields if x["name"] == part)
            fields = f.get("fields", [])
        shapes[(cls, fld)] = [(x["name"], x["type"]) for x in f["fields"]]
    assert len(shapes) == 6
    assert len({tuple(v) for v in shapes.values()}) == 1, shapes
    # A covariate is the same entry plus `along` and `cyclic`, holding one value
    # per position (data_body plan AMENDMENT 6): every condition sub-field is on
    # it under the same name, and its value forms are arrays.
    cov = next(x for x in RECORDS["data"][1]["fields"] if x["name"] == "covariates")
    ks = {x["name"]: x for x in cov["fields"]}
    assert "labels" not in ks and "values" not in ks
    assert {n for n, _ in shapes[("statement", "conditions")]} <= set(ks), sorted(ks)
    # `logical` is on the condition entry too since 2026-10-22 ([logical entries])
    # the new numeric shape (did_v2_numeric_shape_plan.md [one shape for measured numbers], Jess Haley 2026-11-17): a covariate's `source_numeric` is a number
    # array, declared here; a condition's holds a number or text ([numeric shape
    # details] (1)), declared as `number_or_text` since [source numeric is number
    # or text] (Jess Haley, 2026-11-19, DID-matlab ded029f4 #510); `source_origin` /
    # `source_spacing` go with `origin`
    assert set(ks) - {n for n, _ in shapes[("statement", "conditions")]} == {
        "along", "cyclic", "origin", "spacing", "key", "index",
        "source_origin", "source_spacing"}, sorted(ks)
    cond = dict(shapes[("statement", "conditions")])
    assert cond["source_numeric"] == "number_or_text"
    assert ks["source_numeric"]["type"] == "matrix"
    assert ks["term"]["mustBeScalar"] is False
    assert ks["count"]["mustBeScalar"] is False and ks["text"]["mustBeScalar"] is False
    # the old shape is gone (plan section 9 step 4): regular positions are flat numbers
    for gone in ("quantity", "matrix"):
        assert gone not in ks, gone
    for flat in ("origin", "spacing"):
        assert ks[flat]["type"] == "double" and "fields" not in ks[flat], flat


def test_session_bounded_reference():
    """INVERTED 2026-09-25 (#65 increment 3b, jess: schema first). This checked the
    class's shape; the class is now DELETED, and its bounded window lives on
    `relative_time_reference` (relative_to -> the session, start + duration).
    2026-12-02 ([old time classes retire as the new value lands]):
    relative_time_reference is retired too, and a time during the session is a
    `time_reference` framed by the session ([frame lives on the time])."""
    for gone in ("session_bounded_reference", "session_relative_reference",
                 "epoch_bounded_reference", "relative_time_reference",
                 "absolute_time_reference"):
        assert gone not in RECORDS, f"{gone} came back"
    tr = RECORDS["time_reference"][1]
    assert tr["document_class"].get("abstract") is False
    assert "frame_id" in [d["name"] for d in tr["depends_on"]]


def test_directed_relation_optional_time_reference():
    """An event-relation (e.g. encountered) can carry when — an optional
    time_reference dep so the relation is the timestamped record (D10)."""
    deps = {d["name"]: d for d in RECORDS["directed_relation"][1]["depends_on"]}
    assert "time_reference_id" in deps
    assert deps["time_reference_id"]["mustBeNonEmpty"] is False
    # child/parent stay required
    assert deps["child_id"]["mustBeNonEmpty"] is True


def test_assertion_is_timeless():
    """Timing model: requiredness is expressed by WHERE time_reference is declared.
    interaction REQUIRES it (event); assertion declares NONE at all
    (a timeless fact cannot even carry a clock anchor); the shared statement
    parent stays neutral. So it is never a uniform parent-optional flag."""
    # DENOMINATOR: count the assertions actually examined, so a chain lookup
    # that silently stopped matching cannot leave this passing on zero classes.
    seen = 0
    for name in RECORDS:
        chain = _chain(name)
        if "assertion" not in chain and name != "assertion":
            continue
        seen += 1
        deps = _flat_dep_names(name)
        assert "time_reference_id" not in deps, \
            f"{name} is an assertion — it must not declare time_reference"
    # one since 2026-10-08: the join leaves are gone, a kind is a mixin
    assert seen >= 1, f"only {seen} assertion class(es) examined"
    # the parent declares no time either; only the interaction branch requires it
    assert "time_reference_id" not in _flat_dep_names("statement")
    assert _flat_dep_names("interaction")  # (interaction side checked above)


def test_data_body_classes():
    assert RECORDS["data_body"][1]["document_class"].get("abstract") is True
    # INVERTED 2026-08-14 BY THE #45 HOIST. This asserted `statement` was NOT on
    # the abstract parent, and that the two children declared it with OPPOSITE
    # required-ness -- required on sampled_body, optional on opaque_body. That
    # asymmetry was the defect the hoist exists to remove: same edge, same
    # referent, two answers.
    #
    # It is now ONE edge on the parent, REQUIRED. Team decision 2026-08-14, on
    # the measurement that all THREE code paths minting a data_body already set
    # it (jSorterOutput, foldGenericFiles, and NDI's
    # stimulusPresentationToManipulation), so opaque_body's documented
    # "free-standing attachment" case had zero emitters.
    # RENAMED `owner` by #73 (item 24) and WIDENED to standalone data documents
    # (item 20): a shared image, waveform or term list needs a body too. Still ONE
    # edge on the parent, still REQUIRED.
    statement = next(d for d in RECORDS["data_body"][1]["depends_on"]
                     if d["name"] == "owner_id")
    # WIDENED 2026-11-01 ([migration record], Jess Haley,
    # did_v2_go_forward_class_audit.md: "the report as its body"): a `migration`
    # document's report is its body.
    assert statement["must_refer_to_document_class"] == "statement,value,migration"
    # REPEATS since 2026-10-21 (Jess Haley, did_v2_recording_observation_plan.md):
    # a raw recording file is ONE body shared by the observation of every
    # electrode recorded in it, so the edge repeats (T15) -- and the requirement
    # moved from `mustBeNonEmpty` (which cannot describe a repeated edge; see
    # test_numbered_edge_families_declare_cardinality) to `min_count: 1`. Still
    # REQUIRED: a body must belong to at least one owner.
    assert statement.get("multiple") is True
    assert statement.get("min_count") == 1, (
        "the hoisted `owner` edge must be REQUIRED (min_count 1) -- optional "
        "would drop a guarantee sampled_body already enforced under the armed "
        "#37 gate")
    assert statement.get("ordered") is False
    for body in ("sampled_body", "opaque_body"):
        assert "data_body" in _chain(body)
        assert RECORDS[body][0] == "data_body"   # its family folder
        # and NEITHER child re-declares it: a child cannot tighten a parent
        # field (#69) and redeclaring is SILENT, so a re-declaration here would
        # be invisible drift rather than an error.
        own = {d["name"] for d in RECORDS[body][1].get("depends_on", [])}
        assert "owner_id" not in own, (
            f"{body} re-declares `owner`; it is inherited from data_body now")
    sft = _flat_field_types("sampled_body")
    # `datum` IS GONE (signed sec.5): its `dtype` became
    # `statement.datum_type`, and `unit` / `shape` / `kind` were dropped
    # -- unit was empty at 4 of 4 writers, shape was read two ways by its own
    # writers, and kind was the axis COUNT restated.
    assert sft.get("datum") is None, (
        "sampled_body declares `datum` again; it collapsed to datum_type on the "
        "statement")
    # `sample_time` IS GONE FROM THE BODY (signed sec.2, step 5: "time becomes an
    # ordinary axis" and "both sample_time blocks retire"). INVERTED rather than
    # updated: this asserted the field's PRESENCE, so it was written from the same
    # premise as the code it was guarding and would have passed straight through
    # the retirement. Its five sub-fields map onto `axes` with nothing left over
    # (regular/t0/dt/n/offsets -> regular/origin/spacing/n/values).
    assert sft.get("sample_time") is None, (
        "sampled_body declares `sample_time` again; it retired into `axes`, "
        "which is the single home for a body's index dimensions")
    assert sft.get("dimensions") is not None and sft.get("covariates") is not None, (
        "sampled_body must declare `dimensions` + `covariates` (`axes`, then "
        "`keys`, before) -- it is where the retired sample_time's content went")
    assert "keys" not in sft, "sampled_body carries `keys` again (AMENDMENT 6)"
    # `summary` IS GONE (#68, signed sec.9 "summary is DROPPED, not deferred in
    # place"). It was minted empty on every body -- `{value: {}, time: {}}` --
    # with no writer filling it and no reader consulting it.
    assert sft.get("summary") is None, (
        "sampled_body declares `summary` again; it was dropped as a vacuous "
        "composite, not deferred")
    # 2.D Option 1: sampled_body stays LEAN (a no-daq derived body needs only
    # datum + sample_time + bytes). The acquisition header lives on
    # acquisition_epoch. The ONE opt-in addition is `axes` for multi-dim derived
    # data with no epoch -- optional (array-of-records), so it never burdens the
    # common scalar/time-series case.
    # LIGHTSHEET L3 (2026-09-25): `keys` moved UP to data_body -- the two bodies
    # split by who lays out the bytes, and an opaque body may describe its array
    # too. sampled_body still HAS it, through the chain.
    # #73 item 65 (2026-09-29): and on up to `data`, shared with value.
    # AMENDMENT 6 (2026-10-22): `keys` became `dimensions` + `covariates` on `data`,
    # and sampled_body REQUIRES the inherited dimensions.
    assert "dimensions" not in {f["name"] for f in RECORDS["sampled_body"][1]["fields"]}
    assert RECORDS["sampled_body"][1]["require_inherited"] == ["dimensions"]
    sampled_axes = next(f for f in RECORDS["data"][1]["fields"]
                        if f["name"] == "dimensions")
    assert sampled_axes["mustBeNonEmpty"] is False
    assert sampled_axes["mustBeScalar"] is False
    # opaque_body carries a small descriptor (generic_file is INTENDED to fold onto
    # it, 2.D slice A -- see test_the_two_stranding_classes_have_a_tombstone for why
    # that fold is not built and what opaque_body still lacks).
    # THROUGH THE CHAIN: the #45 hoist (2026-08-14) moved these to `data_body`.
    # opaque_body still HAS them, one level up, which is what this assertion is
    # about -- it cares that an opaque body can describe its payload, not where
    # the declaration sits.
    of = set(_flat_field_types("opaque_body"))
    assert {"format", "filename", "notes"} <= of   # `description` until [one free-text field: notes]


def test_the_two_stranding_classes_have_a_tombstone():
    """`generic_file` and `valid_interval` are REAL did_v1 classes that had NO V_eta
    schema AND no migrator -- the only two in that state. With neither, a document
    of these classes is not migrated, not passed through and not quarantined; it is
    lost.

    THIS TEST REPLACES `test_generic_file_folded_to_opaque_body`, which asserted
    `"generic_file" not in RECORDS`. That assertion was TRUE and it was pinning the
    stranding: the fold it named was never built (0 of 82 migrators_j entries match
    generic|valid), so "dissolves into opaque_body" described an intention, and the
    test made the intention indistinguishable from the outcome. Inverted rather than
    deleted, for the same reason the three `epochid` tests were inverted.

    What is asserted now is the tombstone, NOT a model: both classes are v1 SOURCE
    names marked `retire`, restated from the NDI writer, holding v1 documents alive
    until the team signs a model. The fold to opaque_body is still the intended
    destination for generic_file -- it cannot happen yet because opaque_body has no
    content_hash to hold the MD5 `checksum`, which is checked here so that the day
    it gains one, this test says so."""
    disp = {e["class_name"]: e.get("disposition") for e in INDEX["schemas"]}
    # valid_interval LEFT THE TREE 2026-11-01 ([one folder, final classes
    # only]): DID-matlab V2 161f3d40 carries every v1 valid_interval whole as
    # v1 (did2.convert.noMigratorCarryRows, carry-164, [classes without a
    # migrator carry as v1]), stamped did_v1 and never validated against V2, so
    # it is no longer stranded and needs no tombstone. What must hold for it
    # now: it is not in the tree and its name is retired.
    import veta_record
    assert "valid_interval" not in RECORDS
    assert "valid_interval" in veta_record.RETIRED_CLASSES
    # generic_file LEFT THE TREE 2026-11-02 ([ensemble and generic_file
    # checked as v1], Jess Haley, 2026-11-01): since DID-matlab #351 pass 1
    # hands a v1 generic_file on unchanged, checked against NDI's own v1
    # template (+setup/+conv/+babu/import.m writes all five fields, the file
    # and the document_id edge) and stamped did_v1, never validated against
    # V2; did2.convert.foldGenericFiles converts it from that v1 document. Its
    # renamed-spelling tombstone is not needed: not in the tree, name retired.
    assert "generic_file" not in RECORDS
    assert "generic_file" in veta_record.RETIRED_CLASSES
    assert "generic_file" not in disp

    # THE FIELD THAT BLOCKED THE FOLD, NOW INVERTED. This assertion read
    #
    #     assert "content_hash" not in ...opaque_body fields...
    #         "opaque_body gained content_hash -- the fold is no longer blocked
    #          on it; re-open the disposition"
    #
    # and it did exactly the job it was written for: the team re-opened the
    # disposition on 2026-08-11 and chose option (a), so opaque_body gained
    # content_hash and the fold was built. INVERTED, NOT DELETED -- a test
    # written from the same premise as the code cannot catch the code, and this
    # one was written from the premise that the fold is blocked. Deleting it
    # would leave nothing asserting the checksum has somewhere to land; the
    # three `epochid` tests were inverted for the same reason.
    # (The v1 `checksum` is NDI's generic_file template field, read by
    # foldGenericFiles from the v1 document; the tombstone that restated it is
    # deleted, so what is asserted is where it lands.)
    # READ THROUGH THE CHAIN, NOT OFF THE CLASS. The #45 hoist landed
    # 2026-08-14 and moved these onto `data_body`; an opaque_body still HAS
    # content_hash, one level up. The intent this test was written for is
    # unchanged -- the MD5 must have somewhere to land -- so the assertion
    # follows the field rather than the declaration site.
    ob_fields = set(_flat_field_types("opaque_body"))
    assert "content_hash" in ob_fields, (
        "opaque_body LOST content_hash -- the generic_file -> opaque_body fold "
        "(did2.convert.foldGenericFiles) drops the MD5 ndi.fun.file.MD5 "
        "computes, which is the one field whose whole purpose is not to be lost")
    ch = next(f for f in RECORDS["data_body"][1]["fields"]
              if f["name"] == "content_hash")
    assert ch["mustBeNonEmpty"] is False, (
        "content_hash is optional on the SIGNED data_body model; requiring it "
        "would quarantine every opaque_body minted from a source that computes "
        "no hash (jSorterOutput's external sorter directories, for one)")
    # THE HOIST IS DONE, and this half of the test is INVERTED rather than
    # deleted. It used to assert the four fields were on the CHILD and that
    # `data_body` was empty -- the state before step 2. They are on the parent
    # now, and opaque_body declares nothing of its own, which is the signed
    # sec.6 shape in as many words: "nothing of its own -- its content is
    # 'these bytes are not an array', which the class name states."
    assert not RECORDS["opaque_body"][1]["fields"], (
        "opaque_body declares fields of its own again -- after the hoist its "
        "content is exactly 'these bytes are not an array'")
    db_fields = {f["name"] for f in RECORDS["data_body"][1]["fields"]}
    # #73 (items 25/31) added the file identity facts an UNHELD body needs
    # (hash_algorithm, size_bytes, file_created/_modified) and `redundant`.
    # Lightsheet L1/L3 (2026-09-25) moved `keys` + `complete` up from sampled_body
    # and added `conditions` (a one-value fact true of one body's values).
    assert {"format", "compression", "filename", "content_hash",
            "notes", "hash_algorithm", "size_bytes", "file_created",
            "file_modified", "redundant",
            "conditions"} == db_fields, db_fields
    # #73 item 65: `keys` + `complete` moved on up to `data` (shared with value).
    # AMENDMENT 6 (2026-10-22): `keys` became `dimensions` + `covariates`, and
    # `complete` is deleted (sparse data is one row dimension).
    data_fields = {f["name"] for f in RECORDS["data"][1]["fields"]}
    assert {"dimensions", "covariates"} <= data_fields
    assert not {"keys", "complete"} & data_fields, data_fields
    # AND THE CONDITION THIS TEST ATTACHED TO `compression` IS NOW DUE, not
    # moot: it said that if `compression` ever appeared, content_hash must state
    # WHICH byte stream it covers (plan open question 3). It appeared, so the
    # answer is asserted rather than trusted.
    assert "AS STORED" in ch["documentation"] and "compression" in ch["documentation"], (
        "`compression` exists, so content_hash's documentation must say whether "
        "it hashes the compressed or the decompressed bytes "
        "(did_v2_data_body_model_plan.md, open question 3)")


def test_timeseries_encoding_subtypes_dissolved():
    """2.D encoding-in-name slice: timeseries_data_{binary,csv,edf} were EMPTY
    subtypes whose only content was the FORMAT in the class name. The format is
    already carried by the dataseries_data ancestor's storage.format, so they
    dissolve; the timeseries_data parent (the series carrier) is retained."""
    for enc in ("timeseries_data_binary", "timeseries_data_csv", "timeseries_data_edf"):
        assert enc not in RECORDS


def test_dataseries_carrier_family_dissolved():
    """2.D slice C: the draft dataseries carrier family dissolves under Option 1 --
    header (axes/channels/storage) -> acquisition_epoch, payload -> sampled_body.
    content_hash is preserved onto sampled_body. zarr SURVIVES as the storage-recipe
    descriptor (load-bearing for directory's zarr_implicit manifest)."""
    for c in ("dataseries_data", "timeseries_data", "imageseries_data"):
        assert c not in RECORDS
    # `zarr` IS DELETED (signed sec.10 "zarr is DELETED, not migrated"). This
    # line read `assert "zarr" in RECORDS  # kept: storage descriptor`, which
    # was the pre-decision state: a V_gamma invention with no did_v1 source,
    # nothing subclassing it, nothing depending on it and no migrator touching
    # it. Its `codecs[]` models per-chunk ARRAY codecs, while the compression
    # V_eta actually meets is archives and tiff+lzw -- which `data_body.
    # compression` now carries.
    assert "zarr" not in RECORDS
    # THROUGH THE CHAIN, same reason: `content_hash` hoisted to `data_body` with
    # the rest of the byte descriptors. The carrier family still dissolved into
    # a body that can carry a hash, which is what this asserts.
    assert "content_hash" in set(_flat_field_types("sampled_body"))


def test_zarr_pyramid_orphans_dissolved():
    """2.D slice D: ephys_zarr / image_zarr / dataseries_pyramid are forward-looking
    subtypes with NO source (0 NDI refs, 0 migrators, no v1 doc def) -> 0 corpus
    presence -> dissolve schema-only. zarr STAYS (storage descriptor); pyraview
    STAYS (real NDI presence -> observation-tier fold with #9)."""
    for c in ("ephys_zarr", "image_zarr", "dataseries_pyramid"):
        assert c not in RECORDS
    # zarr DELETED (signed sec.10); pyraview STAYS -- it has real NDI presence
    # and folds at the observation tier with #9. The two were paired here on the
    # old reading that zarr was a kept storage descriptor.
    # pyraview was then deleted with the retire classes nothing passes through
    # (2026-10-30, [one folder, final classes only]).
    assert "zarr" not in RECORDS and "pyraview" not in RECORDS


def test_data_type_value_is_body_backable():
    """§A.7/§A.9: a value's location is storage_mode (inline | body), not a class, so
    a data-type leaf (voltage_observation, ...) can be body-backed (value in a
    sampled_body). The composites' `value` must therefore NOT be unconditionally
    required -- otherwise a body-backed quantity observation quarantines on the empty
    inline value. Inline-requiredness is an ingest validator, not the meta-schema."""
    for comp in ("voltage", "frequency", "mass", "current", "temperature"):
        fields = {f["name"]: f for f in RECORDS[comp][1]["fields"]}
        assert fields[comp]["mustBeNonEmpty"] is False, comp   # the kind's cell


def test_phase1_source_cleanup_and_dep_typing():
    """Phase 1: dissolved source classes deleted (they have J dissolvers + no
    surviving referencer); and the surviving-infra deps get their now-settled
    targets (epochid -> acquisition_epoch on the ingested caches; directory
    nesting). openminds*/measurement are intentionally NOT deleted yet."""
    for gone in ("dataset_remote", "dataset_session_info", "session_in_a_dataset",
                 "metadata_editor"):
        assert gone not in RECORDS
    # held then; measurement was deleted 2026-10-30 with the retire classes
    # nothing passes through ([one folder, final classes only]). INVERTED
    # 2026-11-03 for openminds: [handed-on are v1 as written] (Jess Haley,
    # did_v2_go_forward_class_audit.md) -- since DID-matlab #374 (da487311) pass 1
    # hands an openminds document on exactly as v1 wrote it, stamped did_v1 and
    # never validated against V2, so its retire class file is deleted and its
    # name retired.
    import veta_record
    assert "openminds" not in RECORDS and "measurement" not in RECORDS
    assert "openminds" in veta_record.RETIRED_CLASSES
    def _dep(cls, name):
        return next(d for d in RECORDS[cls][1]["depends_on"] if d["name"] == name)
    # `daqreader_epochdata_ingested` USED to be asserted here as carrying an
    # `epochid` DEPENDENCY typed to acquisition_epoch. It has none, and never did:
    # all three NDI ingest templates declare exactly ONE dependency, daqreader_id,
    # and `epochid` is a SUPERCLASS contributing a block that holds the epoch-id
    # STRING. This test was asserting the invented shape. See the correction in
    # did_v2_6_7_walkthrough_STATE.md.
    # CHANGED 2026-11-19 ([retired classes leave V2] step 3): the
    # `daqreader_epochdata_ingested` tombstone is deleted (handed on as v1 since
    # DID-matlab #374; the epoch_id lift keeps its source as v1 since #491), so
    # the same fact is pinned on NDI's template, which the v1 document is
    # checked against: one edge, daqreader_id, and `epochid` a superclass.
    assert "daqreader_epochdata_ingested" not in RECORDS
    assert "daqreader_epochdata_ingested" in veta_record.RETIRED_CLASSES
    gt_dei = _ndi_ground_truth()["classes"]["daqreader_epochdata_ingested"]
    assert gt_dei["depends_on"] == ["daqreader_id"], \
        "did_v1 has no epochid dependency -- epochid is a superclass block"
    assert "epochid" in gt_dei["superclasses"]
    # #60, INVERTED: this asserted that `epochfiles_ingested` carried an `epochid`
    # edge typed to acquisition_epoch. Both halves were wrong. NDI writes
    # `filenavigator_id` and V_eta had DROPPED it, declaring the invented `epochid`
    # REQUIRED instead -- empty on all 6,921 corpus documents. The class is now
    # `ingestion_manifest` (the old name encoded a MODE, the T13 error `_ndr` and
    # `_mfdaq` were de-encoded for) and carries the real edge plus an epoch edge.
    # AND INVERTED AGAIN, 2026-08-09, for the same reason one layer along: this
    # asserted the source class was GONE, which is what the build did -- it
    # deleted `epochfiles_ingested` the moment `ingestion_manifest` was minted.
    # Nothing migrates those documents yet (#60's migrator half), so every one
    # reached validation under a class with no schema: corpus B run #2, 2,484
    # quarantines, on a 0-quarantine gate. A test written from the same premise
    # as the code cannot catch the code. The tombstone stays until a migrator
    # provably consumes it, which is what _DELETE_PHASE8 exists to enforce and
    # what deleting the file directly bypassed.
    # INVERTED A THIRD TIME, 2026-11-03, on a changed premise rather than a
    # wrong one: [handed-on are v1 as written] (Jess Haley,
    # did_v2_go_forward_class_audit.md). Since DID-matlab #374 (da487311) pass 1
    # hands an `epochfiles_ingested` document on exactly as v1 wrote it, stamped
    # did_v1 and never validated against V2, to resolveEpochProbemap, so no
    # document reaches validation under the tombstone and it cannot quarantine
    # one; a DID-matlab probe run with the five retire files left out
    # (41568516626) changed nothing in JH and 20211116. The tombstone is deleted
    # and its name retired. The edge NDI writes is NDI's template's, which the
    # v1 document is checked against.
    assert "epochfiles_ingested" not in RECORDS
    assert "epochfiles_ingested" in veta_record.RETIRED_CLASSES
    gt_efi = _ndi_ground_truth()["classes"]["epochfiles_ingested"]
    assert "filenavigator_id" in gt_efi["depends_on"], \
        "NDI's template carries the edge the handed-on v1 document keeps"
    assert "ingestion_manifest" in RECORDS
    # #73 review item 40 (2026-09-25): the restored navigator edge carries the
    # V_eta name, pointing at `epoch_file_pattern` (the navigator's signed
    # successor, id preserved). The v1 tombstone keeps `filenavigator_id`.
    _efp = _dep("ingestion_manifest", "epoch_file_pattern_id")
    assert _efp["mustBeNonEmpty"] is True
    assert _efp["must_refer_to_document_class"] == "epoch_file_pattern"
    assert not any(d["name"] == "filenavigator_id"
                   for d in RECORDS["ingestion_manifest"][1]["depends_on"])
    assert _dep("ingestion_manifest", "epoch_id")["must_refer_to_document_class"] == "entity"
    assert not any(d["name"] == "epochid"
                   for d in RECORDS["ingestion_manifest"][1]["depends_on"])
    # #73 review item 39 (2026-09-25): no serialized epochprobemap on the V_eta
    # class -- its rows decompose (recording -> observations, stimulator ->
    # term_manipulation) or are refused (imaging, until #24). The v1 TOMBSTONE
    # keeps the field: that is the writer's shape.
    im_fields = [f["name"] for f in RECORDS["ingestion_manifest"][1]["fields"]]
    assert "epochprobemap" not in im_fields, im_fields
    # [manifest file list is file_paths] (Jess Haley, 2026-12-01, #414): the
    # file list is `file_paths`; `files` is gone (it also collided with the
    # envelope key `files` on the flat schema)
    assert "file_paths" in im_fields, im_fields
    assert "files" not in im_fields, im_fields
    # the serialized probe map stays on the v1 document (NDI's template), which
    # is what resolveEpochProbemap decomposes
    assert "epochprobemap" in gt_efi["fields"], gt_efi["fields"]
    # `directory` USED to be asserted here as carrying a self-referential
    # `parent_directory_id` typed to itself. The team DELETED the class on
    # 2026-08-11 (build_v_eta.py `_DELETE_NO_V1_PROVENANCE`, where the
    # measurement behind the call is recorded): provenance V_gamma, never a
    # did_v1 class, nothing subclassed it, nothing depended on it, nothing
    # minted or consumed it, and its three distinctive field names appeared in
    # no code anywhere.
    #
    # INVERTED rather than deleted. Asserting the class is GONE keeps this line
    # doing work: a `directory.json` reappearing -- from a stray copytree, a
    # revert, or a V_gamma import -- would otherwise pass unnoticed, and the
    # edge it declares points at itself, so nothing else would catch it either.
    assert "directory" not in RECORDS, (
        "`directory` is back in the built set; it was deleted by team decision "
        "2026-08-11 and nothing should be reintroducing it")


def test_daqreader_ndr_de_encoded():
    """Chunk c: daqreader_ndr encoded a reader subtype in the CLASS NAME. It
    dissolves; its distinguishing fields de-encode onto the generic daqreader as
    OPTIONAL (the subtype is discriminated by ndi_daqreader_class), and the
    subtype-prefixed field name (ndr_reader_string) is dropped -> reader_string.

    CHANGED 2026-11-19 ([retired classes leave V2] step 3): `daqreader` was an
    intermediate name (migrators_j/daqreader_ndr.m hands the de-encoded body to
    migrators_j/daqreader.m, which folds it to `acquisition_reader` + a
    software entity, or carries it, carry-100/130), and its retire tombstone is
    deleted. The de-encoded field lives on `acquisition_reader`, so that is
    what is read now."""
    import veta_record
    assert "daqreader_ndr" not in RECORDS
    assert "daqreader" not in RECORDS
    assert "daqreader" in veta_record.RETIRED_CLASSES
    dr = {f["name"]: f for f in RECORDS["acquisition_reader"][1]["fields"]}
    assert dr.get("reader_string", {}).get("mustBeNonEmpty") is False
    # INVERTED 2026-08-10, not updated. This asserted that `file_extension` is
    # CARRIED onto daqreader -- the behaviour the signed daq-configuration
    # decision deletes ("the invented `file_extension` and `metadata_names` are
    # DELETED"). The test was written from the same premise as the code, so it
    # could only ever confirm it; the fix is to assert the opposite, the same way
    # the three `epochid` tests had to be inverted rather than edited.
    #
    # "Invented" is measured: across 1,002 .m files and every template/schema on
    # NDI origin/main, `file_extension` and `metadata_names` each have ZERO hits.
    # No real document carries either, so dropping the declaration cannot trip
    # `undeclaredField` -- and declaring a field no document has is the
    # wrong-assumed-shape defect that produced ~2,078 quarantines.
    assert "file_extension" not in dr, (
        "file_extension is deleted by the signed decision; it has 0 hits in NDI")
    assert "ndr_reader_string" not in dr and "ndi_daqreader_ndr_class" not in dr


def test_mfdaq_ingested_de_encoded():
    """Chunk c: daqreader_mfdaq_epochdata_ingested encoded the reader subtype
    (`mfdaq`) in its CLASS NAME. It dissolves onto the generic
    daqreader_epochdata_ingested -- its only distinguishing content, `parameters`,
    becomes an OPTIONAL field (empty for readers that do not slice by segment).

    INVERTED 2026-11-19 on a changed premise ([retired classes leave V2] step
    1 then step 3): since DID-matlab #480 (181eb168) the mfdaq archive is handed
    on exactly as v1 wrote it, not renamed onto the retired generic class, and
    that tombstone is deleted. `parameters` stays on the v1 document (NDI's
    template), where ndi.migrate.internal.ingestedArchiveBodies reads the
    segment lengths."""
    import veta_record
    assert "daqreader_mfdaq_epochdata_ingested" not in RECORDS
    assert "daqreader_epochdata_ingested" not in RECORDS
    assert "daqreader_epochdata_ingested" in veta_record.RETIRED_CLASSES
    gt = _ndi_ground_truth()["classes"]["daqreader_mfdaq_epochdata_ingested"]
    assert gt["fields"] == ["parameters"]
    assert "daqreader_epochdata_ingested" in gt["superclasses"]


def test_ingested_caches_epochid_dep_only():
    """The epochdata_ingested caches stay device-layer ⑦ infra (NOT folded to
    sampled_body -- they carry no subject). That half of chunk (b) stands.

    THE OTHER HALF DID NOT. This test used to assert `epochid not in supers`,
    on the premise that "the epoch link is the inherited required epochid DEP".
    There is no such dependency in did_v1 -- `epochid` is a SUPERCLASS whose
    block holds the epoch-id STRING (`t00001`), set explicitly by both concrete
    writers. Dropping the mixin left the epoch identity with nowhere to land,
    and the same false premise shipped as an rmfield() in the mfdaq migrator
    that deleted it outright. The assertion is inverted here so the superclass
    is required, not forbidden.

    CHANGED 2026-11-19 ([retired classes leave V2] step 3): both cache
    tombstones and `epochid` are deleted (handed on as v1, DID-matlab
    HAND_ON_CLASSES), so the superclass chain is pinned on NDI's templates,
    which the v1 documents are checked against: the image cache inherits the
    generic cache, which carries `epochid`."""
    import veta_record
    for gone in ("daqreader_image_epochdata_ingested",
                 "daqreader_epochdata_ingested", "epochid"):
        assert gone not in RECORDS, gone
        assert gone in veta_record.RETIRED_CLASSES, gone
    gt = _ndi_ground_truth()["classes"]
    supers = set(gt["daqreader_image_epochdata_ingested"]["superclasses"])
    assert "daqreader_epochdata_ingested" in supers
    assert "epochid" in gt["daqreader_epochdata_ingested"]["superclasses"], \
        "epochid is a did_v1 superclass of the ingest caches, not a dependency"
    assert "epochid" not in gt["daqreader_epochdata_ingested"]["depends_on"]
    # the caches are NOT collapsed into the data_body genus
    assert "sampled_body" not in supers


def test_binding_is_formalized_in_meta_schema():
    """D9: the `binding` block is a validated property of `constraints`, not an
    advisory free-form key."""
    binding = META["$defs"]["field_definition"]["properties"]["constraints"] \
        .get("properties", {}).get("binding")
    assert binding is not None and binding["type"] == "object"
    # inline admissible-set spec: keyed_by / values / ontology+root_node (Q: the
    # separately-named value_set is dropped; source->ontology, root->root_node).
    assert "keyed_by" in binding["properties"] and "values" in binding["properties"]
    assert "ontology" in binding["properties"] and "root_node" in binding["properties"]
    assert "value_set" not in binding["properties"]
    # #73 audit 2 D5 (c): `root` (an inline set's name) and `source` (where the members
    # come from) ARE declared now -- they were in use on every inline set while the
    # meta-schema said nothing -- and the binding object is closed.
    assert "root" in binding["properties"] and "source" in binding["properties"]
    assert binding.get("additionalProperties") is False
    # controlled-vocabulary (openMINDS) binding: a directly-named term set
    assert {"vocabulary", "term_set", "vocabulary_version"} <= set(binding["properties"])
    # #32 increment 2: the lexical-shape key. Declared with a CLOSED enum -- one
    # member -- because a `node_form` the validator does not recognise is
    # tolerated at runtime (an old validator must not invent a verdict about a
    # newer rule), so an unknown value would otherwise be accepted in silence at
    # BOTH ends and enforce nothing anywhere.
    assert binding["properties"]["node_form"] == {"type": "string",
                                                  "enum": ["curie"]}


def test_dataset_controlled_term_assertions_take_ontology_terms():
    """A dataset's accessibility / ethics assessment / experimental approach are
    term ASSERTIONS about the dataset entity since 2026-10-08 (signed,
    did_v2_entity_composition_plan.md sec. 4). Since 2026-10-19 (Jess) they take
    ontology terms (CURIE nodes) like every other assertion, not openMINDS instance
    IRIs: openMINDS is an export target, reached through the crosswalk, and its
    term sets change between versions (v6 drops ProductAccessibility and
    EthicsAssessment)."""
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    rows = {r["variable"]["name"]: r for r in reg["subject_statement_bindings"]
            if r.get("entity_type") == "Data Set"}  # the label (L2, 2026-10-22)
    expected = {
        # the registry entry's `spelling` since 2026-10-19 (signed,
        # did_v2_prefix_spelling_plan.md); lowercase 2026-10-08 to 2026-10-19.
        # Since 2026-10-21 (Jess Haley, binding variables) each row is named by
        # its registered term's label and carries its node: `accessibility` became
        # NCIT's label, and ethics assessment / experimental approach took minted
        # EMPTY terms (they had no node until then).
        "Open or Controlled Data Access Indicator": "NCIT:C175887",
        # ethics jurisdiction replaces ethics assessment, and each of the three
        # carries a CLOSED list of registered value terms (Jess Haley, 2026-10-21)
        "ethics jurisdiction": "EMPTY:0000359",
        "experimental approach": "EMPTY:0000356",
        # technique and data type, each a closed list of openMINDS terms by
        # openMINDS's own ids (Jess Haley, 2026-10-26, did_v2_go_forward_class_audit.md
        # [dataset form terms], [census terms] T2)
        "Technique": "NCIT:C16847",
        "Scientific Data Type": "NCIT:C175886",
    }
    assert set(expected) <= set(rows), sorted(rows)
    assert "ethics assessment" not in rows
    for name, node in expected.items():
        r = rows[name]
        assert r["class"] == "assertion" and r["value_kind"] == "term", r
        assert r["node_form"] == "curie" and r["variable"]["node"] == node, r
        assert "vocabulary" not in r and "term_set" not in r, r
        assert isinstance(r["values"], list) and r["values"], r
    # the field bindings that remain are the entity's own: its type
    assert [(r["class"], r["field"]) for r in reg["entity_field_bindings"]] == [
        ("entity", "type")]


# openMINDS `latest` as pinned by openMINDS_MATLAB v0.12.0 (NDI-matlab's pin;
# G108(1), Jess Haley 2026-11-06). Each type's property names, read from
# openMetadataInitiative/openMINDS `schemas/latest/core/...<type>.schema.omi.json`
# at commit 19412fad8f493ef33f240df4d4109ddb73966f5e; for these five types they
# equal openMINDS_MATLAB v0.12.0's (dfd95a168ed8335cca054b241e7a5f7bea4a0de2)
# generated `latest` classes. Moving the pin is a deliberate change: update these
# lists, the crosswalk's `openminds` block, and the crosswalk rows together
# (Jess Haley, 2026-11-06, did_v2_go_forward_class_audit.md [openMINDS crosswalk on latest]).
OPENMINDS_PIN = {"version": "latest",
                 "schema_commit": "19412fad8f493ef33f240df4d4109ddb73966f5e",
                 "openminds_matlab": "v0.12.0"}
OPENMINDS_LATEST_PROPS = {
    "DatasetVersion": {
        "accessibility", "contribution", "contributorAffiliation", "copyright",
        "dataType", "description", "digitalIdentifier", "documentation",
        "ethicsJurisdiction", "experimentalApproach", "fullName", "funding",
        "homepage", "howToCite", "inputData", "isPrecededBy", "isVariantOf",
        "isVersionOf", "keyword", "preparationType", "protocol", "publicationStatus",
        "relatedPublication", "releaseDate", "repository", "shortName",
        "studiedSpecimen", "studyTarget", "supportChannel", "technique",
        "usageCondition", "versionIdentifier", "versionSpecification",
    },
    "Person": {
        "alternateName", "associatedAccount", "contactInformation", "digitalIdentifier",
        "familyName", "givenName", "preferredName",
    },
    "Organization": {
        "acronym", "alternateName", "countryOfFormation", "digitalIdentifier",
        "hasParent", "homepage", "jurisdiction", "location", "membership", "name",
        "type",
    },
    "Funding": {"acknowledgement", "awardNumber", "awardTitle", "funder"},
    "SoftwareVersion": {
        "accessibility", "contribution", "contributorAffiliation", "copyright",
        "dependency", "description", "digitalIdentifier", "documentation", "fullName",
        "funding", "homepage", "howToCite", "implements", "inputFormat",
        "isPrecededBy", "isVariantOf", "isVersionOf", "keyword", "language",
        "operatingDevice", "operatingSystem", "outputFormat", "programmingLanguage",
        "publicationStatus", "relatedPublication", "releaseDate", "repository",
        "scope", "shortName", "supportChannel", "usageCondition",
        "versionIdentifier", "versionSpecification",
    },
}


def _openminds_crosswalk():
    return _load(os.path.join(REPO_ROOT, "schemas", "registry", "did_v2_openminds_crosswalk.json"))


def _deferred_ok(where, e):
    """A deferred entry is allowed only with a non-empty note saying what it needs."""
    assert isinstance(e.get("notes"), str) and e["notes"].strip(), \
        f"{where} is deferred with no notes: say what it needs (a term, a decision)"


def _check_crosswalk_entry(where, e, valid_kinds, field_names, relation_terms,
                           registered, curie):
    """One crosswalk entry (a property row, or one of its `parts`) resolves to a
    real target, or is explicitly not stored, or is deferred with a note."""
    kind = e["target_kind"]
    assert kind in valid_kinds, f"{where}: bad kind {kind}"
    if kind == "field":
        assert e["ndi_target"] in field_names, \
            f"{where} -> field {e['ndi_target']} absent on entity"
    elif kind == "relation":
        rels = e["ndi_target"] if isinstance(e["ndi_target"], list) else [e["ndi_target"]]
        assert rels, where
        for rel in rels:
            assert rel in relation_terms, f"{where} -> unknown relation term {rel}"
    elif kind == "assertion":
        assert e["value_kind"] in RECORDS, \
            f"{where}: assertion needs a real value kind, not {e.get('value_kind')}"
        assert e["ndi_target"] in registered, (
            f"{where} -> assertion variable {e['ndi_target']!r} is not registered "
            "(by name) in did_v2_term_registry.json; use a registered term or mark "
            "the row deferred with \"needs a term\"")
        if "term_set" in e:
            assert isinstance(e["term_set"], list) and e["term_set"], where
    elif kind == "global_identifier":
        assert e["ndi_target"] == "IRI" or e["ndi_target"] in curie["prefixes"], \
            f"{where}: {e['ndi_target']} is not a registered prefix"
    elif kind in ("implied", "projection"):
        assert e.get("notes"), f"{where}: {kind} entry must be explained"
    else:
        _deferred_ok(where, e)
        assert "ndi_target" not in e, f"{where}: a deferred row names no target"


def test_openminds_crosswalk_round_trips():
    """Round-trip guarantee: every openMINDS property of every crosswalked type, at
    the pinned version, has an EXPLICIT crosswalk entry whose target resolves to a
    real entity field / registered relation / registered assertion variable /
    global_identifier prefix -- or is explicitly implied/projection, or deferred
    with a note (visible, never silently dropped). The number of deferred entries
    is reported, never hidden."""
    xw = _openminds_crosswalk()
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    relation_terms = {r["relation"]["name"] for r in reg["relation_bindings"]}
    # by name (Jess Haley, 2026-11-06, [crosswalk assertions registered])
    registered = {t["name"] for t in _load(os.path.join(
        os.path.dirname(VETA), "registry", "did_v2_term_registry.json"))["terms"]}

    # 0. the pin: the file says which openMINDS it was written against
    assert xw["crosswalk_version"] == "2.0.0", xw["crosswalk_version"]
    assert xw["openminds"]["version"] == OPENMINDS_PIN["version"]
    assert OPENMINDS_PIN["openminds_matlab"] in xw["openminds"]["pinned_by"]
    assert OPENMINDS_PIN["schema_commit"] in xw["openminds"]["schema_source"]

    # 1. completeness: each type covers its pinned property list, exactly.
    assert set(xw["types"]) == set(OPENMINDS_LATEST_PROPS), set(xw["types"])
    for type_name, props in OPENMINDS_LATEST_PROPS.items():
        got = set(xw["types"][type_name]["properties"])
        assert got == props, (
            f"crosswalk {type_name} drift from openMINDS {OPENMINDS_PIN['version']}: "
            f"missing={sorted(props - got)} extra={sorted(got - props)}")

    # 2. every entry resolves, or is explicitly not stored, or deferred with a note.
    valid_kinds = {"field", "relation", "global_identifier", "implied", "projection",
                   "assertion", "deferred"}
    curie = _load(os.path.join(os.path.dirname(VETA), "registry", "CURIE_lookups_meta.json"))
    ent = _load(SP.class_path("entity"))
    types = {v["name"] for v in next(
        f for f in ent["fields"] if f["name"] == "type")["constraints"]["binding"]["values"]}
    field_names = {f["name"] for f in ent["fields"]}
    inspected = 0
    by_kind = {}
    for type_name, spec in xw["types"].items():
        assert spec["ndi_entity"] == "entity", type_name
        assert spec["entity_type"] in types, f"{type_name}: unknown entity type"
        for prop, top in spec["properties"].items():
            inspected += 1
            # a structured openMINDS property (Copyright{holder, year, ...}) maps
            # each of its own properties under `parts`; each part is checked like
            # a row (Jess Haley, 2026-11-07, [copyright year is a date assertion])
            parts = [(f"{type_name}.{prop}", top)] + [
                (f"{type_name}.{prop}.{p}", pe) for p, pe in top.get("parts", {}).items()]
            for where, e in parts:
                _check_crosswalk_entry(where, e, valid_kinds, field_names,
                                       relation_terms, registered, curie)
            by_kind.setdefault(top["target_kind"], []).append(f"{type_name}.{prop}")
    assert inspected == sum(len(p) for p in OPENMINDS_LATEST_PROPS.values()), inspected

    # 3. every Data Set statement binding is crosswalked by a DatasetVersion row
    #    (registry <-> crosswalk agreement). Denominator first: the check is not
    #    vacuous.
    dv_targets = {e.get("ndi_target") for e in xw["types"]["DatasetVersion"]["properties"].values()
                  if e["target_kind"] == "assertion"}
    ds_rows = [r for r in reg["subject_statement_bindings"] if r.get("entity_type") == "Data Set"]
    assert ds_rows, "no Data Set statement bindings found: the agreement check would be vacuous"
    for row in ds_rows:
        assert row["variable"]["name"] in dv_targets, \
            f"binding {row['variable']['name']} (Data Set) has no DatasetVersion crosswalk row"

    deferred = by_kind.get("deferred", [])
    contribution_deferred = [k for k, e in xw["contribution_types"]["edges"].items()
                             if e["target_kind"] == "deferred"]
    report = (f"openMINDS crosswalk: {inspected} properties inspected over "
              f"{len(xw['types'])} types; "
              + ", ".join(f"{k} {len(v)}" for k, v in sorted(by_kind.items()))
              + f"; contribution edges deferred {len(contribution_deferred)}"
              + f"; {len(ds_rows)} Data Set bindings crosswalked")
    print(report)
    if deferred or contribution_deferred:
        warnings.warn(report + ". Deferred: " + ", ".join(deferred + [
            "contribution_types.edges." + k for k in contribution_deferred]))


def test_openminds_contribution_types():
    """The CRediT -> openMINDS ContributionType table (G108(2); Jess Haley,
    2026-11-06, [unmapped roles not exported]): every value of
    directed_relation.roles has exactly one row; an exported role names an openMINDS
    contribution type, one-to-one so the import recovers the role; a role with no
    match is not exported, and says so."""
    import veta_record
    ct = _openminds_crosswalk()["contribution_types"]
    dr = _load(SP.class_path("directed_relation"))
    binding = next(f for f in dr["fields"] if f["name"] == "roles")["constraints"]["binding"]
    values = {v["name"]: v["node"] for v in binding["values"]}
    assert set(values) == set(veta_record.CREDIT_ROLES), set(values)
    rows = ct["roles"]
    assert len(rows) == len(values) and {r["role"]["name"] for r in rows} == set(values)
    exported = [r for r in rows if r["export"]]
    for r in rows:
        assert r["role"]["node"] == values[r["role"]["name"]], r
        if r["export"]:
            assert r["match"] in ("exact", "close"), r
            assert r["openminds"]["node"] == "openminds:contributionType/" + r["openminds"]["name"], r
        else:
            assert "openminds" not in r and r["notes"].strip(), r
    om_types = [r["openminds"]["name"] for r in exported]
    assert len(om_types) == len(set(om_types)), "two roles export as one openMINDS type"
    not_exported = sorted(r["role"]["name"] for r in rows if not r["export"])
    assert not_exported == ["conceptualization", "corresponding author", "visualization"], \
        not_exported
    for name in ("conceptualization", "visualization"):
        row = next(r for r in rows if r["role"]["name"] == name)
        assert "[unmapped roles not exported]" in row["notes"], row
    # the contribution edges: each a registered relation, or deferred with a note
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    relation_terms = {r["relation"]["name"] for r in reg["relation_bindings"]}
    for edge, e in ct["edges"].items():
        assert edge in relation_terms, edge
        if e["target_kind"] == "deferred":
            _deferred_ok(f"contribution_types.edges.{edge}", e)
        else:
            assert e["target_kind"] == "relation", (edge, e)
            if "openminds" in e:
                assert e["openminds"]["node"] == \
                    "openminds:contributionType/" + e["openminds"]["name"], (edge, e)
    print(f"contribution types: {len(rows)} roles inspected; exported {len(exported)} "
          f"(exact {sum(r['match'] == 'exact' for r in exported)}, "
          f"close {sum(r['match'] == 'close' for r in exported)}); "
          f"not exported {len(not_exported)}: {not_exported}")


def test_software_crosswalks_to_openminds_softwareversion():
    """R1 kept the entity named `software` (not `software_version`) -- version is a
    field, not part of the name (T13). openMINDS parity is therefore a crosswalk-entry
    concern, and this is that entry."""
    xw = _openminds_crosswalk()
    sv = xw["types"]["SoftwareVersion"]
    assert sv["ndi_entity"] == "entity" and sv["entity_type"] == "software"
    props = sv["properties"]
    assert props["fullName"]["ndi_target"] == "name"
    assert props["versionIdentifier"]["target_kind"] == "assertion"
    assert props["versionIdentifier"]["ndi_target"] == "version number"
    # the per-run environment is NOT on the entity: openMINDS operatingSystem /
    # programmingLanguage describe the software, ours describe the run, so they are
    # explicitly projections onto the calculation's own edges (R1; #73 item 53 made
    # the run's os and interpreter `software` documents via role edges).
    for prop, edge in (("operatingSystem", "operating_system_id"),
                       ("programmingLanguage", "interpreter_id")):
        assert props[prop]["target_kind"] == "projection"
        assert edge in props[prop]["notes"]
    # on `interaction` since 2026-10-26 (Jess Haley, did_v2_go_forward_class_audit.md
    # [run environment on interactions]): a manipulation and an observation have
    # them too; `calculation` inherits them and no longer declares them
    edges = {e["name"]: e for e in RECORDS["interaction"][1]["depends_on"]}
    calc = {e["name"] for e in RECORDS["calculation"][1]["depends_on"]}
    assert not calc & {"interpreter_id", "operating_system_id"}, calc
    for edge in ("interpreter_id", "operating_system_id"):
        assert edges[edge]["must_refer_to_document_class"] == "entity"
    # neither is required: the interpreter since 2026-10-04 (a compiled program,
    # e.g. WormLab, has none -- a required edge would force an invented one), the
    # OS since 2026-10-21 (Jess Haley: required when known, absent when the source
    # never recorded it -- no v1 calculation records one)
    assert edges["operating_system_id"]["mustBeNonEmpty"] is False
    assert edges["interpreter_id"]["mustBeNonEmpty"] is False
    assert "runtime_environment_id" not in edges
    assert "execution_environment" not in RECORDS and "runtime_environment" not in RECORDS


def test_ndi_class_handles_marked_needs_ndi():
    """Governance sweep: each kept device/sync infra class that discriminates its
    implementation by an NDI-runtime class name flags that `ndi_<x>_class` field
    `needs_ndi` -- DID keeps the value for round-trip but cannot resolve the class
    (it lives in NDI-matlab). The marker is a declared, meta-schema-valid property."""
    assert "needs_ndi" in META["$defs"]["field_definition"]["properties"]
    # daqsystem, syncgraph and daqmetadatareader were deleted 2026-10-30 ([one folder, final
    # classes only]); syncrule 2026-11-03 ([handed-on are v1 as written], Jess
    # Haley: pass 1 hands it on exactly as v1 wrote it, never validated against
    # V2, so its `ndi_syncrule_class` is NDI's template's). The classes still in
    # the tree keep the marker.
    # daqreader and filenavigator, the last two carriers of the marker, were
    # deleted 2026-11-19 ([retired classes leave V2] step 3): DID-matlab folds
    # each to its V2 home (acquisition_reader / epoch_file_pattern, with the
    # handle as a software entity) or carries it whole as v1, so their
    # `ndi_<x>_class` handles are NDI's templates'. No class in the tree
    # carries the marker now; the meta-schema still declares it, and the sweep
    # below still refuses over-marking should one return.
    import veta_record
    for gone in ("syncrule", "daqreader", "filenavigator"):
        assert gone not in RECORDS and gone in veta_record.RETIRED_CLASSES, gone
    gt = _ndi_ground_truth()["classes"]
    assert "ndi_daqreader_class" in gt["daqreader"]["fields"]
    assert "ndi_filenavigator_class" in gt["filenavigator"]["fields"]
    # every needs_ndi field is an ndi_<x>_class handle (no over-marking)
    assert len(RECORDS) == CLASS_COUNT, (len(RECORDS), CLASS_COUNT)   # denominator
    for _tier, d in RECORDS.values():
        for f in d.get("fields", []):
            if f.get("needs_ndi"):
                assert f["name"].startswith("ndi_") and f["name"].endswith("_class")


# test_syncrule_mapping_epochnode_routed_through_time_reference: removed 2026-10-30; syncrule_mapping was deleted
# with the retire classes nothing passes through ([one folder, final classes only]).

def test_writer_set_dependencies_are_reported():
    """#54: the ground truth reports the dependency names NDI's WRITERS set, and
    which of them nothing declares -- the direction neither checker could see.

    `set_dependency_value` / `add_dependency_value_n` with 'ErrorIfNotFound', 0 APPEND
    an entry no schema declares (did/document.m:262-266), and the validator allows
    undeclared depends_on entries wholesale (+did2/+schema/cache.m:598). So an edge can
    exist in every real document, be declared nowhere, and be dropped in silence.

    THIS TEST WAS REWRITTEN 2026-08-09, and both halves of why matter.

    It used to assert that `openminds` appears in the undeclared list. That stopped
    being true for a GOOD reason -- the ground truth now reads NDI's schema documents
    as well as its templates, and `openminds_schema.json` declares the edge -- so the
    undeclared list is legitimately empty and the old assertion was pinning a defect
    in place.

    But an empty list is exactly what silentLoss taught us never to trust, so the
    guard moved to the DENOMINATOR. That was not theoretical: the sweep's regex
    required the dependency name as the SECOND argument, matching only the functional
    form `set_dependency_value(doc, 'name', id)`. NDI writes METHOD calls,
    `doc.set_dependency_value('name', id)`, so the scan found 5 call sites in 1,002
    files -- missing all five in tuning_response.m:323-328 and all three in
    system.m:489-497 -- and reported "0 undeclared", which read as a clean result. It
    was a property of the regex. Printing the denominator is what exposed it.

    So: zero undeclared is allowed and is the current answer. A scan that looked at
    almost nothing is not."""
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_ndi_ground_truth.json")) as fh:
        gt = json.load(fh)
    assert "writer_dependencies" in gt, "the #54 sweep is missing from the ground truth"
    scan = gt["summary"].get("writer_dependency_scan")
    assert scan, "the sweep reports no denominator -- its zero cannot be believed"

    assert scan["m_files_scanned"] > 500, (
        f"only {scan['m_files_scanned']} .m file(s) scanned: "
        "the sweep is not reading NDI")
    assert scan["dependency_call_sites"] >= 100, (
        f"only {scan['dependency_call_sites']} dependency call site(s) found "
        f"across {scan['m_files_scanned']} files -- the previous regex found 5 "
        "here because it required the name as the SECOND argument, and NDI "
        "writes method calls")

    # Positive controls: edges we have READ in the writer with our own eyes, so a
    # future regex change that silently narrows the scan again fails here.
    written = set(scan["distinct_dependencies_written"])
    for name, site in (
            ("stimulus_response_scalar_parameters_id", "tuning_response.m:323"),
            ("stimulator_id", "tuning_response.m:328"),
            ("stimulus_control_id", "tuning_response.m:327"),
            ("daqmetadatareader_id", "system.m:496"),
            ("syncrule_id", "syncgraph.m:850"),
            ("openminds", "openMINDSobj2ndi_document.m")):
        assert name in written, (
            f"{name} is set at {site} and the sweep did not see it")

    for r in gt["writer_dependencies"]:
        assert r["writer_sites"], "a row with no call site is not evidence"


def test_method_is_the_inline_block_plus_an_identity():
    """#74, as reshaped 2026-10-21 (did_v2_method_plan.md, Jess Haley, built ahead of
    signature): the standalone document's own block IS the method -- `term` and
    `parameters` beside `name`, so a document reads `method.term` /
    `method.parameters` exactly as an interaction's inline `method` block does --
    and no domain-specific fields at all.

    The class was `method_parameters` (the settings alone) until 2026-10-21: its
    settings were separated from the method they configure, so it is renamed
    `method` and carries the term beside them. The typed knobs still belong in the
    settings SHAPE, whose identity is a bound `variable`."""
    assert "method_parameters" not in RECORDS
    d = RECORDS["method"][1]
    names = {f["name"] for f in d["fields"]}
    # `parameters` exists only inside a `method` block (T13 amendment, proposed)
    assert {"name", "term", "parameters"} <= names
    assert "method_parameters" not in names and "method" not in names
    sub = {x["name"]: x for x in d["fields"]}
    assert sub["term"]["type"] == "ontology_term"
    assert sub["term"]["constraints"]["binding"] == {"strength": "preferred",
                                                      "node_form": "curie"}
    entry = sub["parameters"]
    assert entry["mustBeScalar"] is False, "the settings are a LIST of entries"
    subs = {s["name"] for s in entry["fields"]}
    assert {"variable", "numeric", "term", "count", "text", "logical"} <= subs
    assert not ({"quantity", "matrix"} & subs), "the old numeric shape is removed"
    # identity is the bound variable; no value field. `unit` IS declared since
    # #73 audit 2 D4 (amending the signed "no unit field", as data_body Amendment 1
    # did for keys): the canonical value is in it.
    assert "unit" in subs and "source_unit" in subs and "data_type" not in subs
    var = next(s for s in entry["fields"] if s["name"] == "variable")
    assert var["type"] == "ontology_term"
    # no domain fields leaked onto the class
    assert not ({"threshold", "refractory_period", "waveform_window"} & names)
    deps = {x["name"]: x for x in d["depends_on"]}
    # `subject_id` became `entity_id` 2026-10-08 (did_v2_entity_composition_plan.md sec. 9)
    assert set(deps) == {"software_id", "entity_id", "epoch_id", "parent_id"}
    # the self-edge is lineage, and points at its own class, or at a pipeline
    # ([a method's parent may be a pipeline], Jess Haley, 2026-12-02,
    # did_v2_go_forward_class_audit.md: `method.parent_id` refers to `method,entity`)
    assert deps["parent_id"]["must_refer_to_document_class"] == "method,entity"
    assert deps["parent_id"]["mustBeNonEmpty"] is False


def test_settings_edge_is_on_the_interaction_branch_only():
    """#74: only `interaction` gets the edge. The assertion branch is
    timeless and methodless -- "this animal is of strain PR811" has no algorithm --
    so 30 assertion leaves must NOT inherit it. Named `method_id` -> `method` since
    2026-10-21 (`method_parameters_id` until then; did_v2_method_plan.md)."""
    assert "method_id" in _flat_dep_names("interaction")
    assert "method_id" in _flat_dep_names("observation")
    assert "method_id" not in _flat_dep_names("assertion")
    assert "method_parameters_id" not in _flat_dep_names("interaction")
    # and it stays optional: a run with unnamed settings uses the inline block
    dep = next(x for x in RECORDS["interaction"][1]["depends_on"]
               if x["name"] == "method_id")
    assert dep["mustBeNonEmpty"] is False
    # a method, or a method pipeline: a Group entity whose steps are methods
    # (Jess Haley 2026-12-01 [multi-step methods are pipelines]: "an
    # interaction's `method_id` may name the pipeline")
    assert dep["must_refer_to_document_class"] == "method,entity"
    assert "[multi-step methods are pipelines]" in dep["documentation"]
    # "never both" was replaced 2026-10-22 (Jess Haley [method shared plus own]):
    # an inline block beside method_id adds settings only this run had
    assert "method_shared_and_own" in dep["documentation"]
    rules = {r["name"] for r in RECORDS["interaction"][1].get("rules", [])}
    assert "method_shared_and_own" in rules


def test_strain_is_an_entity_with_a_recursive_pedigree():
    """#56, as amended 2026-10-08 (signed, did_v2_entity_composition_plan.md
    sec. 4-5): a strain is an `entity` of type strain; its facts are assertions
    and its pedigree is a `derived_from` relation (strain -> strain), so a shared
    background is still stored once and referenced. `global_identifier` stays
    OPTIONAL and repeatable: Dabrowska's Cre lines carry no identifier at all."""
    assert "strain" not in RECORDS
    gi = next(f for f in RECORDS["entity"][1]["fields"] if f["name"] == "global_identifier")
    assert gi["mustBeNonEmpty"] is False
    assert gi["mustBeScalar"] is False, "global_identifier must be repeatable"
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    # by node (Jess Haley 2026-10-22 [vocabulary nodes] L1): derived_from,
    # instance_of; entity types by their label (L2)
    rel = {r["relation"]["node"]: r for r in reg["relation_bindings"]}
    assert rel["prov:wasDerivedFrom"]["child_types"] == [] and rel["prov:wasDerivedFrom"]["parent_types"] == []
    assert "Organism Strain" in rel["EMPTY:0000382"]["parent_types"]


def test_term_assertion_keeps_its_inline_value_and_gains_strain_id():
    """REVERSED 2026-10-08 (signed, did_v2_entity_composition_plan.md sec. 5).
    #56 kept an inline strain term on the assertion plus an optional `strain_id`
    edge, on the drift argument that 115 strains carry no identifier and may
    warrant no document. Entities need no identifier (a person without an ORCID
    is still a person), so every strain is an entity and a subject is
    `instance_of` it: one representation, and no assertion carries an edge."""
    assert "term_assertion" not in RECORDS
    assert "strain_id" not in _flat_dep_names("assertion")
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    # instance_of by node, endpoint types by label ([vocabulary nodes] L1, L2)
    io = next(r for r in reg["relation_bindings"] if r["relation"]["node"] == "EMPTY:0000382")
    assert io["relation"]["name"] == "instance of"
    assert set(io["parent_types"]) == {"Product", "Organism Strain"}


def test_numbered_edge_families_declare_cardinality():
    """#63: a `name_#` family declares min_count/max_count, and never claims
    `mustBeNonEmpty`.

    `mustBeNonEmpty` cannot describe a family -- a MISSING instance is not a blank
    one, and `silentLoss.requiredDependencies` excludes numbered edges for exactly
    that reason. Three families were nonetheless declared required and verified by
    nothing. The count is the checkable fact, so it is the one that gets declared;
    leaving the old flag set would keep two flags disagreeing about one thing."""
    # T15 (2026-09-25): a family is any REPEATED edge (`multiple`) -- a V_eta
    # edge repeats one name, a did_v1 tombstone still carries `_#`.
    fams = []
    for name, (_tier, d) in RECORDS.items():
        for dep in d.get("depends_on", []):
            if dep.get("multiple"):
                fams.append((name, dep))
    assert fams, "no repeated edges found -- the sweep is broken"
    for cls, dep in fams:
        assert "min_count" in dep, f"{cls}.{dep['name']} declares no min_count"
        assert dep["mustBeNonEmpty"] is False, (
            f"{cls}.{dep['name']} still claims mustBeNonEmpty, which cannot "
            "describe a family")
        if "max_count" in dep:
            assert dep["max_count"] >= max(dep["min_count"], 1)
    # the spine and the purpose edge are the two that must be PRESENT
    required = {(c, d["name"]) for c, d in fams if d["min_count"] >= 1}
    # An interaction's time: the edge's min_count 1, or, once a time may be
    # inline (#306 step 2), the rule interaction_has_time that replaces it
    # (Decided by Jess Haley, 2026-12-02 [an interaction has a time]). One of
    # the two must hold.
    interaction_rules = {r["name"] for r in RECORDS["interaction"][1].get("rules", [])}
    assert (("interaction", "time_reference_id") in required
            or "interaction_has_time" in interaction_rules)
    assert ("purpose", "interaction_id") in required
    # (syncgraph, whose syncrule_id_# NDI lets be empty, was deleted 2026-10-30
    # with the retire classes nothing passes through.)


def test_data_body_carrier_dispositions():
    """2.D collapse: data_body has EXACTLY 2 members; the format/series carriers are
    folded/placed. `image` is KEPT (image_observation's geometry mixin, so it must
    persist); zarr (orphaned descriptor) and pyraview (folds with #9) are leaving."""
    bodies = {r[1]["document_class"]["class_name"]
              for r in RECORDS.values()
              if "data_body" in {s["class_name"]
                                 for s in r[1]["document_class"].get("superclasses", [])}}
    assert bodies == {"sampled_body", "opaque_body"}
    disp = {e["class_name"]: e.get("disposition") for e in INDEX["schemas"]}
    # #73 item 51 (2026-09-25): the V_eta `image` value and its leaf RETIRE. The
    # name is the did_v1 tombstone again (retire), and image_observation is gone.
    # ... and the did_v1 tombstone that kept the name was deleted 2026-10-28 with
    # every deprecated/ class ([carried v1 validates against NDI templates])
    assert "image" not in disp
    assert "image_observation" not in disp
    # `zarr` HAS NO DISPOSITION ANY MORE because it has no class: it was deleted
    # outright (signed sec.10) rather than retired, and it left _RET_CARRIERS in
    # the same change -- a disposition for a name nothing declares would make the
    # final class set report on a phantom.
    assert "zarr" not in disp
    assert "pyraview" not in disp   # deleted 2026-10-30 ([one folder, final classes only])
    # a persisting class never has a RETIRING superclass (the image bug: a kept
    # class whose mixin was marked retire). in_progress supers are fine -- they are
    # kept infra whose ⑥/⑦ disposition is just not finalized.
    for _tier, d in RECORDS.values():
        if disp.get(d["document_class"]["class_name"]) == "persist":
            for s in d["document_class"].get("superclasses", []):
                assert disp.get(s["class_name"], "persist") != "retire", \
                    f"{d['document_class']['class_name']} persists but super " \
                    f"{s['class_name']} is retiring"


def test_no_revived_classes_in_migrators():
    """Guardrail (tools/coverage.py): every class_name a V_eta migrator EMITS must
    exist in the built schema (or the tracked known-non-V_eta allow-list). Catches
    reviving a dead class / inventing a non-existent one -- the stimulus_manipulation
    / bath error class -- in <1s. Skips when the sibling migrator repos are absent."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "coverage_tool", os.path.join(REPO_ROOT, "tools", "coverage.py"))
    cov = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cov)
    emitted = cov.emitted_classes()
    if not emitted:
        pytest.skip("migrator sibling repos not checked out")
    new, _ack = cov.guardrail(cov.veta_index(), emitted)
    assert not new, f"migrators emit classes absent from the V_eta schema: {new}"


def test_a_stimulus_recipe_is_a_method_document():
    """INVERTED 2026-10-21 (did_v2_method_plan.md, Jess Haley, built ahead of
    signature). This pinned a `visual_grating` composite (orientation + spatial /
    temporal frequency + contrast). A class per stimulus kind does not generalise
    beyond visual neuroscience, and a playlist mixes kinds, so a stimulus given as a
    recipe is now a `method` document -- a term plus its parameters -- that an
    `item` names. `visual_grating` and `spatial_frequency` (which existed only for
    it) are deleted."""
    assert "visual_grating" not in RECORDS
    assert "spatial_frequency" not in RECORDS
    assert "visual_grating_manipulation" not in RECORDS
    assert "item" in RECORDS and "item_manipulation" not in RECORDS   # a mixin since 2026-10-08
    item_id = next(e for e in RECORDS["item"][1]["depends_on"] if e["name"] == "item_id")
    assert "`method` document" in item_id["documentation"]


def test_openminds_import_is_absent():
    """openminds_import was REMOVED 2026-07-30 by team sign-off, reversing the earlier
    "PERSIST as (7) provenance" call.

    INVERTED, not deleted. This test previously asserted the class existed and that
    the registry's openMINDS `version` stayed null because the import-provenance
    document was "the single source of truth" it resolved from. Both halves needed
    reversing together: nothing ever emitted the class -- zero documents, no
    migrator, no importer, not even the round-trip test -- so the "source of truth"
    resolved nothing, and the null was not deferral, it was absence.

    Asserting the ABSENCE keeps the reversal honest: if the class comes back, it
    comes back with an emitter and a decision, not by accident.
    """
    assert "openminds_import" not in RECORDS, (
        "openminds_import was removed by team decision; re-adding it needs an "
        "import path that actually stamps it (see did_v2_tenet_audit.md)")
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    om = reg["controlled_vocabularies"]["openMINDS"]
    assert om["version"] is None
    # the note must not promise resolution from a class that no longer exists
    assert "UNRESOLVED" in om["notes"], (
        "the registry still claims the openMINDS version is resolved elsewhere")


def _leaf_ok(concrete, cls):
    """A binding `class` must be a concrete (non-abstract) statement leaf."""
    dc = concrete.get(cls)
    return dc is not None and not dc.get("abstract", False)


def test_binding_registry_meta_present():
    """D9: the binding registry ships with the subject_defining bindings (the kind
    ingestion invariant) folded into subject_statement_bindings as a flagged
    subset, not a separate kind_variables list."""
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    # the old separate lists are gone -- folded into subject_statement_bindings
    assert "kind_variables" not in reg and "subject_kind_variables" not in reg
    ssb = reg["subject_statement_bindings"]
    defining = [b for b in ssb if b.get("subject_defining")]
    names = {b["variable"]["name"] for b in defining}
    # `instrument type` is named by its registered term, NCIT Equipment Type,
    # since 2026-10-21 (Jess Haley, binding variables)
    assert {"Species", "Equipment Type", "cell type", "material type",
            "culture type"} <= names
    # each subject_defining row is a term assertion drawing from an ontology
    # subtree, except `material type`: since 2026-10-21 (Jess Haley) its kind is
    # any registered term (a material can be an agar plate), so it carries
    # node_form curie and no subtree
    for b in defining:
        if b["variable"]["name"] == "Developmental Stage":
            # a time-varying property is stated by an interaction, never an
            # assertion (Jess Haley 2026-10-22 [developmental stage]); its
            # subtrees are UBERON's and the WBls life-stage root
            assert (b["class"], b.get("value_kind")) == (["observation", "calculation"], "term")
            assert b["root_node"] == "UBERON:0000105"
            assert b["additional_roots"] == [{"ontology": "WBls", "root_node": "WBls:0000075"}]
            continue
        assert (b["class"], b.get("value_kind")) == ("assertion", "term")
        # Equipment Type joined them 2026-10-30 ([equipment type is the device
        # kind list], Jess Haley, 2026-10-29): a closed list of the registered
        # device kinds instead of the OBI:0000968 subtree
        if b["variable"]["name"] in ("material type", "culture type", "Equipment Type"):
            assert "ontology" not in b and "root_node" not in b, b
            assert b.get("node_form") == "curie", b
        else:
            assert b.get("ontology") and b.get("root_node")
    in_index = {e["class_name"]: e for e in INDEX["schemas"]}
    assert in_index["binding_registry_meta"].get("is_meta") is True


def test_subject_statement_bindings_well_formed():
    """Each subject_statement_bindings row carries a NodeRef `variable` and a
    concrete statement leaf `class`; no `value` (the leaf fixes the type).
    (`test_binding_examples_well_formed` until 2026-10-21, when the illustrative
    `binding_examples` block was deleted.)"""
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    assert "bindings" not in reg  # renamed -> subject_statement_bindings
    assert "binding_examples" not in reg  # deleted 2026-10-21 (Jess Haley)
    concrete = {r[1]["document_class"]["class_name"]: r[1]["document_class"]
                for r in RECORDS.values()}
    for b in reg["subject_statement_bindings"]:
        assert set(b["variable"]) >= {"node", "name"}
        # a row may allow more than one direction (Developmental Stage, 2026-10-22)
        for c in (b["class"] if isinstance(b["class"], list) else [b["class"]]):
            assert _leaf_ok(concrete, c), f"{c} must be a concrete leaf"
            # a direction names its kind beside it since 2026-10-08 (composition)
            if c in ("assertion", "observation", "manipulation", "calculation"):
                assert b.get("value_kind") in concrete, f"{b} needs a value_kind"
        assert "data_type" not in b, "the leaf class replaces data_type"
        if "method" in b:
            assert set(b["method"]) >= {"node", "name"}
        if "values" in b:  # values are ontology-term NodeRefs, not bare strings
            assert all(isinstance(v, dict) and {"node", "name"} <= set(v)
                       for v in b["values"]), f"values must be NodeRefs: {b}"


def test_relation_bindings_present():
    """D6: the binding registry enumerates the admissible directed/undirected
    relation terms — the single source of truth for `directed_relation.relation`
    values (subject-side + entity-side), each pinned to its carrier `class` with
    typed `from`/`to` endpoints."""
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    assert "relation_vocabulary" not in reg  # renamed -> relation_bindings
    rows = reg["relation_bindings"]
    # keyed by NAME for the checks on names, and by NODE for the rest: since
    # 2026-10-22 the stored name is the ontology label of the node and code
    # matches relations by node (Jess Haley [vocabulary nodes] L1)
    # A relation may have a row on each carrier: the gene mappings are directed
    # and, when symmetric, undirected (Jess Haley 2026-11-01 [undirected
    # relation widened]). So names and nodes are unique per carrier `class`, and
    # the maps below keep a relation's FIRST row (its directed one).
    vocab, by_node = {}, {}
    for r in rows:
        vocab.setdefault(r["relation"]["name"], r)
        if r["relation"]["node"]:
            by_node.setdefault(r["relation"]["node"], r)
    per_class_names = {(r["class"], r["relation"]["name"]) for r in rows}
    per_class_nodes = {(r["class"], r["relation"]["node"]) for r in rows if r["relation"]["node"]}
    assert len(per_class_names) == len(rows), "two relation rows of one class share a name"
    # every relation row has a node since 2026-11-10: "temporally aligned with"
    # took EMPTY:0000440 (Jess Haley [culture and alignment nodes]); it was the one without
    assert len(per_class_nodes) == len(rows), "two relation rows of one class share a node, or a row has none"
    both = sorted(n for c, n in per_class_nodes if c == "undirected_relation"
                  and ("directed_relation", n) in per_class_nodes)
    assert both == ["EMPTY:0000381", "EMPTY:0000386"], both
    # the subject-side terms the migrators already emit + the new entity-layer terms
    # `observes` left with #73 audit 2 D5 (replaced by the statement's instrument_id).
    assert "observes" not in vocab
    for handle, node in (
            ("part_of", "BFO:0000050"), ("member_of", "RO:0002350"),
            ("derived_from", "prov:wasDerivedFrom"), ("encountered", "RO:0002437"),
            ("has_author", "schema:author"), ("funded_by", "schema:funding"),
            ("issued_by", "schema:funder"), ("affiliated_with", "schema:affiliation"),
            ("cites", "schema:citation"), ("documented_by", "schema:subjectOf"),
            # openMINDS crosswalk-parity terms (deferred -> minted)
            ("has_custodian", "schema:maintainer"), ("contributed_by", "schema:contributor"),
            ("copyright_holder", "schema:copyrightHolder"), ("alternative_of", "SIO:000497"),
            ("input_data", "schema:isBasedOn"), ("follows_protocol", "EMPTY:0000378"),
            ("suborganization_of", "schema:parentOrganization"),
            # #73 audit 2 D5: item 24's mappings, and the first undirected rows
            ("orthologous gene mapping", "EMPTY:0000386"),
            ("gene alias mapping", "EMPTY:0000381"),
            ("paired_with", "EMPTY:0000380"), ("same_as", "owl:sameAs")):
        assert node in by_node, f"{handle} ({node}) missing from relation_bindings"
    # term identity is a {node, name} NodeRef, mirroring variable/method.
    assert all({"node", "name"} <= set(r["relation"]) for r in rows)
    # directed endpoints are child/parent, matching the schema directed_relation
    # child/parent deps (not the old advisory `category`).
    # (undirected rows carry a symmetric `relatum_types` instead, #73 audit 2 D5;
    # `member_types` until Jess Haley 2026-11-01 [undirected registry columns are relata])
    assert all({"relation", "class", "child_types", "parent_types"} <= set(r)
               for r in rows if r["class"] == "directed_relation")
    assert all({"relation", "class", "relatum_types", "relatum_role"} <= set(r)
               for r in rows if r["class"] == "undirected_relation")
    assert not any(k.startswith("member_") for r in rows for k in r), \
        "a member_* column is back ([undirected registry columns are relata])"
    # clock_alignment.relation is bound to its own rows since 2026-10-22
    # (Jess Haley [clock alignment relation bound])
    assert all(r["class"] in ("directed_relation", "undirected_relation", "clock_alignment")
               for r in rows)
    assert [n for n, r in vocab.items() if r["class"] == "clock_alignment"] == [
        "temporally aligned with"]
    # #73 audit 2 D5: the first undirected rows (paired_with, same_as), and the
    # symmetric gene mappings ([undirected relation widened]); only they carry
    # relatum_types
    assert {r["relation"]["node"] for r in rows if r["class"] == "undirected_relation"} == {
        "EMPTY:0000380", "owl:sameAs", "EMPTY:0000386", "EMPTY:0000381"}
    assert all("relatum_types" not in r for r in rows
               if r["class"] == "directed_relation")
    # written as the registry entry's `spelling` since 2026-10-19 (signed,
    # did_v2_prefix_spelling_plan.md); it was lowercase from 2026-10-08
    assert by_node["BFO:0000050"]["relation"]["name"] == "part of"
    # a URL lives in global_identifier since 2026-10-08, so these are gone
    for gone in ("stored_at", "has_homepage"):
        assert gone not in vocab, f"{gone} is back"
    # `hosted_by` came back 2026-10-15 (jess) with a different child: the DATASET
    # a host keeps a copy of, not a web_resource (which no longer exists).
    # Entity types are stored by their label since 2026-10-22 ([vocabulary nodes] L2).
    hosted, developed = by_node["schema:provider"], by_node["schema:producer"]
    assert hosted["child_types"] == ["Data Set"]
    assert hosted["parent_types"] == ["organization"]
    assert developed["child_types"] == ["software"]
    assert developed["parent_types"] == ["organization"]
    assert by_node["EMPTY:0000379"]["child_types"] == ["Organism Strain"]  # distributed_as
    assert by_node["EMPTY:0000379"]["parent_types"] == ["Product"]
    # every endpoint type is a real class or an entity `type` (2026-10-08)
    ent = RECORDS["entity"][1]
    known = {r[1]["document_class"]["class_name"] for r in RECORDS.values()} | {
        v["name"] for v in next(f for f in ent["fields"] if f["name"] == "type")[
            "constraints"]["binding"]["values"]}
    for r in rows:
        for t in r.get("child_types", []) + r.get("parent_types", []) + \
                r.get("relatum_types", []):
            assert t in known, f"{r['relation']['name']} endpoint {t} unknown"
    # member_of: a member of a group entity (Jess Haley 2026-10-22 [member_of endpoints]),
    # or a program of a software pipeline (2026-11-12 [pipeline steps use member of])
    assert by_node["RO:0002350"]["parent_types"] == ["Group", "software"]
    # every relation has a node (Jess Haley 2026-10-22 [vocabulary nodes]); the
    # clock alignment kind, the last without one, took EMPTY:0000440 on 2026-11-10
    # ([culture and alignment nodes])
    assert [n for n, r in vocab.items() if not r["relation"]["node"]] == []
    assert vocab["temporally aligned with"]["relation"]["node"] == "EMPTY:0000440"
    for gone in ("recorded_by", "measured_distance_to", "aliquot_of", "passage_of"):
        assert gone not in vocab, f"{gone} was retired 2026-10-22"
    # entity-layer endpoint types match what the migrators mint (has_author)
    assert by_node["schema:author"]["child_types"] == ["Data Set"]
    assert by_node["schema:author"]["parent_types"] == ["Person"]


def test_stored_vocabulary_names_are_the_labels_of_their_nodes():
    """Jess Haley 2026-10-22 [vocabulary nodes] L1, L2
    (did_v2_relation_inheritance_plan.md): a relation's stored `name`, an entity
    type and a channel type are the ontology LABEL of their node, as the term
    registry holds it; the registry holds nodes, not synonyms, so the old
    snake_case handles have no row. A term with no node keeps its name.

    `derived_from` is prov:wasDerivedFrom stored as PROV-O's rdfs:label
    "wasDerivedFrom" ([derived from general], [derived from label]); nothing is
    pending."""
    terms = _load(os.path.join(REPO_ROOT, "schemas", "registry", "did_v2_term_registry.json"))["terms"]
    label = {t["node"]: t["name"] for t in terms}
    pending = set()
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    stored = [("relation_bindings", r["relation"]["node"], r["relation"]["name"])
              for r in reg["relation_bindings"]]
    stored += [("entity_type_bindings", r["node"], r["type"])
               for r in reg["entity_type_bindings"]]
    for cls, fld in (("entity", "type"), ("directed_relation", "relation"),
                     ("undirected_relation", "relation"), ("clock_alignment", "relation")):
        f = next(x for x in RECORDS[cls][1]["fields"] if x["name"] == fld)
        stored += [(f"{cls}.{fld}", v["node"], v["name"])
                   for v in f["constraints"]["binding"]["values"]]
    print(f"DENOMINATOR: {len(stored)} stored vocabulary name(s), "
          f"{sum(1 for _, n, _ in stored if n)} with a node")
    assert sum(1 for _, n, _ in stored if n) > 0
    bad = [(w, n, nm, label.get(n)) for w, n, nm in stored
           if n and (n, nm) not in pending and label.get(n) != nm]
    assert not bad, bad
    # the endpoint lists name entity types by the same stored names
    types = {r["type"] for r in reg["entity_type_bindings"]}
    classes = {r[1]["document_class"]["class_name"] for r in RECORDS.values()}
    for r in reg["relation_bindings"]:
        for t in r.get("child_types", []) + r.get("parent_types", []) + \
                r.get("relatum_types", []):
            assert t in types or t in classes, (r["relation"]["name"], t)


# ------------------------------------------------- value-cell convention conformance
# Every `value` composite exposes its payload at ONE predictable slot, `value`.
# That is what makes T3's `direction x value` factoring mechanical: `mass.value`
# means the same under voltage_observation and voltage_calculation. The rule was unwritten for
# most of the project's life and two classes silently drifted off it, so it is a test
# now rather than a convention.
# Empty: every value composite conforms. (contrast_sensitivity was the last
# exception -- its flat v1 bag is now reshaped onto a `value` cell with a model_fit
# array. Keep this set empty; a new entry needs a recorded reason and an exit plan.)
_VALUE_SLOT_EXCEPTIONS = set()


def _data_type_composites():
    for name, (tier, d) in RECORDS.items():
        chain = [s["class_name"] for s in d["document_class"].get("superclasses", [])]
        if "value" in chain:
            yield name, d


def test_data_type_composites_expose_one_value_slot():
    offenders = {}
    for name, d in _data_type_composites():
        if name in _VALUE_SLOT_EXCEPTIONS:
            continue
        names = [f["name"] for f in d.get("fields", [])]
        if names != [name]:
            offenders[name] = names
    assert not offenders, (
        "value composites must expose exactly one payload field, named for the "
        "kind ([a quantity cell is named for its kind], Jess Haley, 2026-12-02; "
        f"descriptors ride INSIDE the cell, beside the payload): {offenders!r}")


def test_value_slot_exceptions_are_still_real():
    # Guard the guard: if an exception has been fixed, it must leave this set, so the
    # allowlist cannot quietly outlive the problem it documents.
    for name in _VALUE_SLOT_EXCEPTIONS:
        assert name in RECORDS, f"{name} is no longer a class; drop it from the allowlist"
        names = [f["name"] for f in RECORDS[name][1].get("fields", [])]
        assert names != [name], (
            f"{name} now conforms — remove it from _VALUE_SLOT_EXCEPTIONS")


def test_named_composite_cells_declare_their_layout():
    # A named composite type must declare its sub-fields inline: a type that is only an
    # enum string is undeclared, and undeclared internals are an opaque blob to the
    # validator, the query-path generator and the viewer alike.
    # `date` joins the PRIMITIVE set 2026-08-13, beside `timestamp`. It is a
    # scalar string (the validator accepts it on the char branch), so it has no
    # internals to declare and is not the kind of thing this test is about --
    # which is named COMPOSITE cells whose layout would otherwise be opaque.
    # `number_or_text` (2026-11-19, [source numeric is number or text], DID-matlab
    # ded029f4 #510) is a scalar number or one row of text: no internals either.
    named = set(META["$defs"]["field_definition"]["properties"]["type"]["anyOf"][0]["enum"]) - {
        "did_uid", "char", "string", "integer", "double", "matrix", "timestamp",
        "date", "boolean", "structure", "number_or_text"}
    # A nested quantity that names its value class declares its layout THERE
    # ([quantity reference type], Jess Haley 2026-10-27, did-schema #66): the
    # validators expand that class's `value` cell, so the reference is not
    # opaque -- provided the class it names really declares a cell.
    cells = {n: v for n, (_, d) in RECORDS.items()
             for v in [next((x for x in d.get("fields", []) if x["name"] == n), None)]
             if v is not None and v.get("fields")}
    missing = []

    def walk(cls, fields, prefix):
        for f in fields or []:
            path = f"{prefix}.{f['name']}"
            # a choice of value leaves (a list type) is judged by R19
            if isinstance(f["type"], str) and f["type"] in named and not f.get("fields") \
                    and f["type"] not in cells:
                missing.append(f"{cls}:{path} (type {f['type']})")
            walk(cls, f.get("fields"), path)

    for name, (tier, d) in RECORDS.items():
        walk(name, d.get("fields"), name)
    assert not missing, (
        f"named composite cells missing declared sub_fields: {missing[:20]!r}")


def test_dimensioned_cells_carry_source_provenance():
    # Every dimensioned cell keeps the raw input losslessly beside the canonical, so a
    # unit conversion is never destructive. (count/score/ontology_term are the
    # documented exceptions: a count has no dimensional scaling, a score is
    # scale-relative, a term is an identity.)
    exempt = {"count", "score", "ontology_term"}
    # `date` has no unit to convert from: {instant, precision, source_value (the
    # source's text, which the numeric shape plan keeps), approximate} (#73 audit 2
    # D10, the T14 value-cell rule's declared-precision case).
    exempt_classes = {"date"}
    # AND THE AXIS ENTRY, which hoists the triple RATHER THAN DROPPING IT
    # (2026-08-14, AMENDMENT 1 + 2 to the data_body plan). An axis carries
    # `unit`, `source_unit` and `approximate` at the TOP of the entry, shared by
    # whichever value form it uses, and the per-slot `origin`/`spacing`/`values`
    # then carry `value` + `source_value`. Splitting the triple across two levels
    # is the POINT -- one axis has one unit and one approximate flag, and
    # `jMeasureArray` proves the per-element copies were always identical:
    # `m(k) = struct('source_unit', char(unit), ..., 'approximate', false)`.
    # `conditions` is the same shape for the same reason (AMENDMENT 2).
    #
    # KEYED ON THE FIELD NAME, NOT ON AN ENUMERATED LIST OF MOUNTS. This read
    # `{("sampled_body", "axes"), ("statement", "axes")}` and broke the
    # moment `acquisition_epoch.axes` folded into the same entry (2026-08-14,
    # signed addendum sec.5, "ALL THREE AXES DECLARATIONS FOLD INTO THE ONE
    # ENTRY"). A hard-coded pair list needs an edit every time a mount is added
    # -- the maintenance defect the fold exists to remove, reproduced inside a
    # test that guards it.
    #
    # Exempting by NAME is safe only because something else constrains the SHAPE:
    # `test_all_axes_declarations_are_the_one_entry` asserts every `axes`
    # declaration in the tree is the one signed entry. Without that this would be
    # a hole, since any field called `axes` would then skip the triple check.
    # `axes` was renamed `keys` by #73 (item 14). `conditions` joined once
    # AMENDMENT 2 was built (#73 item 23), with the same hoisted descriptors.
    # `method_parameters` (the parameter entry) joined with #73 audit 2 D4: it now has
    # the key / condition entry's shape, unit + source_unit at the top of the entry.
    # Renamed `parameters` on 2026-10-21 (inside the one `method` block,
    # did_v2_method_plan.md); on the standalone `method` class it is a top-level field.
    # `keys` became `covariates` (data_body plan AMENDMENT 6, 2026-10-22): the same
    # hoisted triple, on the entry that now carries the positions.
    hoisted_field_names = {"covariates", "conditions", "parameters"}
    bad = []
    for name, (tier, d) in RECORDS.items():
        if name in exempt_classes:
            continue
        for f in d.get("fields", []):
            t = f["type"]
            if t in exempt or not f.get("fields"):
                continue
            if f["name"] in hoisted_field_names:
                continue
            subs = {sf["name"] for sf in f["fields"]}
            # `source_numeric` is `source_value` renamed, and the old name is
            # removed from the value cells (did_v2_numeric_shape_plan.md [one
            # shape for measured numbers], section 9 step 4, did-schema#346)
            if ("source_unit" in subs or "source_numeric" in subs) and not {
                    "source_unit", "source_numeric", "approximate"} <= subs:
                bad.append(f"{name}.{f['name']} ({t}): {sorted(subs)}")
    assert not bad, f"dimensioned cells missing the source triple: {bad!r}"


def test_no_new_duplicate_field_declarations_in_a_chain():
    # #69's cheap interim, asserted here as well as in CI so a local run catches it.
    #
    # A subclass that redeclares an ancestor's field creates TWO live storage
    # locations for one fact and nothing says which wins. It is invisible by
    # construction: resolvePlacement's collision check fires only within one
    # targetBlock, and the default placement puts ancestor and descendant in
    # DIFFERENT blocks, so the redeclaration never trips it -- and a cross-block
    # duplicate name is checked nowhere else either.
    #
    # A RATCHET, not a zero. Most rows are V1 FIDELITY: NDI's own templates
    # declare a class-block `name` beside `base.name`, and a tombstone that
    # dropped it would stop matching the writer. The fidelity split is DERIVED
    # from schemas/generated/did_v2_ndi_ground_truth.json -- see the tests below, and the
    # tool's docstring for why the hand list it replaced had to go.
    # LOADED BY PATH, not imported. `tools/` has no __init__.py and the package
    # is installed with `pip install -e .`, so `import tools.x` resolves locally
    # (cwd on sys.path) and raises ModuleNotFoundError in CI. Running only
    # `pytest tests/test_veta.py` locally hid it; CI runs the whole suite.
    mod = _load_tool("check_duplicate_field_declarations")

    classes = mod.load_classes()
    assert classes, "no V_eta classes were read -- the check would pass vacuously"
    rows = mod.find_duplicates(classes)
    assert len(rows) <= mod.BASELINE, (
        f"new duplicate field declaration(s): {[(c, f, o) for c, f, o in rows][:20]!r}")
    assert len(rows) == mod.BASELINE, (
        f"BASELINE is stale ({len(rows)} found, baseline {mod.BASELINE}) -- "
        "lower it so the ratchet keeps the ground it won")


def test_duplicate_field_fidelity_split_is_derived_from_the_ground_truth():
    """The V1-FIDELITY split must come from NDI, not from a list beside it.

    THE HAND LIST DRIFTED, in the direction that costs documents: the module
    docstring said "six of the nine rows are V1 FIDELITY" and named
    `stimulus_parameter.name` as the sixth while the set held five and omitted
    it, so a field NDI's own schema declares was filed under "no template forces
    this -- OPEN: which block is authoritative?". Acting on that bucket means
    dropping the field from a PURE PASSTHROUGH tombstone, which leaves it
    undeclared on every real document and quarantines all of them.

    So this asserts the property the list could not have: every V1-FIDELITY
    verdict is RE-DERIVED here, straight out of the ground truth artifact, by
    code that shares nothing with the tool's classifier but the artifact itself.
    """
    mod = _load_tool("check_duplicate_field_declarations")

    classes = mod.load_classes()
    gt_index, gt_stats = mod.load_ground_truth()
    # DENOMINATORS, asserted rather than printed. A missing artifact would make
    # every row NOT-DERIVABLE, and "0 misfiled rows" would be true and vacuous.
    assert gt_stats["present"], (
        f"ground truth artifact not read ({gt_stats['error']}) -- this check "
        "would pass while classifying nothing")
    assert gt_stats["classes"] > 0 and gt_stats["field_names"] > 0, gt_stats
    assert classes, "no V_eta classes were read -- the check would pass vacuously"
    rows = mod.find_duplicates(classes)
    # The tree holds no duplicate row since V2 `base.name` was deleted
    # ([v1 name goes to the class's own name field], [base.name kept until
    # retire classes leave], 2026-11-19). The classifier is tested on rows of
    # each kind built from the v1 truth: did_v1 declares `name` in both base and
    # stimulus_parameter (V1-FIDELITY), and `entity` has no did_v1 class
    # (NOT-DERIVABLE; the row the tree held until 2026-11-19).
    assert rows == [], rows
    rows = [("stimulus_parameter", "name", ("base", "stimulus_parameter")),
            ("entity", "name", ("base", "entity"))]

    classified, _ = mod.classify(rows, gt_index, gt_stats)
    assert {r["derived"] for r in classified} == {mod.V1_FIDELITY, mod.NOT_DERIVABLE}, classified
    assert len(classified) == len(rows)

    # Independent re-derivation: read the raw artifact, not the tool's index.
    with open(mod.GROUND_TRUTH) as fh:
        raw = json.load(fh)
    norm = mod._norm
    v1 = {norm(cn): {norm(f) for f in (e.get("fields") or [])}
          for cn, e in (raw.get("classes") or {}).items()}

    for r in classified:
        declaring = [o for o in r["owners"]
                     if norm(o) in v1 and norm(r["name"]) in v1[norm(o)]]
        unknown = [o for o in r["owners"] if norm(o) not in v1]
        if r["derived"] == mod.V1_FIDELITY:
            assert len(declaring) >= 2, (
                f"{r['leaf']}.{r['name']} is filed V1-FIDELITY but did_v1 "
                f"declares it in {declaring!r}, fewer than two blocks")
        elif r["derived"] == mod.V_ETA_SHADOW:
            assert not unknown and len(declaring) < 2, (
                f"{r['leaf']}.{r['name']} is filed V_eta-SHADOW but "
                f"unknown={unknown!r} declaring={declaring!r}")
        else:
            assert r["derived"] == mod.NOT_DERIVABLE, r
            assert unknown, (
                f"{r['leaf']}.{r['name']} is filed NOT-DERIVABLE but every "
                "declaring class has a did_v1 counterpart -- the ground truth "
                "could have answered it")

    # The row the drift misfiled was stimulus_parameter.name. That class was
    # deleted 2026-10-30 ([one folder, final classes only]; RETIRED_CLASSES in
    # tools/veta_record.py), so the row no longer exists to pin.


def test_duplicate_field_overrides_cannot_outvote_ndi_and_cannot_go_stale():
    """The hand list survives only as a NOT-DERIVABLE override, and a dead one fails.

    Both halves matter, and for opposite reasons. An override that could
    overrule the artifact would reintroduce the drift under a new name; an
    override nobody uses is an exception nobody is checking, which is exactly
    how the old list went wrong -- by omission, silently, for two days.
    """
    mod = _load_tool("check_duplicate_field_declarations")

    classes = mod.load_classes()
    gt_index, gt_stats = mod.load_ground_truth()
    assert gt_stats["present"], gt_stats
    rows = mod.find_duplicates(classes)

    # The tree may hold no derivable row (the last, stimulus_parameter.name,
    # left with its class on 2026-10-30). The override mechanics are tested on
    # that row, built from the v1 truth: did_v1 declares `name` in both base and
    # stimulus_parameter, so the ground truth answers it.
    if not any(r["derived"] != mod.NOT_DERIVABLE
               for r in mod.classify(rows, gt_index, gt_stats)[0]):
        rows = rows + [("stimulus_parameter", "name", ("base", "stimulus_parameter"))]
    # Nor any NOT-DERIVABLE row since V2 `base.name` was deleted (2026-11-19,
    # [v1 name goes to the class's own name field]): the four were a class's
    # own `name` beside it. `entity` has no did_v1 class, so its former row is
    # one the ground truth cannot answer.
    if not any(r["derived"] == mod.NOT_DERIVABLE
               for r in mod.classify(rows, gt_index, gt_stats)[0]):
        rows = rows + [("entity", "name", ("base", "entity"))]
    derivable = [r for r in mod.classify(rows, gt_index, gt_stats)[0]
                 if r["derived"] != mod.NOT_DERIVABLE]
    undecided = [r for r in mod.classify(rows, gt_index, gt_stats)[0]
                 if r["derived"] == mod.NOT_DERIVABLE]
    assert derivable and undecided, (
        "this test needs one row of each kind to mean anything; got "
        f"{len(derivable)} derivable, {len(undecided)} not")

    # 1. An override on a row the artifact ANSWERS is refused, and the reported
    #    bucket stays the derived one -- NDI wins, the hand entry loses.
    victim = (derivable[0]["leaf"], derivable[0]["name"])
    wrong = mod.V_ETA_SHADOW if derivable[0]["derived"] == mod.V1_FIDELITY \
        else mod.V1_FIDELITY
    out, ovr = mod.classify(rows, gt_index, gt_stats,
                            {victim: (wrong, "a hand claim contradicting NDI")})
    got = next(r for r in out if (r["leaf"], r["name"]) == victim)
    assert victim in ovr["refused"], ovr
    assert got["bucket"] == got["derived"] != wrong, got

    # 2. An override on a NOT-DERIVABLE row applies.
    target = (undecided[0]["leaf"], undecided[0]["name"])
    out, ovr = mod.classify(rows, gt_index, gt_stats,
                            {target: (mod.V1_FIDELITY, "renamed from a v1 source")})
    got = next(r for r in out if (r["leaf"], r["name"]) == target)
    assert target in ovr["used"] and got["bucket"] == mod.V1_FIDELITY, (got, ovr)

    # 3. An override matching no row is reported unused...
    _, ovr = mod.classify(rows, gt_index, gt_stats,
                          {("no_such_class", "no_such_field"): (mod.V1_FIDELITY, "x")})
    assert ovr["unused"] == [("no_such_class", "no_such_field")], ovr

    # 4. ...and unused or refused overrides FAIL the tool, with or without
    #    --enforce. Driven through main() so the exit code is the thing tested.
    real = mod.OVERRIDES
    try:
        for bad, label in ((({("no_such_class", "no_such_field"):
                              (mod.V1_FIDELITY, "stale")}), "unused"),
                           (({victim: (wrong, "contradicts NDI")}), "refused")):
            mod.OVERRIDES = bad
            for argv in ([], ["--enforce"]):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = mod.main(argv)
                assert code == 1, (
                    f"a {label} override exited {code} with argv={argv!r} -- a "
                    "silent stale exception is the defect this replaces")
                assert "FAIL:" in buf.getvalue(), buf.getvalue()
    finally:
        mod.OVERRIDES = real

    # 5. And the committed set is clean under the real overrides.
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        assert mod.main(["--enforce"]) == 0, buf.getvalue()


def test_ndi_schema_documents_are_all_read():
    """The ground truth reads NDI's SCHEMA documents, not just its templates -- and
    says how many, in what shape, and how many it could not parse.

    THREE WAYS THIS SWEEP SILENTLY READ NOTHING, all found on 2026-08-09:

    1. It did not read schema_documents at all. A dependency can be declared in the
       schema and NOT in the template -- `syncgraph.json` has `depends_on: []` while
       `syncgraph_schema.json` declares `syncrule_id` -- so V_eta was reported as
       inventing an edge it had declared correctly.

    2. Schema documents key the class as `classname`, not the template's
       `document_class.class_name`. Reading the template spelling matched nothing
       and returned a clean empty dict.

    3. FIVE of the 89 files are JSON Schema draft 2019-09, not the flat shape, with
       dependency names as `const` under properties.depends_on.items[]. They are the
       whole `vhlab_voltage2firingrate` family -- whose WRITER is in no repository we
       have, so this schema is the only ground truth that exists for it. Skipping
       them made `binnedspikeratevm.sorting_parameters_id` read as a DID invention.

    And two files are not valid JSON at all: `"parameters": [-Inf,Inf,0]` is MATLAB,
    not JSON, so a strict parse threw away both files INCLUDING their well-formed
    depends_on blocks. One of them is `valid_interval`, an UNVERIFIED coverage row.
    """
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_ndi_ground_truth.json")) as fh:
        gt = json.load(fh)
    scan = gt["summary"].get("ndi_schema_document_scan")
    assert scan, "no denominator for the schema-document sweep"
    assert scan["files"] > 80, (
        f"only {scan['files']} schema document(s) read -- "
        "the sweep is not finding NDI's set")
    assert scan["json_schema_form"] >= 5, (
        "the JSON Schema-shaped documents are being skipped again "
        f"({scan['json_schema_form']} found)")
    assert scan["unparseable"] == 0, (
        f"{scan['unparseable']} schema document(s) could not be parsed; the "
        "MATLAB -Inf fallback has stopped working or NDI has a new malformation")

    classes = gt["classes"]
    # positive controls, one per failure mode above
    assert "syncrule_id" in classes["syncgraph"]["depends_on"], \
        "schema-only dependency lost: syncgraph declares syncrule_id in its schema"
    assert "sorting_parameters_id" in classes["binnedspikeratevm"]["depends_on"], \
        "JSON Schema-shaped document lost: binnedspikeratevm declares this"
    assert "element_id" in classes["valid_interval"]["depends_on"], \
        "the -Inf fallback is not working: valid_interval_schema.json declares this"


# ---------------------------------------------------------------------------
# The per-class decisions artifact (schemas/generated/did_v2_decisions.json). Until
# 2026-10-21 it held decision FAMILIES; each class now cites its own decision
# line (tools/decision_citations.py).
#
# WHY IT IS TESTED HERE. The board's own staleness check proves the file is
# REGENERATED; these prove it is USABLE -- that the viewer's join key exists,
# that a class has one record, and above all that "decided" is never asserted
# without a decision line. That last one is the whole point of the artifact:
# it carries a `decided` state into a UI, so a bug that
# set it wrongly would launder a proposal into a decision on a screen, one step
# further from the plan document than the board ever was.
# ---------------------------------------------------------------------------

DECISIONS = os.path.join(REPO_ROOT, "schemas", "generated", "did_v2_decisions.json")


def _decisions():
    with open(DECISIONS) as fh:
        return json.load(fh)


def test_decisions_artifact_exists_and_covers_every_open_class():
    dec = _decisions()
    with open(os.path.join(REPO_ROOT, "schemas", "generated", "index.json")) as fh:
        idx = json.load(fh)
    open_classes = {s["class_name"] for s in idx["schemas"]
                    if s.get("disposition") == "in_progress"}
    recs = dec["by_class"]
    missing = sorted(c for c in open_classes if c not in recs or not recs[c]["open"])
    assert not missing, (
        f"in_progress classes with no decision record: {missing}. An open "
        "class nobody tracks is the failure the status board exists to prevent.")
    # The denominator, asserted rather than assumed: the artifact must agree
    # with its own records (in_progress plus retire-with-no-plan).
    assert dec["summary"]["open_classes"] == sum(1 for r in recs.values() if r["open"])
    assert dec["summary"]["open_classes"] >= len(open_classes)


def test_each_class_has_exactly_one_decision_record():
    # REPLACES test_no_class_is_claimed_by_two_families (2026-10-21). The
    # families are gone; a class now carries its own record, keyed by its name.
    dec = _decisions()
    assert len(dec["by_class"]) == dec["summary"]["classes"] > 0, (
        "no decision records, or the summary disagrees with them")
    for name, rec in dec["by_class"].items():
        assert rec["class_name"] == name, (name, rec["class_name"])


def _doc_path(document):
    """A cited document: the unique docs/**/<name> for a bare name, else a
    path from the repo root ([markdown cleanup and rename] part (5))."""
    import sys
    sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
    import doc_paths
    return doc_paths.resolve(document) or os.path.join(
        REPO_ROOT, "docs", document)


def _decision_line_at(document, line):
    path = _doc_path(document)
    with open(path) as fh:
        return fh.read().splitlines()[line - 1].lstrip()


def test_decided_is_never_asserted_without_a_decision_line():
    # INVERTS test_signed_is_never_asserted_without_a_signoff_line for the
    # per-class record (2026-10-21). "decided" must point at a line that IS a
    # decision line -- read here from the file, not from the tool's parser.
    n = 0
    for name, rec in _decisions()["by_class"].items():
        if rec["state"] == "decided":
            n += 1
            where = rec["decided_in"]
            assert where and where["document"] and where["line"], name
            text = _decision_line_at(where["document"], where["line"])
            assert (text.startswith("TEAM-SIGN-OFF")
                    or re.match(r"(?:[-*>]\s+)?(?:\*\*)?Decided by "
                                r"(?:Jess Haley|Steve Van Hooser), "
                                r"\d{4}-\d{2}-\d{2} \[[^\]]+\]", text)), (
                f"{name} is marked decided at {where['document']}:{where['line']}, "
                f"which is not a decision line: {text[:80]!r}")
            assert rec["decision"], f"{name} is decided with no decision text"
            assert any(c["resolved"] for c in rec["citations"]), name
        else:
            assert rec["state"] == "proposed (not decided)", (name, rec["state"])
            assert rec["decided_in"] is None and rec["decision"] is None, name
            assert not any(c["resolved"] for c in rec["citations"]), name
    assert n, "no class is decided -- the check above checked nothing"


def test_every_cited_document_exists():
    recs = _decisions()["by_class"]
    cites = [c for r in recs.values() for c in r["citations"]]
    assert cites, "no citations -- this sweep would check nothing"
    for c in cites:
        doc = c["document"]
        path = _doc_path(doc)
        assert os.path.exists(path), (
            f"a citation names {doc}, which does not exist -- the viewer "
            "renders that path as the place the decision is recorded.")


def test_the_viewer_actually_syncs_the_decisions_artifact():
    # A generated artifact nobody copies into the app is a file that changes
    # nothing. The coverage ledger had this wiring; the decisions did not, and
    # the deploy workflow's path filter needed the same explicit line because
    # `schemas/V_*/**` does not match a file sitting directly under schemas/.
    with open(os.path.join(REPO_ROOT, "web", "scripts", "sync-schemas.mjs")) as fh:
        sync = fh.read()
    assert "did_v2_decisions.json" in sync
    assert "decisions.json" in sync
    with open(os.path.join(
            REPO_ROOT, ".github", "workflows", "deploy-web.yml")) as fh:
        deploy = fh.read()
    # Since [schema folders by family] the decisions are
    # schemas/generated/did_v2_decisions.json, and one recursive pattern
    # covers every path under schemas/.
    assert '"schemas/**"' in deploy, (
        "deploy-web.yml will not redeploy when the decisions change")


def test_target_source_distinguishes_emitted_from_passthrough():
    """The ledger must not assert `X -> X` for a class no migrator touches.

    The fallback used to be `targets = [vname]` with the comment
    "passthrough/rename: same-name class is the target" -- an ASSERTION wearing
    the clothes of an observation. 34 of 102 rows had no curated entry, and 15
    of those carry a SIGNED decision naming a DIFFERENT target, so the ledger
    was quietly contradicting the plan documents. Same shape as the old
    "dissolved (rename/decompose)" label on 32 rows: a default that reads as a
    finding.
    """
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_coverage_ledger.json")) as fh:
        rows = json.load(fh)["rows"]
    assert rows, "empty ledger -- the sweep is broken"
    for r in rows:
        assert r["target_source"] in (
            "emitted", "decided", "uncurated", "passthrough", "unknown"), (
            f"{r['v1_class']} has target_source {r['target_source']!r}")
        # a passthrough names exactly the same-name class and nothing else
        if r["target_source"] == "passthrough":
            assert r["targets"] == [r["veta_class"]], (
                f"{r['v1_class']} is a passthrough but names targets "
                f"{r['targets']} rather than its own V_eta class")
            assert not r["migrator"], (
                f"{r['v1_class']} has a migrator yet is labelled a passthrough. "
                "A migrator with no curated entry is `uncurated`, not a "
                "passthrough -- this exact case (control_stimulus_ids) is what "
                "caught the first draft of this split.")
    # The denominator, so a sweep that silently stopped classifying is visible.
    kinds = {k: sum(1 for r in rows if r["target_source"] == k)
             for k in ("emitted", "decided", "uncurated", "passthrough", "unknown")}
    # This equality is the denominator, and it EARNED its keep on 2026-08-10:
    # adding the `decided` state moved 31 rows out of the four names listed here,
    # and the sum caught it immediately -- 71 != 102 -- where the per-row
    # membership assertion above had already been widened and passed. A tally
    # that only counts the states it knows about would have reported a clean
    # sweep over two thirds of the ledger.
    assert sum(kinds.values()) == len(rows), (
        f'{sum(kinds.values())} rows classified out of {len(rows)} -- a state is missing from this tally')
    assert kinds["emitted"] > 0 and kinds["passthrough"] > 0


def test_no_passthrough_row_claims_a_migrator_emits_it():
    """Every curated (`emitted`) row must really have a migrator or a second pass.

    Catches the inverse mistake: marking a row emitted because a decision says
    so, which would make the ledger claim a migration nobody wrote -- the mirror
    of the bug this split fixes, and the reason the decided target is NOT
    written into the curated map.

    IT FIRED FOR REAL on 2026-08-10, when 28 per-class accounts were written for
    classes whose families are signed but unbuilt. Merely ADDING a curated entry
    flipped each row to `emitted` -- exactly the false claim above, since no
    migrator produces any of them. The fix was not to relax this assertion but to
    give coverage.py a fifth state, `decided`, for an entry that records a signed
    disposition while claiming no emission. This test still holds `emitted` to its
    full meaning; the sibling below holds `decided` to its own.
    """
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_coverage_ledger.json")) as fh:
        rows = json.load(fh)["rows"]
    assert sum(1 for r in rows if r["target_source"] == "emitted") > 0, (
        "no emitted rows -- this sweep would check nothing")
    for r in rows:
        if r["target_source"] == "emitted":
            assert r["migrator"] or r["second_pass"] or r["carried"], (
                f"{r['v1_class']} is marked emitted but no migrator, second "
                "pass or carried class backs it")


def test_decided_rows_record_a_disposition_without_claiming_a_migration():
    """`decided` means signed-and-unbuilt, and must not drift into either neighbour.

    Two ways the state could rot, so both are asserted. It must not absorb rows a
    migrator DOES implement -- that is `emitted`, and keeping them apart is the
    entire point. And it must not become a bucket for rows with no recorded
    account -- that is `passthrough` or `unknown`; every `decided` row has to
    carry the prose that justifies the label.
    """
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_coverage_ledger.json")) as fh:
        rows = json.load(fh)["rows"]
    decided = [r for r in rows if r["target_source"] == "decided"]
    assert decided, "no decided rows -- this sweep would check nothing"
    for r in decided:
        assert not r["targets"], (
            f"{r['v1_class']} is `decided` but names emitted targets -- if a "
            "migrator produces them the row is `emitted`")
        assert (r.get("how") or "").strip(), (
            f"{r['v1_class']} is `decided` with no `how` -- the label claims an "
            "account exists, so one must")


def test_uncurated_stays_at_zero():
    """RATCHET at 0: every migrator must have a curated target entry.

    `uncurated` means a migrator runs and nothing records what it emits. All
    five that existed (control_stimulus_ids, image, measurement,
    kilosort_clusters, kiasort_clusters) were closed by reading the migrators,
    so the honest guard is now that the count cannot climb back up -- adding a
    migrator without a curated row is a deliberate act that has to move this
    baseline.

    A RATCHET RATHER THAN THE PROPERTY TEST IT REPLACES. That test asserted
    "every uncurated row has a migrator" and, at zero rows, passed while
    checking nothing -- indistinguishable from a test that verified something.
    Same defect as a census reporting 0 while reading no documents.
    """
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_coverage_ledger.json")) as fh:
        rows = json.load(fh)["rows"]
    unc = sorted(r["v1_class"] for r in rows if r["target_source"] == "uncurated")
    assert unc == [], (
        f"{len(unc)} migrator(s) with no entry in did_v2_migration_targets.json: "
        f"{unc}. The ledger cannot say what they emit, so it says nothing -- add "
        "the row by READING THE MIGRATOR, never by copying what a plan intends.")
    # the denominator, so a sweep that silently stopped classifying is visible
    assert len(rows) > 0 and any(r["target_source"] == "emitted" for r in rows)


# ---------------------------------------------------------------------------
# #32 binding governance, increment 1 (team decision 2026-08-10: "preferred
# first, strength on the field", then "C for now" -- strength only, no
# admissible set named yet).
# ---------------------------------------------------------------------------

_PIVOT_BINDINGS = [
    ("statement", "variable"),
    # the bound term inside the `method` block since 2026-10-21 (did_v2_method_plan.md)
    ("interaction", "method.term"),
    ("purpose", "purpose"),   # interaction_purpose until [purpose renamed now]
]


def _pivot_field(d, dotted):
    """The field at a dotted path (`method.term`), or None."""
    fields, hit = d["fields"], None
    for part in dotted.split("."):
        hit = next((f for f in fields if f["name"] == part), None)
        if hit is None:
            return None
        fields = hit.get("fields") or []
    return hit


# The strength each pivot binding is at. `statement.variable` moved to
# `required` under Jess Haley's decision of 2026-12-01 (did_v2_go_forward_class_audit.md
# [every variable binding required]), after every bound variable slot was
# measured on the corpora; `method.term` and `purpose` are not variables and
# stay `preferred`.
_PIVOT_STRENGTH = {
    ("statement", "variable"): "required",
    ("interaction", "method.term"): "preferred",
    ("purpose", "purpose"): "preferred",
}


def test_the_three_pivot_fields_are_bound_at_their_decided_strength():
    """`term.value` resolves keyed_by `variable`, so the key deciding what every
    term value may be must itself be governed. All three carried
    `constraints = {}` until this landed."""
    assert set(_PIVOT_STRENGTH) == set(_PIVOT_BINDINGS)
    for cls, fname in _PIVOT_BINDINGS:
        _tier, d = RECORDS[cls]
        hit = _pivot_field(d, fname)
        assert hit, f"{cls} declares no field {fname!r}"
        b = (hit.get("constraints") or {}).get("binding")
        assert b, f"{cls}.{fname} carries no binding"
        want = _PIVOT_STRENGTH[(cls, fname)]
        assert b["strength"] == want, (
            f"{cls}.{fname} is {b['strength']!r}, not {want!r}. A move to "
            "`required` is set only after a corpus has measured how many real "
            "documents would fail it -- flipping blind on a 0-quarantine gate is "
            "what produced 2,484 corpus-B quarantines.")


def test_the_pivot_bindings_name_no_admissible_set_yet():
    """Still option C on the SET, and now a shape rule alongside it.

    THIS TEST DID ITS JOB AND WAS THEN AMENDED, which is the only honest way to
    record it. It asserted `set(b) == {"strength"}` -- a deliberate tripwire so
    that any growth of these three bindings had to be argued for -- and #32
    increment 2 tripped it by adding `node_form: curie`. The tripwire is kept,
    narrowed to what it was actually protecting: NO ADMISSIBLE SET may appear
    here by guesswork.

    The distinction the amendment turns on:

      an admissible SET  says which terms are allowed. Undecided for these
                         three, and undecidable in this repository -- the
                         candidate set for `variable` is NDIC.txt, which moved
                         to VH-Lab/ndi-ontology-matlab (commit 2c19bf24c).
                         Inventing a root node here would be the fabrication
                         the ground-truth track exists to remove.
      a SHAPE rule       says the value must be a term REFERENCE at all -- a
                         well-formed CURIE. It picks no vocabulary, so it
                         cannot be a wrong guess about one, and it is
                         checkable with nothing loaded.

    So `ontology` / `root_node` / `values` / `keyed_by` / `term_set` remain
    forbidden and `node_form` is admitted, by name.
    """
    forbidden = {"ontology", "root_node", "values", "keyed_by", "term_set",
                 "vocabulary", "root", "source"}
    for cls, fname in _PIVOT_BINDINGS:
        _tier, d = RECORDS[cls]
        fld = _pivot_field(d, fname)
        b = fld["constraints"]["binding"]
        assert set(b) == {"strength", "node_form"}, (
            f"{cls}.{fname} binding grew keys {sorted(set(b) - {'strength', 'node_form'})}. "
            "Naming an admissible set is a separate decision (option A or B).")
        assert not (set(b) & forbidden), (cls, fname, sorted(set(b) & forbidden))
        assert b["node_form"] == "curie", (cls, fname, b)


def test_statement_variable_is_required_and_every_registry_row_has_a_node():
    """WHY `required` is not affordable, stated as evidence rather than caution.

    Until 2026-09-22 EVERY row in `subject_statement_bindings` carried
    `"variable": {"node": "", "name": "..."}` -- an empty node -- and this test
    asserted the invariant across the whole list. That was positive evidence
    that a `required` node_form binding would reject the very file that defines
    the vocabulary, and it is why the DID-matlab validator
    (did2.schema.cache/checkBinding) rejects only on `required` and ships
    behind a switch that is disarmed by default.

    #120 added the FIRST row with a real CURIE (NCIT:C16608 "gene expression",
    the pyramid observation), so the whole-list invariant is now false. The
    argument for `preferred` is UNCHANGED, though: five of the six registry
    rows still carry an empty node, and a `required` binding on the field
    would still reject the file it lives in. The question the earlier
    invariant deferred -- "when can we tighten to required?" -- reopens the
    moment EVERY row carries a real CURIE, not the moment ONE does; until
    then, `preferred` is the honest strength and this test just pins that.

    RULE: at least one bound-variable row must still carry an empty node
    (i.e. some pivot variable still lacks a resolvable CURIE), which is the
    concrete evidence that `required` would reject a real file. If someone
    fills every node in, this test fails and says to re-examine the strength
    -- which is the moment the question should be reopened.
    """
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    rows = reg["subject_statement_bindings"]
    assert rows, "no rows -- this test would verify nothing"
    # THE TRIPWIRE FIRED ON 2026-10-21. Jess Haley's binding-variable decision
    # gave the last eight rows a registered term, so every row now carries a
    # real CURIE and the evidence above ("`required` would reject the registry
    # file itself") is gone. Re-examining the strength is a TEAM decision that
    # has not been made, and it needs a corpus measurement first, so this test
    # now pins the two facts side by side instead of failing: every row has a
    # node, AND the strength is still `preferred`. Whoever changes either one
    # changes this test and says why.
    # CHANGED 2026-12-03: the strength is now `required`, by Jess Haley's
    # decision of 2026-12-01 (did_v2_go_forward_class_audit.md [every variable
    # binding required]), on the corpus measurement this test asked for (every
    # bound variable slot that holds entries reads 0 empty-node and 0
    # unregistered on all six corpora). The other fact still holds: every
    # registry row keeps its node, so `required` does not reject the file.
    without_node = [r["variable"].get("name") for r in rows
                    if not r["variable"].get("node")]
    assert without_node == [], (
        f"{len(without_node)} binding variable row(s) lost their node: {without_node}")
    stmt = _load(SP.class_path("statement"))
    var = next(f for f in stmt["fields"] if f["name"] == "variable")
    binding = var["constraints"]["binding"]
    assert binding.get("strength") == "required", (
        "statement.variable's strength is not `required`, the strength Jess Haley "
        "decided on 2026-12-01 [every variable binding required]. A change is a "
        "team decision measured on a corpus. Record it here.")


def test_field_and_registry_strengths_agree():
    """Strength is authoritative ON THE FIELD (team, 2026-08-10) -- and three
    facts are nonetheless stored twice.

    dataset.accessibility / ethics_assessment / experimental_approach state
    their strength both in the field constraint and in the registry's
    entity_field_bindings. They agree today, but nothing checked them against
    each other, so they agreed by coincidence. This makes it by construction.
    """
    # NOT in RECORDS: the registry is a meta file with no `document_class`, so
    # it is not a schema record. Load it by path.
    with open(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json")) as fh:
        reg = json.load(fh)
    efb = {(r["class"], r["field"]): r.get("strength")
           for r in reg["entity_field_bindings"]}
    assert efb, "no entity_field_bindings rows -- this check would verify nothing"
    checked = 0
    for (cls, fname), reg_strength in efb.items():
        _t, d = RECORDS[cls]
        hit = [f for f in d["fields"] if f["name"] == fname]
        assert hit, f"registry names {cls}.{fname}, which the schema does not declare"
        b = (hit[0].get("constraints") or {}).get("binding") or {}
        assert b.get("strength") == reg_strength, (
            f"{cls}.{fname}: field says {b.get('strength')!r}, registry says "
            f"{reg_strength!r}. The FIELD is authoritative; update the registry "
            "row to match, or drop it.")
        checked += 1
    assert checked == len(efb)


# ---------------------------------------------------------------------------
# #67 -- the did_clocktype vocabulary: 9 NDI clocktypes -> 4 staged ontology terms
# ---------------------------------------------------------------------------
#
# GROUND TRUTH, and it is NOT derived from anything on the DID side. Read from
# NDI-matlab origin/main:
#
#   $ git show origin/main:src/ndi/+ndi/+time/clocktype.m
#     switch type
#       case {'utc','approx_utc','exp_global_time','approx_exp_global_time',...
#             'dev_global_time', 'approx_dev_global_time', 'dev_local_time', ...
#             'no_time','inherited'}
#
# Transcribed here because CI does not have NDI-matlab checked out;
# test_ndi_clocktype_transcription_matches_ndi re-reads the real file and fails
# loudly whenever the repo IS present, so this constant cannot rot unnoticed.
NDI_CLOCKTYPES = {
    "utc", "approx_utc", "exp_global_time", "approx_exp_global_time",
    "dev_global_time", "approx_dev_global_time", "dev_local_time",
    "no_time", "inherited",
}

# The FOUR the signed walkthrough keeps (did_v2_time_reference_model_plan.md:468,
# TEAM-SIGN-OFF [time_reference] 2026-08-08, CHANGE 3 + CHANGE 4).
DID_CLOCKTYPE_TERMS = ["utc", "dev_local_time", "dev_global_time", "exp_global_time"]
# [clock terms get nodes] / [census terms] T4 (Jess Haley, 2026-10-26): each
# stored value is the registered term, node and label (empty-ontology 25188df).
DID_CLOCKTYPE_NODES = {
    "utc": ("wikidata:Q1536", "UTC"),
    "dev_local_time": ("EMPTY:0000403", "device local time"),
    "dev_global_time": ("EMPTY:0000404", "device global time"),
    "exp_global_time": ("EMPTY:0000405", "experiment global time"),
}

# Every field that carries the vocabulary. Gate 1 of the clock-alignment sign-off
# says clock_alignment_configuration.clock "must use the same four" as the time
# model -- so both are listed and the test compares them to each other, not each
# to a separate expectation.
# 2026-12-02 ([old time classes retire as the new value lands], Jess Haley):
# relative_time_reference left with its `value.clock`, and a time carries no
# clock term ([time readings have no clock term]); the four terms stay
# registered and clock_alignment_configuration.clock is the one carrier left.
_CLOCKTYPE_FIELDS = [
    ("clock_alignment_configuration", ("clock",)),
]


def _field_at(record, path):
    fields = record["fields"]
    node = None
    for name in path:
        hit = [f for f in fields if f["name"] == name]
        assert hit, f"no field {name!r} in {[f['name'] for f in fields]}"
        node = hit[0]
        fields = node.get("fields", [])
    return node


def test_did_clocktype_partitions_ndi_nine():
    """The four kept terms are a real subset of NDI's nine, and the five dropped
    ones are dropped for the reasons the sign-off gives -- not by accident.

    This is the check that a test written from the build script's own premise
    would miss: it starts from NDI's list, not from ours.
    """
    kept = set(DID_CLOCKTYPE_TERMS)
    assert len(DID_CLOCKTYPE_TERMS) == 4, DID_CLOCKTYPE_TERMS
    assert kept <= NDI_CLOCKTYPES, sorted(kept - NDI_CLOCKTYPES)
    dropped = NDI_CLOCKTYPES - kept
    assert dropped == {
        # CHANGE 4: the approx_ prefix de-encodes to time_reference.clock_tolerance
        # { seconds: 5 }. It must NOT fold into a boolean -- the five seconds would
        # be lost.
        "approx_utc", "approx_exp_global_time", "approx_dev_global_time",
        # CHANGE 4: an epoch_clock asserting "this thing keeps no time". V_eta's
        # translation is NO TIMES => NO REFERENCE: no document, not a value.
        "no_time",
        # CHANGE 4: a resolution instruction; `relative_to` already IS that
        # pointer and can name WHICH device. Recorded in the plan as an
        # ABSENCE-BASED call awaiting a corpus check, so it is left UNMINTED
        # rather than declared nonexistent.
        "inherited",
    }, sorted(dropped)


def test_ndi_clocktype_transcription_matches_ndi():
    """Re-read NDI's own clocktype.m when the repo is present, so NDI_CLOCKTYPES
    above cannot silently drift from the source it claims to quote.

    SKIPPED in CI (no NDI-matlab checkout). That is a real limitation, stated
    rather than papered over: in CI the constant is a transcription and nothing
    more.
    """
    import re
    import subprocess
    ndi = os.environ.get("NDI_MATLAB_PATH", "/home/user/NDI-matlab")
    if not os.path.isdir(os.path.join(ndi, ".git")):
        pytest.skip(f"NDI-matlab not checked out at {ndi}")
    # NDI `origin/main` at the LOCKED sha (tools/sibling_lock.json), like
    # every tool that reads it.
    rev = _load_tool("sibling_lock").main_refs("NDI-matlab")[0][1]
    try:
        src = subprocess.run(
            ["git", "show", f"{rev}:src/ndi/+ndi/+time/clocktype.m"],
            cwd=ndi, capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        pytest.skip(f"cannot read clocktype.m from origin/main ({rev}): {exc}")
    # the `case {...}` list inside setclocktype() is the authority: the docstring
    # tables are prose and could disagree with the code.
    m = re.search(r"case \{('.*?')\}\s*\n", src, re.DOTALL)
    assert m, "clocktype.m no longer has a `case {...}` validity list -- re-read it"
    found = set(re.findall(r"'([a-z_]+)'", m.group(1)))
    assert found == NDI_CLOCKTYPES, (
        f"NDI_CLOCKTYPES is stale. clocktype.m now validates {sorted(found)}; "
        f"the constant says {sorted(NDI_CLOCKTYPES)}")


def test_clock_fields_are_ontology_terms_bound_to_the_same_four():
    """#67 CHANGE 3: `clock` is an ontology_term, not a bare char -- `relation`
    beside it already is one and `variable` is one everywhere.

    Both carriers share ONE binding, which is what gate 1 of the clock-alignment
    sign-off actually asks for; asserting each against its own copy of the list
    would let them drift apart while both tests stayed green.
    """
    seen = []
    for cls, path in _CLOCKTYPE_FIELDS:
        assert cls in RECORDS, f"{cls} is not in the built schema set"
        _tier, d = RECORDS[cls]
        fld = _field_at(d, path)
        where = cls + "." + ".".join(path)
        assert fld["type"] == "ontology_term", f"{where} is {fld['type']!r}"
        # the named-type expansion must have given it the {node, name} cell
        assert [f["name"] for f in fld.get("fields", [])] == ["node", "name"], where
        assert fld["blank_value"] == {"node": "", "name": ""}, where
        b = fld["constraints"]["binding"]
        assert b["root"] == "did_clocktype", where
        assert b["strength"] == "required", where
        # values are NodeRefs, not bare strings -- the field is a {node, name}
        # cell, so a bare "utc" cannot say which half it is. Same rule the
        # registry already states (test_subject_statement_bindings_well_formed).
        assert [v["name"] for v in b["values"]] == [DID_CLOCKTYPE_NODES[t][1] for t in DID_CLOCKTYPE_TERMS], where
        assert all(set(v) == {"node", "name"} for v in b["values"]), where
        # maxLength was a char-cell constraint and has no meaning on a NodeRef
        assert "maxLength" not in fld["constraints"], where
        seen.append(b)
    assert len(seen) == len(_CLOCKTYPE_FIELDS) == 1
    assert all(b == seen[0] for b in seen), (
        "the did_clocktype carriers have diverged; gate 1 of the "
        "clock-alignment sign-off requires the SAME four")
    assert "relative_time_reference" not in RECORDS


def test_clocktype_nodes_are_the_registered_terms():
    """INVERTED 2026-10-31 ([clock terms get nodes], built by did-schema after
    DID-matlab f510a050 (#314) and NDI-matlab 86038a21 (#1106) compare clock
    nodes). The nodes are no longer EMPTY: [census terms] T4 decided utc ->
    wikidata:Q1536 and minted EMPTY:0000403-0000405 (empty-ontology 25188df),
    registered in did_v2_term_registry.json. What this test used to say, kept
    for the record: the nodes were EMPTY deliberately.

    An NDI-side CURIE would be `NDIC:<identifier>` (NDI writes
    ['NDIC:' int2str(item.Identifier)] in +setup/+conv/+marder/
    temptable2stimulusparameters.m:25 and +setup/+stimulus/+vhlab/
    add_stimulus_approach.m:51). The table those identifiers come from,
    ndi_common/controlled_vocabulary/NDIC.txt, was removed from NDI-matlab in
    commit 2c19bf24c ("moved to ndi-ontology-matlab") and its last in-tree
    revision holds no clock terms. So there is no authority in scope that can
    assign one, and an invented integer would be a fabricated CURIE.

    This test exists so that when the nodes ARE minted, the minting is a
    deliberate edit with a real source -- not a value that appeared.
    """
    checked = 0
    for cls, path in _CLOCKTYPE_FIELDS:
        _tier, d = RECORDS[cls]
        b = _field_at(d, path)["constraints"]["binding"]
        assert len(b["values"]) == 4, cls
        assert [(v["node"], v["name"]) for v in b["values"]] == [
            DID_CLOCKTYPE_NODES[t] for t in DID_CLOCKTYPE_TERMS], cls
        checked += len(b["values"])
    assert checked == 4, (
        f"expected 4 nodes (4 terms x 1 carrier since 2026-12-02); inspected {checked}")


def test_retiring_epoch_clock_fields_untouched_by_67():
    """RETIRED 2026-09-25 (#65 increment 3b). This guarded the still-minted
    `epoch_bounded_reference.epoch_clock` (NDI's nine clock types, char) against
    being narrowed while emitters wrote it. The class is now deleted schema-first
    by team decision, so there is nothing left to guard; what remains checkable is
    that no epoch reference class survives."""
    for cls in ("epoch_relative_reference", "epoch_bounded_reference"):
        assert cls not in RECORDS, f"{cls} came back; the #65 collapse deleted it"


def test_no_list_valued_field_is_typed_char():
    """A `char` field that is not scalar CANNOT validate, so it must not exist.

    +did2/+schema/cache.m:965-970 accepts only a char array or a SCALAR string
    for `char`; the `string` branch (cache.m:971-1001) is the one written to
    accept the cell-of-chars MATLAB's jsondecode produces from a JSON array. So
    `type: char` + `mustBeScalar: false` is a contradiction the schema can state
    and the validator can only reject -- every real multi-valued document
    quarantines on `did2:validation:typeMismatch`.

    THREE FIELDS HELD THIS SHAPE until 2026-08-10 -- `epoch_file_pattern`'s two
    pattern lists and `strain.synonym` -- and none had been exercised, because no
    migrator emitted any of them yet. It was found by an agent writing the
    filenavigator fold, which would have been the first thing to hit it.

    A ZERO, not a ratchet: there is no legitimate instance of this combination.
    """
    bad = []

    def walk(cls, fields, prefix=""):
        for f in fields:
            if f.get("type") == "char" and f.get("mustBeScalar") is False:
                bad.append((cls, prefix + f["name"]))
            for sub in f.get("fields") or []:
                walk(cls, [sub], prefix + f["name"] + ".")

    seen = 0
    for cls, (_tier, body) in RECORDS.items():
        seen += 1
        walk(cls, body.get("fields", []))
    assert seen > 0, "no classes read -- this sweep would pass vacuously"
    assert not bad, (
        f"list-valued fields typed `char` cannot validate; use `string`: {bad!r}")


def test_sampled_body_axes_now_has_the_coordinate_slot_ngrid_needs():
    """INVERTED 2026-08-14. This asserted the slot does NOT exist; it does now.

    THE TRIPWIRE WORKED, and that is worth recording before the assertion is
    changed. The old test was written as #47's GUARD 2 made executable: the ngrid
    fold refuses a document carrying explicit coordinates because
    `axes[k].values` did not exist, and the test pinned that PREMISE so the guard
    could not quietly outlive its reason. Its own words: "When #45 lands the
    slot, this test fails -- which is the signal that the refusal can be relaxed,
    rather than a guard quietly outliving its reason."

    #45 landed the slot (TEAM-SIGN-OFF [data_body] 2026-08-14 plus AMENDMENT 1),
    the test failed on the first build, and its failure message said exactly what
    to do. This is the rare case of a stale justification being caught BY
    CONSTRUCTION rather than by someone noticing.

    WHAT IS NOW OWED, AND IT IS NOT DONE HERE. The carry --
    `ngrid.coordinates -> axes[k].values` -- is #46/#48 work: retiring `ngrid` is
    gated on BOTH its consumers (`ngrid` itself and `ontologyImage`), and that is
    a signed plan of its own. Landing the SLOT does not land the CARRY, and
    `DID-matlab .../+migrators_j/private/jNgridBody.m:166` still raises
    `did2:convert:ngridCoordinatesHaveNoHome`. That refusal is now a DEFERRAL
    rather than a necessity, and it is correct to keep it until the carry is
    built: folding without carrying would DELETE real positions, which is the
    loss the guard exists to stop.

    So this test now asserts the slot's EXISTENCE -- the precondition the carry
    needs -- and the two-way pressure moves to the migrator half, where
    testNgridSampledBodyFold still pins the refusal.
    """
    assert "sampled_body" in RECORDS, "sampled_body is the ngrid fold's target"
    # Lightsheet L3, then #73 item 65: sampled_body inherits `keys` from `data`.
    # data_body plan AMENDMENT 6 (2026-10-22): the coordinate slot is now on a
    # COVARIATE along the dimension (`keys` -> `dimensions` + `covariates`).
    assert "data" in _chain("sampled_body")
    _tier, body = RECORDS["data"]
    axes = [f for f in body["fields"] if f["name"] == "covariates"]
    assert len(axes) == 1, "sampled_body must inherit exactly one `covariates` field"
    sub = [s["name"] for s in axes[0].get("fields", [])]
    # DENOMINATOR FIRST, kept from the original: without it an empty sub-field
    # list would pass or fail for the wrong reason.
    assert len(sub) >= 4, (
        f"only {len(sub)} axis sub-field(s) read ({sub!r}) -- too few to conclude "
        "anything about a coordinate slot")
    # The numeric shape (did_v2_numeric_shape_plan.md [one shape for measured
    # numbers]) moved the slot from `quantity` {value, source_value} to `numeric`
    # beside `source_numeric`; `quantity` was removed on 2026-11-21 (section 9 step 4).
    assert "numeric" in sub, (
        f"`sampled_body.axes[]` declares {sub!r} with no `numeric`. The signed axis "
        "entry carries the coordinates for an irregular axis; without it the ngrid "
        "carry has nowhere to land and jNgridBody's refusal becomes permanent.")
    # and the slot has to be able to hold BOTH halves of a coordinate array
    assert "source_numeric" in sub, (
        f"`axes[]` declares {sub!r} with no `source_numeric`; the canonical + "
        "as-recorded pair is what lets a fold carry coordinates without silently "
        "normalising them")
    assert "quantity" not in sub


def test_all_axes_declarations_are_the_one_entry():
    """Signed addendum sec.5: "ALL THREE AXES DECLARATIONS FOLD INTO THE ONE ENTRY".

    THIS PINS THE DECISION ITSELF, NOT A SHAPE. The plan's ground-truth section
    counts THREE incompatible spellings of regular-vs-enumerated in the built
    tree, and the whole point of the entry is that there stops being more than
    one. A test checking only `sampled_body` would let the other two drift back
    -- which is exactly how the tree acquired three shapes to begin with, each
    added by someone looking at one class.

    So the assertion is IDENTITY ACROSS DECLARATIONS, not a hard-coded field
    list. A hard-coded list here would be a fourth copy of the thing, needing
    edits in lockstep with the builder -- the same maintenance defect one level
    up. `sampled_body` is the reference because it is the mount the signed entry
    was written against.

    THE BUILDER IS DELIBERATELY NOT IMPORTED to read `axis_subfields()` directly.
    `build_v_eta.py` does its work at module scope -- `write(...)` calls sit at
    the top level, not behind `__main__` -- so importing it from a test would RUN
    A BUILD as a side effect of collection, writing into `schemas/`. That is
    Operating Rule 1 violated by an import statement.

    WHAT THIS DOES NOT CATCH, said plainly: if all three declarations drift
    TOGETHER, identity still holds. That is why the two facts the team stated in
    its own words are asserted separately below, as themselves.

    `zarr` IS EXCLUDED, AND ITS EXCLUSION IS THE ONE HARD-CODED FACT. Decision 10
    DELETES zarr rather than migrating it (V_gamma invention, no v1 source, zero
    migrator references), so folding its axes would be work on a class on its way
    out. This is why the plan's denominator reads 3 where a sweep of the built
    tree reads 4 -- recorded here so the discrepancy is never read as a miss.
    """
    # data_body plan AMENDMENT 6 (2026-10-22): the one entry is now TWO lists,
    # `dimensions` (the axes) and `covariates` (what is known along them), and
    # both must be the one shape wherever they are declared. `keys` is gone.
    found, found_dims, stale = {}, {}, []

    def walk(fields, cls):
        for f in fields or []:
            if f["name"] == "covariates":
                found[cls] = [s["name"] for s in f.get("fields", [])]
            # a `dimensions` beside a `covariates` (coordinate_system has an
            # unrelated `dimensions` of its own: its frame's axes)
            if f["name"] == "dimensions" and f.get("fields") and "covariates" in {
                    g["name"] for g in fields}:
                found_dims[cls] = [s["name"] for s in f.get("fields", [])]
            if f["name"] == "keys" and f.get("fields"):
                stale.append(cls)
            walk(f.get("fields"), cls)

    for name, (_tier, body) in RECORDS.items():
        walk(body.get("fields"), name)

    # DENOMINATOR FIRST. Without it a walker that silently found nothing would
    # pass by vacuous agreement -- the `silentLoss` defect, inside a test.
    # #73 item 65 (2026-09-29): value's and data_body's mounts merged into ONE
    # declaration on `data`, so the floor was 2 (data, acquisition_epoch).
    # 2026-11-19 ([retired classes leave V2] step 3): `acquisition_epoch` is
    # deleted, so `data` is the one mount left -- pinned by name rather than
    # by a floor of 1, so a walker that stopped reaching `data` still fails.
    assert sorted(found) == ["data"], (
        f"only {len(found)} `axes` declaration(s) found across {len(RECORDS)} "
        f"classes ({sorted(found)!r}). The plan counts three that must fold plus "
        "zarr; finding fewer means the walker is not reaching them, not that the "
        "fold is done.")

    assert not stale, f"`keys` came back on {stale} (AMENDMENT 6 replaced it)"
    assert sorted(found_dims) == sorted(found), (found_dims, found)
    # AMENDED 2026-10-22 (Jess Haley, [covariate details] 5.3a): `chunk` is a
    # sampled_body's alone, so an acquisition_epoch's dimensions carry no `chunk`;
    # apart from it the entry is still the one shape everywhere.
    assert len({tuple(s for s in v if s != "chunk") for v in found_dims.values()}) == 1, found_dims
    assert found_dims["data"] == ["term", "n", "chunk"], found_dims["data"]
    assert "chunk" not in found_dims.get("acquisition_epoch", []), found_dims

    folded = {c: s for c, s in found.items() if c != "zarr"}
    # Lightsheet L3 (2026-09-25): the body mount is data_body now (inherited by
    # both bodies), so it is the reference.
    assert "data" in folded, (
        "data declares no `covariates` -- it is the reference mount for the "
        "signed entry, so its absence means the walker, not the schema, is wrong")
    expected = folded["data"]
    for cls, sub in sorted(folded.items()):
        assert sub == expected, (
            f"`{cls}.axes[]` declares {sub!r}, but sampled_body declares "
            f"{expected!r}. All three axes declarations fold into ONE entry "
            "(signed addendum sec.5) -- build it with `axis_subfields()` in "
            "build_v_eta.py rather than authoring a fourth spelling.")

    # The two facts the team stated in its own words, asserted as themselves
    # rather than as a consequence of the lists matching.
    for cls, sub in sorted(folded.items()):
        assert "sample_rate" not in sub, (
            f"`{cls}.axes[]` still carries `sample_rate` -- a FREQUENCY stating "
            "the same fact `spacing` states as a duration. Team: none carries it.")
        assert "origin" in sub, (
            f"`{cls}.axes[]` has no `origin`, so it cannot say where the axis "
            "starts. Team: every one carries the regularity flag and an origin.")
        # AMENDMENT 6: the regularity flag is the presence of origin + spacing.
        assert "regular" not in sub and "positions_from" not in sub, sub


def test_the_ngrid_fold_targets_exist_and_can_hold_what_the_fold_emits():
    """The schema half of the #47 fold, checked against what the migrator emits.

    `migrators_j/ontology_image.m` mints an `image_observation` + a
    `sampled_body` on its subject-bearing arm today; since #73 item 51 the pixels are
    an `intensity_observation` and the image's ontology nodes a `term_observation`. Both halves are LOCKSTEP: the
    migrator alone would quarantine every folded document, and this side alone
    would be an unused declaration. The migrator's own tests run under MATLAB
    only; this is the half that runs everywhere.

    Asserted from the BUILT set, so it cannot go stale the way a comment does.
    """
    assert len(RECORDS) == CLASS_COUNT, f"{len(RECORDS)} schemas loaded, {CLASS_COUNT} registered"

    # the statement the team named (#73 item 51: intensity_observation, not image_observation)
    assert "image_observation" not in RECORDS
    # an `observation` listing `intensity` since 2026-10-08 (composition, signed)
    assert "intensity_observation" not in RECORDS
    _t, obs = RECORDS["observation"]
    assert not obs["document_class"].get("abstract"), (
        "observation is the minted class; an abstract one cannot be "
        "instantiated (cache.m raises did2:validation:abstractInstantiation)")
    assert obs["document_class"]["value_kind"]["root"] == "value"
    assert "value" in _chain("intensity")

    # the body it is bound to
    _t, sb = RECORDS["sampled_body"]
    assert not sb["document_class"].get("abstract")
    # `statement` is INHERITED from data_body since the #45 hoist, and it is
    # REQUIRED there -- so the guarantee this asserts is stronger than before,
    # not weaker: it now covers opaque_body too, which used to declare the same
    # edge optional.
    edges = {e["name"]: e
             for c in _chain("sampled_body")
             for e in RECORDS[c][1].get("depends_on", [])}
    assert edges["owner_id"].get("min_count", 0) >= 1, (
        "the fold binds the body to its statement through `owner` "
        "(named `statement` until #73); "
        "an optional edge here would let a body be minted belonging to nobody")

    # WAS: "`datum.kind` must admit 'array' -- an ngrid is an N-D grid by
    # definition, and this is an ENUM, so a wrong word quarantines every folded
    # body." `datum` collapsed (signed sec.5) and `kind` went with it: scalar
    # vs array IS the axis count, which `axes[]` now states directly, so the
    # ngrid fold's N-D-ness is expressed by having N axis entries rather than by
    # a word. The property this guarded is now checked where it lives.
    assert not [f for f in sb["fields"] if f["name"] == "datum"], (
        "sampled_body declares `datum` again")
    axes = next(f for f in RECORDS["data"][1]["fields"]
                if f["name"] == "dimensions")  # item 65: inherited; AMENDMENT 6
    assert axes["mustBeScalar"] is False, (
        "sampled_body.axes must be a LIST -- an ngrid is an N-D grid, and the "
        "axis count is what replaced datum.kind's scalar/array distinction")

    # `axes[].name` is the one axis sub-field that is REQUIRED, which is why
    # jNgridBody emits positional names (`axis_1` ...) rather than blanks.
    # AMENDMENT 6 (2026-10-22): the axis is a dimension {term, n}, and both are
    # required ([along by index]: a dimension carries a term, "3y"); what varies
    # along it is a covariate, which requires its `variable` and `along`.
    axes = next(f for f in RECORDS["data"][1]["fields"]
                if f["name"] == "dimensions")  # item 65: inherited
    required = [s["name"] for s in axes["fields"] if s.get("mustBeNonEmpty")]
    cov = next(f for f in RECORDS["data"][1]["fields"] if f["name"] == "covariates")
    assert [s["name"] for s in cov["fields"] if s.get("mustBeNonEmpty")] == [
        "variable", "along"]
    # UPDATED 2026-08-14: was `["name"]`. The signed axis entry drops `name` --
    # its own examples ('contrast', 'orientation') ARE variables, and a
    # free-text name beside a bound `variable` is the escape hatch that makes
    # the binding pointless -- and requires `variable` and `n` instead. `n` is
    # required because an axis that cannot say how long it is cannot index
    # anything; that is the jrclust `n = 0` shape the plan refuses.
    assert required == ["term", "n"], (
        f"the axis entry's required sub-fields changed to {required!r} -- jNgridBody fills "
        "`name` and leaves the rest defaulted, so a new requirement quarantines "
        "every folded body")

    # `external` true is what says the pixels are in the sampled_body (#73 item 60:
    # it replaced storage_mode 'body', and lives on value with the value; `data_body`
    # until [data_body flag is external], Jess Haley, 2026-12-01)
    _t, dt = RECORDS["value"]
    assert "external" in {f["name"] for f in dt["fields"]}


def test_the_rf_family_and_ngrid_are_retired_and_nothing_inherits_them():
    """[retire check now] (Jess Haley, 2026-10-31, did_v2_go_forward_class_audit.md)
    REPLACES five tests that pinned the v1 tombstones `hartley_calc`,
    `hartley_reverse_correlation`, `reverse_correlation` and `ngrid` "so unmigrated documents validate" (`calculator` stays: it has no
    migrator, so a v1 `calculator` document would pass through under it). That premise ended with
    [passthrough stays v1: how]: a carried document is stamped did_v1 and never
    validated against V2 (DID-matlab v1_to_v2.m, "A CARRIED DOCUMENT IS v1 END
    TO END"). DID-matlab V2 a78299d8's hartley_calc migrator converts to
    receptive_field_calculation, carries with a `carried_as_v1` note
    (carry-049, carry-100, carry-138) or quarantines; a standalone ngrid is
    carried by +migrators/ngrid.m. No v1 document passes through under any of
    the four, so their files are deleted and their names are RETIRED_CLASSES.
    What must hold now: none is in the tree, and no class reaches one."""
    assert len(RECORDS) == CLASS_COUNT, f"{len(RECORDS)} schemas loaded, {CLASS_COUNT} registered"   # denominator
    gone = ("hartley_calc", "hartley_reverse_correlation", "reverse_correlation",
            "ngrid")
    for name in gone:
        assert name not in RECORDS, name
    for name, (_t, body) in RECORDS.items():
        supers = {s["class_name"] for s in body["document_class"]["superclasses"]}
        assert not supers & set(gone), (name, supers & set(gone))
        for e in body.get("depends_on", []):
            assert e.get("must_refer_to_document_class") not in gone, (name, e["name"])


def test_openminds_stimulus_passthrough_keeps_the_second_pass_join_keys():
    """#75, the schema half. The 635 `StimulationApproach` documents go to
    `interaction_purpose` via the NDI second pass -- and pass 1 can only defer to
    that pass if the passthrough still carries the two facts the pass joins on.

    THE ROUTING IS SIGNED, twice, and by only one destination. Of the 23
    TEAM-SIGN-OFF lines under schemas/, exactly ONE names these documents:

        did_v2_go_forward_class_audit.md:3
        TEAM-SIGN-OFF [misc singletons]: jess, 2026-08-09 -- ... `interaction_purpose`
        is KEPT ... and is the destination for the 635 `StimulationApproach`
        documents via a second pass -- so #71 is repaired by re-targeting, with
        pass 1 emitting nothing ...

    and the [stimulus] sign-off's own body (did_v2_stimulus_model_plan.md:124-132)
    resolves the same way. The `term_assertion` route #75 called the second
    "signed plan" was never a plan: it was `migrators_j/openminds_stimulus.m`,
    and that file now emits nothing (`bodies = {preBody}` at :84).

    WHAT THIS PINS, and why each one is load-bearing rather than decorative:

    1. `stimulus_element_id`, not `stimulus_id`. NDI's template, its schema and
       `openMINDSobj2ndi_document.m:58` all name the edge `stimulus_element_id`;
       `stimulus_id` was a DID-side invention, and reading it is what produced 635
       empty subjects (#71). It is also the JOIN KEY: the approach document and the
       stimulus document both point at the same stimulator, which is the only path
       across the epoch-id namespace gap #76a measured (in Dab all 635 approach
       epoch ids carry an `epoch_` prefix and none of the 1,242 presentation epoch
       ids do -- the two classes share ZERO epoch ids).

    2. The `epochid` superclass, carrying its `epochid` field. This is the ENTIRE
       argument that decided `interaction_purpose` over `term_assertion`: the
       assertion tier is timeless by construction (`time_reference_#` lives on
       `interaction`, the other branch), so an assertion cannot hold the
       epoch both NDI writers set (`stimulusDocMaker.m:407-412`,
       `add_stimulus_approach.m:59-65`). Drop the epoch from the passthrough and
       the second pass has nothing to resolve -- silently, because a passthrough
       that lost a field still validates.

    3. No fields and no other edges. A tombstone that grows a statement-shaped
       field is a migrator emitting again.

    Nothing else watches this: `check_tombstones.py` compares against the NDI
    template, which cannot express "this shape is what the deferred pass needs",
    and no MATLAB fixture pins the superclass chain."""
    # INVERTED 2026-11-01 ([one folder, final classes only]), not deleted. This
    # pinned the TOMBSTONE's shape (one `stimulus_element_id` edge, the `epochid`
    # superclass, no fields) because pass 1 passed every document through
    # under it. DID-matlab #355 carries each one whole as v1 instead
    # (carry-165, [v1 passthroughs accepted]): stamped did_v1, never validated
    # against V_eta, and checked against NDI's own v1 template. The join keys
    # points 1 and 2 protect now travel on the untouched v1 document itself, so
    # the tombstone is deleted. What must hold: it is gone, its name is retired,
    # and its carry row exists.
    import veta_record
    assert len(RECORDS) == CLASS_COUNT, f"{len(RECORDS)} schemas loaded, {CLASS_COUNT} registered"   # denominator
    assert "openminds_stimulus" not in RECORDS
    assert "openminds_stimulus" in veta_record.RETIRED_CLASSES
    with open(os.path.join(REPO_ROOT, "schemas", "registry",
                           "did_v2_carry_register.json")) as fh:
        rows = {r["id"]: r for r in json.load(fh)["rows"]}
    assert rows["carry-165"]["v1_class"] == "openminds_stimulus", (
        "carry-165 is the row that carries every openminds_stimulus as v1")

    # The destination the sign-off names must exist, and must not be emittable
    # with a blank required edge -- which is the standing reason the build stays
    # a second pass rather than a pass-1 migrator.
    # `interaction_purpose` was renamed `purpose` ([purpose class], built by
    # [purpose renamed now], did_v2_go_forward_class_audit.md, 2026-10-31).
    assert "purpose" in RECORDS, (
        "the signed destination for these 635 documents no longer exists")
    assert "interaction_purpose" not in RECORDS, "the rename is a move, not a copy"
    ip = {d["name"]: d for d in RECORDS["purpose"][1]["depends_on"]}
    assert ip["interaction_id"]["min_count"] >= 1, (
        "interaction_id is REQUIRED, so a pass that cannot resolve an "
        "interaction must pass through rather than emit a blank edge")
    purpose = next(f for f in RECORDS["purpose"][1]["fields"]
                   if f["name"] == "purpose")
    # [notes on three classes]: its one free-text field is `notes`, as on statement
    own = {f["name"] for f in RECORDS["purpose"][1]["fields"]}
    assert "notes" in own and "comment" not in own, sorted(own)
    assert purpose["mustBeScalar"] is True, (
        "one purpose per document is what keeps the v1 and V_eta counts equal at "
        "635: an epoch carrying two approach names was two v1 documents and "
        "becomes two purpose documents")


def test_acquisition_epoch_declares_the_vhsb_payload():
    """Defect 3 of the four in `did_v2_epoch_plan.md`, closed.

    `acquisition_epoch` IS `element_epoch` (the RENAME map entry at
    build_v_eta.py:138), and NDI's template declares a file on it:

        database_documents/element_epoch.json
            "files": { "file_list": [ "epoch_binary_data.vhsb" ] }

    V_eta declared `"file": []`, while every real document carries the payload
    -- measured on corpus B and recorded in the migrator's own header
    (+migrators_j/element_epoch.m: "every element_epoch body has
    `files.file_list = {'epoch_binary_data.vhsb'}` with an ndicloud location").
    That is the `image_stack` bug in its undeclared direction, on a class where
    100% of documents trip it.

    The name is NOT snake_cased: `universalRenames.m:308` skips the structural
    keys (`skip = {'document_class','depends_on','file','files'}`), so a
    migrated document reaches the validator still spelling it NDI's way.

    The plan files this under "repairs, not decisions, and true under either
    option", which is why it lands while the dissolution stays blocked on
    #65 -> #67/#32.

    INVERTED 2026-11-19 on a changed premise ([retired classes leave V2] step
    1 then step 3): since DID-matlab #481 (71a83a26) an `element_epoch` is
    handed on exactly as v1 wrote it, never renamed to `acquisition_epoch`,
    and that tombstone is deleted. The payload travels on the v1 document,
    checked against NDI's template, and resolveEpochProbemap makes the .vhsb
    the data body of the epoch's observation. So the file is pinned on NDI's
    template, and the retired name must stay out of the tree.
    """
    import veta_record
    assert "acquisition_epoch" not in RECORDS
    assert "acquisition_epoch" in veta_record.RETIRED_CLASSES
    assert "element_epoch" not in veta_record.RENAME, (
        "element_epoch is no longer renamed: it is handed on as v1")
    files = _ndi_ground_truth()["classes"]["element_epoch"]["files"]
    assert files == ["epoch_binary_data.vhsb"], (
        "NDI's element_epoch template must still declare the file_list entry "
        f"every handed-on document carries; got {files!r}")


# test_oneepoch_and_acquisition_epoch_agree_about_the_payload: removed 2026-10-30; oneepoch was deleted with
# the retire classes nothing passes through ([one folder, final classes only]), so
# acquisition_epoch has no second half to disagree with.

def test_directed_relation_has_an_optional_epoch_id_slot():
    """The DID-schema half of a recorded, signed blocker.

    `did_v2_OPEN_WORK.md` lists, under "Blockers found in DID-schema, each of
    which stops a signed model being finished":

        `directed_relation` has no `epoch_id` slot, and no migrator mints an
        `epoch`  ->  the ensemble's `member_of` edges CANNOT be epoch-scoped,
        so the per-epoch MAP document cannot be consumed and stays a
        passthrough.

    Both halves were required. `did2.convert.epochMint` closed the minting
    half; this is the schema half.

    Signed twice: TEAM-SIGN-OFF [ensemble] (jess, 2026-08-06) requires
    "EPOCH-SCOPED member_of edges carrying their epoch and column order", and
    TEAM-SIGN-OFF [epoch] (jess, 2026-08-08) drops `epochid` "in favour of a
    uniform epoch_id edge".

    OPTIONAL is load-bearing, not incidental: #37's
    strictMode('RequiredDependencies') is ARMED, and most relations (part_of,
    has_author, derived_from) have no epoch at all. A required edge here would
    rebuild the invented-empty-edge pattern under the repair's own name.
    """
    deps = {d["name"]: d for d in RECORDS["directed_relation"][1]["depends_on"]}
    assert "epoch_id" in deps, (
        "directed_relation needs an epoch_id slot or the signed ensemble model "
        "cannot express an epoch-scoped member_of edge")
    # an epoch is an `entity` of type epoch since 2026-10-08 (signed)
    assert deps["epoch_id"]["must_refer_to_document_class"] == "entity"
    assert deps["epoch_id"]["mustBeNonEmpty"] is False, (
        "epoch_id must stay OPTIONAL -- most relations have no epoch, and "
        "#37's RequiredDependencies gate is armed")
    # column order was already there; the epoch was the missing half.
    assert any(f["name"] == "order"
               for f in RECORDS["directed_relation"][1]["fields"])


def test_the_epoch_id_edge_is_spelled_the_same_way_everywhere():
    """"A UNIFORM epoch_id edge" is a claim a test can hold to.

    The epoch sign-off drops `epochid` "in favour of a uniform epoch_id edge".
    Uniform means one name and one target on every class that carries it -- if
    one class spelled it `epochid` or pointed it at `acquisition_epoch`, the
    join the whole family exists to create would be broken in that one place,
    and nothing else would notice.

    Denominator-style: this asserts over EVERY class that declares the edge, so
    a class added later is covered without editing the test.
    """
    holders = {
        name: {d["name"]: d for d in rec["depends_on"]}["epoch_id"]
        for name, (_tier, rec) in RECORDS.items()
        if any(d["name"] == "epoch_id" for d in rec.get("depends_on", []))
    }
    # 4 -> 3 (#73 item 61, 2026-09-25): acquisition_metadata_file retired; its
    # bytes are an opaque_body of the stimulator's term_manipulation.
    assert len(holders) >= 3, (
        "expected at least the three known holders (ingestion_manifest, "
        f"method_parameters, directed_relation); got {sorted(holders)!r}")
    for name, d in sorted(holders.items()):
        # the epoch is an `entity` of type epoch since 2026-10-08 (signed)
        assert d["must_refer_to_document_class"] == "entity", (
            "{}.epoch_id must point at the epoch entity, not {!r}".format(name, d["must_refer_to_document_class"]))


# ---------------------------------------------------------------------------
# #29 -- the ensemble model (TEAM-SIGN-OFF [ensemble], jess, 2026-08-06)
# ---------------------------------------------------------------------------

def _ndi_ground_truth():
    with open(os.path.join(REPO_ROOT, "schemas",
                           "generated", "did_v2_ndi_ground_truth.json")) as fh:
        return json.load(fh)


def test_ensemble_tombstone_left_the_tree():
    """The `ensemble` tombstone is DELETED (2026-11-02), and nothing replaces it.

    Decided by Jess Haley, 2026-11-01 [ensemble and generic_file checked as v1]
    (did_v2_go_forward_class_audit.md): "in the first pass, a v1 `ensemble` or
    `generic_file` is checked against NDI's v1 template at the locked main ...
    and is then converted by its later step as before ...; their
    renamed-spelling `retiring/` files are deleted". Since DID-matlab #351 pass 1
    hands the v1 map on unchanged, stamped did_v1, never validated against V2,
    and NDI's second pass (ensembleMembership) reads the roster from its
    `neuron_id_N` edges. The facts the four tombstone tests pinned (the
    `neuron_id_#` family, NDI's own `neuron_names.txt`, the ground-truth match,
    no membership edge on the map) are now NDI's template's: DID-matlab
    v1_to_v2 checks the map against it and counts the writer's `neuron_id_N`
    edges as template edges ([writer fields over the template are template
    fields]).

    What must hold here: the class is not in the tree, its name is retired, and
    it has no disposition row. The ground truth still lists NDI's `ensemble`.
    """
    import veta_record
    assert "ensemble" not in RECORDS
    assert "ensemble" in veta_record.RETIRED_CLASSES
    disp = {e["class_name"]: e.get("disposition") for e in INDEX["schemas"]}
    assert "ensemble" not in disp
    gt = _ndi_ground_truth()["classes"]["ensemble"]
    assert set(gt["depends_on"]) >= {"element_id", "element_epoch_id"}


def test_member_of_registry_row_is_timed_and_ordered_as_the_signoff_requires():
    """The sign-off says the edge carries an epoch AND a column order.

    TEAM-SIGN-OFF [ensemble]: members are "EPOCH-SCOPED member_of edges carrying
    their epoch and column order". A registry row saying `timed: false,
    ordered: false` would contradict the signed model in the one place a future
    validator will read. `binding` is not enforced yet, so this costs nothing
    today and gets expensive the moment something reads it.
    """
    with open(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json")) as fh:
        reg = json.load(fh)
    # member_of by node; its stored name is "member of" since 2026-10-22 (Jess
    # Haley [vocabulary nodes] L1)
    rows = [r for r in reg["relation_bindings"]
            if r["relation"]["node"] == "RO:0002350"]
    assert len(rows) == 1, f'expected exactly one member_of row; got {len(rows)}'
    row = rows[0]
    assert row["class"] == "directed_relation"
    assert row["timed"] is True, "the epoch scope makes this edge timed"
    assert row["ordered"] is True, "column order makes this edge ordered"
    # Jess Haley 2026-10-22 [member_of endpoints]: a member of a group entity;
    # software joins the members (a software pipeline, T20)
    # entity types by their label ([vocabulary nodes] L2)
    phys = ["organism", "cell culture", "tissue", "cell", "Group", "device", "material entity",
            "software",
            # a step of a method pipeline (Jess Haley 2026-12-01 [multi-step
            # methods are pipelines])
            "method"]
    # parent: a group, or a software pipeline (Jess Haley 2026-11-12 [pipeline
    # steps use member of], amending [member_of endpoints])
    assert row["child_types"] == phys and row["parent_types"] == ["Group", "software"], (
        "a neuron is a member of an ensemble group")


# ===================== `logical` -- the valid_interval go-forward home ============
#
# TEAM DECISION 2026-08-12 (jess@walthamdatascience.com): `validity` and
# `validity_observation` are REPLACED by `logical` and `logical_observation`.
# The 32 `*_observation` data_types name a KIND OF VALUE; `validity` was the
# only one naming a SEMANTIC, and a semantic belongs in
# `statement.variable` -- which is what the live table-column pass
# already does (`resolveLawnPlateSubjects.m:1106-1113` sends six distinct
# fluorescence semantics to ONE `intensity_observation`, told apart by
# `variable`). `boolean` was impossible as a class name: it is a hard-coded
# primitive in DID-matlab's type switch (`+did2/+schema/cache.m:1793`), so a
# composite of that name would send every struct-valued field into that check.
# `logical` follows the `term`/`ontology_term` precedent -- the value name
# differs from the field-type name it wraps.
#
# THE MODEL ITSELF IS STILL UNSIGNED. The 2026-08-11 "decision" it rests on was
# a QUESTION recorded as an answer (OPEN_WORK #103); what is decided is the
# naming. The tests below are the hazards named with the model, one test each,
# so a regression names the hazard it re-opened rather than a field.


def test_logical_is_a_boolean_valued_statement_leaf():
    """The shape: a `statement`-derived class carrying a BOOLEAN, sharing
    the statement family's time reference.

    `variable` (what is judged), `entity_id` (whose data) and `time_reference_#`
    (over which stretch) are all INHERITED -- from statement and
    interaction -- which is the whole point of "takes a subject
    statement". If the chain ever stops reaching interaction, the class
    silently loses its time anchor and starts asserting over all time, so the
    chain is asserted here rather than assumed.
    """
    assert "logical" in RECORDS
    # #73 item 52 (2026-09-25): the leaf is deleted. valid_interval, its only user,
    # moved to time_observation (amendment 1, 2026-08-18); `logical` stays, like
    # every value.
    assert "logical_observation" not in RECORDS
    assert "validity" not in RECORDS and "validity_observation" not in RECORDS, (
        "the replaced classes are still built; a name that means the same thing "
        "twice is how a migrator ends up emitting the dead one")
    _tier, comp = RECORDS["logical"]
    # CONCRETE since #73 item 19: every value composite is instantiable (a
    # standalone value document is content, not a claim).
    assert not comp["document_class"].get("abstract")
    assert [s["class_name"] for s in comp["document_class"]["superclasses"]] == ["value"]

    # T14: ONE payload slot, `value`. Until 2026-11-17 it was a BARE boolean array
    # (the cell it replaced, `{value: boolean}`, was a wrapper around nothing).
    # did_v2_numeric_shape_plan.md [one shape for measured numbers] (Decided by
    # Jess Haley, 2026-11-17, section 3: "logical.value.logical makes sense next
    # to voltage.value.volts") makes it the block {logical}, named for its
    # canonical field as every value class's cell is; the bare true/false is the
    # old shape, removed by section 9 step 4 (did-schema#346). The block carries
    # no provenance triple: a truth value has no unit, no source unit and cannot
    # be approximate.
    # The cell is named for its kind since [a quantity cell is named for its
    # kind] (Jess Haley, 2026-12-02): `logical.logical`.
    assert [f["name"] for f in comp["fields"]] == ["logical"]
    val = comp["fields"][0]
    assert val["type"] == "structure", (
        "`logical.value` is the block {logical}; a bare boolean is the removed old shape")
    assert val["mustBeScalar"] is False and val["blank_value"] == []
    assert [sf["name"] for sf in val["fields"]] == ["logical"], (
        "the block holds the truth value(s) and nothing else: no source triple")
    inner = val["fields"][0]
    assert inner["type"] == "boolean", (
        "the team asked for true/false. A term-valued 'valid'/'garbage' pair "
        "would encode a boolean as a vocabulary (T13) and would make the "
        "invalid half unreachable the same way the CLASS NAME did in v1")
    assert inner["mustBeScalar"] is False, (
        "a series is ONE block whose `logical` is an array (section 8 answer 4)")
    # A logical with no value still says nothing at all -- the hollow document
    # silentLoss and isFragment exist to catch. Since data_body AMENDMENT 5
    # (2026-10-21, decided, not signed) the parent `value` rule
    # `value_inline_or_body` refuses it, not a per-class required field, so a
    # body-backed logical is legal.
    assert val["mustBeNonEmpty"] is False
    assert "value_inline_or_body" in {r["name"] for r in RECORDS["value"][1]["rules"]}
    # And the class name is NOT a field type: `boolean` is the field type, and it
    # is a validator primitive, so `logical` must stay out of the meta enum.
    assert "logical" not in META["$defs"]["field_definition"]["properties"]["type"]["anyOf"][0]["enum"]



def test_absence_of_a_logical_statement_must_keep_meaning_valid():
    """HAZARD 1. `ndi.app.markgarbage` is OPT-IN: no `valid_interval` document
    means the whole epoch is good data (markgarbage.m:172-176 returns the whole
    requested span when it finds no record).

    A class that states true/false explicitly can destroy that in two ways, and
    both are mechanical, so both are gated here:

      * something REQUIRES a logical statement, so a subject without one reads
        as incomplete rather than as valid;
      * the reading rule lives only in prose, so a consumer assumes
        "no statement = unknown" and every epoch in every dataset that never ran
        markgarbage is silently reclassified.

    NOTHING WE CURRENTLY GATE ON WOULD CATCH EITHER. The corpus gate counts
    quarantines and orphans; a corpus with no markgarbage documents is 0/0 both
    before and after a reclassification that changes the meaning of every epoch
    in it.
    """
    offenders = []
    for name, (_tier, d) in RECORDS.items():
        for dep in d.get("depends_on", []):
            required = dep.get("mustBeNonEmpty") or (dep.get("min_count") or 0) > 0
            if dep.get("must_refer_to_document_class") in (
                    "logical", "logical_observation") and required:
                offenders.append("{}.{}".format(name, dep["name"]))
    assert offenders == [], (
        "these edges REQUIRE a logical statement: {}. Absence must stay a "
        "legal, meaningful state -- it is how every dataset that never ran "
        "markgarbage says 'all of this is good data'.".format(
            ", ".join(offenders)))

    # And nothing subclasses it into a position where a parent's requirement
    # could reach it.
    children = [n for n, (_t, d) in RECORDS.items()
                if any(s["class_name"] == "logical"
                       for s in d["document_class"]["superclasses"])]
    assert children == [], (
        f"logical gained subclasses ({children!r}); each one is a new way for "
        "the boolean to become required somewhere")

    doc = RECORDS["logical"][1]["fields"][0]["documentation"]
    # SCOPED BY `variable`, and that scoping is load-bearing now that the class
    # is generic. `validity` named the semantic, so "no statement of this class"
    # and "no statement about data validity" were one sentence; under `logical`
    # they are not, and an unscoped rule would let a subject with no statement
    # about some unrelated boolean read as "data valid".
    assert "ABSENCE OF *EVERY* `logical` STATEMENT ABOUT A SUBJECT'S DATA "\
           "VALIDITY MEANS ITS DATA IS VALID" in doc, (
        "the absence rule is DECLARED (T14), not left in a plan document. A "
        "consumer that never read our prose has to get this right, because "
        "reading it wrong is silent")
    assert "scoped BY `variable`" in doc, (
        "the absence rule lost its `variable` scoping. Unscoped on a GENERIC "
        "boolean class it claims something about every subject that never "
        "carried a validity judgement at all")


def test_the_four_reading_rules_are_declared_on_the_class():
    """Team, 2026-08-12. FOUR reading rules for a V_eta consumer, DECLARED on
    the class rather than left in `did_v2_logical_observation_plan.md`.

    T14 is the reason, and it is the same reason the absence rule is declared:
    a consumer that never read our plan documents still has to get these right,
    and EVERY WAY OF GETTING THEM WRONG IS SILENT. A consumer that stops at the
    first `derived_from` hop, or that copies interval numbers without their
    anchor, or that reads "we could not project this" as "valid", produces
    documents that validate, a corpus that is 0-quarantine and 0-orphan, and
    an answer that is wrong about which stretches of a recording are usable.

    Each assertion below pins ONE rule by the clause that carries its meaning,
    not by a paraphrase -- a rule softened in the documentation should fail
    here rather than pass on a near-match.
    """
    doc = RECORDS["logical"][1]["fields"][0]["documentation"]

    # RULE 1 -- transitive, and over `derived_from` specifically.
    assert "INHERITANCE WALKS THE WHOLE `derived_from` CHAIN, TRANSITIVELY" in doc
    assert "ANY DEPTH" in doc, (
        "rule 1 lost its depth claim. A single-hop walk never reaches the "
        "electrode from a neuron, which is the case the rule exists for")
    # And the divergence from NDI is stated as what it IS. NDI's fallback DOES
    # recurse (markgarbage.m:149 calls loadvalidinterval on underlying_element,
    # and that function contains the same block), so a claim that V_eta
    # diverges by DEPTH would be false -- it diverges by EDGE and by SCOPE.
    assert "it is NOT depth" in doc, (
        "the divergence claim drifted back to depth. NDI recurses "
        "(markgarbage.m:149); V_eta differs by walking `derived_from` in the "
        "migrated graph and by scoping the walk to one `variable`")

    # RULE 2 -- the anchor travels with the statement.
    assert "NEVER THE" in doc and "INTERVAL NUMBERS ALONE" in doc
    assert "converts through the syncgraph" in doc

    # RULE 3 -- three states, and the third is NOT valid.
    assert "THERE ARE THREE STATES, NOT TWO" in doc
    assert "UNKNOWN, AND NOT VALID" in doc, (
        "the third state stopped being distinguished from the first. In v1 "
        "they collapse -- markgarbage.m:190 skips an unprojectable interval "
        "and :198-199 then returns the WHOLE requested span -- so a clock "
        "mismatch reads as 'all of this data is good'. That collapse is the "
        "thing this rule exists to break")

    # RULE 4 -- and the number, without which rule 3 cannot be checked.
    assert "THE FAILURE MUST BE COUNTABLE" in doc
    assert "REPORTS the" in doc and "could not project" in doc

    # AND IT MUST NOT CLAIM MORE THAN THAT. The rule is scoped to NO STATEMENT
    # AT ALL. It does NOT extend to the gaps BETWEEN statements, and v1's answer
    # there is the opposite: `markvalidinterval` marks a valid interval "(all
    # else is garbage)" (markgarbage.m:42), and once any interval projects into
    # an epoch, identifyvalidintervals returns ONLY the marked ones
    # (markgarbage.m:200-204). Decomposing one v1 document into N statements
    # does not carry that closure, so a reader who over-applies the absence rule
    # to a gap inverts the meaning of the document -- "only 10-50s is usable"
    # becomes "everything is usable".
    #
    # The team DEFERRED deciding what a gap means (2026-08-11). An UNDEFINED gap
    # is safe to defer; a gap silently read as valid is not. This pins the
    # scoping so the deferral cannot quietly become an answer.
    assert "DOES NOT EXTEND TO THE GAPS BETWEEN STATEMENTS" in doc, (
        "the absence rule lost its scope. Unqualified, it reads as 'any stretch "
        "with no statement is valid', which INVERTS a v1 document that marked "
        "the good stretches and meant the rest was garbage")
    assert "OPEN TEAM DECISION" in doc, (
        "the gap question stopped being marked open. It is deferred, not "
        "resolved -- if it has been decided, record the decision and change "
        "this assertion to pin the answer instead")


def test_logical_does_not_carry_a_v1_array_position():
    """HAZARD 2, RESOLVED AND INVERTED 2026-08-12. This test used to assert the
    OPPOSITE and was named `test_validity_carries_the_v1_array_position_that_
    order_is_load_bearing_for`.

    The old premise: `+app/+stimulus/tuning_response.m:253-256` reads
    `interval(1,1)`..`interval(1,2)` -- "the FIRST interval" -- so v1's
    array-append order (markgarbage.m:89) had to be carried through the
    decomposition, in `sequence`.

    The premise is false, and the evidence is the two call sites, read from NDI
    `origin/main` (42c94e53b). `interval` is the RETURN VALUE of
    `identifyvalidintervals`; the stored array `vi` is loaded at :253 into a
    variable that is never read again. And `identifyvalidintervals`
    (markgarbage.m:178-204) iterates `for i=1:size(vi,1)` accumulating through
    `vlt.math.interval_add` -- a SET UNION -- and never indexes `vi` by
    position. So the append order is invisible to its only consumer: a storage
    artifact, not a fact.

    This is the shape CLAUDE.md names under "A TEST WRITTEN FROM THE SAME
    PREMISE AS THE CODE CANNOT CATCH THE CODE" -- the schema, the migrator and
    the test all asserted one unchecked reading of a call site. So the
    replacement pins the DELETION rather than removing the test.
    """
    # The leaf that carried `sequence` is itself gone (#73 item 52); the value
    # type declares only `value`, so `sequence` cannot come back through it.
    assert "logical_observation" not in RECORDS
    assert [f["name"] for f in RECORDS["logical"][1]["fields"]] == ["logical"]   # its cell
    # An ordinal is NOT retired as a concept -- directed_relation's (named
    # `sequence` until the T20 rename, now `order`) is a real order over a real
    # sequence. Pinned so this deletion is not read as a licence to delete
    # that one.
    dr = [f for f in RECORDS["directed_relation"][1]["fields"]
          if f["name"] == "order"]
    assert len(dr) == 1 and dr[0]["type"] == "integer", (
        "directed_relation.order went with it; that one orders a genuine "
        "sequence and was never part of HAZARD 2")
    # T20 renamed it; the old name must not come back beside the new one.
    assert not any(f["name"] == "sequence"
                   for f in RECORDS["directed_relation"][1]["fields"]), (
        "directed_relation.sequence was renamed to `order` by T20 "
        "(TEAM-SIGN-OFF [tenet T20, group entities], 2026-10-21)")


def test_logical_inheritance_is_re_derived_not_materialised():
    """HAZARD 3 IS DECIDED: RE-DERIVE (team, 2026-08-11; re-affirmed in #73).

    `loadvalidinterval` falls back to `underlying_element` when a derived
    element has no intervals of its own (markgarbage.m:146-155) -- a QUERY-TIME
    rule in NDI, and V_eta keeps it one. The statement is stored once, on the
    element the v1 document named, and a consumer walks the element lineage to
    find it. RENAMED from ..._forecloses_neither_answer_..., which kept the
    materialising answer buildable through `observation.derived_from_#`;
    that edge left the observation chain in #73 (an observation derived from
    other statements is a calculation), and no copy is ever written, so nothing
    needs it.
    """
    inherited = RECORDS["observation"][1]["depends_on"]
    assert not [d for d in inherited if d["name"] == "input_id"], (
        "observation carries input_id again -- under the #73 rule "
        "an observation has no inputs in the dataset, and a materialised copy "
        "of a validity statement is ruled out by the re-derive decision")
    # What the re-derive walk DOES need: the statement points at the element
    # the v1 document named -- statement's own edge, which reaches any entity
    # (2026-10-08) and so the subject element.m's id-preserving promotion lands on.
    sid = [d for d in RECORDS["statement"][1]["depends_on"]
           if d["name"] == "entity_id"]
    assert len(sid) == 1 and sid[0]["must_refer_to_document_class"] == "entity"


def test_repeated_edges_are_numbered_families():
    """INVERTED BY T15 (2026-09-25). This asserted every repeated edge is a `_#`
    family and vice versa (team, 2026-09-24: "make all match"). T15 replaced
    numbering: a V_eta edge that repeats REPEATS ITS ONE NAME, declares
    `multiple`, and declares `ordered`. `_#` survives only on did_v1 tombstones,
    which describe documents as written -- and there the old pairing (`_#` <=>
    `multiple`) still holds. `control_designation` is exempt while its shape is
    under review (it keeps `derived_from_#`)."""
    V1_FAMILIES = {"neuron_id_#", "daqmetadatareader_id_#", "syncrule_id_#"}
    PARKED = set()   # control_designation deleted by #73 item 67
    bad, veta_multi = [], 0
    for name, (_, schema) in RECORDS.items():
        for d in schema.get("depends_on", []):
            n, multi = d["name"], bool(d.get("multiple"))
            if n.endswith("_#"):
                if (name, n) in PARKED:
                    continue
                if n not in V1_FAMILIES:
                    bad.append((name, n, "a V_eta edge is still numbered"))
                elif not multi:
                    bad.append((name, n, "v1 family without multiple"))
            elif multi:
                veta_multi += 1
                if "ordered" not in d:
                    bad.append((name, n, "repeated V_eta edge declares no `ordered`"))
                if not n.endswith("_id"):
                    bad.append((name, n, "edge is not a noun ending _id"))
    assert veta_multi >= 10, f"only {veta_multi} repeated V_eta edges seen"
    assert not bad, bad


def test_t15_ordered_flags_match_the_table():
    """T15's appendix: exactly three repeated edges are ORDERED -- the playlist,
    a key's label source, and a sync policy's rule list (NDI breaks ties by rule
    order). Everything else repeated is a set."""
    ordered = sorted((c, d["name"]) for c, (_, s) in RECORDS.items()
                     for d in s.get("depends_on", [])
                     if d.get("multiple") and d.get("ordered"))
    assert ordered == [
        ("clock_alignment_policy", "clock_alignment_configuration_id"),
        ("data", "key_id"),
        ("dose", "ingredient_id"),   # 2026-10-21 [dose per ingredient]
        ("formulation", "ingredient_id"),
        ("item", "item_id"),
    ], ordered


def test_leaves_exist_only_when_needed():
    """#73 item 50 (team, 2026-09-25): every value stays; a direction leaf exists
    only once a writer or a decided target needs it. The 52 leaves nothing needed are
    gone, their data types are not, and the rule is written into T3."""
    # tools/veta_record.py holds the builder's list since 2026-10-21 (#128)
    with open(os.path.join(REPO_ROOT, "tools", "veta_record.py")) as fh:
        build = fh.read()
    body = build.split("_DELETE_UNUSED_LEAVES = {", 1)[1].split("}", 1)[0]
    gone = set(re.findall(r'"([a-z_]+)"', body))
    # 51 in item 50, + logical_observation in item 52, - visual_grating_manipulation
    # on 2026-10-21: its value class was deleted (did_v2_method_plan.md), so the leaf
    # is no longer written and has nothing to delete.
    assert len(gone) == 51
    for leaf in gone:
        assert leaf not in RECORDS, f"{leaf} was deleted as unused (#73 item 50)"
        composite = leaf.rsplit("_", 1)[0]
        if composite == "image":
            # the `image` value retired in #73 item 51; the name lived on as the
            # did_v1 tombstone, deleted 2026-10-28 with every deprecated/ class
            # ([carried v1 validates against NDI templates])
            continue
        assert composite in RECORDS, f"value {composite} must stay"
    # 2026-10-08 (signed): no join leaf is made at all -- the value kind is a
    # mixin -- so the leaves item 50 kept went too, and their values stay.
    for gone2, value in (("position_observation", "position"),
                         ("temperature_manipulation", "temperature"),
                         ("voltage_observation", "voltage"), ("term_assertion", "term"),
                         ("date_assertion", "datetime")):  # [the date leaf becomes datetime]
        assert gone2 not in RECORDS and value in RECORDS
    with open(os.path.join(REPO_ROOT, "docs", "did_v2_tenets.md")) as fh:
        tenets = fh.read()
    assert "A leaf is made when it is needed, not in advance" in tenets


def test_inline_method_has_the_document_shape():
    """Signed [spike processing parameters] 2026-08-09, built #73 item 22: the inline
    settings keep the SAME name and shape as the standalone document's. Since
    2026-10-21 (did_v2_method_plan.md) that is the whole `method` block,
    {term, parameters}, on interaction, relation, clock_alignment_configuration and
    the `method` document. Pinned equal (documentation and required-ness aside) so
    the mount points cannot drift."""
    def shape(cls):
        if cls == "method":     # the class's own block is the method
            f = {"fields": [x for x in RECORDS[cls][1]["fields"]
                            if x["name"] in ("term", "parameters")]}
        else:
            f = next(x for x in RECORDS[cls][1]["fields"] if x["name"] == "method")
        def strip(x):
            if isinstance(x, dict):
                return {k: strip(v) for k, v in x.items()
                        if k not in ("documentation", "mustBeNonEmpty")}
            if isinstance(x, list):
                return [strip(v) for v in x]
            return x
        return strip(f)
    inline, document = shape("interaction"), shape("method")
    assert inline["fields"] == document["fields"]
    assert [s["name"] for s in inline["fields"]] == ["term", "parameters"]
    params = inline["fields"][1]
    # #73 audit 2 D4, then 2026-10-19: the one single-value entry, shared with
    # `conditions` (data_body AMENDMENT 3).
    # `numeric` and `tolerance`: the new numeric shape (did_v2_numeric_shape_plan.md [one shape for measured numbers], Jess Haley 2026-11-17)
    # `source_numeric` since 2026-11-19 ([source numeric is number or text])
    # `quantity` and `matrix` removed 2026-11-21 (the old shape; plan section 9 step 4)
    assert [s["name"] for s in params["fields"]] == [
        "variable", "unit", "source_unit", "approximate",
        "term", "numeric", "source_numeric", "tolerance", "count", "text",
        "logical"]
    assert params["mustBeScalar"] is False and inline["mustBeScalar"] is True
    assert inline == shape("clock_alignment_configuration")
    assert inline == shape("relation")


def test_conditions_have_amendment_2_shape():
    """data_body AMENDMENT 2 (signed 2026-08-14), built #73 item 23: the four
    descriptors sit at the top of each condition, `count` flattens, and `quantity`
    held {value, source_value} until the numeric shape flattened it into `numeric`
    and `source_numeric` (removed 2026-11-21). No per-element unit or approximate
    remains."""
    f = next(x for x in RECORDS["statement"][1]["fields"]
             if x["name"] == "conditions")
    names = [x["name"] for x in f["fields"]]
    assert names[:4] == ["variable", "unit", "source_unit", "approximate"]
    sub = {x["name"]: x for x in f["fields"]}
    # AMENDMENT 3 (2026-10-19): the value forms flatten to one value each.
    assert sub["count"]["type"] == "integer" and "fields" not in sub["count"]
    assert "fields" not in sub["numeric"] and "fields" not in sub["source_numeric"]
    assert "quantity" not in sub


def test_bodies_split_by_who_lays_out_the_bytes():
    """Lightsheet walkthrough L1-L3 (2026-09-25, docs/history/review/73/OPEN_ITEMS.md; not
    signed). `keys`, `complete` and `conditions` live on data_body, so an opaque
    body may describe its array and any body may carry a one-value fact of its own;
    only sampled_body declares a byte layout, and it gains `fill_value`.
    data_body plan AMENDMENT 6 (2026-10-22): `keys` became `dimensions` +
    `covariates` and `complete` was deleted."""
    db = {f["name"]: f for f in RECORDS["data_body"][1]["fields"]}
    db.update({f["name"]: f for f in RECORDS["data"][1]["fields"]})   # item 65
    sb = {f["name"] for f in RECORDS["sampled_body"][1]["fields"]}
    ob = {f["name"] for f in RECORDS["opaque_body"][1]["fields"]}
    assert {"dimensions", "covariates", "conditions"} <= set(db), sorted(db)
    assert not {"keys", "complete"} & set(db), sorted(db)
    # `datum_order` moved up to `data`, beside `keys`, 2026-10-20 (Haley audit D-5)
    assert sb == {"byte_order", "fill_value"}, sb
    assert "datum_order" in db
    assert ob == set(), ob
    # the key-positions edge follows `keys` up, so an opaque body's keys can use it
    assert "key_id" in {e["name"] for e in RECORDS["data"][1]["depends_on"]}
    assert "key_id" not in {e["name"] for e in RECORDS["sampled_body"][1]["depends_on"]}
    # a body's conditions have the statement's entry shape (Amendment 2)
    ss = next(f for f in RECORDS["statement"][1]["fields"]
              if f["name"] == "conditions")
    assert ([s["name"] for s in db["conditions"]["fields"]]
            == [s["name"] for s in ss["fields"]])
    # the rules live in the docs, since a per-document validator cannot see them
    chunk = next(s for s in db["dimensions"]["fields"] if s["name"] == "chunk")
    assert "sampled_body ONLY" in chunk["documentation"]
    assert "padding" in chunk["documentation"] and "fill_value" in chunk["documentation"]
    assert "EXACTLY the array's axes" in db["dimensions"]["documentation"]
    assert "chunk" not in {s["name"] for s in db["covariates"]["fields"]}
    rules = {r["name"]: r for r in RECORDS["data"][1]["rules"]}
    assert rules["dimension_chunk_sampled_only"]["fields"] == ["dimensions.chunk"]
    fv = next(f for f in RECORDS["sampled_body"][1]["fields"] if f["name"] == "fill_value")
    # #73 audit 2 D13: ONE fill value, a char literal read per datum_type.
    assert fv["mustBeNonEmpty"] is False and fv["blank_value"] == ""
    assert fv["type"] == "char" and fv["mustBeScalar"] is True


def test_chemical_formulation_dose_are_documents_with_one_how_much_each():
    """#73 item 59 (2026-09-25; not signed): chemical = what you buy, formulation =
    what you make (ingredients by edge), dose = what you give (formulation by edge),
    product = a bought item. No inline copies; `route` gone; moles type renamed."""
    def subs(c):
        return {f["name"]: f for f in RECORDS[c][1]["fields"][0]["fields"]}
    def edges(c):
        return {e["name"]: e for e in RECORDS[c][1]["depends_on"]}
    assert set(subs("chemical")) == {"substance", "concentration"}
    assert subs("chemical")["substance"]["mustBeNonEmpty"] is True
    assert edges("chemical")["product_id"]["must_refer_to_document_class"] == "entity"
    f = subs("formulation")
    # `type` since 2026-10-03 (did_v2_study_plan.md): what kind of mixture it is.
    assert set(f) == {"type", "ingredients", "ph", "osmolarity"}
    assert {s["name"] for s in f["ingredients"]["fields"]} == {
        "mass", "volume", "substance_amount", "count", "concentration"}
    ing = edges("formulation")["ingredient_id"]
    # `strain` since 2026-10-02 (plan section G): bacteria suspended in broth.
    assert ing["must_refer_to_document_class"] == "chemical,formulation,entity"   # a strain is an entity since 2026-10-08
    # min_count 0 since #73 audit 2 D13: a bought product need not list ingredients;
    # the `ingredients_or_product` rule says one of the two is present.
    assert ing["multiple"] and ing["ordered"] and ing["min_count"] == 0
    assert "ingredients_or_product" in {r["name"] for r in RECORDS["formulation"][1]["rules"]}
    d = subs("dose")
    # `ingredients` since 2026-10-21 (Jess Haley, [dose per ingredient]): the amount of
    # one ingredient, paired by order with a repeated `ingredient_id` edge on the dose.
    assert set(d) == {"mass", "volume", "substance_amount", "count", "amount_per_body_mass",
                      "ingredients"}
    assert {s["name"] for s in d["ingredients"]["fields"]} == {
        "mass", "volume", "substance_amount", "count", "amount_per_body_mass"}
    assert d["ingredients"]["mustBeScalar"] is False and d["ingredients"]["blank_value"] == []
    di = edges("dose")["ingredient_id"]
    assert di["must_refer_to_document_class"] == ing["must_refer_to_document_class"]
    assert di["multiple"] and di["ordered"] and di["min_count"] == 0
    assert di["mustBeNonEmpty"] is False
    assert {r["name"] for r in RECORDS["dose"][1]["rules"]} == {
        "ingredients_match_edges", "ingredient_in_formulation"}
    assert "route" not in d and "formulation" not in d
    assert {s["name"] for s in d["amount_per_body_mass"]["fields"]} >= {
        "grams_per_gram", "liters_per_gram", "moles_per_gram"}
    assert edges("dose")["formulation_id"]["mustBeNonEmpty"] is True
    assert "amount" not in RECORDS and "substance_amount" in RECORDS
    assert "osmolar" in {s["name"] for s in RECORDS["concentration"][1]["fields"][0]["fields"]}
    # a product is an `entity` of type product since 2026-10-08 (signed): its
    # catalog and lot numbers are text assertions, its vendor a `sold_by` relation
    assert "product" not in RECORDS
    reg = _load(os.path.join(os.path.dirname(VETA), "registry", "binding_registry_meta.json"))
    # sold_by by node (OBI:0000647 has_supplier, [vocabulary nodes] K4, L1)
    sold = next(r for r in reg["relation_bindings"] if r["relation"]["node"] == "OBI:0000647")
    assert sold["child_types"] == ["Product"] and sold["parent_types"] == ["organization"]


def test_value_descriptors_live_with_the_value():
    """#73 item 60 (2026-09-25; not signed): keys / complete / datum_type /
    source_datum_type / key_id (key_labels_id until 2026-10-05) / the `data_body` flag
    live on value; the
    statement keeps only the claim, and references a shared value through value_id."""
    dt = {f["name"] for f in RECORDS["value"][1]["fields"]}
    # `datum_type` became `data_type` 2026-10-08 (signed, composition plan sec. 2)
    # `data_body` became `external` 2026-12-01 ([data_body flag is external])
    assert dt == {"data_type", "source_data_type", "external"}
    # #73 item 65: the array shape is declared once, on the shared parent `data`.
    # `datum_order` joined `keys` here 2026-10-20 (Haley audit D-5): it describes the
    # same array, inline or in a body
    # AMENDMENT 6 (2026-10-22): `keys` became `dimensions` + `covariates`;
    # `complete` was deleted ([no complete]).
    assert {f["name"] for f in RECORDS["data"][1]["fields"]} == {
        "dimensions", "covariates", "datum_order"}
    assert "key_id" in {e["name"] for e in RECORDS["data"][1]["depends_on"]}
    ss = RECORDS["statement"][1]
    # `distributive` (2026-10-02): whether a statement about a group holds of each
    # member -- a fact about the claim, not a value descriptor, so it stays here.
    # `notes` (2026-10-14, Jess): prose about the claim, moved up from interaction
    # so that an assertion can say why it holds.
    assert {f["name"] for f in ss["fields"]} == {"variable", "conditions", "distributive", "notes"}
    # `coordinate_system_id` (Jess Haley, 2026-10-27 [site frame is a coordinate
    # system]): the optional coordinate system a statement's coordinates are in.
    assert {e["name"] for e in ss["depends_on"]} == {"entity_id", "value_id",
                                                     "coordinate_system_id"}
    for name in RECORDS:
        assert "storage_mode" not in _flat_field_types(name), name


def test_value_bearing_classes_are_data_types():
    """A class that carries a `value` payload is a concrete `value` (T3, T14;
    #73 item 19), so its leaves are a direction x a data type and a standalone value
    can be a `value_id` target or own a body.

    REGRESSION (2026-10-04 tenet audit): `humidity` (PR #86) was written ⊂ base and
    abstract, like every composite before section 12 reparents them, but was left
    out of section 12's DATA_TYPES list -- so it shipped outside `value` and no
    test noticed, because nothing asked this question of every class.

    Exempt by name, each for a stated reason: the time references (an anchored
    "when", T6/item 10, not a value of a quantity) and `demo` (NDI's demoNDI test
    fixture, whose `value` is the example calculator's input).
    """
    exempt_roots = {"time_reference"}
    exempt = {"demo"}
    disp = {e["class_name"]: e.get("disposition") for e in INDEX["schemas"]}
    checked, bad = 0, []
    for name, (tier, d) in RECORDS.items():
        if tier == "deprecated" or disp.get(name) == "retire" or name in exempt:
            continue
        # a value cell: `value`, or (since [a quantity cell is named for its kind],
        # Jess Haley, 2026-12-02) a value kind's field named for the kind. A
        # field named for its class outside the value family (`purpose.purpose`)
        # is not a value cell.
        chain = _chain(name)
        own = {f["name"] for f in d.get("fields", [])}
        if "value" not in own and not (name in own and "value" in chain):
            continue
        if exempt_roots & set(chain) or name == "value":
            continue
        checked += 1
        if "value" not in chain or d["document_class"].get("abstract"):
            bad.append(f"{name}: superclasses {[s['class_name'] for s in d['document_class']['superclasses']]}, "
                       f"abstract={d['document_class'].get('abstract')}")
    assert checked > 40, f"only {checked} value-bearing classes checked"
    assert not bad, "value-bearing classes outside value:\n  " + "\n  ".join(bad)


def test_item_generalises_timed_sequence():
    """`timed_sequence` became `item` (did_v2_study_plan.md, signed 2026-10-04): a value
    naming, at each position along its keys, ONE document out of the ordered list of
    distinct documents in `item_id`. Nothing in it is about stimuli or time: `item_id`
    may point at any document (a patch subject as well as a stimulus), the playlist
    field is `item`, and there are manipulation and calculation leaves."""
    assert "timed_sequence" not in RECORDS and "timed_sequence_manipulation" not in RECORDS
    _tier, d = RECORDS["item"]
    assert [s["class_name"] for s in d["document_class"]["superclasses"]] == ["value"]
    assert not d["document_class"].get("abstract")
    edge = {e["name"]: e for e in d["depends_on"]}["item_id"]
    assert edge["must_refer_to_document_class"] == "base"
    assert edge["multiple"] is True and edge["ordered"] is True
    val = next(f for f in d["fields"] if f["name"] == "item")   # the kind's cell
    subs = {s["name"] for s in val["fields"]}
    # AMENDMENT 6 (2026-10-22): `offset` and `control_item` are deleted; the end of
    # each presentation is the `offset time` covariate and the control the
    # `control condition` covariate ([control as covariate]).
    assert subs == {"item"}, subs
    assert "presentation_order" not in subs
    # the signed section puts many values in a body, so `value` cannot be required
    assert not val.get("mustBeNonEmpty"), "an item's values may sit in a body"
    # no item_manipulation / item_calculation since 2026-10-08: `item` is a mixin
    for leaf in ("item_manipulation", "item_calculation"):
        assert leaf not in RECORDS, leaf


def test_key_id_takes_positions_from_one_data_type():
    """`key_labels_id` / `labels_from` became `key_id` / `positions_from`
    (did_v2_study_plan.md, 2026-10-05): a key takes its positions from another
    document's value, mirroring `value_id`, and that document must be a value
    (a statement leaf such as an encounter-onset list, or a standalone value such as a
    gene list) -- never a subject, an entity or a body. No class keeps the old names."""
    edge = {e["name"]: e for e in RECORDS["data"][1]["depends_on"]}["key_id"]
    assert edge["must_refer_to_document_class"] == "value"
    assert edge["multiple"] and edge["ordered"]
    # AMENDMENT 6 (2026-10-22): the key's `positions_from` is the covariate's
    # `document` value form ([along by index]), renamed `key` (Jess Haley,
    # 2026-11-01, [covariate key]); the `key_id` edge stays.
    cov = next(f for f in RECORDS["data"][1]["fields"] if f["name"] == "covariates")
    names = {f["name"] for f in cov["fields"]}
    assert "key" in names and "positions_from" not in names and "document" not in names
    doc = next(f for f in cov["fields"] if f["name"] == "key")
    assert doc["type"] == "integer" and doc["blank_value"] == -1
    assert len(RECORDS) == CLASS_COUNT, f"{len(RECORDS)} schemas loaded, {CLASS_COUNT} registered"   # denominator
    for cls, (_tier, d) in RECORDS.items():
        assert "key_labels_id" not in {e["name"] for e in d.get("depends_on", [])}, cls
    # the calculation leaves are a mixin since 2026-10-08; the values stay
    for leaf, dt in (("time_calculation", "time"), ("acceleration_calculation", "acceleration")):
        assert leaf not in RECORDS and dt in RECORDS, leaf


def test_a_matrix_covariate_holds_an_array_at_each_position():
    """INVERTED 2026-10-22. This asserted a key carries no `matrix` form (AMENDMENT 4
    left a key whose positions are vectors undecided). data_body plan AMENDMENT 6
    decided it: a `matrix` covariate holds a whole array at each position, and the
    value's dimensions stay exactly its own axes (Jess Haley, 2026-10-22 [matrix
    covariate], answer "B"). The numeric shape (did_v2_numeric_shape_plan.md [one
    shape for measured numbers], section 4) folds it into `numeric`: "an array at
    each position adds dimensions"; `matrix` was removed 2026-11-21 (section 9
    step 4)."""
    cov = next(x for x in RECORDS["data"][1]["fields"] if x["name"] == "covariates")
    assert not any(x["name"] == "matrix" for x in cov["fields"])
    m = next(x for x in cov["fields"] if x["name"] == "numeric")
    assert m["type"] == "matrix" and m["mustBeScalar"] is False
    assert "an array at each position adds dimensions" in m["documentation"]
    rules = {r["name"]: r for r in RECORDS["data"][1]["rules"]}
    assert "followed by the array's own shape" in rules["covariate_shape"]["statement"]


# ---------------------------------------------------------------------------
# data_body plan AMENDMENT 6 (2026-10-22): dimensions and covariates replace keys.
# Decided by Jess Haley: [covariates], [conditions stay on the statement],
# [along by index], [matrix covariate], [no complete], [bare dimension],
# [epoch covariates]; [control as covariate] in the stimulus-response plan.
# ---------------------------------------------------------------------------

# `quantity` and `matrix` until 2026-11-21: the numeric shape's `numeric` holds both
# (did_v2_numeric_shape_plan.md [one shape for measured numbers], section 9 step 4)
_VALUE_FORMS = ("origin", "numeric", "count", "term", "text", "logical", "key")


def _a6_fields(cls, name):
    f = next(x for x in RECORDS[cls][1]["fields"] if x["name"] == name)
    return f, {x["name"]: x for x in f["fields"]}


def test_a6_dimension_entry_is_term_n_chunk():
    dims, sub = _a6_fields("data", "dimensions")
    assert list(sub) == ["term", "n", "chunk"]
    assert dims["mustBeScalar"] is False and dims["blank_value"] == []
    assert sub["term"]["type"] == "ontology_term" and sub["term"]["mustBeNonEmpty"] is True
    # `required` with the variables: data_body plan [covariate details] (5.4 "B"),
    # built with did_v2_go_forward_class_audit.md [every variable binding required].
    assert sub["term"]["constraints"]["binding"] == {"strength": "required",
                                                     "node_form": "curie"}
    assert sub["n"]["type"] == "integer" and sub["n"]["mustBeNonEmpty"] is True
    assert "NOT unique" in sub["term"]["documentation"]


def test_a6_covariate_entry_shape():
    _cov, sub = _a6_fields("data", "covariates")
    # `numeric`, `source_numeric`, `tolerance`, `source_origin`, `source_spacing`:
    # the new numeric shape (did_v2_numeric_shape_plan.md [one shape for measured numbers], Jess Haley 2026-11-17), where DID-matlab
    # did2.schema.numericShapeFields puts them; `quantity` and `matrix` removed
    # 2026-11-21 (the old shape, plan section 9 step 4)
    assert list(sub) == ["variable", "along", "unit", "source_unit", "approximate",
                         "numeric", "source_numeric", "tolerance",
                         "origin", "spacing", "source_origin", "source_spacing",
                         "count", "term", "text",
                         "logical", "key", "index", "cyclic"]
    assert sub["variable"]["mustBeNonEmpty"] is True
    assert sub["variable"]["constraints"]["binding"]["node_form"] == "curie"
    along = sub["along"]
    assert (along["type"], along["mustBeScalar"], along["mustBeNonEmpty"]) == (
        "integer", False, True)
    assert "0-based" in along["documentation"] and "NON-EMPTY" in along["documentation"]
    # flat numbers since the old {value, source_value} block was removed (2026-11-21)
    for flat in ("origin", "spacing", "source_origin", "source_spacing"):
        assert sub[flat]["type"] == "double" and sub[flat]["mustBeScalar"] is True, flat
        assert "fields" not in sub[flat], flat
    assert sub["logical"]["type"] == "boolean" and sub["logical"]["mustBeScalar"] is False
    assert sub["key"]["type"] == "integer" and sub["key"]["blank_value"] == -1
    # removed with the key entry; `document` renamed `key` ([covariate key])
    for gone in ("n", "regular", "positions_from", "chunk", "document"):
        assert gone not in sub, gone


def test_a6_rules_replace_the_key_rules():
    rules = {r["name"]: r for r in RECORDS["data"][1]["rules"]}
    assert set(rules) == {"covariate_one_value_form", "covariate_along",
                          "covariate_single_dimension_forms", "covariate_cyclic",
                          "dimension_chunk_sampled_only", "covariate_shape",
                          "variable_once"}, sorted(rules)
    for old in ("key_regular_origin_spacing", "key_positions_one_form",
                "key_chunk_sampled_only"):
        assert old not in rules
    # every field a rule names is declared (a rule over a missing field checks nothing)
    _c, cov = _a6_fields("data", "covariates")
    _d, dim = _a6_fields("data", "dimensions")
    declared = {"dimensions"} | {f"covariates.{k}" for k in cov} | {
        f"dimensions.{k}" for k in dim}
    for r in rules.values():
        assert set(r["fields"]) <= declared, (r["name"], set(r["fields"]) - declared)
    # `index` is named because it goes only beside `key` ([key covariate index])
    # the new numeric shape's fields go with their form (did_v2_numeric_shape_plan.md [one shape for measured numbers], Jess Haley 2026-11-17, section 6)
    assert {f"covariates.{x}" for x in _VALUE_FORMS} | {"covariates.spacing",
                                                          "covariates.index"} | {
        f"covariates.{x}" for x in ("source_numeric", "tolerance",
                                    "source_origin", "source_spacing")} == set(
        rules["covariate_one_value_form"]["fields"])
    assert "exactly one" in rules["covariate_single_dimension_forms"]["statement"]
    assert "non-empty" in rules["covariate_along"]["statement"]
    assert "distinct" in rules["covariate_along"]["statement"]


def _covariate_problems(dimensions, covariate):
    """The AMENDMENT 6 rules, transcribed, applied to one covariate entry."""
    out = []
    forms = [f for f in _VALUE_FORMS if f in covariate and f != "key"]
    if "key" in covariate and covariate["key"] >= 0:
        forms.append("key")
    if ("origin" in covariate) != ("spacing" in covariate):
        out.append("origin without spacing")
    if len(forms) != 1:
        out.append(f"value forms {forms}")
    # [key covariate index] (Jess Haley, 2026-11-01): `index` only beside `key`
    index = covariate.get("index")
    if index is not None and forms != ["key"]:
        out.append("index without key")
    along = covariate.get("along") or []
    if not along:
        out.append("along empty")
    if len(set(along)) != len(along):
        out.append("along repeats")
    if any(not 0 <= k < len(dimensions) for k in along):
        out.append("along out of range")
    if ("origin" in forms or "key" in forms) and len(along) != 1:
        out.append("single-dimension form along several")
    # [covariate details] 5.1a: `cyclic` only on origin+spacing or a numeric of one
    # number per position (`quantity`, not `matrix`, before the numeric shape)
    if covariate.get("cyclic") and (
            len(along) != 1 or not {"origin", "numeric"} & set(forms)
            or ("numeric" in forms and len(_nested_shape(covariate["numeric"])) != 1)):
        out.append("cyclic not origin+spacing or numeric along one")
    # rule `covariate_shape` ([covariate rules named] 6.1a); a key's `index`:
    # n integers >= 0 ([key covariate index])
    if forms == ["key"] and index is not None and not out:
        n = dimensions[along[0]]["n"]
        if len(index) != n or any(not isinstance(i, int) or i < 0 for i in index):
            out.append(f"index {index}, along extent {n}")
    if len(forms) == 1 and not out and forms[0] not in ("origin", "key"):
        form = forms[0]
        want = [dimensions[k]["n"] for k in along]
        got = _nested_shape(covariate[form])
        # a `numeric` may hold an array at each position: its own axes follow
        if got[:len(want)] != want or (form != "numeric" and len(got) != len(want)):
            out.append(f"shape {got}, along extents {want}")
    return out


def _nested_shape(v):
    """The shape of a JSON nested list (a scalar or a {name} term is one datum)."""
    shape = []
    while isinstance(v, list):
        shape.append(len(v))
        v = v[0] if v else None
    return shape


def _variable_once_problems(conditions, value_covariates, bodies_covariates):
    """Rule `variable_once`: a variable at most once across a statement's conditions,
    its value's covariates and any ONE body's covariates. RELAXED for covariates
    (Jess Haley, 2026-11-01, [covariate variable may repeat], "Yes, relax it"): a
    covariate is identified by its variable, its `along` and its `key`, so two
    covariates may share a variable when they differ in either; a condition's
    variable still appears nowhere else."""
    def key(v):
        return (v.get("node") or "").lower() or ("name", (v.get("name") or "").lower())

    def ident(c):
        k = c.get("key", -1)
        return (key(c["variable"]), tuple(sorted(c.get("along") or [])),
                -1 if k is None else k)
    out = []
    conds = [key(c["variable"]) for c in conditions]
    for body in bodies_covariates or [[]]:
        covs = list(value_covariates) + list(body)
        idents = [ident(c) for c in covs]
        cov_vars = {i[0] for i in idents}
        dup = sorted({str(i[0]) for i in idents if idents.count(i) > 1}
                     | {str(k) for k in conds if conds.count(k) > 1 or k in cov_vars})
        if dup:
            out.append(f"variable more than once: {dup}")
    return out


def test_a6_the_stimulus_presentation_example_satisfies_the_rules():
    # [presentation dimension term]: OBI:0000807, not the label `presentation`
    dims = [{"term": {"node": "OBI:0000807", "name": "presentation of stimulus"}, "n": 3}]
    covs = [
        {"variable": {"node": "EMPTY:0000368", "name": "onset time"}, "along": [0],
         "numeric": [0.0, 2.0, 4.0], "source_numeric": [0.0, 2.0, 4.0]},
        {"variable": {"node": "EMPTY:0000369", "name": "offset time"}, "along": [0],
         "numeric": [1.0, 3.0, 5.0], "source_numeric": [1.0, 3.0, 5.0]},
        {"variable": {"node": "XCO:0000099", "name": "control condition"}, "along": [0],
         "logical": [False, True, False]},
    ]
    for c in covs:
        assert _covariate_problems(dims, c) == [], c


def test_a6_rule_counterexamples_are_refused():
    two = [{"term": {"name": "row"}, "n": 4}, {"term": {"name": "column"}, "n": 5}]
    bad = {
        "along empty": {"variable": {}, "along": [], "count": [1]},
        "along repeats": {"variable": {}, "along": [0, 0], "count": [1]},
        "along out of range": {"variable": {}, "along": [2], "count": [1]},
        "value forms": {"variable": {}, "along": [0], "count": [1], "text": ["a"]},
        "origin without spacing": {"variable": {}, "along": [0], "origin": 0},
        "single-dimension form along several": {
            "variable": {}, "along": [0, 1], "origin": 0, "spacing": 1},
        "cyclic not origin+spacing or numeric along one": {
            "variable": {}, "along": [0], "term": [{"name": "a"}] * 4, "cyclic": True},
        # INVERTED 2026-10-22 ([covariate details] 5.1a): `count` and `matrix` were
        # allowed `cyclic`; only origin+spacing and quantity are now (`numeric` of
        # one number per position since the numeric shape)
        "cyclic not origin+spacing or numeric along one (count)": {
            "variable": {}, "along": [0], "count": [1, 2, 3, 4], "cyclic": True},
        "cyclic not origin+spacing or numeric along one (array per position)": {
            "variable": {}, "along": [0], "numeric": [[0, 0]] * 4, "cyclic": True},
        "shape": {"variable": {}, "along": [0], "count": [1, 2, 3]},
        "shape (order)": {"variable": {}, "along": [1, 0], "logical": [[True] * 5] * 4},
        "shape (numeric along its dimension)": {
            "variable": {}, "along": [0], "numeric": [1, 2, 3]},
        "value forms (the old shape is no form)": {
            "variable": {}, "along": [0], "quantity": {"value": [1, 2, 3, 4]}},
    }
    for why, c in bad.items():
        got = _covariate_problems(two, c)
        assert any(g.startswith(why.split(" (")[0]) for g in got), (why, got)
    # the shape rule's positive cases: along order, an array's own axes after them
    ok = [{"variable": {}, "along": [1, 0], "logical": [[True] * 4] * 5},
          {"variable": {}, "along": [0], "numeric": [[0.0, 1.0]] * 4},
          {"variable": {}, "along": [0], "numeric": [0.0, 1.0, 2.0, 3.0],
           "cyclic": True},
          {"variable": {}, "along": [1], "origin": 0, "spacing": 1,
           "cyclic": True}]
    for c in ok:
        assert _covariate_problems(two, c) == [], c
    # a key form along one dimension is fine; -1 is "not used"
    assert _covariate_problems(two, {"variable": {}, "along": [1], "key": 0}) == []
    assert _covariate_problems(two, {"variable": {}, "along": [1], "key": -1}) == [
        "value forms []"]


def test_key_covariate_index():
    """Jess Haley, 2026-11-01 [key covariate index] ("2. Ok"): a `key` covariate
    may carry `index`, one 0-based entry number per position of its dimension;
    position k is entry index[k] of the keyed document's value. Without it,
    position k is entry k."""
    _cov, sub = _a6_fields("data", "covariates")
    ix = sub["index"]
    assert (ix["type"], ix["mustBeScalar"], ix["mustBeNonEmpty"], ix["blank_value"]) == (
        "integer", False, False, [])
    assert "[key covariate index]" in ix["documentation"]
    assert "[key covariate index]" in sub["key"]["documentation"]
    rules = {r["name"]: r for r in RECORDS["data"][1]["rules"]}
    for name in ("covariate_one_value_form", "covariate_shape"):
        assert "covariates.index" in rules[name]["fields"], name
        assert "[key covariate index]" in rules[name]["statement"], name
    rows = [{"n": 3}]
    gene = {"node": "NCIT:C16612", "name": "Gene"}
    # the sketch Jess approved
    a = {"variable": gene, "along": [0], "key": 0, "index": [5, 5, 9]}
    b = {"variable": gene, "along": [0], "key": 1, "index": [12, 30, 4]}
    assert _covariate_problems(rows, a) == [] and _covariate_problems(rows, b) == []
    assert _variable_once_problems([], [a, b], []) == []
    assert _covariate_problems(rows, {"variable": gene, "along": [0], "key": 0}) == []
    assert _covariate_problems(rows, dict(a, index=[5, 5])) != []
    assert _covariate_problems(rows, dict(a, index=[5, -1, 9])) != []
    assert _covariate_problems(rows, {"variable": gene, "along": [0], "count": [1, 2, 3],
                                      "index": [0, 1, 2]}) != []


# test_a6_epoch_copy_is_the_same_entry_and_says_document_is_unusable: removed
# 2026-11-19; `acquisition_epoch`, which held the epoch's copy of the
# dimensions/covariates entry, was deleted with the last retire classes
# ([retired classes leave V2] step 3): an element_epoch is handed on as v1
# (DID-matlab #481) and dissolved by resolveEpochProbemap, so `data` holds the
# one copy (test_all_axes_declarations_are_the_one_entry pins that).


def test_a6_no_class_declares_the_removed_fields():
    """`keys`, `complete`, `regular`, `positions_from` and item's `offset` /
    `control_item` are gone everywhere (a tombstone keeps v1 names; none of these is
    a v1 field name of a tombstone that declares it)."""
    hits = []

    def walk(fields, path):
        for f in fields or []:
            p = path + f["name"]
            if f["name"] in ("keys", "positions_from", "control_item") or (
                    f["name"] in ("complete", "regular") and f["type"] == "boolean"):
                hits.append(p)
            walk(f.get("fields"), p + ".")

    assert len(RECORDS) == CLASS_COUNT, (len(RECORDS), CLASS_COUNT)
    for cls, (tier, d) in RECORDS.items():
        if tier == "deprecated":
            continue
        walk(d.get("fields"), cls + ".")
    assert not hits, hits
    item_value = next(f for f in RECORDS["item"][1]["fields"] if f["name"] == "item")
    assert [s["name"] for s in item_value["fields"]] == ["item"]


def test_a6_control_condition_term_is_registered_under_the_xco_prefix():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "schemas", "registry", "CURIE_lookups_meta.json")) as fh:
        xco = json.load(fh)["prefixes"]["xco"]
    assert xco["spelling"] == "XCO" and xco["uri_base"].endswith("/obo/XCO_")
    with open(os.path.join(root, "schemas", "registry", "did_v2_term_registry.json")) as fh:
        terms = json.load(fh)["terms"]
    row = [t for t in terms if t["node"] == "XCO:0000099"]
    assert len(row) == 1 and row[0]["name"] == "control condition", row
    assert "[control as covariate]" in row[0]["decided"]


# ---------------------------------------------------------------------------
# 2026-10-22, Jess Haley, did_v2_data_body_model_plan.md: [covariate details],
# [covariate rules named], [presentation dimension term], [onset and offset
# terms], [tuning grid].
# ---------------------------------------------------------------------------

def test_a6_cyclic_only_on_origin_spacing_or_quantity():
    rules = {r["name"]: r for r in RECORDS["data"][1]["rules"]}
    r = rules["covariate_cyclic"]
    # `numeric` takes `quantity`'s place in the new numeric shape (did_v2_numeric_shape_plan.md [one shape for measured numbers], Jess Haley 2026-11-17)
    # `quantity` removed with the old shape (2026-11-21, plan section 9 step 4)
    assert set(r["fields"]) == {"covariates.cyclic", "covariates.along", "covariates.origin",
                                "covariates.spacing", "covariates.numeric"}, r["fields"]
    assert "[covariate details]" in r["statement"]
    # `acquisition_epoch`'s copy left with the class (2026-11-19, [retired
    # classes leave V2] step 3); `data` holds the one entry.
    for cls in ("data",):
        _c, cov = _a6_fields(cls, "covariates")
        doc = cov["cyclic"]["documentation"]
        assert "`origin`+`spacing` or a `numeric` covariate" in doc and "not on `count`" in doc, cls


def test_a6_covariate_shape_and_variable_once_are_named_rules():
    """The names are shared with DID-matlab did2.build, which enforces them."""
    rules = {r["name"]: r for r in RECORDS["data"][1]["rules"]}
    shape, once = rules["covariate_shape"], rules["variable_once"]
    assert "covariates.along" in shape["fields"] and "dimensions.n" in shape["fields"]
    assert "covariates.numeric" in shape["fields"] and "covariates.matrix" not in shape["fields"]
    assert "in `along` order" in shape["statement"]
    assert "followed by the array's own shape" in shape["statement"]
    assert once["fields"] == ["covariates.variable", "covariates.along", "covariates.key"]
    assert "at most once" in once["statement"] and "`conditions`" in once["statement"]
    assert "any one of its bodies' `covariates`" in once["statement"]


def test_a6_variable_once_counterexamples():
    onset = {"variable": {"node": "EMPTY:0000368", "name": "onset time"}}
    ctrl = {"variable": {"node": "XCO:0000099", "name": "control condition"}}
    assert _variable_once_problems([], [onset, ctrl], [[], []]) == []
    # two bodies may each carry the same variable: each is checked on its own
    assert _variable_once_problems([], [], [[onset], [onset]]) == []
    assert _variable_once_problems([onset], [onset], []) != []
    assert _variable_once_problems([], [onset], [[ctrl], [onset]]) != []
    # a label and a node are different keys; two labels of one name are one
    assert _variable_once_problems([{"variable": {"name": "x"}}], [{"variable": {"name": "X"}}],
                                   []) != []


def test_variable_once_is_relaxed_for_covariates():
    """Jess Haley, 2026-11-01 [covariate variable may repeat] ("Yes, relax it", to
    "Why can't covariates use the same variable?"): two covariates may share a
    variable when they differ in `along` (a channel x channel matrix) or in `key`
    (the two gene columns of a gene-list mapping). Conditions still allow each
    variable once, and never beside a covariate of the same variable."""
    gene = {"node": "", "name": "gene"}
    chan = {"node": "", "name": "channel"}
    a = {"variable": gene, "along": [0], "key": 0}
    b = {"variable": gene, "along": [0], "key": 1}
    assert _variable_once_problems([], [a, b], []) == []
    assert _variable_once_problems([], [a, dict(a)], []) != []
    rows = {"variable": chan, "along": [0], "term": [{"name": "A"}, {"name": "B"}]}
    cols = {"variable": chan, "along": [1], "term": [{"name": "A"}, {"name": "B"}]}
    assert _variable_once_problems([], [rows, cols], []) == []
    assert _variable_once_problems([], [rows, dict(rows)], []) != []
    # a condition stays once, and never beside a covariate of its variable
    assert _variable_once_problems([{"variable": chan}], [rows, cols], []) != []
    assert _variable_once_problems([{"variable": gene}, {"variable": gene}], [], []) != []
    once = {r["name"]: r for r in RECORDS["data"][1]["rules"]}["variable_once"]
    assert "differ in `along` or in `key`" in once["statement"]
    assert "[covariate variable may repeat]" in once["statement"]


def test_a6_presentation_onset_offset_terms_are_registered():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "schemas", "registry", "did_v2_term_registry.json")) as fh:
        terms = json.load(fh)["terms"]
    want = {"OBI:0000807": ("presentation of stimulus", "[presentation dimension term]"),
            "EMPTY:0000368": ("onset time", "[onset and offset terms]"),
            "EMPTY:0000369": ("offset time", "[onset and offset terms]")}
    for node, (name, tag) in want.items():
        row = [t for t in terms if t["node"] == node]
        assert len(row) == 1 and row[0]["name"] == name, (node, row)
        assert row[0]["status"] == "decided" and tag in row[0]["decided"], row
    assert not [t for t in terms if t["name"] in ("onset time", "offset time")
                and t["status"] == "staged"]


def test_a6_tuning_curve_dimensions_follow_the_tuning_grid_decision():
    value = next(f for f in RECORDS["tuning_curve"][1]["fields"] if f["name"] == "tuning_curve")
    doc = value["documentation"]
    assert "full grid" in doc and "`stimulus condition` dimension" in doc
    assert "[tuning grid]" in doc


def test_no_deprecated_tier():
    """Decided by Jess Haley, 2026-10-27 [carried v1 validates against NDI
    templates] (did_v2_go_forward_class_audit.md): a document carried whole as v1
    is validated against NDI-matlab's v1 templates, not did-schema tombstones;
    then every `deprecated/` tombstone and V2 `base.name` are deleted. V2
    `base.name` waits ([base.name kept until retire classes leave], Jess Haley,
    2026-10-29); the tombstones go now.

    This replaces the tests that pinned the tombstones' existence (image,
    image_collection, image_stack, image_stack_parameters). Their premise, "a
    passthrough with no schema quarantines", stopped being true in DID-matlab:
    `v1_to_v2.m` counts such a document (`passthrough_unvalidated_no_schema`)
    and DID-matlab's passthrough tests assert it is not quarantined.
    """
    assert len(RECORDS) == CLASS_COUNT, f"{len(RECORDS)} schemas loaded, {CLASS_COUNT} registered"   # denominator
    folders = {e["family"] for e in INDEX["schemas"]}
    assert "deprecated" not in folders, folders
    assert not os.path.isdir(os.path.join(VETA, "deprecated"))
    for cls in ("image", "image_collection", "image_stack", "image_stack_parameters",
                "lightsheet_zarr_level", "lightsheet_zarr_pyramid", "projectvar",
                "stimulus_parameter_table"):
        assert cls not in RECORDS, cls
