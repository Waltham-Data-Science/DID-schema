"""Every relation declares what passes along it (did_v2_relation_inheritance_plan.md).

Tenet T17 reads what reaches a child from its parent off the relation's own
`passes` in binding_registry_meta.json, so a reader cannot disagree with the
schema and a new relation cannot be added without the choice being made.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REG = ROOT / "schemas" / "registry" / "binding_registry_meta.json"
BASE = ROOT / "schemas" / "did_v2" / "document.json"   # the root class, `base` until [flat document layout is the target]
INTERACTION = ROOT / "schemas" / "did_v2" / "interaction.json"
PASSES = {"assertions", "distributive", "context", "nothing"}
# entity types are stored by their ontology label since 2026-10-22 (Jess Haley
# [vocabulary nodes] L2); the endpoint lists name them by handle, in
# `<side>_entity_types` (Jess Haley, 2026-12-27 [one consistency batch], the
# 2026-12-27 v2 schema review's D1)
PHYSICAL = ["organism", "culture", "tissue", "cell", "group", "device", "material"]


def _rows():
    return json.loads(REG.read_text())["relation_bindings"]


def _row(node):
    # by node: the stored name is the ontology label (Jess Haley 2026-10-22
    # [vocabulary nodes] L1), and code matches relations by node
    return next(r for r in _rows() if r["relation"]["node"] == node)


def test_every_relation_declares_one_of_the_four_values():
    rows = _rows()
    assert rows, "no relation_bindings rows read"
    bad = [r["relation"]["name"] for r in rows if r.get("passes") not in PASSES]
    assert not bad, f"{len(bad)} of {len(rows)} row(s) without a valid `passes`: {bad}"


def test_the_inheriting_relations_are_the_ones_t17_names():
    by = {}
    for r in _rows():
        by.setdefault(r["passes"], set()).add(r["relation"]["node"])
    # aliquot_of and passage_of folded into sample_of, "derives from part of"
    # (Jess Haley 2026-10-22 [vocabulary nodes] K5). By node (L1): part_of,
    # sample_of, instance_of; member_of; contained_in.
    assert by["assertions"] == {"BFO:0000050", "ENVO:01003004", "EMPTY:0000382"}
    assert by["distributive"] == {"RO:0002350"}
    # connected to (RO:0002170) passes nothing again: the session index no
    # longer reads `passes` ([session placement is its own column], Jess
    # Haley, 2026-12-11); it places a wired probe in its rig's sessions
    # through `places_child_in_parent_sessions` (test below)
    assert by["context"] == {"RO:0001025"}


def test_session_placement_is_its_own_column():
    """Decided by Jess Haley, 2026-12-11 [session placement is its own
    column], [relations place by link and by containment]
    (did_v2_go_forward_class_audit.md): every relation_bindings row carries a
    yes/no `places_child_in_parent_sessions`, apart from `passes`; the rows
    that say yes are the physical containment rows `part of`, `located in`,
    `connected to`, and `sameAs`. [wiring places a probe in its rig's
    sessions]: `connected to` is one of them."""
    rows = _rows()
    assert rows, "no relation_bindings rows read"
    col = "places_child_in_parent_sessions"
    bad = [r["relation"]["name"] for r in rows if not isinstance(r.get(col), bool)]
    assert not bad, f"{len(bad)} of {len(rows)} row(s) without a true/false `{col}`: {bad}"
    yes = {r["relation"]["node"] for r in rows if r[col]}
    assert yes == {"BFO:0000050", "RO:0001025", "RO:0002170", "owl:sameAs"}


def test_part_of_is_physical_and_records_use_included_in():
    part = _row("BFO:0000050")
    assert part["relation"]["name"] == "part of"
    # [software components are named as their repo calls them] (Jess Haley,
    # 2026-12-11, did_v2_go_forward_class_audit.md): a software component is
    # "part of" its program, so `software` joins the physical types
    assert part["child_entity_types"] == PHYSICAL + ["software"]
    assert part["parent_entity_types"] == PHYSICAL + ["software"]
    assert part["child_classes"] == [] and part["parent_classes"] == []
    inc = _row("schema:isPartOf")
    assert inc["relation"]["name"] == "isPartOf"
    assert inc["passes"] == "nothing"
    # a recording epoch is included_in its session where membership is
    # stated (DID-matlab epochMint and NDI write it: [session membership is
    # stated, not stored], 2026-11-30), so the row takes the epoch as a child
    # and the Session as its parent
    assert set(inc["child_entity_types"]) == {"session", "study", "epoch"}
    assert set(inc["parent_entity_types"]) == {"study", "dataset", "session"}


def test_subjects_and_rigs_participate_in_their_sessions():
    """Decided by Jess Haley, 2026-12-11 [every subject states its session]
    and [every rig states its session] (did_v2_go_forward_class_audit.md):
    one bound relation, "participates in" (RO:0000056), from a subject (an
    organism or a cell culture) or a rig (a device) to the Session entity;
    it passes nothing.

    Widened by Jess Haley, 2026-12-22 [time places statements, participation
    places entities] (did_v2_go_forward_class_audit.md): "`participates in` a
    session or an epoch, for any entity", so the child is any entity and the
    parent a Session or a recording epoch (it was organism, cell culture or
    device -> Session)."""
    r = _row("RO:0000056")
    assert r["relation"]["name"] == "participates in"
    assert r["class"] == "directed_relation"
    assert r["child_classes"] == ["entity"] and r["child_entity_types"] == []
    assert set(r["parent_entity_types"]) == {"session", "epoch"}
    assert r["passes"] == "nothing"
    assert r["timed"] is False
    assert r["places_child_in_parent_sessions"] is False


def test_a_study_names_its_subjects_by_has_participant():
    """Jess Haley, 2026-12-22 [the four experimental units] and [time places
    statements, participation places entities]
    (did_v2_go_forward_class_audit.md): a study "links to its sessions and
    subjects by relations, and holds no membership itself", and an entity is
    in a unit when a relation states it, "a study's 'has participant'". One
    bound relation, "has participant" (RO:0000057), from the Study entity to
    a subject; it passes nothing and places the study in no session (the
    study holds no membership; membership passes upward only)."""
    r = _row("RO:0000057")
    assert r["relation"]["name"] == "has participant"
    assert r["class"] == "directed_relation"
    assert r["child_entity_types"] == ["study"]
    assert set(r["parent_entity_types"]) == {"organism", "culture"}
    assert r["passes"] == "nothing"
    assert r["timed"] is False
    assert r["places_child_in_parent_sessions"] is False
    # a session is part of a study by the existing `isPartOf` row
    inc = _row("schema:isPartOf")
    assert "session" in inc["child_entity_types"] and "study" in inc["parent_entity_types"]


def test_the_containment_rows_pass_membership():
    """Jess Haley, 2026-12-22 [time places statements, participation places
    entities]: "containment passes along where the relation's binding says
    so". The binding that says so is the `places_child_in_parent_sessions`
    column ([session placement is its own column]); `part of` and `located
    in` say yes."""
    for node in ("BFO:0000050", "RO:0001025"):
        assert _row(node)["places_child_in_parent_sessions"] is True, node


def test_session_membership_is_stated_not_stored():
    """Decided by Jess Haley, 2026-11-30 [session membership is stated, not
    stored] (did_v2_go_forward_class_audit.md): the required `session_id` edge
    on every document is removed (it was the field `base.session_id` until
    2026-10-20). Every interaction has a time that names its frame: Decided
    by Jess Haley, 2026-12-10 [an interaction's time is shared or inline,
    and names its frame] amends the `time_reference_id` part of that
    decision, so the edge stays OPTIONAL (an inline time is the other way),
    the rules `interaction_has_time` and `time_shared_or_inline` enforce it,
    and an inline time's `frame_id` is declared on `interaction`."""
    root = json.loads(BASE.read_text())
    assert root["document_class"]["class_name"] == "document"
    assert "session_id" not in {f["name"] for f in root["fields"]}
    assert "session_id" not in {d["name"] for d in root["depends_on"]}
    inter = json.loads(INTERACTION.read_text())
    deps = {d["name"]: d for d in inter["depends_on"]}
    assert deps["time_reference_id"]["mustBeNonEmpty"] is False
    assert "frame_id" in deps
    assert "time_reference" in {f["name"] for f in inter["fields"]}
    rules = {r["name"] for r in inter.get("rules", [])}
    assert {"interaction_has_time", "time_shared_or_inline"} <= rules


def test_dataset_level_kinds_are_a_closed_list():
    """Decided by Jess Haley, 2026-12-10 [dataset-level documents have no
    session membership] (did_v2_go_forward_class_audit.md): only a closed
    list of kinds may be session-less -- the dataset entity, people,
    organizations, funding, publications, software and method documents.
    Decided by Jess Haley, 2026-12-11 [relations place by link and by
    containment] (3): protocols join the list; strains, products and studies
    stay off it.
    The registry lists them by entity type (node, as the entity type
    bindings register it) and by class name; DID-matlab's integrity check
    reads the list and reports any other v2 document with no session
    membership as an orphan. Decided by Jess Haley, 2026-12-11 [migration
    record restored] and [orphan report unchanged]: the `migration` record is
    a session-less kind, the only one added. Decided by Jess Haley,
    2026-12-22 [a study is on the dataset-level list]: a study joins the
    list; strains and products stay off it."""
    reg = json.loads(REG.read_text())
    rows = reg["session_less_kinds"]
    types = {r["entity_type"]["node"] for r in rows if "entity_type" in r}
    classes = {r["class_name"] for r in rows if "class_name" in r}
    assert types == {"NCIT:C47824", "NCIT:C25190", "OBI:0000245", "NCIT:C16644",
                     "IAO:0000311", "IAO:0000010", "OBI:0000272", "NCIT:C63536"}
    # strain, product
    assert not types & {"NCIT:C14419", "schema:Product"}
    assert classes == {"method", "migration"}
    assert len(rows) == len(types) + len(classes), "one row per kind"
    bound = {r["node"]: r["type"] for r in reg["entity_type_bindings"]}
    for r in rows:
        if "entity_type" in r:
            t = r["entity_type"]
            assert bound.get(t["node"]) == t["name"], t
    assert (ROOT / "schemas" / "did_v2" / "method.json").is_file()
    assert (ROOT / "schemas" / "did_v2" / "migration.json").is_file()


def test_every_binding_row_has_one_code_handle():
    """Decided by Jess Haley, 2026-12-27 [one consistency batch]
    (did_v2_go_forward_class_audit.md; the 2026-12-27 v2 schema review's D1): a
    `handle` column on every entity_type_bindings and relation_bindings row, the
    snake_case name code uses (DID-matlab did2.build.vocabulary, NDI-matlab
    ndi.v2.vocabNodes), beside the node and the stored label. One handle per
    node: the two rows of one relation (directed and undirected, or the
    clock_alignment row and its directed twin) share it."""
    reg = json.loads(REG.read_text())
    seen = 0
    for table, node_of in (("entity_type_bindings", lambda r: r["node"]),
                           ("relation_bindings", lambda r: r["relation"]["node"])):
        rows = reg[table]
        assert rows, f"no {table} rows read"
        seen += len(rows)
        h_node = {}
        for r in rows:
            h = r.get("handle")
            assert isinstance(h, str) and h and h == h.lower() and " " not in h, (table, r)
            assert h_node.setdefault(h, node_of(r)) == node_of(r), (table, h)
        assert len(set(h_node.values())) == len(h_node), f"{table}: a node with two handles"
    print(f"DENOMINATOR: {seen} binding row(s) inspected")
    ent = {r["node"]: r["handle"] for r in reg["entity_type_bindings"]}
    assert ent["NCIT:C47824"] == "dataset" and ent["OBI:0001876"] == "culture"
    assert ent["EMPTY:0000383"] == "epoch"
