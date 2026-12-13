"""The status board's DERIVED half: what is actually built, and what is proven.

WHY THIS FILE EXISTS
--------------------
`disposition: in_progress` is a HAND-WRITTEN DECLARATION. Every open class is
open because a person typed its name into a literal collection in
`tools/build_v_eta.py`, and it leaves the list only when a person deletes that
line -- never because a migrator landed, a test passed or a corpus went green.
`test_in_progress_is_a_declaration_not_a_measurement` pins that fact with its
own denominator so the diagnosis cannot quietly stop being true.

The board now derives, per open class, the two things the declaration cannot
carry: is anything BUILT for it, and does the last census show any document of
it SURVIVING. The rest of this file holds that derivation to the standard the
project keeps paying for when it is not held:

  * a reference that is a COMMENT, a STRING VALUE or an EMISSION must not be
    counted as build progress -- every one of those errs in the reassuring
    direction, which is the direction this repo's mistakes have all gone;
  * a census that measured nothing must not read as a census that found
    nothing. A report with no `unconverted_count` key is silence, not zero;
  * absence of evidence gets its own state and is never folded into
    "nothing built".
"""

import importlib.util
import json
import os
from pathlib import Path

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = os.path.join(REPO_ROOT, "tools")
INDEX = os.path.join(REPO_ROOT, "schemas", "generated", "index.json")
DECISIONS = os.path.join(REPO_ROOT, "schemas", "generated", "did_v2_decisions.json")
STATUS = os.path.join(REPO_ROOT, "docs", "generated", "did_v2_STATUS.md")


def _load_tool(name):
    spec = importlib.util.spec_from_file_location(name,
                                                  os.path.join(TOOLS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sb = _load_tool("status_board")


def _open_classes():
    with open(INDEX) as fh:
        idx = json.load(fh)
    return sorted(sb.open_class_names(idx["schemas"]))


# THE OPEN SET IS EMPTY SINCE 2026-11-19: see tests/_probe_board.py. The
# tests that exercise the MACHINERY ask the sweep about PROBE_CLASSES or read a
# board rendered in a scratch copy that holds them as open again; the committed
# artifact's own state -- no open class -- is pinned by
# test_in_progress_is_a_declaration_not_a_measurement.
from _probe_board import PROBE_CLASSES, probe_board  # noqa: E402


def _sweep_classes():
    """The open set, or PROBE_CLASSES while it is empty."""
    return set(_open_classes()) or set(PROBE_CLASSES)


def _probe_board():
    return probe_board(_did_root(), _ndi_root())


class _Args:
    def __init__(self, did=None, ndi=None, census=None):
        self.did = did
        self.ndi = ndi
        self.census = census or []
        self.check = False


# ---------------------------------------------------------------------------
# THE DIAGNOSIS, PINNED
# ---------------------------------------------------------------------------

def test_in_progress_is_a_declaration_not_a_measurement():
    """Every open class is open because a human wrote its name down.

    This is not a style complaint -- it is the reason the board could not answer
    "how close are we". A class cannot leave `in_progress` by being finished, so
    the count is a lower bound on progress that never rises on its own, and it
    sat at 31 through a day in which seven families were built.

    Pinned with a denominator on both sides. If a future `_disposition()` starts
    DERIVING `in_progress` from something, this test fails and the docstring at
    the top of `tools/status_board.py` needs rewriting -- which is the point.

    Since 2026-10-21 (OPEN_WORK #128) the declaration is DATA: `disposition` in
    schemas/generated/index.json, written by hand. Until then it was a literal in
    build_v_eta.py (`_DECIDED_PENDING` / `_IN_PROGRESS`). validate_v_eta.py
    rewrites every other index field from the class files and keeps this one,
    so it is still a declaration and never a measurement.
    """
    # The open set was EMPTY from 2026-11-19 ([retired classes leave V2] step
    # 3) to 2026-12-11, when `purpose` retired ([purpose retires], Jess Haley,
    # did_v2_go_forward_class_audit.md): it was a retire class in retiring/,
    # kept loadable until the siblings' readers stopped naming it, so it was
    # open by declaration; its file was deleted on 2026-12-13 once DID-matlab
    # stopped reading it ([retired classes leave V2]). Pinned as the state, so any other class reopened by hand
    # shows here and must carry the disposition_note saying what is open.
    # `demo` joined it on 2026-12-11 ([demo class retires; v1 demo deferred],
    # Jess Haley, did_v2_go_forward_class_audit.md): retired into retiring/,
    # loadable for documents migrated before, with its disposition_note.
    # 2026-12-12: the four DAQ configuration classes and the two clock
    # alignment configuration classes retire the same way ([DAQ setup is
    # statements about the rig], [clock alignment setup is statements about the
    # rigs], Jess Haley, 2026-12-10), each note citing its decision.
    open_classes = _open_classes()
    with open(INDEX) as fh:
        idx = {s["class_name"]: s for s in json.load(fh)["schemas"]}
    assert len(idx) > 0, "the index lists no class -- this sweep read nothing"
    # each open class's note names the decision that retired it
    retired_by = {"demo": "[demo class retires; v1 demo deferred]",
                  "acquisition_configuration": "[DAQ setup is statements about the rig]",
                  "acquisition_reader": "[DAQ setup is statements about the rig]",
                  "epoch_file_pattern": "[DAQ setup is statements about the rig]",
                  "epoch_parameter_reader": "[DAQ setup is statements about the rig]",
                  "clock_alignment_configuration": "[clock alignment setup is statements about the rigs]",
                  "clock_alignment_policy": "[clock alignment setup is statements about the rigs]"}
    assert open_classes == sorted(retired_by), (
        f"{len(open_classes)} open class(es) {open_classes}: a reopened class "
        "needs a disposition_note, and this test its rewrite")
    with open(os.path.join(os.path.dirname(INDEX), "..", "registry",
                           "did_v2_class_dispositions.json")) as fh:
        disp = json.load(fh)
    disp = disp.get("classes", disp)
    for name in open_classes:
        assert disp[name]["disposition"] == "retire", name
        assert retired_by[name] in disp[name].get("disposition_note", ""), name
    src = Path(os.path.join(TOOLS, "validate_v_eta.py")).read_text()
    assert 'disp = prev.get("disposition")' in src, (
        "validate_v_eta.py no longer copies `disposition` from index.json -- if it "
        "now DERIVES it, status_board.py's premise has changed")


# ---------------------------------------------------------------------------
# THE MATLAB SCANNER -- every case here is a real line that fooled a draft
# ---------------------------------------------------------------------------

def test_a_comment_is_not_evidence():
    """+migrators_j documents at length, and every migrator that mentions a class
    it does NOT touch mentions it in a comment. Counting those reports unbuilt
    work as built."""
    code, lits = sb.split_matlab_line("blk = preBody.filter;  % reads the filter\n")
    assert "% reads" not in code
    assert lits == []
    code2, _ = sb.split_matlab_line("%   the `app` block is folded elsewhere\n")
    assert code2.strip() == ""


def test_a_string_value_is_not_a_field_access():
    """The live case: stimulus_response_scalar.m:210 contains the literal
    'ndi.app.stimulus.tuning_response'. A raw search for `.app` finds it, and
    `app` is one of the open classes."""
    line = "    'stimulus response', 'ndi.app.stimulus.tuning_response', ...\n"
    code, lits = sb.split_matlab_line(line)
    assert "ndi.app.stimulus.tuning_response" in [t for t, _col in lits]
    assert ".app" not in code, "the string body leaked into the code half"


def test_transpose_is_not_a_string_delimiter():
    code, lits = sb.split_matlab_line("y = x' * A';\n")
    assert lits == [], f"transpose read as a string: {lits}"
    assert "*" in code


def test_assignment_split_ignores_comparisons_and_brackets():
    assert sb.assignment_split("a = b") == 2
    assert sb.assignment_split("if a == b") is None
    assert sb.assignment_split("if a ~= b") is None
    assert sb.assignment_split("f(a == b)") is None
    assert sb.assignment_split("s.x(i) = 1") is not None


def _kinds(tmp_path, text, classes):
    p = tmp_path / "m.m"
    p.write_text(text)
    import re
    patterns = {c: re.compile(r"\.\s*" + re.escape(c) + r"\b") for c in classes}
    hits, _n = sb.scan_matlab_file(str(p), patterns)
    return {c: [k for _l, k in v] for c, v in hits.items()}


def test_a_write_is_not_a_read(tmp_path):
    """`anchor.time_reference = struct(...)` EMITS the class. The first draft
    counted it as consumption, which put all 18 of session_relative_reference's
    emission sites on the wrong side of the ledger -- the class whose whole open
    question is that those emissions have not moved yet."""
    k = _kinds(tmp_path,
               "anchor.time_reference = struct('is_approximate', true);\n"
               "blk = preBody.filter;\n",
               ["time_reference", "filter"])
    assert k["time_reference"] == ["field_write"]
    assert k["filter"] == ["field_read"]
    assert "field_write" not in sb.CONSUMING_KINDS
    assert "field_read" in sb.CONSUMING_KINDS


def test_a_string_value_that_happens_to_be_a_class_name_is_not_consumption(tmp_path):
    """jSorterOutput.m:77 is `struct('format', 'directory', ...)`. `directory` is
    an open class with nothing built, and the first draft rendered it as built."""
    k = _kinds(tmp_path,
               "body.opaque_body = struct('format', 'directory', 'filename', d);\n",
               ["directory"])
    assert k["directory"] == ["named"]
    assert "named" not in sb.CONSUMING_KINDS


def test_a_class_name_dispatch_is_consumption(tmp_path):
    """ensembleMembership.m:227 selects its input with
    `if ~strcmp(classNameOf(s), 'ensemble')`. That is the entire ensemble
    consumer, and a guard list of only isfield/isstruct missed the whole NDI
    second pass."""
    k = _kinds(tmp_path,
               "if ~strcmp(classNameOf(s), 'ensemble')\n    continue;\nend\n",
               ["ensemble"])
    assert k["ensemble"] == ["guard"]
    assert "guard" in sb.CONSUMING_KINDS


def test_an_isfield_guard_is_consumption(tmp_path):
    k = _kinds(tmp_path,
               "if isfield(preBody, 'app') && isstruct(preBody.app)\n",
               ["app"])
    assert k["app"] == ["guard"]


# ---------------------------------------------------------------------------
# MINTING -- the OTHER half of "is anything built", added 2026-08-10
#
# Every kind above answers "does something CONSUME this v1 block". None of them
# can see a V_eta TARGET that a migrator BUILDS, because no file is named after
# the target of a rename -- and that is how `control_designation` rendered as
# "decided, nothing built" while control_stimulus_ids.m:111 was minting it.
# ---------------------------------------------------------------------------

def test_the_emission_patterns_are_coverage_pys_own():
    """Reuse, asserted rather than intended.

    `tools/coverage.py` already extracts every `'class_name', '<X>'` a V_eta
    migrator writes, for its emitted-class guardrail. A second regex here would
    be a second thing to keep in step with the migrators, and the two would
    disagree silently -- the `dataseries_channel_map` failure, where two
    hand-maintained records contradicted each other and neither won.
    """
    cov = _load_tool("coverage")
    assert [p.pattern for p in sb.CLASS_EMIT] == \
           [p.pattern for p in cov._CLASS_EMIT], (
        "status_board has grown its own copy of coverage.py's class_name "
        "patterns; the two will drift")


def test_a_minted_document_class_is_build_evidence(tmp_path):
    """control_stimulus_ids.m:111, reduced. The v1 source is
    `control_stimulus_ids`; the V_eta target is `control_designation`; no file
    is named after it and nothing reads a `preBody.control_designation`."""
    k = _kinds(tmp_path,
               "v2Body.document_class = struct('class_name', "
               "'control_designation', 'class_version', '1.0.0');\n",
               ["control_designation"])
    assert k["control_designation"] == [sb.EMITTED_CLASS_KIND]
    assert sb.EMITTED_CLASS_KIND not in sb.CONSUMING_KINDS, (
        "a mint is not a consumption; it is a separate fact about a target")


def test_a_superclass_entry_is_not_a_mint(tmp_path):
    """The precision coverage.py's raw sweep does not have, and needs not have.

    A `document_class` struct carries the document's OWN class_name plus a
    `superclasses` array of more class_names. `stimulusBathToBath.m` spells one
    across eight physical lines, so the split is by position inside the JOINED
    statement -- a per-line rule reads the superclass line as a document class,
    and `time_reference` and `epochid` (both open classes) are minted nowhere
    except as somebody else's ancestors.
    """
    text = ("timeRefBody.document_class = struct( ...\n"
            "    'class_name', 'epoch_bounded_reference', 'class_version', '1.0.0', ...\n"
            "    'superclasses', [ ...\n"
            "        struct('class_name', 'time_reference', 'class_version', '1.0.0'), ...\n"
            "        struct('class_name', 'epochid',        'class_version', '1.0.0')]);\n")
    minted = {c for c, _l in sb.emitted_document_classes(text.splitlines(True))}
    assert minted == {"epoch_bounded_reference"}, (
        f"superclass entries counted as minted document classes: {minted}")


def test_a_commented_out_emission_is_not_a_mint():
    """+migrators_j quotes NDI templates and its own prior shapes at length in
    comments. Counting one reports unbuilt work as built."""
    text = ("% v2Body.document_class = struct('class_name', 'ngrid');\n"
            "%{\n"
            "b.document_class = struct('class_name', 'projectvar');\n"
            "%}\n"
            "real.document_class = struct('class_name', 'directory');\n")
    minted = {c for c, _l in sb.emitted_document_classes(text.splitlines(True))}
    assert minted == {"directory"}, f"a commented emission was counted: {minted}"


def test_a_mint_is_reported_at_the_line_a_human_will_find_it_on():
    text = ("x = 1;\n"
            "body.document_class = struct( ...\n"
            "    'class_name', 'control_designation', 'class_version', '1');\n")
    assert sb.emitted_document_classes(text.splitlines(True)) == \
        {("control_designation", 3)}


def test_a_mint_of_a_class_the_decision_retires_is_not_progress():
    """The inversion this scan already recorded once, arriving through a new door.

    `session_relative_reference`'s whole open question is its COLLAPSE into
    `relative_time_reference` (signed, did_v2_time_reference_model_plan.md:468). Three
    migrators still mint the old class. That is the work outstanding, not
    evidence of it being done -- so a mint must not move it to (b).
    """
    # Was `session_relative_reference`, deleted 2026-09-25 (#65 increment 3b)
    # and so no longer a board row to discount. The RULE is unchanged; it is
    # exercised on the one remaining discounted class.
    cls = "epochid"
    assert cls in sb.RETIRED_BY_ITS_OWN_DECISION
    mig = {cls: {"migrator_file": None, "n_consuming_refs": 0,
                 "consuming_refs": [], "n_emitted_class_refs": 3,
                 "emitted_class_refs": [], "n_emitting_refs": 0,
                 "emitting_refs": []}}
    ocs = sb.open_class_state({cls}, [], [], mig, {"available": True},
                              None, {"available": False})
    row = ocs["classes"][0]
    assert row["state"] == sb.STATE_A, (
        "minting a class the signed decision retires was read as build progress")
    assert row["emission_discounted"], "the discount must be stated, not silent"
    assert row["n_emitted_class_refs"] == 3, (
        "the discounted mint count must still be REPORTED -- a suppressed "
        "signal that leaves no trace is how a number stops being checkable")


def test_a_mint_of_a_kept_class_is_progress():
    """The other side of the same rule, so the discount cannot quietly become
    universal and take the whole signal back out again."""
    cls = "control_designation"
    assert cls not in sb.RETIRED_BY_ITS_OWN_DECISION
    mig = {cls: {"migrator_file": None, "n_consuming_refs": 0,
                 "consuming_refs": [], "n_emitted_class_refs": 1,
                 "emitted_class_refs": [], "n_emitting_refs": 0,
                 "emitting_refs": []}}
    ocs = sb.open_class_state({cls}, [], [], mig, {"available": True},
                              None, {"available": False})
    assert ocs["classes"][0]["state"] == sb.STATE_B


def test_every_discounted_class_names_a_replacement_that_exists():
    """`RETIRED_BY_ITS_OWN_DECISION` SUPPRESSES build credit, so a typo or a
    since-renamed replacement pins its class at "nothing built" forever and in
    the direction this board exists to stop. `build()` exits non-zero on this;
    the test says so without needing a subprocess."""
    with open(INDEX) as fh:
        built = {s["class_name"] for s in json.load(fh)["schemas"]}
    bad = {c: t for c, t in sb.RETIRED_BY_ITS_OWN_DECISION.items()
           if t not in built}
    assert bad == {}, f"replacement class(es) absent from the built index: {bad}"

    # The discount is transcribed from a decision; the class must CITE that
    # decision (tools/decision_citations.py, which replaced the decision
    # families 2026-10-21), and the citation must resolve.
    cited = set(sb.dc.CITATIONS)
    orphan = sorted(set(sb.RETIRED_BY_ITS_OWN_DECISION) - cited)
    assert orphan == [], (
        f"{orphan} are discounted but cite no decision line, so the "
        "decision the discount is transcribed from cannot be located")
    for c in sb.RETIRED_BY_ITS_OWN_DECISION:
        assert sb.dc.decision_for([c])["state"] == sb.dc.DECIDED, c


def test_the_denominator_of_the_mint_sweep_is_recorded():
    """Operating rule 5, for the new half of the instrument."""
    with open(DECISIONS) as fh:
        ocs = json.load(fh).get("open_class_state") or {}
    msrc = ocs["sources"]["migrator"]
    if not msrc.get("available"):
        pytest.skip("migrator evidence was reused from the snapshot")
    assert "classes_emitted_as_document_class" in msrc, (
        "the mint sweep reports no denominator")
    assert sb.EMITTED_CLASS_KIND in msrc.get("ref_kinds", [])
    rows = ocs["classes"]
    counted = sum(1 for r in rows if r.get("n_emitted_class_refs"))
    assert counted == msrc["classes_emitted_as_document_class"], (
        "the per-class mint rows and the summary denominator disagree")


# ---------------------------------------------------------------------------
# THE MIGRATOR SWEEP -- the undercount it exists to fix
# ---------------------------------------------------------------------------

def _did_root():
    return sb.find_repo("DID-matlab", "DID_MATLAB")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_private_helper_counts_as_a_migrator():
    """The undercount the coverage ledger's filename match produces.

    `app` and `filter` are v1 SUPERCLASS BLOCKS, not standalone documents, so no
    file is named after them -- they are folded by shared helpers in `private/`
    (jSoftwareFromApp.m, jFrequencyFilter.m). The ledger reports `app` as having
    no migrator. This sweep must not.
    """
    # `filter` RETIRED with #73 audit 2 D13 (its V_eta successor, frequency_filter, is
    # signed and built), so it is no longer open; the sweep is still asked about it
    # by name, because the undercount it demonstrates is about the sweep, not the
    # class's disposition.
    # `app` left the open set with its class file (2026-11-19, PROBE_CLASSES
    # above); it is still a v1 superclass block that the private helper
    # folds, so the sweep is asked about it by name, as `filter` is.
    classes = {"app", "filter"}
    mig, src = sb.migrator_evidence(classes, _did_root(),
                                    sb.find_repo("NDI-matlab", "NDI_MATLAB"))
    assert mig is not None and src["files_read"] > 0, (
        "the sweep read no files -- treat as broken, not as clean")
    for cls in ("app", "filter"):
        assert mig[cls]["migrator_file"] is None, (
            f"{cls} now has a same-named migrator; this test no longer "
            "demonstrates the undercount")
        assert mig[cls]["n_consuming_refs"] > 0, (
            f"{cls} is consumed by a private helper and the sweep missed it")
        assert any("private/" in r for r in mig[cls]["consuming_refs"]), (
            f"{cls}'s consumption should be found in a private/ helper")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_control_designation_is_found_by_minting_and_by_nothing_else():
    """THE ROW THAT PROVED THE UNDERCOUNT, held against the real repo.

    `control_designation` is the V_eta target of the v1 class
    `control_stimulus_ids`. Nothing is named after it, nothing consumes it, and
    the ledger offers no decided target -- so before minting was visible the
    board rendered it "(a) decided, nothing built" while
    `migrators_j/control_stimulus_ids.m:111` was building it.

    Asserted as an AND: if a same-named migrator or a consuming reference ever
    appears, this class stops demonstrating the undercount and the test should
    be re-pointed rather than relaxed.
    """
    classes = _sweep_classes()
    if "control_designation" not in classes:
        pytest.skip("control_designation is no longer an open class")
    mig, src = sb.migrator_evidence(classes, _did_root(),
                                    sb.find_repo("NDI-matlab", "NDI_MATLAB"))
    assert mig is not None and src["files_read"] > 0, (
        "the sweep read no files -- treat as broken, not as clean")
    row = mig["control_designation"]
    assert row["migrator_file"] is None, (
        "a migrator is now NAMED control_designation; this row no longer "
        "demonstrates the filename undercount")
    assert row["n_consuming_refs"] == 0, (
        "something now consumes control_designation; re-point this test")
    assert row["n_emitted_class_refs"] >= 1, (
        "control_designation is minted by control_stimulus_ids.m and the "
        "sweep missed it -- the undercount is back")
    assert any("control_stimulus_ids.m" in r
               for r in row["emitted_class_refs"]), row["emitted_class_refs"]


# ---------------------------------------------------------------------------
# THE CENSUS -- silence is not a zero
# ---------------------------------------------------------------------------

def test_no_reports_means_no_class_can_be_corpus_proven():
    classes = _sweep_classes()
    cen, src, probe = sb.census_evidence(classes, ["/does/not/exist"])
    assert cen is None
    assert src["reports_read"] == 0
    assert src["reports_with_survivor_data"] == 0
    assert probe["roots_missing"] == ["/does/not/exist"]

    ocs = sb.open_class_state(classes, [], [], {c: {"migrator_file": "x.m"}
                                                for c in classes},
                              {"available": True}, None, src)
    assert ocs["counts"][sb.STATE_C] == 0, (
        "a class reached corpus-proven with no census at all")
    assert ocs["counts"][sb.STATE_B] == len(classes)


def test_a_report_without_unconverted_count_measured_nothing(tmp_path):
    """The exact shape sitting in this container: six real corpus reports that
    carry `silent_loss` and no survivor breakdown at all. Reading their silence
    as zero would promote every open class to corpus-proven on no evidence."""
    (tmp_path / "Soph-summary.json").write_text(json.dumps(
        {"corpus": "Soph", "total": 101427, "migrated_count": 181825,
         "quarantine_count": 0, "fragment_count": 0,
         "silent_loss": {"total_docs": 181825, "empty_dependency_count": 175}}))
    cen, src, _probe = sb.census_evidence({"daqsystem"}, [str(tmp_path)])
    assert cen is None, "a report with no unconverted_count was read as data"
    assert src["reports_read"] == 1
    assert src["reports_with_survivor_data"] == 0
    assert src["source_documents"] == 101427, (
        "the denominator must still be reported -- 'we read 101427 documents "
        "and none of them told us' is a different fact from 'we read nothing'")


def test_zero_survivors_is_reachable_and_counted(tmp_path):
    """`unconverted_count: 0` with an EMPTY breakdown IS evidence: every class
    was measured and none survived. One missing key apart from the case above."""
    (tmp_path / "Demo-summary.json").write_text(json.dumps(
        {"corpus": "Demo", "total": 100, "unconverted_count": 5,
         "unconverted_by_class": {"syncrule_mapping": 5}}))
    classes = {"syncrule_mapping", "daqsystem"}
    cen, src, _probe = sb.census_evidence(classes, [str(tmp_path)])
    assert src["reports_with_survivor_data"] == 1
    assert cen["syncrule_mapping"]["survivors"] == 5
    assert cen["syncrule_mapping"]["by_corpus"] == {"Demo": 5}
    assert cen["daqsystem"]["survivors"] == 0

    mig = {c: {"migrator_file": c + ".m", "n_consuming_refs": 1,
               "consuming_refs": [c + ".m:1 (guard)"], "n_emitting_refs": 0,
               "emitting_refs": []} for c in classes}
    ocs = sb.open_class_state(classes, [], [], mig, {"available": True}, cen, src)
    by = {r["class_name"]: r["state"] for r in ocs["classes"]}
    assert by["daqsystem"] == sb.STATE_C
    assert by["syncrule_mapping"] == sb.STATE_B


def test_zero_survivors_without_a_build_stays_nothing_built(tmp_path):
    """0 survivors on a class nothing consumes says nothing about the work. It
    is (a), not (c) -- most likely the corpora simply hold none of them."""
    (tmp_path / "Demo-summary.json").write_text(json.dumps(
        {"corpus": "Demo", "total": 100, "unconverted_count": 0,
         "unconverted_by_class": {}}))
    cen, src, _probe = sb.census_evidence({"projectvar"}, [str(tmp_path)])
    mig = {"projectvar": {"migrator_file": None, "n_consuming_refs": 0,
                          "consuming_refs": [], "n_emitting_refs": 0,
                          "emitting_refs": []}}
    ocs = sb.open_class_state({"projectvar"}, [], [], mig, {"available": True},
                              cen, src)
    assert ocs["classes"][0]["state"] == sb.STATE_A


# ---------------------------------------------------------------------------
# ABSENCE OF EVIDENCE IS ITS OWN STATE (operating rule 3)
# ---------------------------------------------------------------------------

def test_unmeasured_is_not_reported_as_nothing_built():
    """With no migrator scan and no ledger target, the honest answer is "we did
    not look". Folding that into (a) would be the ledger's old "dissolved
    (rename/decompose)" label again: an unknown wearing a finding's clothes."""
    ocs = sb.open_class_state({"ngrid"}, [], [], None, {"available": False},
                              None, {"available": False})
    row = ocs["classes"][0]
    assert row["state"] == sb.STATE_U
    assert row["build_evidence_measured"] is False
    assert ocs["counts"][sb.STATE_A] == 0


# ---------------------------------------------------------------------------
# THE ARTIFACTS
# ---------------------------------------------------------------------------

def test_committed_board_carries_the_evidence_snapshot():
    """The snapshot is what makes `--check` meaningful in a CI job that has no
    sibling repos checked out: the board falls back to it rather than rendering
    the evidence as absent."""
    with open(DECISIONS) as fh:
        ocs = json.load(fh).get("open_class_state")
    assert ocs, "did_v2_decisions.json carries no open_class_state block"
    named = {r["class_name"] for r in ocs["classes"]}
    assert named == set(_open_classes()), (
        "the snapshot and the built index disagree about which classes are open")
    assert sum(ocs["counts"].values()) == len(named), (
        "the state counts do not add up to the class count")
    for key in ("migrator", "census"):
        assert key in ocs["sources"], f"no {key} denominator recorded"


def test_the_snapshot_carries_no_wall_clock_or_absolute_paths():
    """A field that changes on every run turns the staleness check into noise,
    and a check people learn to ignore is worse than no check."""
    with open(DECISIONS) as fh:
        blob = json.dumps(json.load(fh)["open_class_state"])
    assert "/home/" not in blob and "\\Users" not in blob, (
        "an absolute path leaked into the committed snapshot")
    for stamp in ("generated_at", "measured_at", "timestamp"):
        assert stamp not in blob, f"{stamp} would make --check fire on nothing"


def test_status_md_reports_its_denominator_before_its_counts():
    """Operating rule 5. `silentLoss` printed "0 empty edges" for two days while
    reading nothing, and the digest that rendered it repeated the omission."""
    with open(STATUS) as fh:
        text = fh.read()
    denom = text.index("### The measurement and its denominator")
    counts = text.index("### Where the 31 open classes sit"
                        if "### Where the 31 open classes sit" in text
                        else "open classes sit")
    assert denom < counts, "the counts render before the denominator"
    for line in ("| build: migrator files inspected |",
                 "| corpus: `*-summary.json` reports read |",
                 "| corpus: reports carrying an `unconverted_count` |"):
        assert line in text, f"missing denominator row: {line}"


def test_status_md_says_when_state_c_is_unreachable():
    """If the census is unavailable the board must SAY SO rather than render (b)
    as (c). Only asserted when it IS unavailable -- an unconditional assertion
    would pass by checking nothing the moment a corpus run lands."""
    with open(DECISIONS) as fh:
        ocs = json.load(fh)["open_class_state"]
    with open(STATUS) as fh:
        text = fh.read()
    if ocs["sources"]["census"].get("reports_with_survivor_data"):
        assert ocs["counts"][sb.STATE_C] >= 0
        return
    assert "**NO CORPUS SURVIVOR DATA.**" in text
    assert ocs["counts"][sb.STATE_C] == 0, (
        "classes are rendered as corpus-proven with no census behind them")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_every_open_class_appears_in_exactly_one_state():
    # on the PROBE board since 2026-11-19: the committed one has no open row
    _text, ocs = _probe_board()
    rows = ocs["classes"]
    assert rows, "no open-class rows -- this sweep would check nothing"
    names = [r["class_name"] for r in rows]
    assert len(names) == len(set(names))
    assert all(r["state"] in sb.OPEN_STATE_LABEL for r in rows)


# ---------------------------------------------------------------------------
# THE MINT IDIOMS -- fixtures CUT FROM THE REAL MIGRATORS, not written here
# ---------------------------------------------------------------------------
#
# WHY THESE FIXTURES ARE EXTRACTED AND NOT TYPED. This repo's standing lesson is
# that A TEST WRITTEN FROM THE SAME PREMISE AS THE CODE CANNOT CATCH THE CODE:
# three tests asserted the `epochid` bug and had to be inverted, and the
# `silentLoss` counter shipped measuring nothing with no tests at all. The
# detector these tests cover missed six of nine `session_relative_reference`
# mints for exactly that reason -- its author's model of a mint was
# `struct('class_name', ...)`, so a hand-typed fixture would have been that
# shape too and would have passed while the migrators minted through a helper.
#
# So `_cut_statement` and `_cut_function` lift the bytes OUT OF THE MIGRATOR
# FILE. If a migrator's shape changes, the fixture changes with it; if a
# migrator stops using an idiom, the extractor finds nothing and the test fails
# loudly rather than checking a shape nobody writes any more. Neither extractor
# calls the detector -- they are plain line scans -- so the fixture cannot be
# built by the machinery under test.

def _ndi_root():
    return sb.find_repo("NDI-matlab", "NDI_MATLAB")


def _mig(rel):
    root = _did_root()
    return None if root is None else os.path.join(
        root, "src/did/+did2/+convert/+migrators_j", rel)


def _cut_statement(path, needle):
    """The physical lines of the first MATLAB statement containing `needle`.

    Continuations are followed by looking for a trailing `...`, which is a plain
    line scan and shares nothing with `logical_statements`.
    """
    with open(path, errors="replace") as fh:
        lines = fh.readlines()
    for i, line in enumerate(lines):
        if needle not in line or line.lstrip().startswith("%"):
            continue
        out = [line]
        j = i
        while lines[j].rstrip().endswith("..."):
            j += 1
            out.append(lines[j])
        return "".join(out), i + 1
    return None, None


def _cut_function(path, name):
    """The whole text of local function `name`, from its `function` line to the
    next one (MATLAB subfunctions do not nest)."""
    with open(path, errors="replace") as fh:
        lines = fh.readlines()
    start = None
    for i, line in enumerate(lines):
        s = line.lstrip()
        if not s.startswith("function"):
            continue
        if start is None and re.search(rf"\b{re.escape(name)}\s*\(", line):
            start = i
        elif start is not None:
            return "".join(lines[start:i])
    return "".join(lines[start:]) if start is not None else None


# E402: this import sits beside the block it serves rather than at the top,
# so the reader meets it where it is used. Deliberate, not an oversight.
import re  # noqa: E402

# THE OLD IDIOMS ARE READ FROM THE TREE THAT STILL WROTE THEM. DID-matlab #218
# merged the port to did-schema #88 at 229c12e; its first parent is the last
# #218 commit whose migrators mint through idioms 1 and 2. Those bytes are cut
# from that commit with `git show` (CI clones DID-matlab in full), so the old
# idioms stay pinned to real code for older trees (the `v_eta-pre73` pin, NDI's
# second pass) while the current-tree fixtures below pin the #88 builder.
PRE_PORT = "229c12e^1"
# The port merge itself still spelled statements by their old LEAF name through
# the builder (`did2.build.statement('intensity_observation', ...)`, which
# did2.build reads as `observation + intensity`); #218 then dropped every leaf
# literal (merge 92200cd, "no old leaf-class literals"). The leaf-name form is
# pinned at the merge, the direction + 'ValueKind' form at the checkout.
PORT_MERGE = "229c12e"
# The last DID-matlab tree whose jDemoFold.m wrote `document_class.class_name`
# as a field (the first parent of ee5c4a55, "Flat layout: ... demo writer").
PRE_FLAT = "2f125f65b06b31fd3a8eda05cb4c407fe38d2b48"
_MJ = "src/did/+did2/+convert/+migrators_j/"


def _source(tmp_path, rel, tree, base=_MJ):
    """A path holding `rel` as it stands in `tree` (None = the checkout)."""
    if tree is None:
        return (_mig(rel) if base == _MJ
                else os.path.join(_did_root(), base, rel))
    import subprocess
    try:
        text = subprocess.run(
            ["git", "-C", _did_root(), "show", f"{tree}:{base}{rel}"],
            check=True, capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        pytest.skip(f"DID-matlab {tree} is not reachable here ({exc}); a "
                    "shallow clone cannot show the pre-port tree")
    p = tmp_path / ("tree_" + rel.replace("/", "_"))
    p.write_text(text)
    return str(p)


_IDIOM_SOURCES = [
    # idiom, file, tree, the needle that finds the mint statement,
    # helper (file, function) to carry beside it, the class it must yield
    ("1 struct literal", "private/jSessionAnchor.m", PRE_PORT,
     "'class_name', 'session_relative_reference'", None,
     "session_relative_reference"),
    ("2 local class-block helper", "fitcurve.m", PRE_PORT,
     "classBlock('session_relative_reference'", ("fitcurve.m", "classBlock"),
     "session_relative_reference"),
    ("2 local class-block helper, 3-arg", "pyraview.m", PRE_PORT,
     "classBlock('session_relative_reference'", ("pyraview.m", "classBlock"),
     "session_relative_reference"),
    # Re-pointed when the sibling lock moved to DID-matlab f79dd21a:
    # element_epoch is carried as v1 there (DID-matlab #481), so its
    # `acquisition_epoch` write is gone; jDemoFold.m's `demo` write is the
    # same idiom.
    # Pinned to a tree when the sibling lock moved to DID-matlab 5aa51620:
    # the flat layout's jDemoFold.m builds through did2.build.document
    # (DID-matlab ee5c4a55), and the file is deleted there (d52f369a, [demo
    # class retires; v1 demo deferred]); no migrator in the checkout writes
    # the class name as a field any more. The bytes are cut from ee5c4a55's
    # first parent, the last tree that wrote it, as idioms 1 and 2 are.
    ("3 class_name field write", "private/jDemoFold.m", PRE_FLAT,
     "v2Body.document_class.class_name = 'demo'", None,
     "demo"),
    # #88 (DID-matlab #218 after 229c12e): the builder.
    ("4 builder, leaf name", "lightsheet_zarr_pyramid.m", PORT_MERGE,
     "did2.build.statement('intensity_observation'", None,
     "observation + intensity"),
    ("4 builder, direction + ValueKind", "../resolveDeferredBaths.m", None,
     "bath = did2.build.statement('manipulation'", None,
     "manipulation + formulation"),
    ("4 builder, entity document", "lightsheet_zarr_pyramid.m", None,
     "software = did2.build.document('entity'", None, "entity"),
    # Re-pointed when the sibling lock moved to DID-matlab bb35b650:
    # did2.build.relativeTimeReference is deleted there (DID-matlab #610), and
    # jSessionAnchor names the session's one time through
    # did2.convert.sessionTime; jTreatmentAnchor.m's did2.build.timeReference
    # call is the same idiom (a builder that mints one fixed class).
    ("4 builder, fixed class", "private/jTreatmentAnchor.m", None,
     "ref = did2.build.timeReference(", None, "time_reference"),
    # Re-pointed when the sibling lock moved to DID-matlab e73aec7:
    # treatment_drug.m's temperature manipulation left the generic migration
    # (DID-matlab dd8acc9e, "Move dataset-specific logic out of the generic
    # migration"); treatment_transfer.m's act is the same idiom.
    # Re-pointed again when the lock moved to DID-matlab 3c6c4d70:
    # treatment_transfer is carried whole as v1 there (carry-107), so its act
    # is gone; probe_location.m's observation is the same idiom.
    ("5 wrapper with ValueKind", "probe_location.m", None,
     "obs = jStatement(preBody, 'observation'",
     ("private/jStatement.m", "jStatement"), "observation + term"),
    ("5 wrapper with a leaf name", "probe_location.m", PORT_MERGE,
     "obs = jStatement(preBody, 'term_observation'",
     ("private/jStatement.m", "jStatement"), "observation + term"),
]


def _idiom_fixture(tmp_path, rel, tree, needle, helper):
    path = _source(tmp_path, rel, tree)
    stmt, lineno = _cut_statement(path, needle)
    assert stmt, (f"{rel}@{tree or 'checkout'} no longer contains {needle!r} -- "
                  "this fixture has stopped describing the real migrator, so "
                  "re-point it rather than relaxing it")
    text = stmt
    if helper:
        fn = _cut_function(_source(tmp_path, helper[0], tree), helper[1])
        assert fn, f"{helper[0]}@{tree or 'checkout'} no longer defines {helper[1]}()"
        text = stmt + "\n" + fn
    return text, lineno


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
@pytest.mark.parametrize("idiom,rel,tree,needle,helper,want", _IDIOM_SOURCES,
                         ids=[s[0] for s in _IDIOM_SOURCES])
def test_every_mint_idiom_in_the_real_migrators_is_detected(
        tmp_path, idiom, rel, tree, needle, helper, want):
    """One fixture per idiom, cut from the migrator that uses it.

    IDIOM 2 WAS THE ONE ORIGINALLY MISSING: six migrators minted
    `session_relative_reference` through a local `classBlock`. IDIOMS 4 AND 5
    are the #88 port's: every per-document migrator now builds through
    did2.build, and a statement's identity is its direction plus its value
    kind (`manipulation + temperature`), whichever way the call spells it.
    """
    text, lineno = _idiom_fixture(tmp_path, rel, tree, needle, helper)
    p = tmp_path / "fixture.m"
    p.write_text(text)
    with open(str(p)) as fh:
        minted = {c for c, _l in sb.emitted_document_classes(fh.readlines())}
    assert want in minted, (
        f'idiom {idiom}, cut verbatim from {rel}@{tree or "checkout"}:{lineno}, was NOT recognised as a mint of {want!r}. Detected: {sorted(minted)}. This is the undercount coming back: the site is filed as a bare mention and the class renders with less outstanding work than it has.')


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_class_block_helper_argument_is_not_mistaken_for_a_mint(tmp_path):
    """`classBlock('session_relative_reference', {'time_reference'})` names TWO
    classes and mints ONE. `time_reference` is itself an open class, and
    counting a superclass as a mint would move it toward "built" on somebody
    else's ancestry -- the same error the statement-position rule already
    prevents for the struct idiom. (Pre-port tree: see PRE_PORT.)"""
    text, _ = _idiom_fixture(tmp_path, "fitcurve.m", PRE_PORT,
                             "classBlock('session_relative_reference'",
                             ("fitcurve.m", "classBlock"))
    p = tmp_path / "fixture.m"
    p.write_text(text)
    with open(str(p)) as fh:
        minted = {c for c, _l in sb.emitted_document_classes(fh.readlines())}
    assert minted == {"session_relative_reference"}, (
        f"the superclass argument was counted as a mint: {sorted(minted)}")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_wrapper_value_kind_is_not_mistaken_for_a_class(tmp_path):
    """The #88 analogue of the superclass test: `jStatement(preBody,
    'observation', ..., 'ValueKind', 'term')` names a direction and a
    value kind and mints ONE document. The kind is not a document of its own,
    and the direction alone is not the identity."""
    text, _ = _idiom_fixture(tmp_path, "probe_location.m", None,
                             "obs = jStatement(preBody, 'observation'",
                             ("private/jStatement.m", "jStatement"))
    p = tmp_path / "fixture.m"
    p.write_text(text)
    with open(str(p)) as fh:
        minted = {c for c, _l in sb.emitted_document_classes(fh.readlines())}
    assert minted == {"observation + term"}, sorted(minted)


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_helper_is_recognised_by_shape_and_not_by_its_name(tmp_path):
    """Nothing in the detector knows the string "classBlock" or "jStatement".

    The real helper is renamed in the fixture. If the recogniser were keyed on
    the name this passes only by accident today and breaks the first time a
    migrator spells its helper differently -- which is how the board came to
    know one idiom out of three in the first place.
    """
    text, _ = _idiom_fixture(tmp_path, "fitcurve.m", PRE_PORT,
                             "classBlock('session_relative_reference'",
                             ("fitcurve.m", "classBlock"))
    text = text.replace("classBlock", "buildTheClassStruct")
    p = tmp_path / "fixture.m"
    p.write_text(text)
    with open(str(p)) as fh:
        lines = fh.readlines()
    assert "classBlock" not in "".join(lines)
    assert sb.class_block_helpers(lines) == {"buildTheClassStruct": 0}, (
        "the class-block helper is being recognised by NAME")
    minted = {c for c, _l in sb.emitted_document_classes(lines)}
    assert minted == {"session_relative_reference"}

    # ... and the #88 wrapper, the same way.
    text, _ = _idiom_fixture(tmp_path, "probe_location.m", None,
                             "obs = jStatement(preBody, 'observation'",
                             ("private/jStatement.m", "jStatement"))
    text = text.replace("jStatement", "makeTheStatement")
    p.write_text(text)
    with open(str(p)) as fh:
        lines = fh.readlines()
    assert "jStatement" not in "".join(lines)
    assert set(sb.builder_wrappers(lines)) == {"makeTheStatement"}, (
        "the builder wrapper is being recognised by NAME")
    minted = {c for c, _l in sb.emitted_document_classes(lines)}
    assert minted == {"observation + term"}, sorted(minted)


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_every_fixed_class_builder_is_read_from_did2_build():
    """`BUILDER_FIXED_CLASS` is a table, so it is checked against the builders:
    each must pass that literal to `forward(...)` in +did2/+build/<name>.m.
    `method` reads its class from the schema (`methodShape`), so it is checked
    by name instead."""
    base = os.path.join(_did_root(), "src/did/+did2/+build")
    # The floor is derived from the builders, not a fixed count: every builder
    # that forwards a literal class must be in the table. (It was `>= 7` until
    # DID-matlab #610 deleted relativeTimeReference and absoluteTimeReference;
    # the table then also gained timeReference, which it had never listed.)
    forwarding = set()
    for name in sorted(os.listdir(base)):
        if name.endswith(".m"):
            with open(os.path.join(base, name)) as fh:
                if re.search(r"^\s*doc\s*=\s*forward\('[a-z_]+'", fh.read(), re.MULTILINE):
                    forwarding.add(name[:-2])
    print(f"DENOMINATOR: {len(forwarding)} did2.build builder(s) forward a literal class")
    assert forwarding, "no builder forwards a literal class -- the scan read nothing"
    missing = forwarding - set(sb.BUILDER_FIXED_CLASS)
    assert not missing, (
        f"did2.build builder(s) {sorted(missing)} mint a fixed class the table does not list")
    for fn, cls in sorted(sb.BUILDER_FIXED_CLASS.items()):
        with open(os.path.join(base, fn + ".m")) as fh:
            src = fh.read()
        if fn == "method":
            assert "forward(shape.docClass" in src, fn
            continue
        assert f"forward('{cls}'" in src, (
            f"did2.build.{fn} no longer forwards {cls!r}; correct BUILDER_FIXED_CLASS")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_session_relative_reference_mints_are_counted_in_full():
    """THE ROW THAT PROVED THIS UNDERCOUNT, held against the real repo.

    Its signed decision is that the class COLLAPSES into `relative_time_reference`,
    so every mint is work still to undo and the count IS the size of the job.
    The board said 3. Nine migrator files mint it, and this test names the six
    the `'class_name'`-comma regex could not see, so a regression cannot show up
    as a smaller number nobody notices.
    """
    classes = _sweep_classes()
    if "session_relative_reference" not in classes:
        pytest.skip("session_relative_reference is no longer an open class")
    mig, src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    assert mig is not None and src["files_read"] > 0, (
        "the sweep read no files -- treat as broken, not as clean")
    row = mig["session_relative_reference"]
    # REF_CAP truncates the listed refs, so the count is asserted from the
    # count field and the membership from whatever was listed.
    assert row["n_emitted_class_refs"] >= 9, (
        f'{row["n_emitted_class_refs"]} mint site(s); at least 9 exist -- three `document_class = struct` and six through a local classBlock helper. A smaller number is the undercount returning.')
    # The #2 epochprobemap measurement (DID-matlab epochMint.m, report-only) READS
    # the two session-anchor class names to classify each recording observation as
    # session- vs epoch-scoped -- a legitimate READ, not a mint, so it is the one
    # kind of occurrence that is neither a mint, a field write nor a comment. It is
    # allow-listed by FILE (not line, which drifts). Any named ref OUTSIDE that
    # instrument is a mint miscategorised as a bare mention -- the undercount this
    # guard exists to catch -- and still fails.
    unexpected = [r for r in row["named_refs"] if "epochMint.m" not in r]
    assert not unexpected and row["n_named_refs"] == len(row["named_refs"]), (
        f'{row["n_named_refs"]} bare mention(s), {len(unexpected)} outside the '
        f'epochMint probemap-measurement read: {row["named_refs"]}. Every occurrence '
        'of this class in the two packages must be a mint, a field write, a comment, '
        'or that one documented classification read.')


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_the_classblock_migrators_are_each_credited_with_their_mint():
    """Named one file at a time, because `>= 9` alone would be satisfied by nine
    mints from anywhere. These six are the ones the old detector could not see.
    """
    classes = _sweep_classes()
    if "session_relative_reference" not in classes:
        pytest.skip("session_relative_reference is no longer an open class")
    root = os.path.join(_did_root(), "src/did/+did2/+convert/+migrators_j")
    expected = []
    for name in ("fitcurve", "image_stack", "jrclust_clusters",
                 "neuron_extracellular", "pyraview", "vmspikefit"):
        path = os.path.join(root, name + ".m")
        stmt, _ = _cut_statement(path, "classBlock('session_relative_reference'")
        if stmt:
            expected.append(name + ".m")
    assert len(expected) == 6, (
        "expected six classBlock minters of session_relative_reference, found "
        f"{expected} -- re-point this test at whatever uses the idiom now, do not "
        "loosen it")
    for name in expected:
        path = os.path.join(root, name)
        with open(path, errors="replace") as fh:
            minted = {c for c, _l in sb.emitted_document_classes(fh.readlines())}
        assert "session_relative_reference" in minted, (
            f"{name} mints session_relative_reference through classBlock and the "
            "detector missed it")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_every_occurrence_lands_in_exactly_one_category():
    """The denominator closes: buckets + comments == raw grep count.

    This is the check that makes the separated categories mean something. If a
    site can be in two buckets, or in none, the counts are decorative. Run
    against `session_relative_reference` because its buckets are the ones that
    were confused.
    """
    cls = "session_relative_reference"
    classes = _sweep_classes()
    if cls not in classes:
        pytest.skip(f"{cls} is no longer an open class")
    mig, _src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    row = mig[cls]
    counted = (row["n_emitted_class_refs"] + row["n_consuming_refs"]
               + row["n_field_write_refs"] + row["n_named_refs"]
               + row["n_comment_mentions"])

    raw = 0
    for _kind, _repo, _label, rel, _grp, skip in sb.MIGRATOR_PACKAGES:
        root = _did_root() if _kind == "did" else _ndi_root()
        if root is None:
            pytest.skip(f"{_repo} not checked out")
        kept, _skipped = sb.package_files(os.path.join(root, rel), set(skip))
        for path in kept:
            with open(path, errors="replace") as fh:
                raw += sum(1 for line in fh if cls in line)
    assert raw > 0, "the raw sweep found nothing -- treat as broken, not clean"
    assert counted == raw, (
        f'{raw} occurrence(s) of {cls} in the packages, {counted} accounted for across the five categories. A site in no bucket is a site nobody counts.')


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_site_names_the_repository_it_came_from():
    """`ndi_second_pass/stimulusBathToBath.m:137` is NDI-matlab, and DID-matlab
    holds no file of that name. The board cited it beside 130-odd DID-matlab
    paths with nothing saying which tree to look in."""
    classes = _sweep_classes()
    mig, src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    assert mig is not None
    repos = {p[1] for p in sb.MIGRATOR_PACKAGES}
    for label in src["packages_read"]:
        assert label.split(":", 1)[0] in repos, label
    seen = 0
    for cls, row in mig.items():
        for key in ("consuming_refs", "emitted_class_refs", "field_write_refs",
                    "named_refs", "comment_mentions"):
            for ref in row[key]:
                seen += 1
                assert ref.split(":", 1)[0] in repos, (
                    f"{cls} cites {ref!r} with no repository")
        if row["migrator_file"]:
            assert row["migrator_file"].split(":", 1)[0] in repos
    assert seen > 0, "no references at all -- this sweep checked nothing"

    ndi_only = os.path.join(
        _ndi_root(), "src/ndi/+ndi/+migrate/+internal/stimulusBathToBath.m")
    assert os.path.exists(ndi_only), (
        "stimulusBathToBath.m has moved; re-point this test at whatever "
        "second-pass file the board still cites")
    assert not os.path.exists(_mig("stimulusBathToBath.m")), (
        "DID-matlab now has a stimulusBathToBath.m too, so this file no longer "
        "demonstrates the ambiguity")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_an_unreadable_class_name_is_counted_and_not_skipped():
    """`struct('class_name', leafClass, ...)` and `classBlock(e.class, ...)` are
    mints this per-file scan cannot NAME. Rule 3: not being able to read a site
    is not evidence there is nothing there, so the sites are counted and listed
    and the mint totals are stated as a floor."""
    classes = _sweep_classes()
    _mig_ev, src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    assert src["n_unresolved_mint_sites"] > 0, (
        "no unresolved mint sites -- either the migrators stopped computing "
        "class names, in which case delete this test, or the counter stopped "
        "counting, which is the failure it exists to catch")
    assert (len(src["unresolved_mint_sites"])
            == src["n_unresolved_mint_sites"])
    for site in src["unresolved_mint_sites"]:
        assert site.split(":", 1)[0] in {p[1] for p in sb.MIGRATOR_PACKAGES}


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_the_artifact_never_sums_unlike_categories():
    """The cell that read *still emitted/named at N site(s)* merged six missed
    mints with nine field writes under one number, and the number was quoted
    onward as one kind of thing."""
    # Asserted on the PER-CLASS BULLETS, which is where the caption lived, and
    # on the format string in the tool. The explanatory prose above the table
    # quotes the old caption on purpose; a rule that forbade the phrase outright
    # would forbid the artifact from explaining what it stopped doing.
    # on the PROBE board since 2026-11-19: the committed one has no open row
    text, ocs = _probe_board()
    bullets = [ln for ln in text.splitlines(True) if ln.startswith("- `")]
    assert bullets, "no per-class bullets -- this sweep would check nothing"
    offenders = [ln for ln in bullets if "emitted/named" in ln]
    assert offenders == [], (
        f'the summed caption is back on {len(offenders)} class row(s); mint, field write and comment are not one quantity: {offenders[:2]}')
    src = Path(os.path.join(TOOLS, "status_board.py")).read_text()
    assert "still emitted/named at %d site(s)" not in src, (
        "the summed caption's format string is back in the renderer")
    rows = ocs["classes"]
    assert rows, "no rows -- this sweep would check nothing"
    for r in rows:
        assert "n_emitting_refs" not in r, (
            "{} carries the summed count again".format(r["class_name"]))
        for key in ("n_emitted_class_refs", "n_field_write_refs",
                    "n_named_refs", "n_comment_mentions"):
            assert key in r, "{} has no {}".format(r["class_name"], key)


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_comment_mention_counts_toward_nothing():
    """Comments are the biggest bucket for several classes and they are evidence
    of nothing. They are counted anyway, in their own column, so that claim is
    checkable from the artifact instead of taken on trust."""
    assert sb.COMMENT_KIND not in sb.CONSUMING_KINDS
    assert sb.COMMENT_KIND not in sb.CODE_KINDS
    assert sb.COMMENT_KIND != sb.EMITTED_CLASS_KIND
    # on the PROBE board since 2026-11-19: the committed one has no open row
    rows = _probe_board()[1]["classes"]
    commented = [r for r in rows if r.get("n_comment_mentions")]
    assert commented, "no class has a comment mention -- the counter is dead"
    only_comments = [r for r in commented
                     if not (r["n_consuming_refs"] or r["n_emitted_class_refs"]
                             or r["n_field_write_refs"] or r["migrator_file"]
                             or r["decided_targets_built"])]
    for r in only_comments:
        assert r["state"] == sb.STATE_A, (
            f'{r["class_name"]} has {r["n_comment_mentions"]} comment mention(s) and nothing else, and is rendered {r["state"]}')


# ---------------------------------------------------------------------------
# THE OTHER HALF OF THE V_eta PASS -- the batch post-passes
# ---------------------------------------------------------------------------
#
# The scan roots named `+migrators_j` and stopped. `+migrators_j` is the
# PER-DOCUMENT half of the DID-side V_eta pass; the other half is the BATCH
# POST-PASSES in `+did2/+convert` itself and its `+entities/`/`+readers/` helper
# packages, which run over the whole converted batch and do what a
# single-document migrator cannot. Roughly half the V_eta-path code built on
# 2026-08-11 lives there and the board could not see any of it.
#
# THE V_zeta PACKAGES STAY OUT. `+migrators`, `+migrators_i` and `+migrators_e`
# are a deliberate, sound exclusion and this section pins it rather than
# relaxing it -- the batch root is their PARENT, so a walk with no exclusion
# would sweep all 38 of them into the build signal.

_CONVERT = "src/did/+did2/+convert"


def _convert_root():
    root = _did_root()
    return None if root is None else os.path.join(root, _CONVERT)


def _batch_package():
    """The MIGRATOR_PACKAGES row for the batch post-passes."""
    rows = [p for p in sb.MIGRATOR_PACKAGES if p[4] == sb.GROUP_BATCH]
    assert len(rows) == 1, (
        f'expected exactly one batch post-pass root, found {len(rows)}')
    return rows[0]


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_the_convert_census_is_the_one_the_board_measures():
    """DENOMINATOR FIRST: 187 = 125 scanned + 38 excluded + 24 added.

    Re-derived from the tree, never from a number written down here: the totals
    are computed by walking `+did2/+convert` and the assertions compare the
    board's own denominator fields against that walk. A file added to
    `+convert` tomorrow shows up on BOTH sides, so this test measures the
    board's reach and not the repo's size.
    """
    base = _convert_root()
    per_dir = {}
    for dirpath, _dirs, names in os.walk(base):
        rel = os.path.relpath(dirpath, base)
        top = "." if rel == "." else rel.split(os.sep)[0]
        per_dir[top] = per_dir.get(top, 0) + sum(1 for n in names
                                                 if n.endswith(".m"))
    total = sum(per_dir.values())
    assert total > 0, "no .m files under +convert -- treat as broken, not clean"

    v_zeta = sum(per_dir.get(p, 0) for p in sb.V_ZETA_PACKAGES)
    migrators_j = per_dir.get("+migrators_j", 0)
    batch = total - v_zeta - migrators_j
    # The V_zeta packages were deleted from DID-matlab (9477babd, #361,
    # "Retire the old +migrators generation"). When the tree holds none of
    # them their group is empty by positive evidence (the walk above found no
    # such directory), and the exclusion must then report 0, checked below.
    v_zeta_present = any(p in per_dir for p in sb.V_ZETA_PACKAGES)
    assert migrators_j and batch and (v_zeta or not v_zeta_present), (
        f'one of the groups is empty: +migrators_j={migrators_j} v_zeta={v_zeta} batch={batch}')

    mig, src = sb.migrator_evidence(_sweep_classes(), _did_root(),
                                    _ndi_root())
    assert mig is not None and src["files_read"], (
        "the sweep read no files -- treat as broken, not as clean")
    assert src["files_read_by_group"][sb.GROUP_BATCH] == batch, (
        f'the board read {src["files_read_by_group"][sb.GROUP_BATCH]} batch post-pass file(s); {batch} .m files sit under +convert outside +migrators_j and the V_zeta packages. The roots have stopped covering the batch half of the pass.')
    assert src["n_files_excluded_v_zeta"] == v_zeta, (
        f'the V_zeta exclusion reports {src["n_files_excluded_v_zeta"]} file(s), the tree holds {v_zeta}. An exclusion that has stopped reaching its files is indistinguishable from a root nobody wrote down -- which is how the batch passes went missing.')
    assert (src["files_read_by_group"][sb.GROUP_MIGRATOR]
            >= migrators_j), "the +migrators_j root stopped being read in full"


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_mint_in_a_batch_post_pass_is_found(tmp_path):
    """The fixture is CUT FROM `resolveDeferredBaths.m`, not written here.

    Same rule as the idiom fixtures above: a fixture built from the same premise
    as the detector cannot catch the detector. These bytes are the migrator's
    own, so if the batch passes change shape the fixture changes with them.

    RE-POINTED 2026-10-21: the pre-port mint of `session_relative_reference`
    (a struct literal) is gone with the #88 port; the pass now mints the bath
    as `did2.build.statement('manipulation', ..., 'ValueKind', 'formulation')`,
    i.e. a `manipulation + formulation`. The sweep is queried in the old leaf
    spelling on purpose: the board must match it to the composed mint.
    """
    path = os.path.join(_convert_root(), "resolveDeferredBaths.m")
    assert os.path.exists(path), (
        "resolveDeferredBaths.m has moved; re-point this test at whatever "
        "batch post-pass mints a document now")
    needle = "bath = did2.build.statement('manipulation'"
    stmt, lineno = _cut_statement(path, needle)
    assert stmt, (
        "resolveDeferredBaths.m no longer mints the bath manipulation -- "
        "re-point this fixture rather than relaxing it")
    p = tmp_path / "fixture.m"
    p.write_text(stmt)
    with open(str(p)) as fh:
        minted = {c for c, _l in sb.emitted_document_classes(fh.readlines())}
    assert minted == {"manipulation + formulation"}, (
        f'the mint at resolveDeferredBaths.m:{lineno} was not recognised. Detected: {sorted(minted)}')

    # ... and the whole-repo sweep must cite it, filed under the batch group.
    cls = "formulation_manipulation"
    mig, _src = sb.migrator_evidence({cls}, _did_root(), _ndi_root())
    row = mig[cls]
    batch = row["by_group"][sb.GROUP_BATCH]
    assert batch["n_emitted_class_refs"] >= 1, (
        f'{batch["n_emitted_class_refs"]} batch mint(s) of {cls}; resolveDeferredBaths.m has one. The board is back to reading half the path.')
    assert any(f"resolveDeferredBaths.m:{lineno}" in r
               for r in batch["emitted_class_refs"]), batch["emitted_class_refs"]
    assert row["n_emitted_class_refs"] == (
        batch["n_emitted_class_refs"]
        + row["by_group"][sb.GROUP_MIGRATOR]["n_emitted_class_refs"]), (
        "the per-group mint counts do not add up to the total")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_the_v_zeta_packages_are_still_excluded():
    """A V_zeta migrator is not evidence a V_eta target is built.

    The batch root is `+convert`, the PARENT of `+migrators`, `+migrators_i` and
    `+migrators_e`, so this exclusion is now load-bearing in a way it was not
    when the roots were enumerated one package at a time. Checked two ways: no
    citation anywhere in the sweep comes from those packages, and the sweep
    reports a NON-ZERO count of files it skipped on their account -- a zero
    would mean the exclusion had stopped reaching them, not that they were gone.
    """
    classes = _sweep_classes()
    mig, src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    assert mig is not None and src["files_read"], (
        "the sweep read no files -- treat as broken, not as clean")
    seen = 0
    for cls, row in mig.items():
        for key in ("consuming_refs", "emitted_class_refs", "field_write_refs",
                    "named_refs", "comment_mentions"):
            for ref in row[key]:
                seen += 1
                for pkg in sb.V_ZETA_PACKAGES:
                    assert (f"/{pkg}/") not in ref, (
                        f"{cls} is cited from the V_zeta package {pkg}: {ref!r}. That "
                        "inflates (b) with work predating every decision here.")
    assert seen > 0, "no references at all -- this sweep checked nothing"
    for site in src["unresolved_mint_sites"]:
        for pkg in sb.V_ZETA_PACKAGES:
            assert (f"/{pkg}/") not in site, site

    base = _convert_root()
    present = [p for p in sb.V_ZETA_PACKAGES if os.path.isdir(os.path.join(base, p))]
    if not present:
        # Deleted from DID-matlab (9477babd, #361): nothing left to exclude,
        # so the exclusion must report exactly 0, not a stale count.
        assert src["n_files_excluded_v_zeta"] == 0, src["n_files_excluded_v_zeta"]
        return
    assert src["n_files_excluded_v_zeta"] > 0, (
        "no file was excluded on V_zeta grounds; the exclusion is either dead "
        "or unreported, and both look identical from the artifact")
    for f in src["files_excluded_v_zeta"]:
        assert any((f"/{p}/") in f for p in sb.V_ZETA_PACKAGES), f


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_batch_evidence_is_distinguishable_from_migrator_evidence():
    """A site in a batch post-pass and a site in a per-document migrator are
    DIFFERENT FACTS about a class and must never arrive as one number.

    Checked at every layer the number passes through: the sweep's per-class
    `by_group`, the derived open-class row, and the rendered artifact.
    """
    classes = _sweep_classes()
    mig, src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    assert mig is not None and src["files_read"]
    assert set(src["groups"]) == set(sb.GROUPS)
    assert src["files_read_by_group"][sb.GROUP_BATCH] > 0, (
        "the batch post-passes contributed no files; there is nothing to "
        "distinguish and the roots have regressed")

    keys = ("n_consuming_refs", "n_emitted_class_refs", "n_field_write_refs",
            "n_named_refs", "n_comment_mentions")
    split_somewhere = 0
    for cls, row in mig.items():
        for k in keys:
            assert row[k] == sum(row["by_group"][g][k] for g in sb.GROUPS), (
                f"{cls}: {k} does not decompose into its groups")
        if any(row["by_group"][sb.GROUP_BATCH][k] for k in keys):
            split_somewhere += 1
    assert split_somewhere > 0, (
        "no open class has any batch post-pass evidence -- the group column is "
        "carrying nothing and the split is decorative")

    # The derived rows carry it too, and the artifact prints it (on the PROBE
    # board since 2026-11-19: the committed one has no open row).
    text, ocs = _probe_board()
    rows = ocs["classes"]
    assert rows, "no rows -- this sweep would check nothing"
    for r in rows:
        assert set(r.get("by_group") or {}) == set(sb.GROUPS), (
            "{} carries no per-group split".format(r["class_name"]))
    assert sb.GROUP_LABEL[sb.GROUP_BATCH] in text, (
        "the artifact never names the batch post-pass group, so a reader "
        "cannot tell which half of the pass a count came from")
    assert "minted (M+B)" in text, (
        "the mint column stopped carrying its migrator/batch split")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_a_class_minted_only_in_a_batch_post_pass_is_not_invisible():
    """Some document classes are minted in the batch passes and NOWHERE the
    board used to look. Before the roots were fixed those mints existed in no
    count at all -- which reads from the artifact as clean ground rather than as
    unread ground, the exact failure mode this repo keeps paying for.

    Derived, not listed: the two sweeps are run and compared.
    """
    def _mints(files):
        out = {}
        for path in files:
            with open(path, errors="replace") as fh:
                for cls, lno in sb.emitted_document_classes(fh.readlines()):
                    out.setdefault(cls, []).append(f'{path}:{lno}')
        return out

    old, new = [], []
    for _k, _repo, _l, rel, group, skip in sb.MIGRATOR_PACKAGES:
        root = _did_root() if _k == "did" else _ndi_root()
        if root is None:
            pytest.skip(f"{_repo} not checked out")
        kept, _s = sb.package_files(os.path.join(root, rel), set(skip))
        (new if group == sb.GROUP_BATCH else old).extend(kept)
    assert old and new, "one of the two groups is empty"
    old_m, new_m = _mints(old), _mints(new)
    assert new_m, "the batch post-passes mint nothing -- treat as broken"
    only_batch = sorted(set(new_m) - set(old_m))
    assert only_batch, (
        "no class is minted only in a batch post-pass any more. If the passes "
        "genuinely converged, delete this test; do not weaken it.")
    for cls in only_batch:
        assert new_m[cls], cls


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_an_unresolvable_batch_mint_is_named_and_not_dropped():
    """`struct('class_name', className, ...)` in a batch post-pass is a mint
    this per-file scan cannot NAME. Rule 3 applies in the new roots exactly as
    in the old: the site is reported as a named unresolved site, never as a
    silent omission."""
    classes = _sweep_classes()
    _mig_ev, src = sb.migrator_evidence(classes, _did_root(), _ndi_root())
    by_group = src["n_unresolved_mint_sites_by_group"]
    assert sum(by_group.values()) == src["n_unresolved_mint_sites"]
    assert by_group[sb.GROUP_BATCH] > 0, (
        "no unresolved mint site in the batch post-passes -- either they "
        "stopped computing class names, in which case delete this test, or the "
        "counter stopped reaching them, which is what it exists to catch")
    listed = src["unresolved_mint_sites_by_group"][sb.GROUP_BATCH]
    assert len(listed) == by_group[sb.GROUP_BATCH]
    for site in listed:
        assert site.startswith("DID-matlab:convert/"), site
        assert "(" in site and site.rstrip().endswith(")"), (
            f"{site!r} does not name the expression it could not resolve")


@pytest.mark.skipif(_did_root() is None, reason="DID-matlab not checked out")
def test_every_mint_idiom_is_recognised_THROUGH_the_batch_root(tmp_path):
    """The idioms are verified IN the new root, not assumed to carry over.

    Measured on the real files, the batch post-passes use idiom 1 only today --
    which is exactly the shape of premise that produced the original defect, so
    it is not left as an assumption. Statements for all three idioms are cut
    from the real migrators that use them and dropped into a tree laid out like
    DID-matlab, so the sweep reaches them THROUGH the batch root and files them
    under the batch group. If a post-pass adopts `classBlock` tomorrow, this
    already passes.

    The bytes are the migrators' own (`_cut_statement`/`_cut_function`, plain
    line scans that never call the detector), for the reason stated above the
    idiom fixtures: a fixture built from the detector's premise cannot catch the
    detector.
    """
    pieces, want = [], set()
    for _idiom, rel, tree, needle, helper, cls in _IDIOM_SOURCES:
        text, _lineno = _idiom_fixture(tmp_path, rel, tree, needle, helper)
        pieces.append(text)
        want.add(cls)
    assert len(want) > 1, "the idiom sources no longer cover distinct classes"

    root = tmp_path / "DID-matlab"
    conv = root / "src" / "did" / "+did2" / "+convert"
    (conv / "+migrators_j").mkdir(parents=True)
    (conv / "transplanted_post_pass.m").write_text("\n".join(pieces))
    # A V_zeta package in the same tree, carrying the same statements: the
    # exclusion must hold even when what it is hiding would otherwise pass.
    (conv / "+migrators_i").mkdir()
    (conv / "+migrators_i" / "decoy.m").write_text("\n".join(pieces))

    mig, src = sb.migrator_evidence(want, str(root), None)
    assert mig is not None, "the batch root was not read at all"
    assert src["files_read_by_group"][sb.GROUP_BATCH] == 1, (
        f'expected exactly the transplanted file, read {src["files_read_by_group"][sb.GROUP_BATCH]}')
    for cls in sorted(want):
        batch = mig[cls]["by_group"][sb.GROUP_BATCH]
        assert batch["n_emitted_class_refs"] >= 1, (
            f"{cls} is minted in the transplanted post-pass and the sweep did not "
            "see it through the batch root")
        assert all("transplanted_post_pass.m" in r
                   for r in batch["emitted_class_refs"]), (
            "{} cites something other than the transplanted file: {}".format(cls, batch["emitted_class_refs"]))
    assert src["n_files_excluded_v_zeta"] == 1, (
        "the decoy V_zeta file was not excluded")


# --------------------------------------------------------------------------
# The "DECIDED by the team, awaiting build" section used to open with three
# HARDCODED lines asserting "the schema has not changed yet", printed under
# every family regardless of what was in the tree. By 2026-08-11 it was false
# for essentially all of them -- a hand check of the target classes those
# families name found every one already built, one of them as a block on
# `interaction` rather than a class file.
#
# That is this project's recurring defect with the sign flipped. The usual
# direction is prose claiming MORE progress than exists; this claimed LESS,
# which is exactly why it survived: understating never produces a wrong build,
# only wasted work. Both are one thing -- a GENERATED artifact stating a fact
# its generator never checked.
#
# The first replacement then repeated the error one layer up. It computed
# "13 target classes named, 13 built, 0 missing" and printed it as a clean
# bill of health while 11 of the 18 families had contributed NOTHING to those
# numbers, because no member of theirs carries a `decided_targets` entry. A
# reassuring "0 not built" that really meant "0 among the families I could
# see" is the `silentLoss` defect verbatim.
#
# So there are two things to hold down, and the second is the important one.
# --------------------------------------------------------------------------

# RETARGETED 2026-10-21: the per-family "DECIDED by the team, awaiting build"
# table became the per-class citation table when the decision families were
# replaced by direct citations. It carries the same `targets built` column.
_AWAITING_HEAD = "## Every decision citation"


def _awaiting_section():
    with open(STATUS) as fh:
        text = fh.read()
    assert _AWAITING_HEAD in text, (
        "the awaiting-build section is gone from the board; if it was renamed, "
        "retarget this test rather than deleting it -- it is the only thing "
        "keeping an unchecked claim out of that section")
    body = text.split(_AWAITING_HEAD, 1)[1]
    # Stop at the next top-level heading.
    nxt = body.find("\n## ")
    return body if nxt == -1 else body[:nxt]


def test_awaiting_build_never_asserts_the_schema_is_unbuilt():
    """The hardcoded claim must not come back, in any spelling."""
    sec = _awaiting_section()
    for banned in ("the schema has not changed yet",
                   "the schema has not changed",
                   "none of these is built"):
        assert banned not in sec, (
            f"the awaiting-build section asserts {banned!r} again. That sentence was "
            "removed because it was false for every family it decorated and "
            "would send a reader to rebuild schema that already exists. If "
            "the tree really has regressed, the per-family `targets built` "
            "column will say so on its own.")


def test_awaiting_build_states_how_many_families_it_could_not_check():
    """RULE 5, applied to the fix and not just to the thing it fixed.

    The section must state how many classes it read and how many citations
    failed, and a class whose targets cannot be checked must say so in words
    (`no target recorded`), never as a blank or a pass.
    """
    sec = _awaiting_section()
    assert "DENOMINATOR" in sec, (
        "the citation section no longer leads with a denominator")
    m = re.search(r"DENOMINATOR: (\d+) class\(es\) cite (\d+) decision "
                  r"line\(s\); (\d+) citation\(s\) do not resolve", sec)
    assert m, "the citation section's denominator is gone or reworded"
    total = int(m.group(1))
    rows = [ln for ln in sec.splitlines() if ln.startswith("| `")]
    assert len(rows) == total, (
        f"the section says {total} classes and lists {len(rows)} -- its own "
        "arithmetic does not close")


def test_awaiting_build_table_carries_a_targets_built_column():
    sec = _awaiting_section()
    assert "| targets built |" in sec, (
        "the per-family `targets built` column is gone. It is what makes the "
        "section's claim derive from the tree instead of from a string.")
    # Every family row must carry a verdict -- a ratio, or the explicit
    # admission that no target is on file. A blank cell would be the old
    # failure in miniature.
    rows = [ln for ln in sec.splitlines()
            if ln.startswith("| `") and ln.count("|") >= 5]
    assert rows, "the citation table has no class rows"
    for ln in rows:
        cell = ln.split("|")[3].strip()
        assert re.fullmatch(r"\d+ of \d+", cell) or cell == "no target recorded", (
            "family row {!r} has an uninterpretable `targets built` cell {!r}".format(ln.split("|")[1].strip(), cell))
