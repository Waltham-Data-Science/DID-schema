#!/usr/bin/env python3
"""ONE entry point for the regenerate-and-gate chain.

    python3 tools/gates.py            regenerate the artifacts, then gate
    python3 tools/gates.py --check    same chain in a scratch mirror; the
                                      working tree is NOT touched
    python3 tools/gates.py --explain  print the derived order and the
                                      evidence for every edge, run nothing

WHY THIS EXISTS. A schema change is an edit to `schemas/did_v2/` (the JSON is
the source since 2026-10-21, checked by `tools/validate_v_eta.py`; until then
`tools/build_v_eta.py` was the file every change went through), and the
cost of an edit is not the file: it is that FOUR generated
artifacts must be regenerated and a chain of checkers re-run afterwards, IN
DEPENDENCY ORDER, and until now every agent retyped that sequence by hand. The
commit log carries the same seven-to-nine commands over and over, sometimes
reordered, sometimes a step short:

    $ git log --format=%B -20 | grep -n "^GATES\\|^Gates:"
    168:GATES: ndi_ground_truth.py OK | build_v_eta.py 245 schemas | pytest ...
    410:Gates: build_v_eta.py 245 schemas; pytest 1211 passed (1210 + 1 added ...
    516:Gates: build_v_eta 245 schemas; pytest 1210 passed (1201 before ...
    857:GATES

A reordering is not cosmetic here. `coverage.py` reads the BUILT
`V_eta/index.json`; `status_board.py` reads the ledger `coverage.py` writes;
`validate_v_eta.py` reads the ground truth `ndi_ground_truth.py` writes. Run them
out of order and every artifact is refreshed, every mtime is new, and the
contents describe a tree that no longer exists. That is the failure this
project punishes hardest, and it leaves no trace.

THE ORDER IS DERIVED, NOT DECLARED. `ORDER` below is a topological sort of
`EDGES`, and every edge names the artifact it is about plus a WITNESS -- a
literal the consumer's own source must contain if it really reads that
artifact. `--explain` re-checks all of them and fails on any edge it cannot
substantiate, so an invented dependency cannot survive here as a comment.

RULE 5, THROUGHOUT. The step count prints FIRST and UNCONDITIONALLY, before
anything runs; every step prints its own headline count; a step whose headline
pattern does not match its output is a FAILURE, not a pass -- because a step
that runs and prints nothing is indistinguishable from a step that was skipped,
which is `silentLoss` and the census digest one layer up.

EXIT CODE. Non-zero if ANY step failed, produced no headline, or was skipped
because a producer it depends on failed. Independent steps keep running after a
failure -- a developer wants every failure, not the first -- but a run with a
failure in it NEVER exits 0.
"""

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable or "python3"
sys.path.insert(0, os.path.join(REPO, "tools"))
import sibling_lock  # noqa: E402

# --------------------------------------------------------------------------
# THE STEPS
# --------------------------------------------------------------------------
# `writes`   -- repo-relative paths the step generates. Used by --check to
#               decide what to diff, and by nothing else.
# `headline` -- a regex with ONE group, matched against the step's combined
#               output. No match => the step FAILS. Deliberately strict: this
#               is the only thing standing between "ran and reported" and
#               "did nothing quietly".
# `always`   -- gate steps that read no generated artifact still run when a
#               producer fails.

def find_repo(name, env):
    """Locate a sibling checkout the way coverage.py and status_board.py do.

    The tools do not agree on this -- coverage.py/status_board.py search
    $NDI_MATLAB|$DID_MATLAB then /home/user then ../, ndi_ground_truth.py and
    check_empty_ontology_nodes.py read $NDI_MATLAB_PATH|$DID_MATLAB_PATH with
    an absolute default, check_tombstones.py reads $DID_MATLAB then ../ -- so
    this takes the UNION. Over-detecting is the safe direction: it makes the
    driver TRY the step and report a real failure, instead of skipping it and
    reporting a smaller chain as complete.

    An explicitly SET environment variable is AUTHORITATIVE, present or not.
    `NDI_MATLAB=/nowhere` therefore means "there is no NDI-matlab here" rather
    than silently falling through to /home/user -- which is what lets a
    sibling-less CI be reproduced on a machine that has the siblings."""
    for var in (env, env + "_PATH"):
        if os.environ.get(var) is not None:
            p = os.environ[var]
            return p if p and os.path.isdir(p) else None
    for cand in (os.path.join("/home/user", name),
                 os.path.join(os.path.dirname(REPO), name)):
        if os.path.isdir(cand):
            return cand
    return None


# Every sibling the lock covers (`sibling_lock.SIBLINGS`, the one list). The
# chain's steps read NDI-matlab and DID-matlab; `ndi_ground_truth` also reads
# NDIcalc-vis-matlab's templates at its locked commit.
SIBLINGS = {name: find_repo(name, env)
            for name, (env, _url) in sibling_lock.SIBLINGS.items()}

# A path that cannot exist, used to say "absent" to a child in the one language
# every one of these tools understands.
_NO_SIBLING = os.path.join(REPO, ".gates-no-such-sibling")


def verify_lock(out=print):
    """THE SIBLING LOCK, printed first and checked before anything runs.

    `tools/sibling_lock.json` names the commit each sibling's working tree must
    be at and the commit every `origin/main` read reads. The tools read the
    locked main themselves; the working trees are VERIFIED here, never moved
    (see tools/sibling_lock.py for why verify rather than materialise). Returns
    the number of problems; a missing lock is one."""
    return sibling_lock.verify(paths=SIBLINGS, out=out)


def child_env():
    """One sibling answer for the whole chain.

    The tools do not resolve siblings the same way, and the difference is not
    academic: check_tombstones.py looks ONLY at $DID_MATLAB then ../DID-matlab,
    while coverage.py and status_board.py also try /home/user. Run the chain
    from a checkout that is not beside DID-matlab and check_tombstones reports
    BLOCKING 6 -- every tombstone graded as a passthrough because it found no
    migrators -- while the driver's own header says the sibling was found. A
    gate that fails on where the repository happens to sit is worse than no
    gate: it is a red build with a true-looking cause.

    So the driver resolves ONCE and tells every child, in all four spellings,
    including when the answer is "absent" -- otherwise a child falls back to a
    default the driver already rejected and the two disagree again."""
    env = dict(os.environ)
    for name, (var, _url) in sibling_lock.SIBLINGS.items():
        p = SIBLINGS.get(name) or _NO_SIBLING
        env[var] = p
        env[var + "_PATH"] = p
    return env


class Step:
    def __init__(self, name, argv, kind, headline, headline_label,
                 writes=(), check_argv=None, external=False, requires=(),
                 needs_paths=(), untracked_writes=(), needs_executables=()):
        self.name = name
        self.argv = list(argv)
        self.kind = kind                      # "generate" | "gate"
        self.headline = re.compile(headline, re.MULTILINE)
        self.headline_label = headline_label
        self.writes = list(writes)
        # Sibling checkouts this step READS. Named, not guessed: `--explain`
        # requires the step's own source to mention each one.
        self.requires = list(requires)
        # Repo-relative paths that must EXIST for the step to have anything to
        # measure. Same footing as `requires`: a step whose subject is absent
        # is reported as NOT RUNNABLE HERE under --ci -- named and counted --
        # and is never rendered as a pass. The one case is the web viewer's
        # served tree, which is gitignored and produced by `npm run build`, so
        # a CI checkout legitimately has none.
        self.needs_paths = list(needs_paths)
        # Repo-relative paths the step writes that git IGNORES: there is no
        # committed copy, so --check never diffs them (`writes` is for that),
        # but they are watched by the working-tree guard, they make the step
        # block its dependents like any other write, and a later step's
        # `needs_paths` entry this step produces is satisfied by the step
        # rather than by the tree as it stood before the run. The one case is
        # the viewer sync ([web assets synced before their check]).
        self.untracked_writes = list(untracked_writes)
        # Executables (looked up on PATH) the step runs. Same footing as
        # `requires`: absent under --ci is NOT RUNNABLE HERE, named and
        # counted, never a pass; absent without --ci the step is attempted and
        # fails as MISSING.
        self.needs_executables = list(needs_executables)
        # A tool that has its OWN --check: composed rather than reimplemented.
        self.check_argv = list(check_argv) if check_argv else None
        self.external = external              # not a tools/*.py script

    @property
    def blocks_dependents(self):
        """DERIVED, not declared: only a step that WRITES an artifact can leave
        a stale one behind, so only a step that writes may force its dependents
        to be skipped. A failing report-only gate (pytest, the targets --check)
        is a failure of the run, never a reason to stop measuring."""
        return bool(self.writes or self.untracked_writes)

    @property
    def missing_siblings(self):
        return [n for n in self.requires if not SIBLINGS.get(n)]

    def missing_paths_given(self, produced=()):
        """`needs_paths` absent from the tree, less those an earlier step in
        this run produces (`produced`: the `untracked_writes` of the runnable
        steps before this one)."""
        return [p for p in self.needs_paths
                if p not in produced and not os.path.exists(os.path.join(REPO, p))]

    @property
    def missing_paths(self):
        return self.missing_paths_given()

    @property
    def missing_executables(self):
        return [x for x in self.needs_executables if shutil.which(x) is None]

    def unavailable_given(self, produced=()):
        """Everything that makes this step un-measurable HERE, in one list, so
        the header, the run loop and the summary cannot disagree about it."""
        return ([f"sibling {n}" for n in self.missing_siblings]
                + [f"executable {x}" for x in self.missing_executables]
                + [f"path {p}" for p in self.missing_paths_given(produced)])

    @property
    def unavailable(self):
        return self.unavailable_given()

    def source_path(self):
        """The file whose content backs this step's declarations, if any."""
        for a in self.argv:
            if a.endswith(".py"):
                return a
        return None

    def __repr__(self):
        return f"Step({self.name})"


def _t(script, *args):
    return [PY, os.path.join("tools", script)] + list(args)


STEPS = [
    # THE `--all` DEFECT DESCRIBED HERE IS FIXED (2026-08-11). The note is kept
    # because the numbers it warned about were real and the RESOLUTION is not the
    # one it expected -- read it before quoting either set of counts.
    #
    # It said: `did_v2_ndi_ground_truth.json` is not reproducible from NDI
    # `origin/main` even though it records `ndi_ref: "origin/main"`, because
    # `classify_divergence` walked `git log --all`, so the
    # `v_alpha_divergence[].provenance` verdicts were a property of whichever
    # refs the local NDI clone happened to carry. That was correct, and it is
    # now demonstrated rather than argued: the OLD code run against a 39-ref
    # clone and against a 1-ref clone of the same origin/main tip produced
    # DIFFERENT artifacts (DID-INVENTED 36|UNKNOWN 31 vs 35|32); the new code
    # produces byte-identical output on both.
    #
    # It also said regenerating would REPLACE 11 DID-INVENTED verdicts with
    # UNKNOWN -- "a loss of record dressed as a refresh" -- and concluded the
    # refresh must not be committed. THE FIRST HALF IS RIGHT AND THE CONCLUSION
    # IS NOT. Those verdicts were read off refs the contract excludes:
    # `treatment_drug` from `origin/feature/newvhlabimport`, and `app` /
    # `element` / `projectvar` from `origin/audri_documents` (files under
    # `ndi_common/unified_documents/`, which is not the template directory at
    # all); 12 rows carried "first NDI version 2026-04-24", a date on which NO
    # commit reachable from ANY ref in this clone adds a template. A verdict
    # derived from a ref the contract excludes is not evidence, so withdrawing
    # it is a CORRECTION, not a regression.
    #
    # Pinning the ref alone would have been a second wrong answer: git's default
    # rename detection reports NDI's template renames as R, which
    # `--diff-filter=A` skips, and 14 of the 67 classes then read "no add-commit
    # found". With `--no-renames` every one of the 67 resolves to a real first
    # version on origin/main.
    #
    #     committed (--all, a clone we no longer have)  47 | 0 | 20
    #     origin/main, renames left on                  35 | 0 | 32
    #     origin/main, renames off  (LANDED)            39 | 1 | 27
    #
    # The 1 is `projectvar`, the first NDI-CHANGED verdict the record has ever
    # carried: its 2023-04-13 first version matches our V_alpha snapshot field
    # for field, so NDI really did change that template and old-shaped documents
    # may exist. The `--all` walk had hidden it behind an off-main file.
    #
    # Pinned by tests/test_ground_truth_provenance_ref.py.
    Step("ndi_ground_truth", _t("ndi_ground_truth.py"), "generate",
         r"^NDI classes captured:\s+(\d+)", "NDI classes captured",
         writes=["schemas/generated/did_v2_ndi_ground_truth.json"],
         # NDIcalc-vis-matlab: [ground truth reads NDIcalc-vis templates].
         requires=["NDI-matlab", "DID-matlab", "NDIcalc-vis-matlab"]),

    # The JSON under schemas/did_v2 is the source (OPEN_WORK #128, 2026-10-21).
    # This step checks every rule build_v_eta.py used to guarantee and writes
    # the derived pieces (generated/index.json, the term registry copy, the
    # relation value sets, the NDI required-ness stamp, the class disposition
    # and quantity lists); --check writes nothing.
    Step("validate_v_eta", _t("validate_v_eta.py", "--quiet-stamp"), "generate",
         r"^V_eta validated: (\d+) schemas", "schemas validated",
         writes=["schemas/did_v2", "schemas/generated/index.json",
                 "schemas/generated/term_registry_meta.json",
                 "schemas/generated/class_disposition_meta.json",
                 "schemas/generated/quantity_list_meta.json"],
         check_argv=_t("validate_v_eta.py", "--check", "--quiet-stamp")),

    # #32. The registry's `strength` column is DERIVED from the field
    # constraints, which are authoritative -- so it must run AFTER the
    # validator that writes the relation fields' value sets, and BEFORE
    # anything that reads the registry.
    Step("regen_binding_strengths", _t("regen_binding_strengths.py"), "generate",
         r"^DENOMINATOR: (\d+) bound field declaration\(s\) read",
         "bound field declarations",
         writes=["schemas/registry/binding_registry_meta.json"],
         check_argv=_t("regen_binding_strengths.py", "--check")),

    # CHECK-ONLY, ALWAYS. `did_v2_migration_targets.json` is half CURATED and
    # half derived (the tool's own words), and a curated file is not this
    # driver's to rewrite -- but coverage.py reads it, so a drift must be
    # reported rather than silently carried. Never invoked without --check.
    Step("refresh_migration_targets",
         _t("refresh_migration_targets.py", "--check"), "gate",
         r"^DENOMINATOR: (\d+) class rows in did_v2_migration_targets\.json",
         "curated target rows", requires=["DID-matlab"]),

    Step("coverage", _t("coverage.py"), "generate",
         r"\((\d+) v1 classes", "v1 source classes in the ledger",
         writes=["docs/generated/did_v2_coverage_ledger.md",
                 "schemas/generated/did_v2_coverage_ledger.json"],
         requires=["NDI-matlab", "DID-matlab"]),

    Step("regen_final_class_set", _t("regen_final_class_set.py"), "generate",
         r": (\d+) persist \(", "classes in the persist set",
         writes=["docs/generated/did_v2_final_class_set.md"]),

    Step("status_board", _t("status_board.py"), "generate",
         r"^\s*open classes: (\d+)", "open classes on the board",
         writes=["docs/generated/did_v2_STATUS.md", "schemas/generated/did_v2_decisions.json"],
         check_argv=_t("status_board.py", "--check")),

    # ---- gates ----------------------------------------------------------
    Step("pytest", [PY, "-m", "pytest", "-q"], "gate",
         r"^(\d+) passed", "tests passed", external=True),

    # THE SAME SUITE WITH THE SIBLINGS HIDDEN, which is what two of the three
    # jobs in `tests.yml` actually run. Added 2026-08-15 after TWO tests in a
    # row were red on their FIRST CI run for the same reason and passed locally
    # every time: `older-pythons` (3.10, 3.11) runs pytest with no sibling
    # checkout, and a test asserting on sibling-derived output cannot be made
    # to fail here by configuration -- `/home/user/DID-matlab` exists whatever
    # the environment says, so the lookup falls through to it and succeeds.
    #
    # A SEPARATE STEP RATHER THAN A FIXTURE INSIDE `pytest`, so its cost is
    # attributable in the per-step table instead of hidden inside the slowest
    # step, and so a failure names WHICH condition broke.
    #
    # It costs a second full suite (~20s). That is the price of reproducing a
    # CI-only condition locally, and this chain has already paid twice for not
    # having it.
    Step("pytest_no_siblings",
         [PY, "-m", "pytest", "-q", "-p", "tests._sibling_absent_plugin"],
         "gate", r"^(\d+) passed", "tests passed with siblings hidden",
         external=True),

    # `tools` JOINED `tests` ON 2026-08-11. The step had read `tests` alone
    # since it was written, so the eighteen scripts that generate every artifact
    # under `schemas/` were linted by nothing -- 559 findings on first
    # measurement, including an undefined name that would have raised in
    # `status_board.py --check`. The residue is carved out by name in
    # pyproject.toml, with what each carve-out still owes.
    Step("ruff", ["ruff", "check", "tests", "tools"], "gate",
         r"(All checks passed!|Found \d+ errors?)", "ruff verdict",
         external=True),

    Step("check_migrator_vocabulary",
         _t("check_migrator_vocabulary.py", "--enforce"), "gate",
         r"still CONSUME invented names\s+: (\d+)", "migrators on invented names"),

    Step("check_tombstones", _t("check_tombstones.py", "--enforce"), "gate",
         r"^\s*BLOCKING\s+: (\d+)", "blocking tombstones",
         requires=["DID-matlab"]),

    # --enforce since 2026-10-28: Jess Haley [redeclarations only narrow].
    Step("check_constraint_refinement",
         _t("check_constraint_refinement.py", "--enforce"), "gate",
         r"^\s*classes walked\s+(\d+)", "classes walked"),

    # --enforce, ADDED with #32. The tool's own usage line has offered it since
    # it was written; the driver ran it report-only, so B5 -- "a field and its
    # registry row disagree", baseline 0 -- printed the disagreement and exited
    # 0. A finding whose baseline is zero and whose exit code is zero is a
    # report, not a gate. Every other ratchet in this chain
    # (field_name_census, check_vacuous_tests,
    # check_migrator_vocabulary, check_tombstones) is already run with it.
    Step("check_binding_governance",
         _t("check_binding_governance.py", "--enforce"), "gate",
         r"V_eta document_class files walked\s+: (\d+)", "class files walked"),

    # Tenet T19 (did_v2_term_registry_plan.md): did2.build refuses a term the
    # registry does not hold, so the registry itself must hold ONE term per
    # meaning -- no node or name twice, every prefix known and spelled.
    Step("check_term_registry", _t("check_term_registry.py"), "gate",
         r"^term registry terms read: (\d+)", "registered terms"),

    # [file patterns are I-Regexp] (Jess Haley, 2026-12-11,
    # did_v2_go_forward_class_audit.md): "a gate that validates patterns
    # against the RFC 9485 grammar plus the one-group rule".
    Step("check_file_patterns", _t("check_file_patterns.py"), "gate",
         r"^schema JSON files read: (\d+)", "schema JSON files read"),

    # [descriptions hold the current meaning] (Jess Haley, 2026-12-27,
    # did_v2_go_forward_class_audit.md; did-schema#671): each description
    # states the current meaning plus one decision tag. Fails on a description
    # with more than one date or tag that its PENDING list does not name; the
    # list may only shrink.
    Step("check_description_history", _t("check_description_history.py"), "gate",
         r"^descriptions read: (\d+)", "descriptions read"),

    # [carry register] (Jess Haley, 2026-10-26, did_v2_go_forward_class_audit.md):
    # every reason the generic migration carries a v1 document whole as v1 is a
    # row of schemas/registry/did_v2_carry_register.json; each row's decision resolves, and
    # no class declares a field a `not_modelled` row forbids.
    Step("check_carry_register", _t("check_carry_register.py"), "gate",
         r"^carry register rows read: (\d+)", "carry register rows"),

    # [open work lives in issues] (Jess Haley, 2026-11-03,
    # did_v2_go_forward_class_audit.md): docs/did_v2_OPEN_WORK.md is frozen as
    # a lookup from row number to GitHub issue, and every OPEN row points at an
    # open issue. Offline: issue state is the committed snapshot
    # tools/open_work_issues.json (`--refresh` rewrites it from GitHub).
    Step("check_open_work_issues", _t("check_open_work_issues.py"), "gate",
         r"^OPEN rows read: (\d+)", "OPEN_WORK rows read"),

    # [build state lives in issues] (Jess Haley, 2026-11-26,
    # did_v2_go_forward_class_audit.md): a decision line with a build left
    # names an open issue (`Tracked in:`). Offline: issue state is the
    # committed snapshot tools/decision_issues.json (`--refresh` rewrites it).
    Step("check_decision_issues", _t("check_decision_issues.py"), "gate",
         r"^decision lines with a pending marker: (\d+)", "decision lines with a pending marker"),

    Step("check_empty_ontology_nodes", _t("check_empty_ontology_nodes.py"), "gate",
         r"V_eta schema files inspected\s+: (\d+)", "schema files inspected",
         requires=["DID-matlab"]),

    Step("check_vacuous_tests", _t("check_vacuous_tests.py", "--enforce"), "gate",
         r"VACUOUS-TEST SWEEP: (\d+) test file\(s\) parsed", "test files parsed"),

    # check_signoff_header_staleness was removed 2026-11-26 ([staleness check
    # removed], Jess Haley, did_v2_go_forward_class_audit.md): it read only the
    # TEAM-SIGN-OFF form, so it could not see a `Decided by` line and could not
    # fire; a plan's state is read from its decision lines.

    # ARMED ON ARRIVAL, 2026-08-15, and the reason is the opposite of the one
    # `check_prose_counts` records two steps down. That one landed report-only
    # because it found six live disagreements nobody had triaged. This one was
    # brought to ZERO CONTRADICTED before it was wired -- the three real hits
    # were corrected in DID-matlab in the same pass -- so arming it cannot turn
    # CI red for an untriaged backlog. The condition for arming is the same in
    # both cases: the count is already 0.
    #
    # IT READS THE SIBLING REPOSITORIES' COMMENTS, so it fails LOUDLY when a
    # sibling is missing rather than reporting a smaller universe -- the
    # `find_repo` trap recorded in CLAUDE.md, which cost a ledger 11 rows and
    # exited 0 about it.
    Step("check_build_claims",
         _t("check_build_claims.py", "--enforce"), "gate",
         r"^DENOMINATOR: (\d+) \.m file\(s\) walked", "sibling .m files walked"),

    # ARMED 2026-08-12. It LANDED report-only, deliberately, because it found
    # SIX live disagreements on its first run (two plan documents saying
    # `value` has 38 direct subclasses, two quoting a 915-file NDI tree,
    # two quoting a 54-document schemas/), and arming a gate onto a non-zero
    # count turns CI red for a condition nobody has triaged -- which trains
    # readers to ignore the job. That is the same call `census_digest.py`
    # records for its four sentinels: "Arming was gated on the count already
    # being 0."
    #
    # ALL SIX WERE CLOSED FIRST, with correction notes in the house style, and
    # the count was 0 BEFORE `--enforce` was added here -- not after. What the
    # six turned out to share is worth keeping beside the switch: FOUR of them
    # had already been corrected in `CLAUDE.md` earlier the same day, and the
    # correction landed in the file that QUOTES the fact rather than the file
    # that STATES it. A per-document checker is exactly what catches that,
    # because agreement is adjudicated per (document, noun) pair.
    Step("check_prose_counts", _t("check_prose_counts.py", "--enforce"), "gate",
         r"^DENOMINATOR: (\d+) document\(s\) globbed", "documents globbed"),

    # REPORT-ONLY, AND IT MUST STAY THAT WAY. The corpus proof is EVIDENCE FROM
    # A NAMED RUN, not something this chain can re-derive: there is no MATLAB
    # here and rung 4 correctly reads `not measured` without corpus reports. So
    # this step reports what the committed snapshot holds and never fails for
    # its absence or its age. A gate that went red because the last corpus run
    # was three weeks ago would be disabled inside a month, and the number it
    # protects would go back to living only in an expiring CI artifact.
    # REPORT-ONLY, and it lands with 332 untriaged sites so it must be. The
    # corpus gate proves documents MIGRATE; nothing proves MATLAB can still READ
    # them, because no job opens a migrated database through NDI's object API.
    # This measures the join -- where NDI reads a document field BY PATH, against
    # what V_eta moves -- so the size of that gap is a number rather than an
    # intuition. Arming it today would redden a job nobody owns, which is how a
    # gate gets ignored; this repository's rule for the switch is
    # census_digest.py's, "arming was gated on the count already being 0".
    Step("check_ndi_read_path", _t("check_ndi_read_path.py"), "report",
         r"^  AT_RISK\s+(\d+) read", "NDI by-path reads of classes V_eta moves",
         requires=["NDI-matlab"]),

    # REPORT-ONLY, the first sibling-first step of the flat-layout pass
    # (did-schema #414; Jess Haley, 2026-11-30 [flat document layout is the
    # target], 2026-12-01 [flat layout is part of generic migration]). It lists
    # every top-level field name the flat namespace would hold, the names two
    # classes declare with a different type, shape or constraint, a field named
    # like an envelope key, and the field-name registry against the tree.
    # ARMED (--enforce) by Jess Haley's decisions [one meaning per name,
    # per-class constraints], [one type per value slot path] and
    # [duplicate-field check folds into the census] (2026-12-01/02,
    # did_v2_go_forward_class_audit.md): it now also fails on a name declared
    # twice in one chain, which check_duplicate_field_declarations (retired
    # into it) failed on. The open rows' meanings stay the team's to review.
    Step("field_name_census", _t("field_name_census.py", "--enforce"), "gate",
         r"^DENOMINATOR: (\d+) class file\(s\) read", "class files read"),

    Step("corpus_proof_snapshot", _t("corpus_proof_snapshot.py", "--check"),
         "report", r"^  DENOMINATOR: committed snapshot carries (\d+) class",
         "class verdicts in the committed corpus proof"),

    # REPORT-ONLY, DELIBERATELY, ON THE SAME GROUND THE STEP ABOVE STARTED
    # FROM. The sibling of `check_prose_counts` for the OTHER thing this
    # project's prose keeps getting wrong: not the number in a sentence, the
    # `file:line` under it. It lands with 34 drifted citations, 0 dead files and
    # 1 notation collision already on the board, so arming it today would turn
    # CI red for a condition nobody has triaged -- which trains readers to
    # ignore the job. This project's own rule for that switch is
    # `census_digest.py`'s: "Arming was gated on the count already being 0."
    #
    # `--enforce` exists and is pinned by `tests/test_citations.py`. Note the
    # count cannot reach 0 by repointing alone: the citation audit's own
    # conclusion was that under active edit a repointed number does not
    # survive a day, and that such files should be cited by SEARCHABLE CONTENT
    # instead. So arming this step is a decision about the citing STYLE, not a
    # cleanup -- and it is not this tool's to take.
    #
    # NO EDGES ARE DECLARED. It reads markdown and three checkouts and no
    # artifact this chain generates, so it has no producer to run behind.
    # It DOES read both siblings, so on a bare runner it is NOT RUNNABLE HERE
    # -- named and counted -- rather than a smaller chain reported as complete.
    Step("check_citations", _t("check_citations.py"), "gate",
         r"^DENOMINATOR: (\d+) document\(s\) globbed", "documents globbed",
         requires=["DID-matlab", "NDI-matlab"]),

    # READS BOTH SIBLINGS, so it is NOT RUNNABLE on a bare runner -- and that
    # is reported rather than counted as agreement. It compares the batch
    # post-pass chain the six-corpus gate composes against the one NDI
    # production composes. The lists are allowed to differ; an UNDECLARED
    # difference is a pass that either ships unmeasured or is measured but not
    # shipped. NDI's own source records both the divergence and what it cost:
    # "two pipelines emitting different classes for one concept, and nothing
    # comparing them", and "Ten divergent rows is enough noise to hide an
    # eleventh, which is precisely how resolveDatasetEntities came to sit
    # unwired." No artifact is written, so this declares no EDGES.
    Step("check_pipeline_parity",
         _t("check_pipeline_parity.py", "--enforce"), "gate",
         r"DENOMINATOR: (\d+) pass\(es\) named by the harness",
         "harness batch passes",
         requires=["DID-matlab", "NDI-matlab"]),

    # THE VIEWER SERVES COPIES, AND THE COPIES WERE GATED BY NOTHING. Four of
    # the artifacts this chain regenerates are read by the web viewer, which
    # cannot fetch them from `schemas/` -- `web/scripts/sync-schemas.mjs` copies
    # them into `web/public/`, and that copy is what a reader reads. Measured
    # 2026-08-12: the served ledger and the generated one disagreed on 5 of 102
    # rows, and `binaryseries_parameters` rendered as `disputed` in the panel
    # while the generated ledger had it resolved with a sign-off citation.
    #
    # THE COPIED PATHS ARE GITIGNORED, so a fresh checkout has none of them,
    # and until 2026-12-19 the gate therefore failed on every local run and was
    # NOT RUNNABLE on every runner. Jess Haley decided [web assets synced
    # before their check] (2026-12-19, did_v2_go_forward_class_audit.md,
    # did-schema #612): the chain runs the sync itself, as the step
    # `sync_web_assets`, after every step that regenerates what it copies and
    # before this gate. The gate keeps its path precondition; the sync's
    # `untracked_writes` satisfies it within the run. Where the sync cannot run
    # (no `node` on PATH, no sync script), --ci reports the sync and this gate
    # NOT RUNNABLE HERE, on the same footing as a missing sibling checkout:
    # named, counted, never a pass.
    #
    # THE MARKER IS `web/public/schemas`, NOT `web/public`, and the difference
    # is not pedantry -- it was measured. `web/public/class_walkthrough.json`
    # is TRACKED (one file, committed 2026-08-12), so `web/public` DOES exist
    # in a bare checkout while none of the copied tree does. Keying on the
    # parent would have let this gate run on a runner and report 904 UNSERVED
    # paths: a red build whose cause is that the sync has not run, which on a
    # runner is correct. `web/public/schemas` is the sync script's own
    # `publicSchemas` root and exists only where the sync has run.
    #
    # THE TWO VIEWER GENERATORS. They are `generate` steps, not gates, and they
    # belong in this chain for the ordinary reason every other generator does:
    # they READ generated artifacts (the coverage ledger, the ground truth, the
    # built index, the tenets document) and WRITE a file that is COMMITTED. An
    # unchained generator whose output is committed is precisely the hole this
    # driver was built to close -- `--check` regenerates into a scratch mirror
    # and diffs, so a stale committed asset now fails there rather than being
    # noticed by a human.
    #
    # IT WAS ALREADY STALE WHEN THIS WAS WIRED, which is why it is wired.
    # `tools/coverage.py` gained a derived per-class `stage` column; all 102
    # ledger rows carry one. `class_walkthrough.json` was generated before that
    # landed and carries none, so the viewer's class page renders every class
    # with its ladder position missing. Nothing reported it: the freshness gate
    # compares a served copy against its SOURCE, and these two assets are
    # written into `web/public/` directly rather than copied into it, so they
    # were the two files that gate could only delegate on -- and it can only
    # delegate to a `--check` that something actually runs.
    #
    # UNLIKE `check_web_assets_fresh`, these declare NO `needs_paths`. That gate
    # needs the gitignored synced tree, which only `sync_web_assets` makes;
    # these two need only the repository and the siblings, so they run in CI
    # like every other generator.
    Step("gen_class_walkthrough", _t("gen_class_walkthrough.py"), "generate",
         r"^DENOMINATOR: (\d+) ledger row\(s\) read", "ledger rows read",
         writes=["web/public/class_walkthrough.json"],
         check_argv=_t("gen_class_walkthrough.py", "--check"),
         # DID-matlab ONLY, and the driver caught me declaring otherwise. I
         # wrote `requires=["NDI-matlab", "DID-matlab"]` by analogy with
         # `coverage` and `ndi_ground_truth`, which do read the NDI checkout.
         # This one does not: it takes NDI's declarations from
         # `did_v2_ndi_ground_truth.json`, an artifact of THIS repository, and
         # opens the NDI tree never. It scans the DID-matlab convert package
         # directly, so that requirement is real. A `requires` naming a
         # checkout the step never reads is not harmless -- it would report the
         # step NOT RUNNABLE HERE on a machine that legitimately has
         # everything it needs.
         requires=["DID-matlab"]),

    Step("tenet_map", _t("tenet_map.py"), "generate",
         r"^DENOMINATOR: (\d+) tenet\(s\) declared", "tenets declared",
         writes=["web/public/tenets.json"],
         check_argv=_t("tenet_map.py", "--check")),

    # THE V_eta SHAPE PANEL (issue #72). The panel reads schemas/did_v2/**/*.json
    # and two docs/ markdown files at BUILD TIME (web/src/veta/sources.ts), so
    # there is no served copy for `check_web_assets_fresh` to compare. What
    # can drift is the inputs against EACH OTHER -- a class built but placed
    # in no category, a category naming a class the tree lost, a tenet
    # heading the parser no longer matches -- and this gate reads the same
    # grammar file the viewer does. It needs no sync and no sibling, so it
    # runs on a bare runner. The post-build half (the bundle really carries
    # every file) is web/scripts/check-veta-bundle.mjs, in the web workflows.
    Step("check_veta_viewer", _t("check_veta_viewer.py"), "gate",
         r"^DENOMINATOR: (\d+) JSON file\(s\) matched", "V_eta JSON files matched"),

    # THE VIEWER SYNC ([web assets synced before their check], Jess Haley,
    # 2026-12-19). The same command `npm run build` and `npm run dev` run as
    # their pre-hook (web/package.json `sync-schemas`), run directly with node
    # because the script imports only node built-ins and needs no
    # `npm install`. It is a `generate` step, so under --check it runs in the
    # scratch mirror like every other generator, and the working tree's
    # web/public/ is not touched. What it writes is gitignored and has no
    # committed copy to diff, hence `untracked_writes` rather than `writes`;
    # `tests/test_gates.py` asserts every one of those paths is ignored and
    # holds no tracked file, so the sync can never overwrite a committed file
    # (it does not touch the two tracked assets, class_walkthrough.json and
    # tenets.json, which their generators write). Its headline is the line the
    # script prints after writing the manifest.
    Step("sync_web_assets", ["node", os.path.join("web", "scripts", "sync-schemas.mjs")],
         "generate",
         r"^sync-schemas: (\d+) set\(s\) \[", "schema sets synced",
         untracked_writes=[os.path.join("web", "public", "schemas"),
                           os.path.join("web", "public", "coverage.json"),
                           os.path.join("web", "public", "decisions.json")],
         needs_executables=["node"],
         needs_paths=[os.path.join("web", "scripts", "sync-schemas.mjs")],
         external=True),

    # It reads no artifact into a file of its own, so it declares no `writes`.
    # Under --check it runs where `sync_web_assets` ran (the scratch mirror),
    # because the copies it grades exist only there; see `_runs_in_mirror`.
    Step("check_web_assets_fresh", _t("check_web_assets_fresh.py"), "gate",
         r"^DENOMINATOR: (\d+) served file\(s\) inspected", "served files inspected",
         needs_paths=[os.path.join("web", "public", "schemas")]),
]

BY_NAME = {s.name: s for s in STEPS}


# --------------------------------------------------------------------------
# THE EDGES -- one row per "X must run before Y", each with the artifact it is
# about, WHY, and a witness that makes the reason checkable instead of asserted.
# --------------------------------------------------------------------------

class Edge:
    def __init__(self, producer, consumer, artifact, reason,
                 witness_file, witness):
        self.producer = producer
        self.consumer = consumer
        self.artifact = artifact
        self.reason = reason
        self.witness_file = witness_file
        self.witness = witness

    def substantiated(self, root=REPO):
        """Does the CONSUMER's own source contain the literal that proves it
        reads the PRODUCER's artifact? An edge that cannot answer yes is an
        edge somebody made up."""
        p = os.path.join(root, self.witness_file)
        if not os.path.exists(p):
            return False, "witness file missing: " + self.witness_file
        with open(p, errors="replace") as fh:
            src = fh.read()
        if re.search(self.witness, src):
            return True, self.witness
        return False, f"no match for {self.witness!r} in {self.witness_file}"


EDGES = [
    Edge("ndi_ground_truth", "validate_v_eta",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "validate_v_eta.py loads the ground truth and stamps NDI's required-ness "
         "onto the schemas as `ndi_mustBeNonEmpty` (D4). Validate first and the "
         "stamp describes the PREVIOUS NDI read.",
         "tools/validate_v_eta.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("ndi_ground_truth", "check_migrator_vocabulary",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "the vocabulary sweep IS a query over `migrator_reads` in the ground "
         "truth; it exits early if the file is absent.",
         "tools/check_migrator_vocabulary.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("ndi_ground_truth", "coverage",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "the ledger gives every ground-truth class a row and counts those with "
         "no registry row against it (did-schema #522); run before the ground "
         "truth and it counts the previous NDI read.",
         "tools/coverage.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("ndi_ground_truth", "check_tombstones",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "every tombstone row is a comparison against the NDI template captured "
         "in the ground truth.",
         "tools/check_tombstones.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("validate_v_eta", "check_tombstones", "schemas/did_v2",
         "the other side of each comparison is the BUILT tombstone, read from "
         "generated/index.json.",
         "tools/check_tombstones.py", r'"did_v2"'),

    Edge("validate_v_eta", "refresh_migration_targets", "schemas/generated/index.json",
         "its INSTRUMENT CHECK asks whether every derived target name exists in "
         "the built V_eta set (via coverage.veta_index).",
         "tools/refresh_migration_targets.py", r"veta_index"),

    Edge("refresh_migration_targets", "coverage",
         "schemas/generated/did_v2_migration_targets.json",
         "the ledger's `how`/target column comes from the curated targets file.",
         "tools/coverage.py", r"did_v2_migration_targets\.json"),

    Edge("validate_v_eta", "coverage", "schemas/generated/index.json",
         "coverage.py reads schemas/generated/index.json to decide which v1 class "
         "has a V_eta home. Run it before the validator and the ledger grades the "
         "previous schema set.",
         "tools/coverage.py", r'"generated", "index\.json"'),

    Edge("validate_v_eta", "regen_final_class_set", "schemas/generated/index.json",
         "the persist set IS the `disposition` markers in the built "
         "generated/index.json -- there is no other source for it.",
         "tools/regen_final_class_set.py", r'"generated", "index\.json"'),

    Edge("validate_v_eta", "check_veta_viewer", "schemas/did_v2",
         "the V_eta shape panel globs the BUILT tree; gating it before the "
         "build grades the previous schema set.",
         "web/src/veta/grammar.json", r'"schemas/did_v2/\*\*/\*\.json"'),

    Edge("regen_final_class_set", "check_veta_viewer",
         "docs/generated/did_v2_final_class_set.md",
         "the panel groups classes by the categories of the generated "
         "final-set document; a stale one places classes wrongly.",
         "web/src/veta/grammar.json", r"did_v2_final_class_set\.md"),

    Edge("validate_v_eta", "status_board", "schemas/generated/index.json",
         "the board's class state is read from the built generated/index.json.",
         "tools/status_board.py", r'"generated", "index\.json"'),

    Edge("coverage", "status_board", "schemas/generated/did_v2_coverage_ledger.json",
         "the board joins its class rows against the ledger JSON coverage.py "
         "writes. Board-before-ledger renders yesterday's coverage under "
         "today's schema set.",
         "tools/status_board.py", r"did_v2_coverage_ledger\.json"),

    # NO EDGE FOR check_build_claims, DELIBERATELY, and the first attempt at one
    # is worth recording because it was wrong in KIND rather than in detail.
    # It declared `docs/did_v2_OPEN_WORK.md` as the artifact carrying an
    # ordering dependency from the signature gate. Two tests caught it at once:
    # the edge could not be substantiated (no step WRITES that file), and
    # `test_the_generated_markdown_list_matches_what_gates_declares` reported
    # did_v2_OPEN_WORK.md as a generated markdown that status_board does not
    # generate. Both were right. An Edge here means "step A writes X, step B
    # reads X"; this gate reads only HAND-MAINTAINED documents and the siblings'
    # comments, so it has no generated input and needs no edge. It sits after
    # check_vacuous_tests by declaration order, which is the honest
    # expression of "related, not dependent".

    # ---- the prose-count checker ----------------------------------------
    # Its whole contract is that the EXPECTED value comes from the tree and the
    # generated artifacts rather than from another sentence, so every artifact
    # it derives a number from is an edge. Grade the prose against artifacts
    # this chain has not yet regenerated and the verdict describes yesterday's
    # tree -- which is the failure the prose already has, arriving in the tool
    # that exists to find it.
    Edge("validate_v_eta", "check_prose_counts", "schemas/did_v2",
         "the V_eta file count, the distinct class names, the `value` "
         "direct subclasses and the bound-field count are all walked out of "
         "the BUILT tree.",
         "tools/check_prose_counts.py", r'"did_v2"'),

    Edge("coverage", "check_prose_counts", "schemas/generated/did_v2_coverage_ledger.json",
         "the `ledger_rows` derivation is `len(ledger['rows'])`. Read the "
         "ledger before coverage.py rewrites it and a document is graded "
         "against the previous v1 universe.",
         "tools/check_prose_counts.py", r"did_v2_coverage_ledger\.json"),

    Edge("ndi_ground_truth", "check_prose_counts",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "`ndi_templates` is the size of the ground truth's `classes` map -- "
         "the artifact is how this tool reads NDI origin/main without opening "
         "the NDI checkout twice.",
         "tools/check_prose_counts.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("regen_binding_strengths", "check_prose_counts",
         "schemas/registry/binding_registry_meta.json",
         "`registry_rows` counts the registry's row lists, and the registry is "
         "rewritten by the strength derivation. The 34-vs-38 correction was "
         "exactly a miscount of those lists, so grading it against a stale "
         "copy would re-create the defect.",
         "tools/check_prose_counts.py", r"binding_registry_meta\.json"),

    Edge("validate_v_eta", "field_name_census", "schemas/did_v2",
         "the census reads every class file in the built tree; read before the "
         "validator rewrites it and a field-name report describes the previous "
         "schema set.",
         "tools/field_name_census.py", r"SP\.class_files"),

    Edge("validate_v_eta", "check_constraint_refinement", "schemas/did_v2",
         "same sweep, one level deeper -- it opens the built declarations.",
         "tools/check_constraint_refinement.py", r'"did_v2"'),

    # ADDED 2026-08-12. This reader had NO ground-truth edge while its four
    # siblings did -- validate_v_eta, check_migrator_vocabulary, check_tombstones
    # and check_duplicate_field_declarations all declare one. It has read the
    # artifact since the #69 adjudication (`GROUND_TRUTH` at
    # check_constraint_refinement.py:174, used for the v1-provenance column that
    # decides whether a redeclaration is did_v1's own shadow or V_eta's).
    #
    # HARMLESS TODAY, AND ONLY BY LUCK: `ndi_ground_truth` already sorts early
    # enough that the artifact happens to be fresh when this step runs. That is
    # a property of the current topological order, not of anything declared --
    # so a future reordering could feed this gate a stale ground truth and its
    # provenance column would silently describe an older NDI. An undeclared
    # dependency that works by accident is the shape this whole file exists to
    # remove; `--explain` now has to substantiate it like every other edge.
    Edge("ndi_ground_truth", "check_constraint_refinement",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "the v1-PROVENANCE column is read from the ground truth: a "
         "redeclaration is did_v1's own shadow only if NDI declares the name "
         "in two of the declaring blocks, and V_eta's otherwise. Read a stale "
         "artifact and a row NDI forces reads as one this side minted -- the "
         "same misreading that let a hand-maintained fidelity list invite the "
         "deletion of a field every passed-through document carries.",
         "tools/check_constraint_refinement.py",
         r"did_v2_ndi_ground_truth\.json"),

    Edge("validate_v_eta", "check_term_registry",
         "schemas/generated/term_registry_meta.json",
         "R6 compares the built copy against the authored source; check it "
         "before the validator and a source edit reads as a stale copy.",
         "tools/check_term_registry.py", r"term_registry_meta\.json"),

    Edge("validate_v_eta", "check_file_patterns", "schemas/generated",
         "P1 reads every JSON file under schemas/, the generated ones included, "
         "for stored rig file patterns; read before the validator rewrites them "
         "and a pattern a class example gains is not looked at.",
         "tools/check_file_patterns.py", r'SCHEMAS\.rglob\("\*\.json"\)'),

    Edge("validate_v_eta", "check_description_history", "schemas/did_v2",
         "it reads every description in the class files, which the validator "
         "rewrites (the `ndi_mustBeNonEmpty` stamp); read before it and the gate "
         "grades the previous tree.",
         "tools/check_description_history.py", r"schema_paths\.class_files\("),

    Edge("validate_v_eta", "check_carry_register", "schemas/generated/index.json",
         "C4 walks every class through index.json to find a field a not_modelled "
         "row forbids; read before the validator rewrites it and a new class is "
         "not looked at.",
         "tools/check_carry_register.py", r"index\.json"),

    Edge("coverage", "check_carry_register", "schemas/generated/did_v2_coverage_ledger.json",
         "C2 checks each row's v1_class against the ledger's v1 source classes; "
         "read before coverage.py writes it and a new v1 class reads as unknown.",
         "tools/check_carry_register.py", r"did_v2_coverage_ledger\.json"),

    Edge("ndi_ground_truth", "check_carry_register",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "C2 also accepts an NDIcalc-vis template class the ground truth read "
         "(`ndicalc_vis_classes`); read before ndi_ground_truth.py writes it and "
         "a carry row for such a class reads as unknown.",
         "tools/check_carry_register.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("validate_v_eta", "check_binding_governance", "schemas/did_v2",
         "the binding registry it audits is checked and partly derived by the validator.",
         "tools/check_binding_governance.py", r"SP\.classes_dir"),

    # ---- #32: the derived strength column --------------------------------
    Edge("validate_v_eta", "regen_binding_strengths", "schemas/did_v2",
         "the validator writes the relation fields' bound value sets (D3) from "
         "the registry, and regen reads every field binding. Regenerate before "
         "it and the column describes the PREVIOUS schema set.",
         "tools/regen_binding_strengths.py", r'"did_v2"'),

    Edge("regen_binding_strengths", "check_binding_governance",
         "schemas/registry/binding_registry_meta.json",
         "B5 compares each registry row's strength against the field's. Audit "
         "the registry before the column is derived and B5 grades a column "
         "that may be stale.",
         "tools/check_binding_governance.py", r"binding_registry_meta\.json"),

    Edge("regen_binding_strengths", "pytest",
         "schemas/registry/binding_registry_meta.json",
         "test_veta.py::test_field_and_registry_strengths_agree opens the "
         "registry by path and compares it to the field declarations; run "
         "before the derivation and it tests the previous column.",
         "tests/test_veta.py", r"binding_registry_meta\.json"),

    Edge("validate_v_eta", "check_empty_ontology_nodes", "schemas/did_v2",
         "the schema half of the sweep walks the built ontology_term fields.",
         "tools/check_empty_ontology_nodes.py", r'"did_v2"'),

    Edge("validate_v_eta", "pytest", "schemas/did_v2",
         "most of tests/test_veta.py asserts against the BUILT tree; running "
         "pytest before the validator tests the previous schema set and passes.",
         "tests/test_veta.py", r'"did_v2"'),

    # ---- the served copies -----------------------------------------------
    # All three producers write something the viewer serves a COPY of, so the
    # freshness comparison has to happen after they have run: grade the copies
    # first and they are compared against the artifacts as they were BEFORE
    # this chain regenerated them, which is a pass that means nothing.
    Edge("validate_v_eta", "check_web_assets_fresh", "schemas/did_v2",
         "the whole V_eta set is copied into web/public/schemas/did_v2; the "
         "checker names V_eta as the set the viewer defaults to and fails when "
         "the contract stops serving it.",
         "tools/check_web_assets_fresh.py", r'GATED_SET = "did_v2"'),

    Edge("coverage", "check_web_assets_fresh",
         "schemas/generated/did_v2_coverage_ledger.json",
         "web/public/coverage.json IS this ledger -- the copy that drifted, and "
         "the reason this gate exists. The checker requires the sync contract "
         "to serve it whenever it is present.",
         "tools/check_web_assets_fresh.py", r"did_v2_coverage_ledger\.json"),

    Edge("coverage", "gen_class_walkthrough",
         "schemas/generated/did_v2_coverage_ledger.json",
         "the walkthrough is BUILT FROM the ledger -- one page per ledger row, "
         "carrying that row's disposition, targets, build_state and its derived "
         "`stage`. Generated before the ledger, it renders the previous "
         "ledger's classes; that is not hypothetical, it is how the asset came "
         "to be missing `stage` on all 102 rows.",
         "tools/gen_class_walkthrough.py", r"did_v2_coverage_ledger\.json"),

    Edge("ndi_ground_truth", "gen_class_walkthrough",
         "schemas/generated/did_v2_ndi_ground_truth.json",
         "the page's `what NDI actually declares` panel is read from the ground "
         "truth, not from a V_eta schema. That direction is the whole repair "
         "track: a walkthrough built from our own schema would show the reader "
         "the shape we assumed rather than the shape NDI writes.",
         "tools/gen_class_walkthrough.py", r"did_v2_ndi_ground_truth\.json"),

    Edge("validate_v_eta", "tenet_map", "schemas/generated/index.json",
         "every class a tenet row names is checked against the BUILT index "
         "before the row is allowed to render, which is what stops the table "
         "showing leadership a rename of a class that no longer exists -- it "
         "already rejected one (`dataseries_channel_map`, deleted 2026-08-09).",
         "tools/tenet_map.py", r"index\.json"),

    # THE CHAIN COULD NOT GO GREEN IN ONE PASS FROM A STALE ASSET, and the
    # missing edge is this one. `pytest` is declared early (it only needs the
    # built tree) and `gen_class_walkthrough` late, but
    # `test_class_walkthrough.py::test_committed_asset_matches_the_generator`
    # asserts the COMMITTED asset equals what the generator would write -- so
    # pass 1 failed that test against the stale copy, step 22 then regenerated
    # it, and pass 2 was green. Measured 2026-08-13 while regenerating three
    # artifacts a DID-matlab commit had moved.
    #
    # A CHAIN THAT NEEDS RUNNING TWICE IS NOT A LOUD FAILURE, WHICH IS WHY IT
    # SURVIVED: the second run is green and looks like the first one worked.
    # The same shape on a runner is a red CI job whose fix is "run it again",
    # and the cost is a reader learning that a red gate here means nothing.
    Edge("gen_class_walkthrough", "pytest",
         "web/public/class_walkthrough.json",
         "test_committed_asset_matches_the_generator compares the COMMITTED "
         "asset against a fresh render, so running pytest before the generator "
         "tests the previous render and fails on a tree the chain is about to "
         "fix itself.",
         "tests/test_class_walkthrough.py",
         r"def test_committed_asset_matches_the_generator"),

    Edge("gen_class_walkthrough", "check_web_assets_fresh",
         "web/public/class_walkthrough.json",
         "the freshness gate cannot compare this asset against a source file -- "
         "it is written into web/public/ rather than copied there -- so it "
         "delegates to the generator's own --check. That delegation is only "
         "worth anything if something runs the generator first.",
         "tools/check_web_assets_fresh.py", r"class_walkthrough\.json"),

    Edge("tenet_map", "check_web_assets_fresh",
         "web/public/tenets.json",
         # THE WITNESS IS THE MECHANISM, NOT THE FILENAME, and the difference is
         # a fact about the gate rather than a convenience. `tenets.json` does
         # not appear in that tool at all: it PAIRS a directly-written asset
         # with its generator by looking the basename up in `tools/*.py` at run
         # time, so it names no such file and naming one would be the hand list
         # this repository keeps having to delete. The walkthrough edge above
         # substantiates on its filename only because that file is also cited in
         # the tool's artifact commentary -- an accident of documentation, not a
         # second mechanism.
         "the gate cannot compare this asset against a source: it is written "
         "into web/public/ rather than copied there. `find_generator` pairs it "
         "with `tenet_map.py` by basename and delegates freshness to that "
         "tool's own --check, which is worth nothing unless the generator has "
         "run first -- hence the edge.",
         "tools/check_web_assets_fresh.py", r"find_generator"),

    Edge("status_board", "check_web_assets_fresh",
         "schemas/generated/did_v2_decisions.json",
         "web/public/decisions.json IS the per-class decision record the board "
         "writes; a stale copy shows a decided class as undecided, which is the "
         "exact failure the artifact was added to remove.",
         "tools/check_web_assets_fresh.py", r"did_v2_decisions\.json"),

    # ---- the viewer sync ([web assets synced before their check]) ----------
    # The sync COPIES; every step that regenerates something it copies must
    # run first, or the copies are of the previous artifacts and the gate after
    # it compares them against sources the chain has since rewritten. The
    # sources are the sync script's own contract (its `resolve(schemasDir,
    # ...)` constants, the whole `did_v*` sets, and the `is_meta` rows of the
    # generated index); `tests/test_gates.py` derives that list with
    # check_web_assets_fresh's contract reader and fails if a step that WRITES
    # one of them has no edge here.
    Edge("validate_v_eta", "sync_web_assets", "schemas/generated/index.json",
         "the sync copies the whole schemas/did_v2 set, the generated index into "
         "it, and every registry the index lists -- three of which "
         "(term_registry_meta, class_disposition_meta, quantity_list_meta) the "
         "validator writes.",
         "web/scripts/sync-schemas.mjs", r'"generated/index\.json"'),

    Edge("regen_binding_strengths", "sync_web_assets",
         "schemas/registry/binding_registry_meta.json",
         "the binding registry is an `is_meta` row of the generated index, and "
         "the sync serves every such row at the path the index gives it.",
         "web/scripts/sync-schemas.mjs", r"e\.is_meta"),

    Edge("coverage", "sync_web_assets",
         "schemas/generated/did_v2_coverage_ledger.json",
         "web/public/coverage.json is a copy of this ledger.",
         "web/scripts/sync-schemas.mjs", r"generated/did_v2_coverage_ledger\.json"),

    Edge("status_board", "sync_web_assets",
         "schemas/generated/did_v2_decisions.json",
         "web/public/decisions.json is a copy of the board's decision record.",
         "web/scripts/sync-schemas.mjs", r"generated/did_v2_decisions\.json"),

    Edge("sync_web_assets", "check_web_assets_fresh", "web/public/schemas",
         "the gate compares the files under web/public/ against their sources; "
         "before the sync has run on a fresh clone there are none, and the gate "
         "reports NOT SYNCED rather than a verdict.",
         "tools/check_web_assets_fresh.py", r'PUBLIC = os\.path\.join\("web", "public"\)'),
]


# --------------------------------------------------------------------------
# ORDER -- derived
# --------------------------------------------------------------------------

def derive_order(steps=STEPS, edges=EDGES):
    """Deterministic topological sort: Kahn's algorithm, ties broken by
    DECLARATION ORDER so the same graph always yields the same sequence and a
    test can assert it."""
    names = [s.name for s in steps]
    rank = {n: i for i, n in enumerate(names)}
    for e in edges:
        for n in (e.producer, e.consumer):
            if n not in rank:
                raise KeyError(f"edge names an unknown step: {n}")
    preds = {n: set() for n in names}
    succs = {n: set() for n in names}
    for e in edges:
        preds[e.consumer].add(e.producer)
        succs[e.producer].add(e.consumer)
    ready = sorted([n for n in names if not preds[n]], key=rank.get)
    out = []
    while ready:
        n = ready.pop(0)
        out.append(n)
        for m in sorted(succs[n], key=rank.get):
            preds[m].discard(n)
            if not preds[m] and m not in out and m not in ready:
                ready.append(m)
        ready.sort(key=rank.get)
    if len(out) != len(names):
        raise ValueError(f"dependency cycle among: {sorted(set(names) - set(out))}")
    return out


ORDER = derive_order()

# Every step that must be SKIPPED when a given step fails (transitive closure
# of the edges). Continuing past a failed producer would gate against a stale
# artifact and report it green, which is the whole defect this driver exists
# to stop.
def _dependents():
    succ = {s.name: set() for s in STEPS}
    for e in EDGES:
        succ[e.producer].add(e.consumer)
    closure = {}
    for n in succ:
        seen, stack = set(), list(succ[n])
        while stack:
            m = stack.pop()
            if m in seen:
                continue
            seen.add(m)
            stack.extend(succ[m])
        closure[n] = seen
    return closure


DEPENDENTS = _dependents()


# --------------------------------------------------------------------------
# running
# --------------------------------------------------------------------------

def run_step(step, cwd):
    t0 = time.time()
    try:
        p = subprocess.run(step.argv, cwd=cwd, capture_output=True, text=True,
                           env=child_env(), check=False)
        out = (p.stdout or "") + (p.stderr or "")
        rc = p.returncode
    except FileNotFoundError as exc:
        return {"rc": 127, "out": f"{exc}\n", "secs": time.time() - t0,
                    "headline": None, "missing_tool": True}
    m = step.headline.search(out)
    return {"rc": rc, "out": out, "secs": time.time() - t0,
                "headline": m.group(1) if m else None, "missing_tool": False}


def _snapshot(paths, root):
    """Content digest of exactly the paths this driver could write. Narrow on
    purpose: other agents edit this tree concurrently, so a whole-tree hash
    would report their work as our mutation."""
    h = {}
    for rel in paths:
        p = os.path.join(root, rel)
        if os.path.isdir(p):
            d = hashlib.sha256()
            for base, dirs, files in os.walk(p):
                dirs.sort()
                for f in sorted(files):
                    fp = os.path.join(base, f)
                    d.update(os.path.relpath(fp, p).encode())
                    with open(fp, "rb") as fh:
                        d.update(fh.read())
            h[rel] = d.hexdigest()
        elif os.path.exists(p):
            with open(p, "rb") as fh:
                h[rel] = hashlib.sha256(fh.read()).hexdigest()
        else:
            h[rel] = "ABSENT"
    return h


def mirror_tracked_tree(root, dest):
    """Copy every TRACKED path into a scratch dir. Tracked, so the mirror is
    the versioned repo and nothing else; from the WORKING TREE, so a developer
    checking their own uncommitted edit sees its effect. On a clean checkout --
    which is what CI has -- the two are the same thing, and this is then
    literally "regenerate and diff against what is committed"."""
    files = subprocess.run(["git", "-C", root, "ls-files", "-z"],
                           capture_output=True, text=True, check=True)
    n = 0
    for rel in files.stdout.split("\0"):
        if not rel:
            continue
        src = os.path.join(root, rel)
        if not os.path.exists(src):
            continue
        dst = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        n += 1
    return n


def diff_artifact(rel, mirror, root):
    """Return (identical, detail) for one generated artifact."""
    a, b = os.path.join(root, rel), os.path.join(mirror, rel)
    if os.path.isdir(b) or os.path.isdir(a):
        p = subprocess.run(["diff", "-rq", a, b], capture_output=True, text=True, check=False)
        if p.returncode == 0:
            return True, ""
        return False, p.stdout.strip()
    p = subprocess.run(["diff", "-u", a, b], capture_output=True, text=True, check=False)
    if p.returncode == 0:
        return True, ""
    body = [ln for ln in p.stdout.splitlines()
            if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    # PRINT THE LINES, NOT JUST HOW MANY. On 2026-08-11 this said
    # "did_v2_STATUS.md DIFFERS -- 4 changed line(s)" on a runner for three
    # consecutive runs while the same command reproduced NOTHING locally, and
    # the count alone gave no way to tell an artifact that had genuinely
    # drifted from one whose generator behaves differently where the sibling
    # repos are absent. A gate that reports a magnitude and withholds the
    # evidence sends the reader back to guessing -- which is the whole failure
    # mode `AN INSTRUMENT MUST REPORT ITS DENOMINATOR` exists to stop.
    #
    # Bounded, because an artifact can legitimately differ by thousands of
    # lines and a CI log is read by scrolling: the first CAP lines, each
    # truncated, and the remainder counted rather than dropped silently.
    CAP, WIDTH = 12, 200
    detail = [f'{len(body)} changed line(s)']
    for ln in body[:CAP]:
        detail.append("      " + (ln[:WIDTH] + " ..." if len(ln) > WIDTH else ln))
    if len(body) > CAP:
        detail.append(f'      ... {len(body) - CAP} further changed line(s) not shown')
    return False, "\n".join(detail)


# --------------------------------------------------------------------------

def explain(root=REPO, out=print):
    order = derive_order()
    out(f'DENOMINATOR: {len(STEPS)} steps declared, {len(EDGES)} dependency edge(s) to substantiate')
    out("")
    out("DERIVED ORDER (topological sort of the edges below; ties by declaration order)")
    for i, n in enumerate(order, 1):
        s = BY_NAME[n]
        ups = sorted({e.producer for e in EDGES if e.consumer == n},
                     key=order.index)
        out(f'  {i:>2}. {n:<34} {s.kind:<9} after: {", ".join(ups) or "-"}')
    out("")
    out("EDGES -- each reason is CHECKED, not asserted: the witness is a literal")
    out("the CONSUMER's own source must contain to be reading that artifact.")
    bad = 0
    for e in EDGES:
        ok, detail = e.substantiated(root)
        if not ok:
            bad += 1
        out("  [{}] {} -> {}".format("OK" if ok else "UNSUBSTANTIATED",
                                 e.producer, e.consumer))
        out(f"       artifact: {e.artifact}")
        out(f"       reason  : {e.reason}")
        out(f"       witness : {detail} in {e.witness_file}" if ok
            else f"       witness : {detail}")
    out("")
    out(f'EDGES SUBSTANTIATED: {len(EDGES) - bad} of {len(EDGES)}')
    out("")
    out("SIBLING CHECKOUTS -- the reason CI cannot run the whole chain.")
    needs = [s for s in STEPS if s.requires]
    out(f'DENOMINATOR: {len(needs)} of {len(STEPS)} steps read a sibling repository')
    for n, p in sorted(SIBLINGS.items()):
        out(f'  {n:<12} {p or "NOT FOUND"}')
    verify_lock(out=out)
    for s in needs:
        src = s.source_path()
        unnamed = []
        if src and os.path.exists(os.path.join(root, src)):
            with open(os.path.join(root, src), errors="replace") as fh:
                body = fh.read()
            unnamed = [n for n in s.requires if n not in body]
        mark = "OK" if not unnamed else "UNSUBSTANTIATED"
        out(f'  [{mark}] {s.name:<34} needs {", ".join(s.requires)}{"" if not unnamed else f"  -- {unnamed} never named in {src}"}')
        if unnamed:
            bad += 1
    out("")
    out("PATH PRECONDITIONS -- a step whose SUBJECT is absent has nothing to")
    out("measure, and reporting that is not the same as passing.")
    needy = [s for s in STEPS if s.needs_paths]
    out(f'DENOMINATOR: {len(needy)} of {len(STEPS)} steps declare a path precondition')
    for s in needy:
        for p in s.needs_paths:
            here = os.path.exists(os.path.join(root, p))
            makers = [t.name for t in STEPS if p in t.untracked_writes]
            made = f"  (made in the run by {', '.join(makers)})" if makers else ""
            out(f'  [{"PRESENT" if here else "ABSENT"}] {s.name:<34} needs {p}{made}')
    out("")
    out("EXECUTABLE PRECONDITIONS -- looked up on PATH; absent under --ci is NOT")
    out("RUNNABLE HERE, never a pass.")
    exe = [s for s in STEPS if s.needs_executables]
    out(f'DENOMINATOR: {len(exe)} of {len(STEPS)} steps declare an executable precondition')
    for s in exe:
        for x in s.needs_executables:
            where = shutil.which(x)
            out(f'  [{"PRESENT" if where else "ABSENT"}] {s.name:<34} needs {x}{"  (" + where + ")" if where else ""}')
    return 1 if bad else 0


def unavailable_in_run(steps):
    """{step name: [what is missing]} for the steps of one run, in run order.

    A `needs_paths` entry that an earlier RUNNABLE step in the same run lists
    in its `untracked_writes` is not missing: that step makes it before this
    one runs (the viewer sync and the gate after it). A producer that is
    itself unavailable produces nothing, so its consumer stays unavailable --
    not runnable is never laundered into runnable."""
    produced, out = set(), {}
    for s in steps:
        missing = s.unavailable_given(produced)
        if missing:
            out[s.name] = missing
        else:
            produced.update(s.untracked_writes)
    return out


def _runs_in_mirror(step, ran):
    """Under --check, where a step runs: every generator in the scratch mirror,
    and a gate in the mirror too when it reads a `untracked_writes` artifact of
    a producer that ran there in this run -- that artifact has no committed
    copy, so the only tree holding it is the mirror. Derived from EDGES, not
    declared per step."""
    if step.kind == "generate":
        return True
    return any(e.consumer == step.name and e.producer in ran
               and e.artifact in BY_NAME[e.producer].untracked_writes
               for e in EDGES)


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Run the V_eta regenerate-and-gate chain once, in order.")
    ap.add_argument("--check", action="store_true",
                    help="regenerate into a scratch mirror and diff; never "
                         "writes to the working tree")
    ap.add_argument("--explain", action="store_true",
                    help="print the derived order and its evidence; run nothing")
    ap.add_argument("--only", action="append", default=None, metavar="STEP",
                    help="run only these steps (still in derived order)")
    ap.add_argument("--list", action="store_true", help="print step names, one per line")
    ap.add_argument("--ci", action="store_true",
                    help="implies --check, and reports (rather than fails) the "
                         "steps whose subject is not on a runner -- an "
                         "NDI-matlab / DID-matlab checkout, or the viewer's "
                         "gitignored web/public tree")
    a = ap.parse_args(argv)
    if a.ci:
        a.check = True

    if a.list:
        for n in ORDER:
            print(n)
        return 0
    if a.explain:
        return explain()

    order = [n for n in ORDER if not a.only or n in a.only]
    steps = [BY_NAME[n] for n in order]
    gens = [s for s in steps if s.kind == "generate"]

    # ---------------- RULE 5: the denominator, first and unconditional ------
    ok_edges = sum(1 for e in EDGES if e.substantiated(REPO)[0])
    print("=" * 78)
    print("V_eta CHAIN -- %s" % ("--check (scratch mirror; working tree untouched)"
                                 if a.check else "regenerate + gate"))
    print(f'DENOMINATOR: {len(steps)} steps will run ({len(gens)} generate, {len(steps) - len(gens)} gate); {len(EDGES)} dependency edges, {ok_edges} substantiated')
    print("            order: {}".format(" -> ".join(order)))
    # WHICH COMMITS ARE BEING MEASURED, before anything is measured. A run
    # against a sibling that is not at the locked commit would regenerate the
    # artifacts from a tree nobody committed to -- in regenerate mode it would
    # WRITE them -- so it stops here, with the command that fixes it.
    lock_bad = verify_lock()
    missing_here = unavailable_in_run(steps)
    unavailable = [s.name for s in steps if s.name in missing_here]
    if unavailable:
        print(f'            NOT RUNNABLE HERE ({len(unavailable)}): {", ".join(unavailable)}')
        for n, p in sorted(SIBLINGS.items()):
            print(f'              sibling {n:<12} {p or "NOT FOUND"}')
        for s in steps:
            for x in s.missing_executables:
                print(f'              executable {x:<9} NOT ON PATH (needed by {s.name})')
            for p in s.missing_paths_given(
                    {w for t in steps[:steps.index(s)]
                     if t.name not in missing_here for w in t.untracked_writes}):
                print(f'              path    {p:<12} ABSENT (needed by {s.name})')
        if not a.ci:
            print("              these will be ATTEMPTED anyway and will fail; "
                  "pass --ci to report them as not-runnable instead.")
    print("=" * 78)
    sys.stdout.flush()

    if ok_edges != len(EDGES):
        print(f'FAIL: {len(EDGES) - ok_edges} dependency edge(s) could not be substantiated. Run --explain.')
        return 1
    if lock_bad:
        print(f'FAIL: the sibling lock reports {lock_bad} problem(s); nothing was run. '
              "Fix the checkout as printed above, or move the lock deliberately "
              "(python3 tools/sibling_lock.py --update, regenerate, commit both).")
        return 1

    mirror = None
    watched = sorted({w for s in STEPS for w in s.writes + s.untracked_writes})
    before = _snapshot(watched, REPO)
    will_generate = [s for s in steps
                     if s.kind == "generate" and not (a.ci and s.name in missing_here)]
    if a.check and will_generate:
        mirror = tempfile.mkdtemp(prefix="veta-gates-check-")
        n = mirror_tracked_tree(REPO, mirror)
        print(f'scratch mirror: {mirror}  ({n} tracked file(s) copied)')
        print()

    results, failed, skipped, composed_failed, no_sibling = {}, [], [], [], []
    t_all = time.time()
    for i, s in enumerate(steps, 1):
        if a.ci and s.name in missing_here:
            # NOT a failure and NOT a skip: the checkout simply is not here.
            # It must still be COUNTED and NAMED, or a shorter chain would read
            # as a complete one -- which is the whole defect this file is about.
            no_sibling.append(s.name)
            print(f'[{i:>2}/{len(steps):>2}] {s.name:<34} NOT-RUNNABLE ({", ".join(missing_here[s.name])} absent here; step not attempted)')
            continue
        blockers = [f for f in failed + skipped
                    if BY_NAME[f].blocks_dependents
                    and s.name in DEPENDENTS.get(f, ())]
        if blockers:
            skipped.append(s.name)
            print(f'[{i:>2}/{len(steps):>2}] {s.name:<34} SKIPPED   (producer failed: {", ".join(blockers)})')
            continue

        # In --check the GENERATORS run inside the mirror; the read-only gates
        # run against the working tree, which is what a developer wants graded.
        # A gate reading an artifact that exists only where its producer ran
        # (an `untracked_writes` path) follows it into the mirror.
        cwd = mirror if (a.check and mirror and _runs_in_mirror(s, results)) else REPO
        argv_used = s.argv
        r = run_step(s, cwd)
        results[s.name] = r

        why = ""
        if r["missing_tool"]:
            status = "MISSING"
            why = f"   executable not found: {s.argv[0]}"
        elif r["rc"] != 0:
            status = "FAIL"
            why = f'   exit={r["rc"]}'
        elif r["headline"] is None:
            status = "NO-HEADLINE"
            why = (f"   exit=0 but the step never printed {s.headline_label!r} -- a step that "
                   "reports nothing is indistinguishable from one that was "
                   "skipped")
        else:
            status = "OK"
        print("[%2d/%2d] %-34s %-11s %6.2fs   %s"
              % (i, len(steps), s.name, status, r["secs"],
                 ("{}: {}".format(r["headline"], s.headline_label))
                 if r["headline"] else "(no headline)"))
        if why:
            print(why)
        if status != "OK":
            failed.append(s.name)
            # A FAILING STEP PRINTS ITS WHOLE OUTPUT. This was `[-12:]`, and the
            # last twelve lines are the WRONG twelve: a gate that reports its
            # findings in severity order puts the actionable section FIRST and
            # the informational one last, so the tail shows the part nobody
            # needs. `check_prose_counts` is the live case -- it prints DISAGREE
            # (the failures) and then SUPERSEDED (explicitly "not a failure"),
            # so a twelve-line tail on a run with ten superseded rows shows two
            # lines of the thing that failed.
            #
            # THAT COST HOURS ON 2026-08-15, and the shape of the cost is worth
            # recording because it is this repo's own recurring error wearing a
            # new hat. The local run printed the full report and passed; CI
            # printed twelve lines and failed; the two were compared AS IF they
            # were the same report, and the difference was read as an
            # unreproducible environment discrepancy. Five configurations were
            # tried -- pristine clone, both interpreters, --ci -- to explain a
            # gap that was an artifact of THIS LINE.
            #
            # An instrument that hides its own evidence is worse than one that
            # is merely absent, for the same reason a wrong line number is worse
            # than none: it looks like the whole answer. If a failing step is
            # ever verbose enough that this floods the log, cap the STEP, not
            # the diagnosis.
            for ln in [ln for ln in r["out"].splitlines() if ln.strip()]:
                print("        | " + ln)
        sys.stdout.flush()
        del argv_used

    # ---------------- --check: the diff -------------------------------------
    diffs = []
    if a.check and not mirror:
        print()
        print("ARTIFACT DIFF: 0 artifact(s) compared -- no generator ran in this "
              "selection, so nothing was regenerated and nothing is claimed.")
    if a.check and mirror:
        print()
        print("ARTIFACT DIFF -- regenerated (scratch) vs committed (working tree)")
        arts = [w for s in steps if s.kind == "generate" and s.name in results
                for w in s.writes]
        not_compared = [w for s in steps if s.kind == "generate"
                        and s.name not in results for w in s.writes]
        print(f'DENOMINATOR: {len(arts)} generated artifact(s) compared')
        for rel in arts:
            same, detail = diff_artifact(rel, mirror, REPO)
            print("  %-42s %s%s" % (rel, "IDENTICAL" if same else "DIFFERS",
                                    ("  -- " + detail.replace("\n", "; ")[:160])
                                    if detail else ""))
            if not same:
                diffs.append(rel)
        # NOT CHECKED is not the same as CHECKED AND CLEAN. Say so, with names.
        print(f'  NOT COMPARED (their generator did not run here): {len(not_compared)}{(" -- " + ", ".join(not_compared)) if not_compared else ""}')
        # Compose the tools that ship their own --check rather than trusting
        # only our diff. Two instruments, one question.
        print()
        print("COMPOSED --check (each tool's own, against the working tree)")
        composed = [s for s in steps if s.check_argv and s.name in results]
        print(f'DENOMINATOR: {len([s for s in steps if s.check_argv])} step(s) ship a --check of their own; {len(composed)} run here')
        for s in composed:
            p = subprocess.run(s.check_argv, cwd=REPO, capture_output=True,
                               text=True, env=child_env(), check=False)
            print(f'  {s.name + " --check":<42} exit={p.returncode}')
            if p.returncode != 0:
                for ln in (p.stdout + p.stderr).strip().splitlines()[-6:]:
                    print("        | " + ln)
                composed_failed.append(s.name)

    # ---------------- did we keep our hands off the tree? -------------------
    after = _snapshot(watched, REPO)
    touched = sorted(k for k in before if before[k] != after.get(k))
    if a.check:
        print()
        print(f'WORKING-TREE GUARD: {len(watched)} watched path(s); {len(touched)} changed during the run')
        for k in touched:
            print(f"  CHANGED: {k}")
        if touched:
            print("  In --check every generator runs with cwd inside the scratch "
                  "mirror, so this driver wrote none of these. Either that is a "
                  "bug here or another process is regenerating concurrently -- "
                  "in both cases the diff above cannot be trusted, so this run "
                  "fails rather than reporting a verdict it did not earn.")

    # ---------------- summary ------------------------------------------------
    ran = len(results)
    print()
    print("=" * 78)
    print(f'SUMMARY: {len(steps)} step(s) declared, {ran} ran, {ran - len(failed)} passed, {len(failed)} failed, {len(skipped)} skipped, {len(no_sibling)} not runnable here')
    if no_sibling:
        print("  NOT RUNNABLE HERE: {}  (needs an NDI-matlab / DID-matlab "
              "checkout, an executable, or a path this checkout does not have; "
              "NOT evidence they would pass)".format(", ".join(no_sibling)))
    if failed:
        print("  FAILED : {}".format(", ".join(failed)))
    if skipped:
        print("  SKIPPED: {}  (a producer they depend on failed)".format(", ".join(skipped)))
    if composed_failed:
        print("  COMPOSED --check FAILED: {}".format(", ".join(composed_failed)))
    if a.check:
        print(f'  ARTIFACTS DIFFERING FROM THE COMMITTED COPY: {len(diffs)}{(" -- " + ", ".join(diffs)) if diffs else ""}')
    print(f'  WALL CLOCK: {time.time() - t_all:.2f}s total')
    for n in order:
        if n in results:
            print(f'      {n:<34} {results[n]["secs"]:6.2f}s')
    print("=" * 78)

    if mirror:
        shutil.rmtree(mirror, ignore_errors=True)

    if failed or skipped or composed_failed or (a.check and (diffs or touched)):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
