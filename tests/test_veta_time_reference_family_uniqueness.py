"""V_eta #52 -- the ONE rule a `time_reference_#` family has to obey.

STATUS: written and run 2026-08-10 against the built V_eta set. This file is
Python and this container has one. The MEASURING half of #52 lives in
DID-matlab (`did2.validate.silentLoss/family_uniqueness_violation`, tested by
`tests/+did2/+unittest/testFamilyUniqueness.m`) and HAS NEVER BEEN EXECUTED --
there is no MATLAB here. Nothing in this file proves anything about that code.

#52'S TITLE IS STALE. It reads "role-name the `time_reference_#` statement
edges"; the row in `docs/did_v2_OPEN_WORK.md` shrank it on 2026-08-08 to one
rule, and `did_v2_time_reference_model_plan.md` CHANGE 5 (:642, inside the SIGNED
2026-08-08 walkthrough section) records why. Four things multiple references on
one document could have meant:

    1. split-anchored interval   NO INSTANCE EXISTS -- every markvalidinterval
                                 call site passes ONE reference for both ends.
                                 So there are NO `start_anchor`/`end_anchor`
                                 edges, and this file asserts their absence.
    2. same extent, N clocks     LIVE (an epoch's epochtable is one
                                 (clock, interval) pair per entry, several per
                                 epoch). The discriminator ALREADY EXISTS,
                                 inside the referenced document: `value.clock`.
    3. recurrence                dissolves into N statements (T4).
    4. epoch extent + statement time    different documents, never a conflict.

Leaving only:

    Within a `time_reference_#` family every member describes the same instant
    or extent, and `value.clock` is UNIQUE across the family.

WHAT THIS FILE CAN AND CANNOT CHECK. It checks the DECLARATION -- that the rule
is written down, machine-readably, on every family it governs, and on no family
it does not. It CANNOT check the rule itself: `value.clock` is a property of the
REFERENCED document, so verifying it needs the other documents in hand. That is
a batch property and it is measured in `did2.validate.silentLoss`. A per-document
version would silently pass whenever it could not resolve a target, which is the
"all-zero census reads as clean" failure this repository has paid for twice.

DENOMINATOR NOTE: every test that counts states what it counted.
"""
import json
import os

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VETA = os.path.join(REPO_ROOT, "schemas", "did_v2")

# The three, named rather than derived. Deriving "every family whose target is a
# time_reference" would let a family drop out of the rule the day a target class
# is renamed -- an absence turning into a reassuring silence, which is the shape
# of every epistemic error recorded in CLAUDE.md.
GOVERNED = set()
# EMPTY since 2026-12-02 (Jess Haley, did_v2_go_forward_class_audit.md):
# interaction.time_reference_id and directed_relation.time_reference_id are
# each ONE time with no referent_unique_by ([an interaction has one time],
# [a directed relation has one time]); entity.time_reference_id is dropped
# ([times are linked from the time, not the epoch]). The three edges the rule
# governed are named here so their new shape is checked edge by edge.
FORMER = {
    ("interaction", "time_reference_id"): "single",
    ("directed_relation", "time_reference_id"): "single",
    ("entity", "time_reference_id"): "dropped",
}


def _edge(cls, name):
    for e in _index():
        if e["class_name"] == cls:
            for dep in _load(e).get("depends_on") or []:
                if dep["name"] == name:
                    return dep
            return None
    raise AssertionError(f"{cls} is not in index.json")
# Clock AND referent: [device clocks on one epoch] (Jess Haley, 2026-10-26,
# did_v2_go_forward_class_audit.md); DID-matlab reads the list since d2c9c1e4.
UNIQUE_BY = ["value.clock", "referent_id"]


def _index():
    with open(os.path.join(os.path.dirname(VETA), "generated", "index.json")) as f:
        return json.load(f)["schemas"]


def _load(entry):
    with open(os.path.join(REPO_ROOT, entry["path"])) as f:
        return json.load(f)


def _families():
    """Every numbered `depends_on` family in the built set, as
    {(class_name, edge_name): dependency_object}. Reads index.json, which is
    AUTHORITATIVE -- examples/ carries document instances whose depends_on
    entries are concrete (`time_reference_1`), not families, and treating one as
    a class declaration is an error already recorded in the plan document."""
    out = {}
    for e in _index():
        d = _load(e)
        for dep in d.get("depends_on") or []:
            # T15 (2026-09-25): a family is a REPEATED edge -- `multiple` --
            # whether V_eta (one repeated name) or a did_v1 tombstone (`_#`).
            if dep.get("multiple") or "#" in dep.get("name", ""):
                out[(e["class_name"], dep["name"])] = dep
    return out


def test_the_meta_schema_can_express_the_rule_at_all():
    # Without this the declaration below is an undeclared key and every schema
    # fails meta-validation (`additionalProperties: false`).
    with open(os.path.join(os.path.dirname(VETA), "registry", "did_schema_meta.json")) as f:
        meta = json.load(f)
    props = meta["$defs"]["dependency_object"]["properties"]
    assert "referent_unique_by" in props, (
        "the meta-schema has no way to say what distinguishes two members of a "
        "family; #63 added min_count/max_count and stopped at HOW MANY")
    desc = props["referent_unique_by"]["description"]
    # The name and the description both have to carry the hard part, because the
    # hard part is the only thing a reader can get wrong: the path is evaluated
    # on the REFERENCED document.
    assert "REFERENCED DOCUMENT" in desc.upper()
    assert "silentLoss" in desc, (
        "the declaration must say where the rule is measured, or it is a "
        "sentence nothing enforces")


def test_every_time_reference_family_declares_the_rule():
    """INVERTED 2026-12-02: no time_reference_id family is left. Each former
    family is checked for its decided shape. DENOMINATOR: 3 edges, each looked up."""
    assert len(FORMER) == 3
    for (cls, name), shape in sorted(FORMER.items()):
        dep = _edge(cls, name)
        if shape == "dropped":
            assert dep is None, f"{cls}.{name} came back"
            continue
        assert dep is not None, f"{cls}.{name} is gone; it is one time"
        assert dep.get("multiple") is False, (cls, dep.get("multiple"))
        assert "referent_unique_by" not in dep and "min_count" not in dep, (cls, sorted(dep))
        assert dep["must_refer_to_document_class"] == "time_reference", cls


def test_no_other_family_silently_acquires_the_rule():
    # Scope guard, in the direction the row asks for. `derived_from_#` members
    # are N DIFFERENT inputs and no uniqueness rule has been decided for them;
    # a rule arriving there by accident would start counting violations that
    # nobody agreed are violations.
    fams = _families()
    carrying = {k for k, v in fams.items() if "referent_unique_by" in v}
    print(f'DENOMINATOR: {len(fams)} numbered families, {len(carrying)} declare referent_unique_by')
    assert carrying == GOVERNED, (
        f"unexpected families carrying the rule: {sorted(carrying - GOVERNED)}; missing: {sorted(GOVERNED - carrying)}")


def test_the_documentation_says_the_index_means_nothing_on_its_own():
    """The single time edges still record that split-anchored intervals have
    NO instance, so the next reader does not re-derive start/end anchors.
    DENOMINATOR: the 2 single edges, both read."""
    checked = 0
    for (cls, name), shape in sorted(FORMER.items()):
        if shape != "single":
            continue
        doc = _edge(cls, name).get("documentation", "")
        assert "start_anchor" in doc, f"{cls}.{name}: the split-anchor note is gone"
        assert "one time" in doc.lower(), f"{cls}.{name}: the documentation must say it is one time"
        checked += 1
    assert checked == 2


def test_no_start_anchor_or_end_anchor_edge_was_built():
    """Operating rule 3, mechanically. The row says split-anchored intervals
    have NO INSTANCE and the named edges must NOT be built. This is a POSITIVE
    check that they are absent from the built set, so a future session that
    re-derives them from `markvalidinterval`'s signature trips a test rather
    than shipping."""
    offenders = []
    n = 0
    for e in _index():
        d = _load(e)
        n += 1
        for dep in d.get("depends_on") or []:
            if dep.get("name") in ("start_anchor", "end_anchor",
                                   "start_anchor_#", "end_anchor_#"):
                offenders.append((e["class_name"], dep["name"]))
    print(f'DENOMINATOR: {n} index.json schemas read')
    assert offenders == [], (
        "split-anchored intervals have NO INSTANCE (every markvalidinterval "
        f"call site passes one reference for both ends). Found: {offenders}")


def test_the_rule_is_checkable_on_exactly_one_class_today_and_says_so():
    """The uncomfortable measurement, recorded rather than smoothed over.

    `value.clock` exists on ONE class in the whole `time_reference` subtree.
    Two of the others -- `session_relative_reference` and
    `session_bounded_reference` -- are where every live anchor document
    currently sits, and they declare no clock at all. So on today's data the
    rule has almost nothing to compare, and any instrument reporting "0
    violations" is reporting "nothing was comparable", not "everything is
    fine". That is exactly the distinction the census denominators exist for.
    """
    entries = {e["class_name"]: e for e in _index()}
    children = {}
    for e in _index():
        for s in e.get("superclasses") or []:
            name = s if isinstance(s, str) else s.get("class_name")
            children.setdefault(name, []).append(e["class_name"])

    closure, stack = [], ["time_reference"]
    while stack:
        c = stack.pop()
        if c in closure:
            continue
        closure.append(c)
        stack += children.get(c, [])

    def has_clock(cls):
        d = _load(entries[cls])
        for f in d.get("fields") or []:
            if f.get("name") == "value":
                return any(sf.get("name") == "clock"
                           for sf in (f.get("fields") or []))
        return False

    with_clock = sorted(c for c in closure if has_clock(c))
    print(f'DENOMINATOR: {len(closure)} classes in the time_reference subtree; {len(with_clock)} declare value.clock: {with_clock}')
    # 1 -> 2 on 2026-08-13, and this is the deliberate update the message below
    # asks for. `epoch_bounded_reference` gained a `value` slot copied verbatim
    # from relative_time_reference so pyraview's epoch EXTENT has transport between
    # pass 1 and did2.convert.epochMint -- it had none, which is why the extent
    # could not be minted. The copy brings `value.clock` with it, so the handle
    # is now comparable by the same discriminator.
    #
    # THAT IS CORRECT RATHER THAN INCIDENTAL: the uniqueness rule says members
    # of one `time_reference_#` family must differ by clock, and a handle that
    # will BECOME a relative_time_reference has to satisfy the same rule or the fold
    # could turn a legal family into an illegal one. The handle is transitional
    # (not in the persist set -- tier 5 is absolute_time_reference +
    # relative_time_reference), so this list shrinks back to one when it is deleted.
    # 2 -> 1 on 2026-09-25, #65 increment 3b: the collapse LANDED on the schema
    # side (schema-first, by team decision), exactly as the message below
    # anticipated. `epoch_bounded_reference` is deleted, so the handle's copy of
    # `value.clock` went with it, and the two session leaves that held the
    # documents are deleted too.
    # 1 -> 0 on 2026-12-02, [old time classes retire as the new value lands]
    # (Jess Haley): relative_time_reference is retired and a time carries no
    # clock term ([time readings have no clock term]). The rule left on
    # directed_relation has nothing to compare; whether it stays is not decided.
    assert with_clock == [], (
        f"the set of classes the rule can compare has changed: {with_clock}. "
        "Update it deliberately.")
    for legacy in ("session_relative_reference", "session_bounded_reference",
                   "epoch_bounded_reference", "relative_time_reference",
                   "absolute_time_reference"):
        assert legacy not in entries, f"{legacy} came back; increment 3b deleted it"


def test_the_rule_is_documented_as_clock_and_referent():
    """[device clocks on one epoch] (2026-10-26) keyed the rule by clock AND
    referent. Since 2026-12-02 no edge declares it, and the two single time
    edges cite the decisions that dropped it. DENOMINATOR: every family in the
    built set, then the 2 single edges."""
    fams = _families()
    print(f'DENOMINATOR: {len(fams)} repeated edges in the built set')
    assert not [k for k, v in fams.items() if "referent_unique_by" in v]
    tags = {"interaction": "[an interaction has one time]",
            "directed_relation": "[a directed relation has one time]"}
    for cls, tag in tags.items():
        assert tag in _edge(cls, "time_reference_id")["documentation"], cls
