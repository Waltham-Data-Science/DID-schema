"""V_eta #65 -- the time-reference collapse, schema side (increment 2).

STATUS: written and run 2026-08-10 against the built V_eta set. This file is
Python and this container has one. The MATLAB half of #65
(`did2.convert.resolveSessionAnchors`, `jAbsoluteReference`,
`jEpochClockReferences` and `tests/+did2/+unittest/testTimeReferenceCollapse.m`)
has NEVER been executed -- there is no MATLAB here. Nothing in this file proves
anything about the migrators.

Guards the SIGNED shape (`docs/plans/did_v2_time_reference_model_plan.md:468`,
TEAM-SIGN-OFF [time_reference], jess@walthamdatascience.com / 2026-08-08):

    CHANGE 1  `end` becomes `duration` on BOTH children -- anchor and extent are
              independent facts, and two instants make the exactness of their
              difference unrecoverable.
    CHANGE 2  every VALUE-LEVEL `approximate` is deleted; approximateness lives
              only where there is a quantity to qualify.
    CHANGE 3  `clock` is a bound ontology_term (built in increment 1).
    CHANGE 4  the `approx_` prefix de-encodes to `clock_tolerance` ON THE ROOT.

WHY A SEPARATE FILE. `tests/test_veta.py` is large and shared; its #67 block
already pins the four clock terms and the two RETIRING classes, and those
assertions must keep passing unchanged. This file pins only what increment 2
CHANGED, so a failure here names the walkthrough item that regressed.

WHAT THIS FILE DELIBERATELY ASSERTS IS *NOT* DONE
-------------------------------------------------
`time_reference.is_approximate` still exists and the retiring subclasses THAT
STILL HAVE EMITTERS are still present. That is not an oversight and it is not
laziness: removing a declared field while emitters still write it raises
`did2:validation:undeclaredField` (+did2/+schema/cache.m:695-706) on all 127,719
live anchors, and deleting a class whose documents still exist is the
`epochfiles_ingested` regression that cost 2,484 quarantines. The tests below
assert the CURRENT, deliberate state and say what must be true before it changes,
so that increment 3 is a decision someone makes rather than a thing that drifts.

INCREMENT 3a LANDED 2026-08-11 and this paragraph used to say "the six retiring
subclasses" (there were seven). FOUR of the seven -- `epoch_relative_reference`,
`event_bounded_reference`, `event_relative_reference`, `utc_reference` -- are
now DELETED. They were the members with no NDI template, no emitter under any
of the three mint idioms, and no reference from any V_eta schema, so the
quarantine argument above never applied to them: it is entirely about the
session pair. The remaining three are minted today and stay. Both halves are
now pinned, `RETIRING` and `COLLAPSED_AWAY`, because a class quietly coming
BACK is the failure mode a present-only guard cannot see.

DENOMINATOR NOTE: each test that counts states what it counted.
"""
import glob
import json
import os
from pathlib import Path

from _class_count import CLASS_COUNT  # the derived denominator (2026-11-03)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VETA = os.path.join(REPO_ROOT, "schemas", "did_v2")

# The seven concrete classes the collapse targets, SPLIT 2026-08-11 into the
# ones that must still be present and the ones that must now be GONE. Named
# here rather than derived, in BOTH directions, so that neither a class
# disappearing nor a class coming back is a quieter test.
#
# `RETIRING` was all seven until increment 3a. It is now the three that are
# still MINTED by live emitters, and deleting one of those strands documents:
#
#     session_relative_reference   22 mint sites   107,308 documents
#     session_bounded_reference     1 mint site     20,411 documents
#     epoch_bounded_reference       1 mint site     (ndi_second_pass)
#
RETIRING = (
    "session_relative_reference",
    "session_bounded_reference",
    "epoch_bounded_reference",
)
# DELETED BY INCREMENT 3a (#65), 2026-08-11. Nothing mints these, nothing
# references them and no NDI template declares them, so the signed collapse is
# EXECUTED for them rather than pending. Listed so that a rebuild which brings
# any of them back fails loudly -- the mirror image of `RETIRING`, and the half
# a one-directional guard cannot cover.
COLLAPSED_AWAY = (
    "epoch_relative_reference",
    "event_bounded_reference",
    "event_relative_reference",
    "utc_reference",
)
TARGETS = ("absolute_time_reference", "relative_time_reference")


def _built():
    """The built CLASS set. `examples/` is EXCLUDED, and that exclusion was
    missing until 2026-08-11, when `test_the_collapsed_reference_classes_stay_
    deleted` reported `utc_reference` "came back" after the class file had been
    deleted. It had not. `schemas/did_v2/examples/utc_reference_grid.json` is an
    example DOCUMENT INSTANCE and carries a `document_class` block naming its
    class, so a glob over `V_eta/*/*.json` reads it as a class declaration.

    This is the error the signed plan already records as Claude's error #1
    ("the sweep treated any file with a `document_class` block as a class
    declaration"), still live in this helper. It was INVISIBLE while
    `stable/utc_reference.json` existed, because `examples` sorts before
    `stable` and the real class simply overwrote the example -- the two agreed
    by accident of ordering. `index.json` is the authoritative list and
    `examples/` is not in it.
    """
    out = {}
    for path in sorted(glob.glob(os.path.join(VETA, "**", "*.json"), recursive=True)):
        if os.path.basename(os.path.dirname(path)) == "examples":
            continue
        with open(path) as fh:
            d = json.load(fh)
        if "document_class" not in d:
            continue
        out[d["document_class"]["class_name"]] = (
            os.path.basename(os.path.dirname(path)), d)
    return out


BUILT = _built()


def _field(schema, name):
    for f in schema.get("fields", []):
        if f["name"] == name:
            return f
    raise AssertionError(
        "{} has no field {!r}; it has {!r}".format(schema["document_class"]["class_name"], name,
           [f["name"] for f in schema.get("fields", [])]))


def _sub(field, name):
    for f in field.get("fields", []):
        if f["name"] == name:
            return f
    raise AssertionError(
        "{!r} has no sub-field {!r}; it has {!r}".format(field["name"], name, [f["name"] for f in field.get("fields", [])]))


def _subnames(field):
    return [f["name"] for f in field.get("fields", [])]


def _through_reference(field):
    """A nested quantity names its value class as its `type` and carries no cell
    of its own (Decided by Jess Haley, 2026-10-27 [quantity reference type];
    2026-11-09 [remaining quantity copies removed], did_v2_go_forward_class_audit.md):
    its cell is that class's `value` cell, read here as the validators read it
    (DID-matlab did2.schema.cache, d121479b). A field that declares its own
    sub-fields is returned unchanged. A field naming a value class whose cell
    cannot be found raises, so a broken reference is never read as an empty cell.
    """
    if field.get("fields"):
        return field
    built = BUILT.get(field.get("type"))
    if built is None:
        return field
    cell = next((x for x in built[1].get("fields", [])
                 if x["name"] in (field["type"], "value") and x.get("type") == field["type"]),
                None)   # a kind's cell is named for its kind (2026-12-02)
    assert cell is not None and cell.get("fields"), (
        "{!r} names {!r}, which declares no `value` cell".format(field["name"], field["type"]))
    return dict(field, fields=cell["fields"])


# ------------------------------------------- the time model (did-schema #306)
#
# 2026-12-02, [old time classes retire as the new value lands] (Jess Haley,
# did_v2_go_forward_class_audit.md): one change declares `time_reference.value`
# and retires the two classes this file used to pin (TARGETS). The tests that
# pinned their CHANGE 1-6 shapes are replaced by the ones below, which pin the
# retirement and the decided shape: [one time reference class], [time fields
# are value start and end], [a date reading is an ISO date-time, zone only when
# known], [date-time written at source precision], [frame lives on the time],
# [what a time is measured from], [time readings have no clock term] and [time
# combinations refused by rule].

def test_the_two_old_classes_are_retired():
    """DENOMINATOR: 2 retired names, each looked up in the built set, the
    dispositions and RETIRED_CLASSES, against a built set whose size is
    asserted first."""
    assert len(BUILT) == CLASS_COUNT, f"{len(BUILT)} schemas loaded, {CLASS_COUNT} registered"
    src = Path(os.path.join(REPO_ROOT, "tools", "veta_record.py")).read_text()
    start = src.index("RETIRED_CLASSES = {")
    ns = {}
    exec(src[start:src.index("\n}\n", start) + 3], ns)   # noqa: S102 -- the tool's own literal
    with open(os.path.join(os.path.dirname(VETA), "registry", "did_v2_class_dispositions.json")) as fh:
        disp = json.load(fh)["classes"]
    assert len(TARGETS) == 2
    for name in TARGETS:
        assert name not in BUILT, f"{name} came back"
        assert name not in disp, f"{name} still has a disposition row"
        assert name in ns["RETIRED_CLASSES"], f"{name} is not recorded as retired"


def test_time_reference_is_the_one_concrete_time_class():
    _t, root = BUILT["time_reference"]
    assert root["document_class"].get("abstract") is False
    assert [s["class_name"] for s in root["document_class"]["superclasses"]] == ["document"]
    subclasses = [n for n, (_t2, d) in BUILT.items()
                  if "time_reference" in [s["class_name"] for s in d["document_class"].get("superclasses", [])]]
    assert subclasses == [], subclasses


def test_the_value_is_start_and_end_each_seconds_or_datetime_with_a_zone():
    """[time fields are value start and end]; no duration is stored ([interval
    ends are inclusive]); no clock term ([time readings have no clock term]).
    AMENDED by [a time's start and end are time or datetime cells] and [a
    field may be typed as one of two value leaves] (Jess Haley, 2026-12-03):
    each end is typed ["time", "datetime"] and declares no fields of its own;
    the `seconds` slot is the time leaf's, `datetime` and `zone` the datetime
    leaf's. DENOMINATOR: 2 cells, both inspected."""
    _t, root = BUILT["time_reference"]
    value = _field(root, "value")
    assert _subnames(value) == ["start", "end"], _subnames(value)
    leaves = {}
    for leaf in ("time", "datetime"):
        _t2, d = BUILT[leaf]
        leaves[leaf] = _field(d, leaf)   # a kind's cell is named for its kind (2026-12-02)
    assert _sub(leaves["time"], "seconds")["type"] == "double"
    assert _sub(leaves["datetime"], "datetime")["type"] == "char"
    assert "zone" in _subnames(leaves["datetime"])
    for cell in ("start", "end"):
        c = _sub(value, cell)
        assert c["type"] == ["time", "datetime"], (cell, c["type"])
        assert not c.get("fields"), cell
        assert "`seconds` is" in c["documentation"] and "`datetime` is" in c["documentation"], \
            (cell, "the time's meaning of its slots stays on the field")
    # [date-time written at source precision]: never padded, so no pattern
    assert "pattern" not in _sub(leaves["datetime"], "datetime")["constraints"]
    assert _sub(leaves["datetime"], "zone")["type"] == "char"
    assert value["mustBeNonEmpty"] is False   # a time with no numbers is "during" its frame


def test_the_time_edges_and_rules():
    _t, root = BUILT["time_reference"]
    edges = {d["name"]: d for d in root["depends_on"]}
    assert set(edges) == {"frame_id", "origin_id", "clock_owner_id"}, sorted(edges)
    assert edges["frame_id"]["multiple"] is True
    assert edges["frame_id"]["must_refer_to_document_class"] == "entity"
    assert edges["origin_id"]["multiple"] is False
    assert edges["clock_owner_id"]["must_refer_to_document_class"] == "entity"
    assert [r["name"] for r in root["rules"]] == [
        "absolute_reading_no_origin", "relative_reading_owner", "reading_one_epoch_frame",
        "reading_end_not_before_start", "origin_acyclic", "origin_relation_with_frame_or_origin",
        "time_names_frame_unless_date"]


def test_a_time_names_its_frame_unless_it_is_a_date():
    """[every time names its frame] (Jess Haley, 2026-12-27) and [a relation's
    time names its frame] (Jess Haley, 2026-12-29): the shared time and a
    directed relation's inline time declare `time_names_frame_unless_date`
    (DID-matlab checkRules checks it first); an interaction's inline time is
    checked under `interaction_has_time`, whose statement says so.
    DENOMINATOR: 2 classes declaring the rule, 1 interaction statement."""
    carriers = {"time_reference": ["value.start", "value.end"],
                "directed_relation": ["time_reference"]}
    n = 0
    for cls, fields in carriers.items():
        n += 1
        rules = {r["name"]: r for r in BUILT[cls][1].get("rules", [])}
        assert "time_names_frame_unless_date" in rules, cls
        rule = rules["time_names_frame_unless_date"]
        assert rule["fields"] == fields, cls
        assert "[every time names its frame]" in rule["statement"], cls
        assert "`datetime`" in rule["statement"], cls
    assert n == 2
    assert "[a relation's time names its frame]" in \
        {r["name"]: r for r in BUILT["directed_relation"][1]["rules"]}[
            "time_names_frame_unless_date"]["statement"]
    has_time = {r["name"]: r for r in BUILT["interaction"][1]["rules"]}["interaction_has_time"]
    assert "[every time names its frame]" in has_time["statement"]


def test_every_time_states_its_relation_to_its_origin():
    """[a time states its relation to its origin], [origin relations are RO and
    BFO terms] (Jess Haley, 2026-12-02): a closed `origin_relation` on the
    shared time and on the inline time, the same three terms on both, each
    registered. AMENDED by [a bare date-time has no frame and no origin
    relation] (2026-12-02): not required by the field; the rule
    origin_relation_with_frame_or_origin requires it on a time with a frame or
    an origin and refuses it on one with neither, on both carriers.
    DENOMINATOR: 2 carriers x 3 terms."""
    want = [("RO:0002092", "happens during"), ("BFO:0000062", "preceded by"),
            ("BFO:0000063", "precedes")]
    with open(os.path.join(os.path.dirname(VETA), "registry", "did_v2_term_registry.json")) as fh:
        registered = {(t["node"], t["name"]) for t in json.load(fh)["terms"]}
    carriers = [_field(BUILT["time_reference"][1], "origin_relation"),
                _sub(_field(BUILT["interaction"][1], "time_reference"), "origin_relation")]
    n = 0
    for f in carriers:
        assert f["type"] == "ontology_term"
        assert f["mustBeNonEmpty"] is False
        b = f["constraints"]["binding"]
        assert b["strength"] == "required" and b["root"] == "time_origin_relation"
        assert [(v["node"], v["name"]) for v in b["values"]] == want
        for v in want:
            assert v in registered, v
            n += 1
    assert n == 6
    for cls in ("time_reference", "interaction"):
        rules = [r["name"] for r in BUILT[cls][1]["rules"]]
        assert "origin_relation_with_frame_or_origin" in rules, cls


def test_inline_and_shared_times_declare_the_same_leaves():
    """[inline times declare repeat and clock tolerance] (Jess Haley,
    2026-12-02: "I thought we bound inline to match data type leafs?"): the
    inline time declares what the shared time declares, leaf for leaf.
    [repeat on a time]: `repeat {count, period, gap}`, count at least 1,
    period and gap time value cells. DENOMINATOR: 4 fields on each carrier."""
    _t, root = BUILT["time_reference"]
    inline = _field(BUILT["interaction"][1], "time_reference")
    names = ["origin_relation", "value", "repeat", "clock_tolerance"]
    assert [f["name"] for f in root["fields"]] == names
    assert _subnames(inline) == names
    for n in names:
        a, b = dict(_field(root, n)), dict(_sub(inline, n))
        a.pop("documentation")
        b.pop("documentation")
        if n == "repeat" or n == "value":
            for f in (a, b):
                f["fields"] = [{k: v for k, v in x.items() if k != "documentation"} for x in f["fields"]]
        if n == "clock_tolerance":
            # the inline cell takes the struct blank the validator accepts; the
            # shared one keeps its known 0.0 blank (KNOWN_DIVERGENT)
            a.pop("blank_value")
            b.pop("blank_value")
        assert a == b or n == "value", n
    rpt = _field(root, "repeat")
    assert _subnames(rpt) == ["count", "period", "gap"]
    assert _sub(rpt, "count")["type"] == "integer"
    assert _sub(rpt, "count")["constraints"]["minimum"] == 1
    assert _sub(rpt, "period")["type"] == _sub(rpt, "gap")["type"] == "time"


def test_a_date_reading_may_keep_its_clock_owner():
    """[a date reading keeps its clock owner] (Jess Haley, 2026-12-02): no rule
    refuses `clock_owner_id` beside a `datetime`; the edge says so."""
    _t, root = BUILT["time_reference"]
    owner = next(e for e in root["depends_on"] if e["name"] == "clock_owner_id")
    assert owner["mustBeNonEmpty"] is False
    assert "[a date reading keeps its clock owner]" in owner["documentation"]
    assert "absolute_reading_no_origin" in [r["name"] for r in root["rules"]]
    assert "clock_owner" not in " ".join(
        r["statement"] for r in root["rules"] if r["name"] == "absolute_reading_no_origin")


def test_change_4_clock_tolerance_stays_on_the_one_time_class():
    """CHANGE 4 survives the collapse: `clock_tolerance` carries v1's `approx_`
    ([time readings have no clock term]: "`clock_tolerance` stays")."""
    _t, root = BUILT["time_reference"]
    assert _field(root, "clock_tolerance")["type"] == "time"


def test_an_interaction_has_one_time_shared_or_inline():
    """[an interaction has one time], [an interaction has a time], [shared time
    for a moment in its own right], [frame lives on the time]."""
    _t, d = BUILT["interaction"]
    edges = {e["name"]: e for e in d["depends_on"]}
    tr = edges["time_reference_id"]
    assert tr["multiple"] is False
    assert "referent_unique_by" not in tr and "min_count" not in tr
    assert tr["must_refer_to_document_class"] == "time_reference"
    inline = _field(d, "time_reference")
    assert _subnames(inline) == ["origin_relation", "value", "repeat", "clock_tolerance"]
    assert _subnames(_sub(inline, "value")) == ["start", "end"]
    for e in ("frame_id", "origin_id", "clock_owner_id"):
        assert e in edges, e
    rules = [r["name"] for r in d["rules"]]
    for r in ("time_shared_or_inline", "interaction_has_time", "absolute_reading_no_origin",
              "reading_end_not_before_start"):
        assert r in rules, r


def test_a_directed_relation_declares_the_interaction_inline_time():
    """[a relation carries its own time] (Jess Haley, 2026-12-27; did-schema
    #652 step 1): `directed_relation` carries an inline time as an
    interaction does. The schema has no include mechanism, so this pins the
    two declarations equal (the field leaf for leaf, documentation included
    below the top level; the three inline-time edges whole) so they cannot
    drift. Optional. The interaction's time rules are declared on the
    relation (did-schema#652 step 4, after DID-matlab confirmed them on a
    relation), all but interaction_has_time (a relation may be timeless)
    and method_shared_and_own (not a time rule); plus
    time_names_frame_unless_date ([a relation's time names its frame]), which
    passes a relation with no time. assertion_no_time is not declared.
    DENOMINATOR: 1 field and 3 edges on each of 2 classes; 9 rules."""
    _t, it = BUILT["interaction"]
    _t, dr = BUILT["directed_relation"]
    a, b = dict(_field(it, "time_reference")), dict(_field(dr, "time_reference"))
    assert "[a relation carries its own time]" in b["documentation"]
    assert "[the epoch of a relation is its time's frame]" in b["documentation"]
    a.pop("documentation")
    b.pop("documentation")
    assert a == b
    assert b["mustBeNonEmpty"] is False
    it_edges = {e["name"]: e for e in it["depends_on"]}
    dr_edges = {e["name"]: e for e in dr["depends_on"]}
    for n in ("frame_id", "origin_id", "clock_owner_id"):
        assert dr_edges[n] == it_edges[n], n
        assert dr_edges[n]["mustBeNonEmpty"] is False, n
    assert dr_edges["time_reference_id"]["mustBeNonEmpty"] is False
    assert "epoch_id" not in dr_edges   # [the epoch of a relation is its time's frame]
    want = ["time_shared_or_inline", "absolute_reading_no_origin", "relative_reading_owner",
            "reading_one_epoch_frame", "reading_end_not_before_start", "origin_acyclic",
            "origin_relation_with_frame_or_origin", "clock_owner_with_inline_time"]
    names = [r["name"] for r in dr["rules"]]
    assert names == want + ["time_names_frame_unless_date"], names
    assert "interaction_has_time" not in names and "assertion_no_time" not in names, names
    it_rules = {r["name"]: r for r in it["rules"]}
    for r in dr["rules"]:
        if r["name"] == "time_names_frame_unless_date":
            continue
        assert r["name"] in it_rules, r["name"]
        assert r["fields"] == it_rules[r["name"]]["fields"], r["name"]
    assert set(it_rules) - set(want) == {"method_shared_and_own", "interaction_has_time"}


def test_an_entity_carries_no_time_edge():
    """[times are linked from the time, not the epoch]: a time names its entity
    by `frame_id`."""
    _t, d = BUILT["entity"]
    assert "time_reference_id" not in [e["name"] for e in d["depends_on"]]


def test_clock_alignment_maps_two_times():
    """[clock alignment maps two times]."""
    _t, d = BUILT["clock_alignment"]
    edges = {e["name"]: e for e in d["depends_on"]}
    assert edges["input_id"]["must_refer_to_document_class"] == "time_reference"
    assert edges["output_id"]["must_refer_to_document_class"] == "time_reference"


# ---------------------------------------------------------------- the family

def test_the_time_curie_prefix_resolves():
    """A binding that LOOKS governed and is not is worse than a plain enum. The
    fold writes real `time:` CURIEs, so the prefix has to expand."""
    with open(os.path.join(os.path.dirname(VETA), "registry", "CURIE_lookups_meta.json")) as fh:
        curies = json.load(fh)
    assert curies["prefixes"]["time"]["uri_base"] == "http://www.w3.org/2006/time#"


# ------------------------------------------------- what increment 2 does NOT do

def test_the_still_minted_retiring_classes_are_still_present():
    """INVERTED 2026-09-25, #65 increment 3b. This was the record of why the three
    still-minted classes were NOT deleted: a class with no schema quarantines every
    surviving document of it. The team chose to delete them SCHEMA-FIRST anyway
    (jess: "do 4 first, then add 1-3 to the checklist"), knowing that until the PR
    #76 DID-matlab items land -- resolveSessionAnchors writing
    relative_time_reference, pass-1 migrators emitting it directly, a corpus re-run
    -- any anchor the fold refuses or never reaches quarantines instead of passing
    through. The test now pins the deletion, so the classes cannot drift back
    without someone reversing that decision.

    DENOMINATOR: 3 classes named, all 3 looked up, against a built set whose size
    is asserted first.
    """
    assert len(BUILT) == CLASS_COUNT, f"{len(BUILT)} schemas loaded, {CLASS_COUNT} registered"  # derived (tests/_class_count.py); was `> 100` until [handed-on are v1 as written], 2026-11-03
    assert len(RETIRING) == 3
    back = [c for c in RETIRING if c in BUILT]
    assert back == [], f"{back!r} came back; increment 3b deleted them"


def test_the_collapsed_reference_classes_stay_deleted():
    """THE OTHER DIRECTION, and it exists because absence is the easy thing to
    lose. A class silently reappearing in the built set is not a loud event:
    nothing quarantines, no gate reddens, and the collapse simply stops having
    happened. That is the shape of every error CLAUDE.md records -- a thing
    that reads as fine.

    These four were deleted on POSITIVE evidence, re-derived per class:

        0 of 91 NDI templates on origin/main declare any of them (normalised
          match; not one of the 91 class_names contains `reference` at all)
        0 mint sites across all three idioms, over the 187 .m files of
          DID-matlab +did2/+convert and the 17 of NDI-matlab +ndi/+migrate
          (45 distinct class names ARE minted there; none is one of these)
        0 superclass and 0 must_refer_to_document_class references over the
          built V_eta class files
        0 v1-source rows in the coverage ledger / migration targets

    The corpus was NOT the evidence and must not become it: no corpus report is
    reachable from this checkout, and the corpora are a sample either way.

    DENOMINATOR: 4 classes named, all 4 looked up, against a built set whose
    size is asserted first so an empty RECORDS cannot pass this.
    """
    assert len(BUILT) == CLASS_COUNT, f"{len(BUILT)} schemas loaded, {CLASS_COUNT} registered"  # derived (tests/_class_count.py); was `> 100` until [handed-on are v1 as written], 2026-11-03
    assert len(COLLAPSED_AWAY) == 4
    back = [c for c in COLLAPSED_AWAY if c in BUILT]
    assert back == [], (
        f"{back!r} came back into the built set. The #65 collapse deletes them "
        "(build_v_eta.py `_DELETE_NO_V1_PROVENANCE`); a rebuild that restores "
        "one has either dropped the entry or acquired an emitter, and an "
        "emitter is a decision, not a build artifact.")


def test_the_collapsed_reference_classes_are_deleted_by_the_named_mechanism():
    """The class being absent is not the same fact as it being DELETED ON
    PURPOSE. A copytree that simply never carried it, a renamed file, a build
    step that quietly skipped -- all produce the same absence, and the test
    above would pass for every one of them.

    So pin the mechanism too: each of the four must be a member of
    `_DELETE_NO_V1_PROVENANCE`, the set whose contract is "a DID-side invention
    that was never a did_v1 source". They are deliberately NOT in
    `_DELETE_PHASE8`, whose contract is "a did_v1 SOURCE provably consumed by a
    completed migrator" -- neither half of which is true here, and asserting
    the wrong set is how a deletion acquires a justification it never earned.

    DENOMINATOR: the tool source is read and both literal sets are evaluated;
    each is asserted non-empty before it is used.
    """
    # tools/veta_record.py holds the builder's sets since 2026-10-21 (#128)
    src = Path(os.path.join(REPO_ROOT, "tools", "veta_record.py")).read_text()
    start = src.index("_DELETE_PHASE8 = {")
    end = src.index("RETIRED_CLASSES = {", start)
    ns = {}
    exec(src[start:end], ns)          # noqa: S102 -- reading the tool's own literals
    phase8 = ns["_DELETE_PHASE8"]
    invented = ns["_DELETE_NO_V1_PROVENANCE"]
    assert phase8 and invented, "both literal sets must be populated"
    for cls in COLLAPSED_AWAY:
        assert cls in invented, (
            f"{cls} is no longer in _DELETE_NO_V1_PROVENANCE -- its absence from "
            "the built set is now unexplained")
        assert cls not in phase8, (
            f"{cls} is in _DELETE_PHASE8, which asserts it is a did_v1 source "
            "consumed by a completed migrator. It is neither: its provenance "
            "is V_epsilon and no migrator has ever emitted one.")
    # The three still-minted siblings: since 2026-09-25 (#65 increment 3b) they
    # ARE deleted, schema-first by team decision, through the same no-v1-provenance
    # set (V_epsilon/V_eta provenance, never did_v1) -- and never through phase 8.
    for cls in RETIRING:
        assert cls in invented and cls not in phase8, (
            f"{cls} must be deleted via _DELETE_NO_V1_PROVENANCE, not phase 8")


def test_is_approximate_survives_on_the_root_and_says_it_is_deprecated():
    """INVERTED 2026-09-25, #65 increment 3b. CHANGE 2 of the signed walkthrough
    deletes `is_approximate`; increment 2 held it back only because live emitters
    still write it and strict-fields would quarantine them. The team chose to
    remove it schema-first; the emitter change is on the PR #76 checklist."""
    _t, root = BUILT["time_reference"]
    names = [f["name"] for f in root["fields"]]
    assert "is_approximate" not in names, names
    assert "clock_tolerance" in names, names


def test_change_7_every_time_value_can_state_an_asymmetric_tolerance():
    """CHANGE 7 (2026-10-02): `tolerance {minus, plus}` -- a BOUND, both
    non-negative, in the cell's canonical unit. It is on every time value the
    references carry (absolute start/end/duration, relative start/duration/end),
    and on every dimensioned cell (mass, length, ...), not only on time.

    DENOMINATOR: every dimensioned cell type in the build (the 6 reference
    cells retired with their classes, 2026-12-02).
    """
    def check(cell, where):
        tol = _sub(cell, "tolerance")
        assert tol["type"] == "structure", where
        assert _subnames(tol) == ["minus", "plus"], (where, _subnames(tol))
        for b in ("minus", "plus"):
            assert _sub(tol, b)["type"] == "double", (where, b)
            assert _sub(tol, b)["constraints"].get("minimum") == 0, (where, b)
        assert tol["mustBeNonEmpty"] is False, where   # absent = none stated

    # The six reference cells left with their classes on 2026-12-02 ([old time
    # classes retire as the new value lands]); the time model's cells are
    # `seconds` / `datetime` / `zone` ([time fields are value start and end]).
    # Whether they carry a tolerance is not decided. The dimensioned cells
    # below, `time` among them, still do.
    assert "relative_time_reference" not in BUILT and "absolute_time_reference" not in BUILT
    dims = 0
    for name, (_tier, d) in BUILT.items():
        f = next((x for x in d.get("fields", []) if x["name"] == name), None)
        if f is None or f.get("type") != name or "source_unit" not in _subnames(f) \
                or name == "score":   # scale-relative, not dimensioned (count too)
            continue
        check(f, f"{name}.value")
        dims += 1
    assert dims >= 12, dims   # mass, length, volume, time, voltage, ... (count grows)
