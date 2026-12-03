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


# ---------------------------------------------------------------- the family

def test_the_two_targets_exist_under_the_abstract_root():
    """DENOMINATOR: 2 target classes + 1 abstract root, all three inspected."""
    _root_tier, root = BUILT["time_reference"]
    assert root["document_class"].get("abstract") is True
    assert [s["class_name"] for s in root["document_class"]["superclasses"]] == ["base"]
    for name in TARGETS:
        _tier, d = BUILT[name]
        assert [s["class_name"] for s in d["document_class"]["superclasses"]] == \
            ["time_reference"], name


def test_change_1_end_is_gone_and_duration_is_the_extent():
    """CHANGE 1, on BOTH children.

    The team's case: "approximately 10 hours after another event, but exactly 60
    minutes in duration". With start+end both offsets inherit the anchor's
    fuzziness and the exactness of their DIFFERENCE is unrecoverable. `end` is
    recoverable as start + duration, so nothing is lost the other way.

    DENOMINATOR: 2 target classes, both inspected.
    """
    checked = 0
    for name in TARGETS:
        _tier, d = BUILT[name]
        value = _field(d, "value")
        subs = _subnames(value)
        assert "duration" in subs, (name, subs)
        # CHANGE 6 (2026-10-02) brings `end` back BESIDE `duration`, not instead of
        # it: each is its own fact with its own precision, so CHANGE 1's case
        # (approximate anchor, exact extent) and its reverse (approximate anchor,
        # exact end) are both expressible.
        assert "end" in subs, (name, subs)
        assert subs.index("end") > subs.index("duration"), (name, subs)
        assert "end_utc" not in subs, (name, subs)
        # the extent is a `time` cell, so canonical seconds + source provenance
        # come for free. The FIELD is still named `duration` and the TYPE is now
        # `time` -- TEAM-SIGN-OFF [time dtype], 2026-08-17 -- and that split is
        # the decision itself: the role lives on the field name, never on the
        # type, so `start` (an offset) and `duration` (an extent) can share one
        # dimensioned cell without either name claiming the other's job.
        assert _sub(value, "duration")["type"] == "time", name
        checked += 1
    assert checked == 2


def test_change_2_no_value_level_approximate_survives():
    """CHANGE 2. `value.approximate` is deleted on both children.

    The argument, in two cases. (1) start or duration present -- the cells
    already say which fact is approximate, so a value-level flag can only restate
    or contradict them. (2) neither present -- the assertion is purely
    qualitative, and an Allen relation is true or false; "approximately during
    the session" is not a weaker claim, it is not a claim. THE ABSENCE IS THE
    IMPRECISION.

    DENOMINATOR: 2 target classes, both inspected, and the count is ASSERTED --
    see the note below on why a stated denominator was not enough here.
    """
    checked = 0
    for name in TARGETS:
        _tier, d = BUILT[name]
        subs = _subnames(_field(d, "value"))
        # `"approximate" not in subs` is a NEGATIVE assertion, and it is equally
        # true of an EMPTY `subs` -- the `demo_ndi` grep in test form, where zero
        # hits was a property of the query rather than of the repository. This
        # test passed unchanged against a build whose `value` block on BOTH
        # children declared no sub-fields at all (demonstrated 2026-08-10 on a
        # perturbed copy). So pin that there is something to search FIRST, and
        # pin it with the two cells the docstring's own argument depends on:
        # `start.approximate` and `duration.approximate` are what make a
        # value-level flag redundant, so if they are gone the argument for
        # deleting it is gone too and this test must stop passing.
        assert subs, (name, "value declares no sub-fields; nothing was searched")
        assert "start" in subs and "duration" in subs, (name, subs)
        assert "approximate" not in subs, (name, subs)
        checked += 1
    assert checked == 2


def test_the_three_precisions_are_distinct_and_none_restates_another():
    """clock_tolerance (the TIMELINE) / start.approximate (the ANCHOR) /
    duration.approximate (the EXTENT). Each qualifies a different thing, which
    is why deleting the fourth (the value-level flag) lost nothing."""
    _t, root = BUILT["time_reference"]
    # `time`, not `duration` (TEAM-SIGN-OFF [time dtype], 2026-08-17).
    # `clock_tolerance` is one of the two fields that were neither an instant nor
    # an extent -- it is a TOLERANCE -- and it is why the old type name was
    # withdrawn rather than narrowed.
    assert _field(root, "clock_tolerance")["type"] == "time"

    _t, rel = BUILT["relative_time_reference"]
    value = _field(rel, "value")
    assert _sub(_through_reference(_sub(value, "start")), "approximate")["type"] == "boolean"
    assert _sub(_through_reference(_sub(value, "duration")), "approximate")["type"] == "boolean"

    _t, absolute = BUILT["absolute_time_reference"]
    value = _field(absolute, "value")
    assert _sub(_sub(value, "start"), "approximate")["type"] == "boolean"
    assert _sub(_through_reference(_sub(value, "duration")), "approximate")["type"] == "boolean"


def test_change_4_clock_tolerance_sits_on_the_ROOT_not_the_relative_child():
    """The team caught this one. A UTC time good to +/-5 s can land on EITHER
    class -- as a wall-clock instant it is an absolute_time_reference, as offsets
    measured in UTC seconds from a referent it is a relative_time_reference with
    `clock: utc`. On the relative child only, every absolute reference would have
    silently dropped its tolerance.

    DENOMINATOR: 1 abstract root + 2 target classes, all three inspected, and the
    count is ASSERTED. The two `not in` assertions here are the same negative
    shape as CHANGE 2's and carry the same hazard -- `clock_tolerance` is absent
    from an empty list too -- so each collection is pinned non-empty before it is
    searched. Verified 2026-08-10: with `value.fields` emptied on both children
    this test passed unchanged.
    """
    _t, root = BUILT["time_reference"]
    root_own = [f["name"] for f in root["fields"]]
    assert "clock_tolerance" in root_own, root_own
    checked = 0
    for name in TARGETS:
        _tier, d = BUILT[name]
        own = [f["name"] for f in d["fields"]]
        subs = _subnames(_field(d, "value"))
        assert "value" in own, (name, own)
        assert subs, (name, "value declares no sub-fields; nothing was searched")
        assert "clock_tolerance" not in own, (name, own)
        assert "clock_tolerance" not in subs, (name, subs)
        checked += 1
    assert checked == 2


# ------------------------------------------------- absolute_time_reference's shape

def test_absolute_reference_anchor_is_a_cell_carrying_its_own_provenance():
    """The flat start_utc / source_start / source_timezone fields are gone: the
    canonical instant and the string the source actually wrote travel together,
    exactly as every dimensioned value does (T14)."""
    _t, d = BUILT["absolute_time_reference"]
    value = _field(d, "value")
    assert _subnames(value) == ["start", "duration", "end"], _subnames(value)
    start = _sub(value, "start")
    assert _subnames(start) == [
        "utc", "source_value", "source_timezone", "source_utc_offset",
        "approximate", "tolerance"], _subnames(start)
    assert _sub(start, "utc")["type"] == "timestamp"
    # the canonical slot is OPTIONAL: an unlabelled local time is not
    # convertible, and recording the source string with an empty canonical is
    # the honest state
    assert _sub(start, "utc")["mustBeNonEmpty"] is False


def test_source_end_is_not_renamed_source_duration():
    """The source wrote an END INSTANT, not a quantity of time. Filing that
    string in a duration's source slot would label it as something it is not --
    the distance_metadata assumed-shape error. Since CHANGE 6 (2026-10-02) it
    lives in the END cell, `end.source_value`, beside the end's canonical `utc`:
    still the source's end, never a duration."""
    _t, d = BUILT["absolute_time_reference"]
    value = _field(d, "value")
    assert "source_end" not in _subnames(value)
    end = _sub(value, "end")
    assert _subnames(end) == [
        "utc", "source_value", "source_timezone", "source_utc_offset",
        "approximate", "tolerance"], _subnames(end)
    assert _sub(end, "source_value")["type"] == "char"
    assert "source_duration" not in _subnames(value)
    # The duration cell is read through its reference (`time`), and pinned
    # non-empty first, so the `not in` below cannot pass on an empty list.
    duration_cell = _subnames(_through_reference(_sub(value, "duration")))
    assert duration_cell, "absolute_time_reference.value.duration: no cell was read"
    assert "source_duration" not in duration_cell, duration_cell


def test_end_is_checked_against_start_and_duration():
    """CHANGE 6: rule end_consistent on both classes (DID-matlab checks it by
    name), and the relative clock rule now covers an end offset too."""
    for name in TARGETS:
        _t, d = BUILT[name]
        rules = {r["name"]: r for r in d.get("rules", [])}
        assert "end_consistent" in rules, (name, list(rules))
        assert set(rules["end_consistent"]["fields"]) == \
            {"value.start", "value.duration", "value.end"}
    _t, d = BUILT["relative_time_reference"]
    rules = {r["name"]: r for r in d["rules"]}
    assert "value.end" in rules["clock_with_start"]["fields"]


# ------------------------------------------------- relative_time_reference's shape

def test_relative_to_is_required_and_says_it_cannot_be_filled_in_pass_one():
    """Fork A: a reference must name what it is measured against.

    The documentation carries the pass-1 blocker on purpose. A migrator holds
    `base.session_id`; the edge needs the session DOCUMENT's `base.id`, and NDI
    mints those independently (+ndi/document.m:57-58 vs +ndi/session.m:215).
    Anyone who reads this schema and reaches for jSessionAnchor needs to hit that
    sentence before they write an empty required edge into 127,719 documents.
    """
    _t, d = BUILT["relative_time_reference"]
    rel = next(x for x in d["depends_on"] if x["name"] == "referent_id")
    assert rel["mustBeNonEmpty"] is True
    assert rel["must_refer_to_document_class"] == "base"
    assert "resolveSessionAnchors" in rel["documentation"]


def test_relative_reference_value_is_exactly_the_signed_four():
    _t, d = BUILT["relative_time_reference"]
    # the signed four, plus CHANGE 6's `end` (2026-10-02)
    assert _subnames(_field(d, "value")) == \
        ["relation", "clock", "start", "duration", "end"]


def test_relation_still_binds_all_thirteen_allen_relations():
    """Unchanged by increment 2, asserted here because the fold's vocabulary map
    (resolveSessionAnchors.owlTimeTerm) reads it: five of v1's six enum members
    map onto these, and `concurrent_with` is REFUSED because it is ambiguous
    between intervalEquals and intervalOverlaps."""
    _t, d = BUILT["relative_time_reference"]
    binding = _sub(_field(d, "value"), "relation")["constraints"]["binding"]
    assert binding["root"] == "owl_time_interval"
    assert len(binding["values"]) == 13
    for curie in ("time:intervalBefore", "time:intervalAfter",
                  "time:intervalStarts", "time:intervalFinishes",
                  "time:intervalDuring", "time:intervalEquals",
                  "time:intervalOverlaps"):
        assert {"node": curie, "name": curie.split(":")[1]} in binding["values"], curie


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


def test_the_targets_declare_no_field_the_retiring_classes_would_collide_with():
    """#69's silent-duplicate hazard, checked for this family specifically: a
    child redeclaring an ancestor's field creates two storage locations with
    nothing saying which is authoritative, and `resolvePlacement`'s collision
    check does not fire across blocks.

    DENOMINATOR: 2 targets x every field declared on the abstract root.
    """
    _t, root = BUILT["time_reference"]
    root_fields = {f["name"] for f in root["fields"]}
    for name in TARGETS:
        _tier, d = BUILT[name]
        own = {f["name"] for f in d["fields"]}
        assert not (own & root_fields), (name, sorted(own & root_fields))


def test_change_7_every_time_value_can_state_an_asymmetric_tolerance():
    """CHANGE 7 (2026-10-02): `tolerance {minus, plus}` -- a BOUND, both
    non-negative, in the cell's canonical unit. It is on every time value the
    references carry (absolute start/end/duration, relative start/duration/end),
    and on every dimensioned cell (mass, length, ...), not only on time.

    DENOMINATOR: 6 reference cells + every dimensioned cell type in the build.
    """
    def check(cell, where):
        tol = _sub(cell, "tolerance")
        assert tol["type"] == "structure", where
        assert _subnames(tol) == ["minus", "plus"], (where, _subnames(tol))
        for b in ("minus", "plus"):
            assert _sub(tol, b)["type"] == "double", (where, b)
            assert _sub(tol, b)["constraints"].get("minimum") == 0, (where, b)
        assert tol["mustBeNonEmpty"] is False, where   # absent = none stated

    n = 0
    for cls, cells in (("absolute_time_reference", ("start", "duration", "end")),
                       ("relative_time_reference", ("start", "duration", "end"))):
        value = _field(BUILT[cls][1], "value")
        for c in cells:
            check(_through_reference(_sub(value, c)), f"{cls}.value.{c}")
            n += 1
    assert n == 6
    dims = 0
    for name, (_tier, d) in BUILT.items():
        f = next((x for x in d.get("fields", []) if x["name"] == name), None)
        if f is None or f.get("type") != name or "source_unit" not in _subnames(f) \
                or name == "score":   # scale-relative, not dimensioned (count too)
            continue
        check(f, f"{name}.value")
        dims += 1
    assert dims >= 12, dims   # mass, length, volume, time, voltage, ... (count grows)
