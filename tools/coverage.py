#!/usr/bin/env python3
"""V_eta migration coverage ledger + guardrail.

Answers two questions fast (no MATLAB, no 2-hour corpus):

  1. LEDGER  -- for every did_v1 source class, what is its V_eta fate (disposition +
     migrator)? Written to docs/generated/did_v2_coverage_ledger.md so "migrate every v1
     class" becomes a visible checklist.

  2. GUARDRAIL -- every class_name a V_eta migrator EMITS must exist in the built
     V_eta schema. Catches "reviving a dead class" / "inventing a non-existent class"
     (the stimulus_manipulation / bath class of error) in <1s. Exits non-zero on a
     violation so CI fails.

Reads the sibling repos (NDI-matlab for the v1 class templates + second-pass
functions; DID-matlab for the migrators_j package). Discover order: env vars
NDI_MATLAB / DID_MATLAB, then /home/user/<repo>, then ../<repo>. Degrades
gracefully (skips a section) when a sibling is absent.

Usage:  python3 tools/coverage.py [--check]
  (no args) regenerate the ledger + print the guardrail report.
  --check   guardrail only; exit non-zero on any violation (for CI).
"""
import glob
import json
import os
import re
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# ONE PARSER FOR DECISION LINES (`TEAM-SIGN-OFF` and `Decided by <team member>`),
# and ONE definition of "this class is decided": tools/decision_citations.py,
# shared with status_board.py. Each class cites the line that decided it; the
# decision-family join that stood here until 2026-10-21 is gone. A second copy
# of the parsing here would be a second place for the laundering holes it
# closes (HTML comments, quotations in code fences, template placeholders) to
# reopen.
import decision_citations as dc  # noqa: E402
import doc_paths  # noqa: E402
import schema_paths  # noqa: E402

# THE SIBLING LOCK (tools/sibling_lock.json): NDI `origin/main` is read at the
# LOCKED sha, so the v1 universe moves only when the lock does.
import sibling_lock  # noqa: E402

SCHEMA_ROOT = os.path.dirname(HERE)
INDEX = os.path.join(SCHEMA_ROOT, "schemas", "generated", "index.json")
LEDGER = os.path.join(SCHEMA_ROOT, "docs", "generated", "did_v2_coverage_ledger.md")
TARGETS = os.path.join(SCHEMA_ROOT, "schemas", "generated", "did_v2_migration_targets.json")
# The authored half of the target map ([schema folders by family] split it).
TARGETS_AUTHORED = os.path.join(SCHEMA_ROOT, "schemas", "registry",
                                "did_v2_migration_decisions.json")


# DENOMINATORS for the two reads this tool's whole left-hand side is built from.
# Printed by main() before any figure that depends on them; see the comments at
# each read for why a silent failure there is not a filter.
TARGETS_SCAN = {"rows": 0, "read": False, "why": None}
# Stage 5's input, and the reason it is a module global like the two above:
# `_summary()` is called from three places and none of them is the one that
# knows where the corpus reports are. Defaults to NOT MEASURED, which is the
# state every run is in until a corpus artifact is put in reach.
CORPUS_SCAN = {"measured": False, "denominator": None,
               "why": "no corpus report root was supplied to this run"}
TEMPLATE_SCAN = {"candidates": 0, "unreadable": 0, "unparseable": 0,
                 "not_a_document_class": 0, "classes": 0,
                 "refs_tried": [], "source": None}
# NDIcalc-vis-matlab's calculator templates (part C of v1_classes): read at the
# locked commit, counted apart, so a calculator class with no DID migrator still
# gets a row (did-schema #522: speed_tuning_bootstrap and
# speedtuning_bootstrap_calc had none). NOT MEASURED when there is no checkout.
NDICALC_SCAN = {"measured": False, "source": None, "candidates": 0,
                "classes": 0, "added": [], "why": None}

# THE NDI GROUND TRUTH (did-schema #522, "Ledger: list v1 classes with no
# registry row"). Every class `tools/ndi_ground_truth.py` records -- NDI's
# templates (`classes`) and NDIcalc-vis-matlab's (`ndicalc_vis_classes`) -- gets
# a ledger row, and the rows whose class has no row in the migration-decision
# registry are counted against that denominator, not left out. Before did-schema
# #521, `speed_tuning_bootstrap` and `speedtuning_bootstrap_calc` were missing
# from the ledger this way.
GROUND_TRUTH = os.path.join(SCHEMA_ROOT, "schemas", "generated",
                            "did_v2_ndi_ground_truth.json")
GROUND_TRUTH_SCAN = {"measured": False, "why": None, "classes": 0,
                     "added": []}
# The ground-truth classes with no registry row when this gate was added
# (2026-12-16, did-schema main f131ff28, 12 of 122). A list that may only
# shrink: a ground-truth class with no registry row that is NOT here fails
# `coverage.py`; one listed here that has since gained a row is printed as
# stale, to be removed. Each one's row reads "no registry row". Empty since
# did-schema #522's registry rows for the 12 (seven transcribed from their
# carry rows; the five section-only classes under [section-only classes fold
# in], per [section-only governs the five registry classes]).
KNOWN_NO_REGISTRY_ROW = frozenset()


def _class_key(name):
    """Spelling-insensitive class key: case and underscores ignored (the
    same match `v1_classes` part C uses for NDIcalc templates)."""
    return str(name).replace("_", "").lower()


def ground_truth_classes(path=None):
    """{class_name: 'ndi' | 'ndicalc'} from the committed NDI ground truth,
    or None with GROUND_TRUTH_SCAN["why"] saying why it could not be read."""
    path = path or GROUND_TRUTH
    try:
        with open(path) as fh:
            gt = json.load(fh)
    except (OSError, json.JSONDecodeError) as exc:
        GROUND_TRUTH_SCAN.update(measured=False, why=f"{type(exc).__name__}: {exc}")
        return None
    out = {}
    for c in gt.get("classes") or {}:
        out[c] = "ndi"
    for c in gt.get("ndicalc_vis_classes") or {}:
        out.setdefault(c, "ndicalc")
    GROUND_TRUTH_SCAN.update(measured=True, why=None, classes=len(out))
    return out


def registry_row_census(rows, gt_classes, known=KNOWN_NO_REGISTRY_ROW):
    """Rule 5: of the ground-truth classes (the denominator), which have no
    ledger row, and which have a ledger row but no registry row.

    A ground-truth class is matched to its ledger row ignoring case and
    underscores (`contrastsensitivity_calc` is the row
    `contrast_sensitivity_calc`). `new` is the part of `without_registry_row`
    not in `known`; `stale` is the part of `known` that now has a row."""
    if gt_classes is None:
        return {"measured": False, "why": GROUND_TRUTH_SCAN.get("why"),
                "ground_truth_classes": None}
    by_key = {_class_key(r["v1_class"]): r for r in rows}
    no_ledger, no_registry = [], []
    for c in sorted(gt_classes):
        r = by_key.get(_class_key(c))
        if r is None:
            no_ledger.append(c)
        elif not r.get("registry_row"):
            no_registry.append(r["v1_class"])
    no_registry = sorted(set(no_registry))
    return {
        "measured": True,
        "why": None,
        "ground_truth_classes": len(gt_classes),
        "with_registry_row": len(gt_classes) - len(no_ledger) - len(no_registry),
        "without_ledger_row": no_ledger,
        "without_registry_row": no_registry,
        "new": sorted(c for c in no_registry if c not in known),
        "stale": sorted(c for c in known if c not in no_registry),
    }


def targets_map():
    """Curated did_v1 -> V_eta emitted-target map (schemas/registry/did_v2_migration_decisions.json,
    with the generated `targets` of schemas/generated/did_v2_migration_targets.json merged in):
    for each source class, the V_eta document class(es) its migrator actually emits
    (superclasses excluded), plus carried/second_pass/how/flags. Keyed by snake-cased
    source class name. Empty if the file is absent.

    A SHRINKING DENOMINATOR, NOT A FILTER, WHICH IS WHY IT REPORTS. `{}` here is
    not "no class has a target" -- it silently strips the `targets` column off
    EVERY row, and the ledger's no-target census then counts each stripped row
    as a class naming no target. The empty-file case is a designed degrade; the
    unreadable-file case is a failure wearing the same clothes. Both are now
    stated in the output with the row count beside them.
    """
    try:
        rows = schema_paths.load_migration_targets_from(
            TARGETS_AUTHORED, TARGETS).get("classes", {})
    except OSError as exc:
        TARGETS_SCAN["why"] = f"{type(exc).__name__}: {exc}"
        return {}
    except json.JSONDecodeError as exc:
        TARGETS_SCAN["why"] = f"JSONDecodeError: {exc}"
        return {}
    TARGETS_SCAN["read"] = True
    TARGETS_SCAN["rows"] = len(rows)
    return rows


def find_repo(name, env):
    for cand in (os.environ.get(env), os.path.join("/home/user", name),
                 os.path.join(os.path.dirname(SCHEMA_ROOT), name)):
        if cand and os.path.isdir(cand):
            return cand
    return None


NDI = find_repo("NDI-matlab", "NDI_MATLAB")
DIDM = find_repo("DID-matlab", "DID_MATLAB")
NDICALC = find_repo("NDIcalc-vis-matlab", "NDICALC_VIS_MATLAB")


def snake(name):
    """Mirror universalRenames' camelCase -> snake_case (block/class field names)."""
    s = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s)
    return s.lower()


def veta_index():
    idx = json.loads(Path(INDEX).read_text())
    return {e["class_name"]: e.get("disposition", "?") for e in idx["schemas"]}


# NDI ships test/demo scaffolding as production templates; these are NOT real v1
# corpus data, so they never count as an unmapped coverage gap (they stay in the
# ledger, tagged nonprod, for completeness).
#
# EVERY ENTRY IS AN ASSERTION THAT NOTHING IN PRODUCTION WRITES THE CLASS, and
# tagging one here has teeth: it suppresses the coverage gap, which is why
# `oneepoch` reached 2026-08-10 with no V_eta schema, no migrator and no row on
# anyone's worklist. The check is a writer sweep on the BARE CLASS NAME,
# splitting src/ from tests/ -- not a guess from the name.
#
# REMOVED 2026-08-10, because it was FALSE: `oneepoch`. It is a documented
# production entry point, and both its writer and its reader are in src/:
#
#   DENOMINATOR: 1,002 .m files on NDI origin/main; every file mentioning "oneepoch"
#     SRC   src/ndi/+ndi/+element/oneepoch.m        the production function
#     SRC   src/ndi/+ndi/+element/oneepoch_bkup.m
#     SRC   src/ndi/+ndi/+element/timeseries.m      addepoch's 7-arg override
#     SRC   src/ndi/+ndi/element.m:387              THE WRITER, inside addepoch()
#     SRC   ndi_common/database_documents/oneepoch.json
#     SRC   ndi_common/schema_documents/oneepoch_schema.json
#     TEST  tests/+ndi/+symmetry/+time/scenario.m
#     TEST  tests/+ndi/+unittest/+element/OneEpochTest.m
#
# `ndi.element.oneepoch` concatenates an element's N epochs into one, and the
# document records that concatenation (`oneepoch.epoch_ids` = the source ids).
# Its epoch id is SYNTHETIC -- `whole_session_<reference>` (oneepoch.m:42) -- and
# did2.validate.sourceCensus has been tracking exactly that string as a grouping
# hazard since it was written, CITING oneepoch.m:42 by line. So the instrument
# already knew this class was real while this list said it was scaffolding: the
# same prose-versus-artifact split that the CLAUDE.md rules exist to break.
#
# REMOVED 2026-08-12, for the same evidence shape as `oneepoch`: `demoNDIMock`.
# THE TEAM RULED, verbatim: *"an example calculator counts as production"*
# (recorded in `did_v2_OPEN_WORK.md` row 111). Its two construction sites are
# both in `src/`, in an example calculator, and neither is a test:
#
#   src/ndi/+ndi/+calc/+example/simple.m:107
#       mock_doc1 = ndi.document('demoNDIMock', 'demoNDI', ...) + ...
#   src/ndi/+ndi/+calc/+example/simple.m:126
#       mock_doc2 = ndi.document('demoNDIMock', 'demoNDI', ...) + ...
#
#   DENOMINATOR: 1,002 .m files on NDI origin/main; `demoNDIMock` appears in
#     exactly ONE of them, the file above -- 0 under tests/.
#
# The paragraph below already said this class was constructed there. What was
# missing was the RULING about what that construction means, and the entry
# survived because "demo scaffolding by construction" reads as an argument
# while being a restatement of the name.
#
# CONSEQUENCE, AND IT IS THE POINT OF THE CHANGE: `demoNDIMock` now shows as a
# coverage GAP. It has no V_eta schema (build_v_eta.py os.removes it), no
# migrator, and no suppression. DO NOT close that gap here and do not suppress
# it another way -- the missing migrator is a separate build, routed elsewhere.
#
# THE TWO THAT REMAIN, and why each stays:
#   `demoNDI`     THE RULING DOES NOT REACH IT. It is a TEST HELPER, and the
#                 ruling covers example calculators. Its construction sites are
#                 10 files: 9 under tests/, and ONE under src/ --
#                 src/ndi/+ndi/+test/+database/test_ndi_document.m:33, which
#                 lives in src/ but sits inside a `+test` PACKAGE. **That last
#                 reading is a JUDGEMENT, made here and not stated by the
#                 team**: a strict src/-vs-tests/ split would call that file
#                 production and remove `demoNDI` too. `simple.m` READS
#                 `demoNDI.value` and constructs `demoNDIMock`, never a
#                 `demoNDI` document -- so the example calculator the ruling is
#                 about does not write this class.
#   `mock`        NO DIRECT CONSTRUCTION SITE AT ALL. `git grep -E
#                 "(ndi\.document|newdocument)\(\s*'mock'"` over origin/main
#                 returns 0 lines; every `mock` hit is the `ndi.mock.*` package
#                 or a comment, which is a different thing wearing the name.
#
# Note the three were NOT unreferenced -- do not re-derive "nonprod" as
# "nothing mentions it"; that grep was run once against the snake_case spelling
# and returned zero for a repository that has never contained that string.
_NONPROD_CLASSES = {"mock", "demoNDI"}

# did_v1 classes dissolved into their modern form BEFORE the V_zeta base V_eta was
# copied from (hence absent from V_zeta). Reviewed and dissolved long ago -- not
# gaps. Value = where they went.
#
# EVERY ENTRY HERE IS AN ASSERTION ABOUT NDI, so it must be checked against NDI
# `origin/main` before being added, and re-checked when NDI moves.
#
# REMOVED 2026-12-11, because the record contradicted itself: `animalsubject:
# subject`. The ledger said "dissolved -> subject" while DID-matlab carries every
# v1 `animalsubject` whole as v1 (+did2/+convert/noMigratorCarryRows.m:
# 'animalsubject', '[carry-158]'), and carry-158 in
# schemas/registry/did_v2_carry_register.json says `home: none decided`, kind
# awaiting_home ([classes without a migrator carry as v1]). Nothing dissolved it
# into `subject`; it has no home yet (did-schema#535).
#
# REMOVED, because it was FALSE: `subjectmeasurement: measurement`. NDI never
# performed that dissolution. `subjectmeasurement` is still a shipped template
# with FOUR in-tree emitters (build_intan_flat_exp.m and three session builders),
# and `measurement` is a NEWER PARALLEL class added 2026-01-05, not a
# replacement. The false entry made the ledger report those documents as
# deliberately retired when in fact they have no V_eta home and no migrator --
# the exact silent loss this ledger exists to surface.
_PRE_ZETA_DISSOLVED = {}


def vzeta_classes():
    """Class names present in the V_zeta base (the set V_eta was copied from).
    A v1 class absent here AND without a V_eta home/migrator was never reviewed by
    the migration -> a genuine gap (vs. one V_zeta reviewed and chose to dissolve)."""
    # The V_zeta tree was deleted 2026-10-21 (OPEN_WORK #128); its class names
    # were captured into tools/veta_record.py first, so this set is unchanged.
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_veta_record", os.path.join(HERE, "veta_record.py"))
    rec = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rec)
    return set(rec.VZETA_CLASSES)


# Migrator files that are NOT per-class consumers (shared helpers / default
# passthrough / second-pass reshapers) -- excluded when a migrator filename is
# read as a v1 source-class name.
_MIG_HELPERS = {
    "identity", "calcCommon", "universalRenames", "Contents",
    "resolveDatasetEntities", "resolveDeferredBaths",
    "jSampledBody", "jGetCharAny",
}
# `syncrule_mapping` WAS IN THIS SET AND IS NOT A HELPER. Removed 2026-08-10.
#
# It is a per-class migrator -- `+migrators_j/syncrule_mapping.m`, the #58 repair
# that keeps the fields a LIVE NDI query reads (syncgraph.m:404-408) -- and it
# had been excluded from `migrator_files()`, so the ledger reported
# `migrator: false` for a class that has had one for as long as #58 has been
# closed. The coverage count was 83 when it should have been 84.
#
# HOW IT GOT HERE: it sits directly after `jSampledBody` and `jGetCharAny` in a
# set of `j`-prefixed shared helpers. It reads as an append into the nearest
# collection rather than a considered exclusion, and nothing distinguished the
# two -- a helper and a real migrator are both just filenames here.
#
# WHY IT SURFACED ONLY NOW, which is the useful part: the ledger's own guard,
# test_no_passthrough_row_claims_a_migrator_emits_it, fires when a row is marked
# `emitted` while nothing backs it. This row only became `emitted` when
# did_v2_migration_targets.json was refreshed and gave it non-empty targets.
# Before that it sat in a state the guard does not inspect, so a wrong exclusion
# and a missing target cancelled each other out and the row looked consistent.
# Two errors agreeing is not the same as being right.
#
# Same direction as every other instrument defect found today: it UNDERSTATED
# what is built. Nothing was ever wrongly claimed as migrated.


def _ndi_main_templates():
    """NDI production v1 templates read from `origin/main` AT THE LOCKED SHA
    (`tools/sibling_lock.json`; `origin/main` then `main` only when there is no
    lock) via git, NOT the checked-out working tree -- a V_eta feature branch
    of NDI can lag main and silently drop classes main has since added
    (ensemble, kilosort_clusters, ...). Returns ({class_name: 'path @ref'}, ref) or (None, None)
    if git/main is unavailable, so the caller falls back to the working tree."""
    if not NDI:
        return None, None
    import subprocess
    ddir = "src/ndi/ndi_common/database_documents"
    for ref, rev in sibling_lock.main_refs("NDI-matlab"):
        try:
            files = subprocess.run(
                ["git", "-C", NDI, "ls-tree", "-r", "--name-only", rev, "--", ddir],
                capture_output=True, text=True, check=True).stdout.splitlines()
        except (OSError, subprocess.CalledProcessError) as exc:
            # RECORDED, not merely skipped. The fallback chain is
            # origin/main -> main -> the working tree, and the docstring above
            # says why that is not neutral: a V_eta feature branch of NDI lags
            # main and ships FEWER classes. Which one was actually read is a
            # fact about every number in the ledger.
            TEMPLATE_SCAN["refs_tried"].append(f"{ref} @ {rev}: {type(exc).__name__}")
            continue
        out = {}
        wanted = [f for f in files if f.endswith(".json")]
        TEMPLATE_SCAN["candidates"] = len(wanted)
        for f in wanted:
            # COUNTED. Each of these skips removes one class from the did_v1
            # SOURCE UNIVERSE -- the `102 v1 classes` headline gates.py matches
            # on, and the denominator of the ledger's no-target census. A
            # template that would not show or would not parse used to make that
            # universe smaller and leave every percentage reading better.
            try:
                blob = subprocess.run(["git", "-C", NDI, "show", f"{rev}:{f}"],
                                      capture_output=True, text=True, check=True).stdout
            except (OSError, subprocess.CalledProcessError):
                TEMPLATE_SCAN["unreadable"] += 1
                continue
            try:
                d = json.loads(blob)
            except json.JSONDecodeError:
                TEMPLATE_SCAN["unparseable"] += 1
                continue
            cn = d.get("document_class", {}).get("class_name")
            if cn:
                out[cn] = f"{f} @{ref}"
            else:
                TEMPLATE_SCAN["not_a_document_class"] += 1
        if out:
            TEMPLATE_SCAN["source"] = ref if rev == ref else f"{ref}@{rev}"
            TEMPLATE_SCAN["classes"] = len(out)
            return out, ref
        TEMPLATE_SCAN["refs_tried"].append(f"{ref} @ {rev}: 0 classes")
    return None, None


def _ndi_worktree_templates():
    """Fallback: NDI templates from the checked-out working tree.

    Counted exactly like the ref path: this is the branch that runs when the ref
    could not be read, so it is the branch most likely to be quietly short.
    """
    out = {}
    paths = sorted(glob.glob(os.path.join(
        NDI, "src/ndi/ndi_common/database_documents/**/*.json"), recursive=True))
    TEMPLATE_SCAN["candidates"] = len(paths)
    for p in paths:
        try:
            blob = Path(p).read_text()
        except OSError:
            TEMPLATE_SCAN["unreadable"] += 1
            continue
        try:
            d = json.loads(blob)
        except json.JSONDecodeError:
            TEMPLATE_SCAN["unparseable"] += 1
            continue
        cn = d.get("document_class", {}).get("class_name")
        if cn:
            out[cn] = os.path.relpath(p, NDI) + " @worktree"
        else:
            TEMPLATE_SCAN["not_a_document_class"] += 1
    TEMPLATE_SCAN["source"] = "worktree"
    TEMPLATE_SCAN["classes"] = len(out)
    return out


def _ndicalc_templates():
    """{class_name: 'path @rev'} for NDIcalc-vis-matlab's templates
    (ndi_common/database_documents/**.json) at the locked commit
    (`sibling_lock.main_refs`), or {} with NDICALC_SCAN saying why."""
    import subprocess
    if not NDICALC:
        NDICALC_SCAN["why"] = "no NDIcalc-vis-matlab checkout"
        return {}
    ddir = "ndi_common/database_documents"
    for ref, rev in sibling_lock.main_refs("NDIcalc-vis-matlab"):
        try:
            files = subprocess.run(
                ["git", "-C", NDICALC, "ls-tree", "-r", "--name-only", rev, "--", ddir],
                capture_output=True, text=True, check=True).stdout.splitlines()
        except (OSError, subprocess.CalledProcessError) as exc:
            NDICALC_SCAN["why"] = f"{ref} @ {rev}: {type(exc).__name__}"
            continue
        out = {}
        wanted = [f for f in files if f.endswith(".json")]
        NDICALC_SCAN["candidates"] = len(wanted)
        for f in wanted:
            try:
                d = json.loads(subprocess.run(
                    ["git", "-C", NDICALC, "show", f"{rev}:{f}"],
                    capture_output=True, text=True, check=True).stdout)
            except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
                continue
            cn = d.get("document_class", {}).get("class_name") if isinstance(d, dict) else None
            if cn:
                out[cn] = f"NDIcalc-vis-matlab {f} @{ref}"
        NDICALC_SCAN.update(measured=True, source=f"{ref}@{rev}", classes=len(out), why=None)
        return out
    return {}


def v1_classes():
    """The complete did_v1 SOURCE-class universe, keyed to its provenance.

    Two independent writers put v1 documents in real corpora, and NEITHER alone
    is the whole universe -- the earlier ledger read only the first and undercounted:

      A. NDI production templates (ndi_common/database_documents/**.json). This is
         the NDI half: 87 classes = the go-forward survivors PLUS the dissolved
         v1 classes (subject_group, treatment*, imageStack*, stimulus_bath, ...).
      B. vhlab app / calculator classes -- contrast_tuning, *_tuning, *_calc,
         hartley_calc, etc. -- generated by analysis apps into real corpora (Soph)
         but NOT shipped as NDI templates. Their footprint is the set of bespoke
         migrators that CONSUME them (a migrators_j / migrators file named after the
         source class). The DID class-provenance doc tags these origin=V_delta
         because the NAME first entered the DID schema then, but the DOCS are v1-era.

    We deliberately do NOT fold in the post-v1 DID intermediate classes (zarr,
    directory, interaction_purpose, daqreader_image_epochdata_ingested, the
    *_observation leaves, data_body, openminds_import, ...): those are V_eta/V_zeta/
    V_gamma TARGET representations, not v1 sources, so they belong on the right-hand
    side of the ledger, never the left.

    Returns {class_name: provenance_note}."""
    out = {}
    # A. NDI shipped templates -- from origin/main so a lagging NDI feature branch
    #    can't silently shrink the v1 universe (working tree is the fallback).
    if NDI:
        main, _ref = _ndi_main_templates()
        out.update(main if main is not None else _ndi_worktree_templates())
    # B. vhlab app/calculator classes: a bespoke migrator consumes them but NDI
    #    ships no template. Match on class name AND its snake form.
    if DIDM:
        have = set(out) | {snake(c) for c in out}
        for pkg in ("migrators_i", "migrators", "migrators_j"):
            base = os.path.join(DIDM, "src/did/+did2/+convert/+" + pkg)
            for p in glob.glob(os.path.join(base, "*.m")):
                cn = os.path.basename(p)[:-2]
                if cn in _MIG_HELPERS or cn in have or snake(cn) in have:
                    continue
                out[cn] = f"app-generated (migrators_{pkg}, no NDI template)"
                have.add(cn)
    # C. NDIcalc-vis-matlab calculator templates, at the locked commit: a
    #    calculator class whose documents real corpora can hold even when no DID
    #    migrator consumes it (did-schema #522). Run after B, and matched
    #    ignoring case and underscores, so a class B already holds under its
    #    migrator's spelling (contrast_sensitivity_calc for the template's
    #    contrastsensitivity_calc) is not counted twice.
    def _key(c):
        return c.replace("_", "").lower()
    held = {_key(c) for c in out}
    for cn, prov in sorted(_ndicalc_templates().items()):
        if _key(cn) not in held:
            out[cn] = prov
            held.add(_key(cn))
            NDICALC_SCAN["added"].append(cn)
    return out


def migrator_files():
    """Bespoke per-class migrators across ALL three convert packages (DID-matlab):
    +migrators_j (V_eta), +migrators (V_zeta/older), +migrators_i (intermediate).
    Each file is named after the SOURCE class it consumes; shared helpers are
    excluded. Scanning all three (not just migrators_j) is why e.g. epochclocktimes
    -- handled in +migrators -- is not mis-flagged as an unmapped gap."""
    if not DIDM:
        return set()
    out = set()
    for pkg in ("migrators_j", "migrators", "migrators_i"):
        base = os.path.join(DIDM, "src/did/+did2/+convert/+" + pkg)
        for p in glob.glob(os.path.join(base, "*.m")):
            cn = os.path.basename(p)[:-2]
            if cn not in _MIG_HELPERS:
                out.add(cn)
    return out


_CLASS_EMIT = [re.compile(r"'class_name'\s*,\s*'([A-Za-z_]\w*)'"),
               re.compile(r'"class_name"\s*,\s*"([A-Za-z_]\w*)"')]


def emitted_classes():
    """class_name values emitted by the V_eta migrators + V_eta second pass.
    Maps class_name -> set of files. stimulusBathToBath is multi-version (also emits
    V_zeta bath/pharmacological_manipulation); those show as violations against the
    V_eta schema -- which is the point (the live V_eta path must not emit them)."""
    out = {}
    roots = []
    if DIDM:
        roots.append(os.path.join(DIDM, "src/did/+did2/+convert/+migrators_j"))
    if NDI:
        roots.append(os.path.join(NDI, "src/ndi/+ndi/+migrate/+internal"))
    for root in roots:
        for p in glob.glob(os.path.join(root, "**/*.m"), recursive=True):
            txt = Path(p).read_text()
            for pat in _CLASS_EMIT:
                for m in pat.finditer(txt):
                    out.setdefault(m.group(1), set()).add(os.path.basename(p))
    return out


# ============================================================================
# THE BATCH POST-PASS DECLARATIONS -- the third consumption channel (row 107).
# ============================================================================
#
# THE UNDERSTATEMENT THIS REPAIRS, IN ONE ROW. `generic_file` is folded into a
# `term_observation` + an `opaque_body` by `did2.convert.foldGenericFiles`, and
# this tool reported it at stage 0, "source identified" -- because rung 1 asks
# whether a migrator file NAMED AFTER the class exists, and a batch post-pass is
# not one. `_rung_consumed` said so in its own comment for weeks: *"the fix is a
# field in did_v2_migration_targets.json, not a grep in this function: a bare
# name sweep over the convert package matches `base` in 9 of the 9 passes and
# `app` in universalRenames, which is noise a stage cannot be built on."*
#
# The fix landed one step further out than that comment predicted, and for the
# better reason. A field HERE would be a DID-schema author's claim about
# DID-matlab code, going stale silently the day the pass changed. Instead the
# PASSES DECLARE, in their own headers, and this reads the declaration --
# the reasoning `_EDGE_REFERENT_UNIQUE` is declared by name in build_v_eta.py
# rather than derived. The parser lives in DID-matlab beside the code it
# describes (`tools/batch_pass_declarations.py`) and is imported by path, so
# there is ONE grammar and one place it can drift from.
#
# THREE PROPERTIES ARE LOAD-BEARING AND EACH IS ASSERTED BY A TEST.
#   1. A PASS WITH NO DECLARATION IS `MISSING`, NEVER AN EMPTY SET. The scan
#      reports the missing ones separately and unconditionally, and a credit is
#      only ever ADDED by a declaration present -- so an unread, unreadable or
#      undeclared pass can never make a rung look better than it is. It can
#      only leave it where it was.
#   2. THE CREDIT IS DISTINGUISHABLE. `build_state.batch_pass_consumers` and
#      `.batch_pass_emits` carry the pass names, the rung `why` strings say
#      "batch post-pass" in words, and the rollup prints which rows moved.
#   3. ONLY AN ATTRIBUTED EMISSION CREDITS RUNG 3. `UNATTRIBUTED` emissions and
#      the `nothing` form credit nothing at all. `resolveValidIntervals`
#      declares `valid_interval -> nothing` because it is dormant by team
#      decision; that row must stay at rung 3 = `no`, and it does.
BATCH_PASS_SCAN = {
    "measured": False, "chain_size": 0, "declared": [], "missing": [],
    "invalid": [], "index": {}, "why": "not read yet",
    "path": None, "chain_info": {}, "per_pass": {},
    "accounting_disagreement": [],
}


def declared_targets(names):
    """A declaration's target list, READ IN THE #88 SPELLING.

    DID-matlab's BATCH-PASS-EMITS / helper headers may name a statement either
    way: the old joined leaf (`voltage_observation`) or the #88 form DID-matlab's
    tests spell with `classKey` (`observation+voltage`). Both are normalised here
    to `compose_target`'s `observation + voltage`, so a header can move to the
    #88 form without any row losing a credit, and an un-moved header keeps
    reading the same. (DID-matlab's own parser decides what it accepts; this
    side accepts both.)
    """
    out = []
    for t in names or []:
        t = compose_target(t)
        if t not in out:
            out.append(t)
    return out


def batch_pass_declarations():
    """Load DID-matlab's declaration scan. Populates BATCH_PASS_SCAN; no return.

    DEGRADES BY SAYING SO. Every failure path here sets `measured` False with a
    `why`, and leaves the index empty -- which cannot promote a row, because
    the two rung functions only ever ADD on evidence found. A missing sibling
    is therefore an UNDER-report that announces itself, never a silent one.
    """
    s = BATCH_PASS_SCAN
    s.update({"measured": False, "chain_size": 0, "declared": [],
              "missing": [], "invalid": [], "index": {}, "chain_info": {},
              "per_pass": {}, "accounting_disagreement": []})
    if not DIDM:
        s["why"] = ("DID-matlab not found, so no pass could be read. Rung 1 and "
                    "rung 3 carry NO batch-post-pass credit in this run -- an "
                    "UNDERSTATEMENT, not a measurement")
        return
    path = os.path.join(DIDM, "tools", "batch_pass_declarations.py")
    s["path"] = path
    if not os.path.isfile(path):
        s["why"] = (f"{path} is absent -- this DID-matlab checkout predates the "
                    "declarations. No batch-post-pass credit in this run")
        return
    # NAMED, not blind (tests/test_tool_skip_denominators.py). The three ways
    # this import can fail are the three named here: the file is unreadable
    # (OSError), it is not valid Python or its own `import census_digest` is
    # missing (ImportError/SyntaxError), or the scan hits a data shape it does
    # not expect (AttributeError/KeyError/TypeError/ValueError). Every one of
    # them lands in `why` and leaves `measured` False, so the failure is an
    # announced UNDER-report and never a silent zero.
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_did_batch_pass_declarations", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out = mod.scan(DIDM)
    except (OSError, ImportError, SyntaxError, AttributeError, KeyError,
            TypeError, ValueError) as exc:
        s["why"] = f"{type(exc).__name__} reading {path}: {exc}"
        return
    if not out.get("chain_derived"):
        s["why"] = ("the batch-pass chain could not be DERIVED from the "
                    "DID-matlab harness: " + str(out.get("why")))
        return
    s["measured"] = True
    s["why"] = None
    s["chain_size"] = out["chain_size"]
    s["declared"] = list(out["declared"])
    s["missing"] = list(out["missing"])
    s["invalid"] = list(out["invalid"])
    s["chain_info"] = out.get("chain_info", {})
    # THE TWO ACCOUNTINGS, KEPT APART SO THEY CAN BE COMPARED. `declared` and
    # `missing` are the scan's SUMMARY lists; `per_pass` is the per-file verdict
    # they were built from. Storing only the summary means a bug that laundered
    # a missing declaration into the declared list -- the one collapse this
    # whole mechanism exists to prevent -- would be invisible on this side of
    # the repo boundary, and invisible on any day the real tree happens to have
    # no missing declarations. `corpus_proven.py` cross-checks its rung against
    # the census it fed in for the same reason.
    s["per_pass"] = {fn: {"declared": bool(d["declared"]),
                          "errors": list(d["errors"])}
                     for fn, d in out["passes"].items()}
    s["accounting_disagreement"] = sorted(
        fn for fn, d in s["per_pass"].items()
        if d["declared"] != (fn in s["declared"])
        or d["declared"] == (fn in s["missing"]))
    # {consumed name -> [{pass, form, targets, reason}]}. An INVALID declaration
    # is indexed for the names it did parse: it is reported as invalid either
    # way, and dropping it whole would turn a malformed line into a silent loss
    # of a credit the pass genuinely earns.
    index = {}
    for fn in out["declared"]:
        d = out["passes"][fn]
        for name in d["consumes"]:
            e = d["emits"].get(name) or {"form": None, "targets": [],
                                         "reason": None}
            index.setdefault(name, []).append(
                {"pass": fn, "form": e["form"],
                 "targets": declared_targets(e["targets"]),
                 "reason": e["reason"]})
    s["index"] = index


def batch_pass_entries(v1_class, veta_class):
    """Declarations naming this row, matched on EITHER spelling.

    V_eta is snake_case and NDI is camelCase (CLAUDE.md, the `demo_ndi` bug), and
    a batch pass reads whichever spelling the batch carries at its point in the
    chain -- `resolveLawnPlateSubjects` matches the MIGRATED `ontology_table_row`
    while the ledger row is NDI's `ontologyTableRow`. So both names on the row
    are offered, plus the snake form of the v1 name. A declared name that
    matches NOTHING is reported by the rollup rather than dropped.
    """
    idx = BATCH_PASS_SCAN["index"]
    out = []
    for n in (v1_class, veta_class, snake(v1_class or "")):
        for e in idx.get(n or "", []):
            if e["pass"] in {x["pass"] for x in out}:
                continue          # one pass credits a row once, not per spelling
            out.append(dict(e, matched_on=n))
    return out


# A RENAME IS A FOURTH SPELLING, and it is the only one of its kind that is
# safe to join on. Added 2026-08-17 for `epochMint`, which reads
# `acquisition_epoch` bodies -- the migrated form of did_v1 `element_epoch` --
# and mints a `relative_time_reference` per clock. It declared that consumption
# truthfully and the ledger still could not credit it, because `element_epoch`
# carries `veta_class = None`, so none of the three spellings above is the name
# the batch actually holds at that point in the chain.
#
# WHY NOT JUST MATCH ON `targets`, WHICH WOULD HAVE BEEN ONE LINE. Measured
# before it was written, over the committed ledger:
#
#   DENOMINATOR: 102 rows; 81 distinct target class name(s) claimed
#     claimed by EXACTLY ONE row : 55
#     claimed by SEVERAL rows    : 26
#   `session_relative_reference`, declared by resolveSessionAnchors, is a
#   target of THIRTY-SIX rows.
#
# So the one-line version credits one pass to 36 rows -- a mass over-credit in
# the reassuring direction, which is the trade this file refuses everywhere
# else. Uniqueness alone is not enough either: `session_bounded_reference` has
# exactly one owner (`ontologyTableRow`), and crediting that row with "a pass
# consumes it" because a pass consumes an ANCHOR its migrator emitted is a
# different claim from the one rung 1 makes.
#
# THE RULE IS THEREFORE THE RENAME CASE AND NOTHING ELSE: the declared name is
# the row's SOLE target, and no other row claims it. Then the migrated name IS
# the row, 1:1, and consuming it is consuming the row's documents. On today's
# ledger that admits exactly one join -- `acquisition_epoch` -> `element_epoch`
# -- and refuses every other declared name, including all 36 above.
def rename_target_owner(targets_by_class):
    """{sole-target name: v1_class} for classes whose migration is a pure rename.

    Takes {v1_class: [target, ...]} for the WHOLE universe and is computed once,
    before rows are built. Not per-row on purpose: the uniqueness half needs
    every class to have answered, so a version that accumulated as rows were
    built would silently degrade to "unique among the classes seen so far" --
    which would make the join depend on iteration order.
    """
    claims = {}
    for cn, targets in targets_by_class.items():
        for t in (targets or []):
            claims.setdefault(t, []).append(cn)
    return {name: owners[0]
            for name, owners in claims.items()
            if len(owners) == 1 and list(targets_by_class[owners[0]]) == [name]}


RENAME_OWNER = {}


def rename_entries(v1_class):
    """Declarations naming this row by its MIGRATED name, rename case only."""
    idx = BATCH_PASS_SCAN["index"]
    out = []
    for name, owner in RENAME_OWNER.items():
        if owner != v1_class:
            continue
        for e in idx.get(name, []):
            out.append(dict(e, matched_on=name))
    return out


# ============================================================================
# THE SHARED HELPER -- the FOURTH consumption channel (the `app` mis-score).
# ============================================================================
#
# `app` read rung 3 = `no`, "the decided target `software` is not among what
# the migrator emits today (nothing)", while `+migrators_j/private/
# jSoftwareFromApp.m` has been folding it into a `software` entity at six call
# sites. Every channel above asks a question about a NAME -- a migrator file
# named after the class, a pass in the derived chain, an `emitted_by`
# cross-reference -- and that helper is named after neither the source nor the
# target. It is tell (1) of the four the open-list reconciliation recorded:
# work landed under a different name and read as work not done.
#
# THE DIRECTION MATTERS AND IT IS THE UNUSUAL ONE. This mis-score UNDERSTATES
# progress, and the cost is the one that has now been paid three times this
# week: a decision re-litigated and an agent dispatched at finished work. It
# was two hours from being reported as a buildable gap.
#
# WHAT WAS REJECTED, AND WHY IT MATTERS MORE THAN WHAT WAS BUILT. The obvious
# repair is to DERIVE this -- walk the call graph from each migrator and credit
# any mint site reachable through its helpers. That was written and measured
# over all 102 rows before it was thrown away. It agrees with the ledger on 22
# of the 31 scored rows, recovers `app` -- and gets `valid_interval` WRONG, in
# the reassuring direction: `resolveValidIntervals.m` contains a
# `logical_observation` mint site behind a guard that is off by team decision,
# so reachability credits a rung for code that cannot run. A derivation cannot
# see dormancy; a declaration states it, and that pass already declares
# `valid_interval -> nothing` with the reason. Trading a pessimistic miss for
# an optimistic one is the worse trade in this repository, so the credit comes
# from a DECLARATION, in the grammar the batch passes already use.
#
# THE ASYMMETRY WITH `batch_pass_declarations` IS DELIBERATE. A pass in the
# chain MUST declare -- the chain is derived, so the denominator is known and
# every member was declared before that gate was armed. There is no equivalent
# derivation for "a helper that owes a declaration", so declaring is VOLUNTARY,
# an undeclared helper credits NOTHING, and DID-matlab's scan prints how many
# helpers mint while declaring nothing. That keeps the substance of rule 1 -- a
# missing declaration can only leave a rung where it was, never make one look
# better -- without arming a gate whose blast radius nobody has measured.
HELPER_SCAN = {"measured": False, "candidates": 0, "minting": 0,
               "declared": [], "undeclared": 0, "invalid": [],
               "minting_undeclared": [], "index": {}, "why": "not read yet"}


def helper_declarations():
    """Load DID-matlab's shared-helper scan. Populates HELPER_SCAN; no return.

    Degrades exactly as `batch_pass_declarations` does: every failure path sets
    `measured` False with a named `why` and leaves the index empty, which
    cannot promote a row because the rung functions only ever ADD on evidence
    found. A missing sibling under-reports and says so.
    """
    s = HELPER_SCAN
    s.update({"measured": False, "candidates": 0, "minting": 0, "declared": [],
              "undeclared": 0, "invalid": [], "minting_undeclared": [],
              "index": {}})
    if not DIDM:
        s["why"] = ("DID-matlab not found, so no helper could be read. Rung 1 "
                    "and rung 3 carry NO shared-helper credit in this run -- "
                    "an UNDERSTATEMENT, not a measurement")
        return
    path = os.path.join(DIDM, "tools", "batch_pass_declarations.py")
    if not os.path.isfile(path):
        s["why"] = (f"{path} is absent -- this DID-matlab checkout predates the "
                    "declarations. No shared-helper credit in this run")
        return
    # NAMED, not blind, and the LAST name is the one that matters here: an
    # older DID-matlab carries `batch_pass_declarations.py` WITHOUT
    # `scan_helpers`, which is an AttributeError and must read as "this
    # checkout cannot answer", never as "no helper declares anything".
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "_did_batch_pass_declarations_helpers", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        out = mod.scan_helpers(DIDM)
        index = mod.helper_index(out)
    except (OSError, ImportError, SyntaxError, AttributeError, KeyError,
            TypeError, ValueError) as exc:
        s["why"] = (f"{type(exc).__name__} reading scan_helpers from {path}: "
                    f"{exc}")
        return
    if not out.get("candidates"):
        # Zero candidates is "looked in the wrong place", not "no helpers".
        s["why"] = ("the helper directories are absent or empty at "
                    + str(DIDM) + " -- 0 candidates, so this is a failed "
                    "lookup and not a measurement")
        return
    s["measured"] = True
    s["why"] = None
    s["candidates"] = out["candidates"]
    s["minting"] = len(out.get("minting") or [])
    s["declared"] = list(out.get("declared") or [])
    s["undeclared"] = len(out.get("undeclared") or [])
    s["invalid"] = list(out.get("invalid") or [])
    s["minting_undeclared"] = list(out.get("helpers_minting_undeclared") or [])
    s["index"] = {name: [dict(e, targets=declared_targets(e.get("targets")))
                         for e in entries]
                  for name, entries in index.items()}


def helper_entries(v1_class, veta_class):
    """Helper declarations naming this row, matched on EITHER spelling.

    Same both-spellings rule as `batch_pass_entries`, for the same reason: a
    helper reads whichever spelling the body carries at its point in the chain,
    and V_eta is snake_case where NDI is camelCase.
    """
    idx = HELPER_SCAN["index"]
    out = []
    for n in (v1_class, veta_class, snake(v1_class or "")):
        for e in idx.get(n or "", []):
            if e["helper"] in {x["helper"] for x in out}:
                continue      # one helper credits a row once, not per spelling
            out.append(dict(e, matched_on=n))
    return out


# Known emissions of NON-V_eta classes, with a tracked reason. These are NOT
# clean -- each is a real issue to fix -- but they are explicitly acknowledged so
# the guardrail fails on NEW (unacknowledged) revived/invented classes.
#   bath / pharmacological_manipulation: stimulusBathToBath is the V_zeta/V_epsilon
#     assembler and emits these V_zeta classes. Under a LIVE V_eta migration
#     assembleDeferred still routes a deferred stimulus_bath through it, so the V_eta
#     path would emit a `bath` V_eta lacks (the corpus is unaffected -- it uses the
#     coarse resolveDeferredBaths -> dose_manipulation). FIX: make the V_eta stimulus
#     _bath assembly emit dose_manipulation (TaskList: stimulusBathToBath V_eta path).
# RENAME IN FLIGHT, added 2026-09-24 (#73, option A, jess): `absolute_reference` and
# `relative_reference` became `absolute_time_reference` / `relative_time_reference`
# (the leaves had dropped the "time" their root and edge carry). DID-matlab still
# emits the OLD names (jAbsoluteReference.m; epochAnchorFold.m, jClockAlignmentBodies.m,
# jEpochClockReferences.m, pyraview.m on claude/v-eta-migration-plan-35jj1z and V2), so
# they are ACKNOWLEDGED here, not allowed silently. REMOVE BOTH ENTRIES when the
# DID-matlab rename lands -- until then a migrated document of either class does not
# validate against this schema, which is why PR #76 must not merge ahead of it.
# 2026-10-08 (signed, did_v2_entity_composition_plan.md): each retired name and what
# a document of it becomes. A join leaf becomes its direction with the value kind as a
# mixin; a merged entity class becomes `entity` with that `type`.
_JOIN_KINDS = {
    "assertion": ["date", "term"],
    "observation": ["acceleration", "concentration", "count", "current", "frequency",
                    "humidity", "intensity", "length", "mass", "position", "pressure",
                    "score", "temperature", "term", "time", "velocity", "voltage",
                    "volume"],
    "manipulation": ["dose", "item", "temperature", "term"],
    "calculation": ["acceleration", "area", "count",
                    "harmonic_component", "intensity", "item", "label", "length",
                    "model_fit", "position", "score", "term", "time",
                    "velocity", "voltage"],
}
# A value kind renamed since: the retired join name keeps the old kind, its
# mixin is the kind's current name ([the date leaf becomes datetime], Jess
# Haley 2026-12-03: `date_assertion` is an assertion with the `datetime` mixin).
_KIND_RENAMED = {"date": "datetime"}
SUPERSEDED_BY_ENTITY_COMPOSITION = {
    f"{_k}_{_d}": [_d, _KIND_RENAMED.get(_k, _k)] for _d, _ks in _JOIN_KINDS.items() for _k in _ks}
for _e in ("subject", "strain", "product", "software", "person", "organization",
           "funding", "web_resource", "dataset", "study", "publication", "session",
           "epoch"):
    SUPERSEDED_BY_ENTITY_COMPOSITION[_e] = ["entity"]
# 39 join leaves + 13 entity classes. The eight v1 calculators keep their
# named classes (contrast_sensitivity_, receptive_field_ and speed_tuning_
# calculation included), so none of them is here.
assert len(SUPERSEDED_BY_ENTITY_COMPOSITION) == 52, len(SUPERSEDED_BY_ENTITY_COMPOSITION)

KNOWN_NON_VETA = {"bath", "pharmacological_manipulation",
                  # [acquisition configuration renamed] (Jess Haley, 2026-11-19,
                  # did_v2_standing_wiring_plan.md): DID-matlab's daqsystem
                  # migrator writes the class the loaded schema holds
                  # (did2.convert.acquisitionConfigurationClass, DID-matlab #520),
                  # so it names both `acquisition_configuration` and the old
                  # `acquisition_system`; against this schema it writes the new
                  # one. Remove when DID-matlab drops the old-name branch.
                  "acquisition_system",
                  "absolute_reference", "relative_reference",
                  # #65 increment 3b, 2026-09-25: deleted SCHEMA-FIRST by team
                  # decision. The emitters still mint them as a pass-1 handle;
                  # moving them is the PR #76 DID-matlab checklist. Remove these
                  # three the moment no migrator names them.
                  "session_relative_reference", "session_bounded_reference",
                  "epoch_bounded_reference",
                  # #73 item 50, 2026-09-25: deleted as an unused leaf. Its only
                  # writer is NDI's superseded stimulusPresentationToManipulation,
                  # which local.m no longer calls (only its own unit tests run it).
                  # Remove when the NDI checklist retires that assembler.
                  "visual_grating_manipulation",
                  # #73 item 51, 2026-09-25: the V_eta `image` data_type and its
                  # leaf retire; a raster goes by what its pixels measure. Four
                  # writers still emit image_observation (image_stack.m,
                  # ontology_image.m, resolveEpochProbemap.m, jRecordingModality.m);
                  # remove when the PR #76 DID-matlab item lands.
                  "image_observation",
                  # #73 item 52: named only on resolveValidIntervals.m's dormant
                  # path. Remove when that emission is rewritten to the signed
                  # time_observation shape (PR #76 DID-matlab checklist).
                  "logical_observation",
                  # #73 item 53: split into interpreter_id + operating_system_id
                  # -> `software`. jRuntimeEnvironment.m still mints it; remove
                  # when the PR #76 DID-matlab change lands.
                  "runtime_environment",
                  # #73 item 61: its bytes become an opaque_body of the stimulator's
                  # term_manipulation. migrators_j/daqmetadatareader_epochdata_ingested.m
                  # still mints it; remove when the PR #76 DID-matlab change lands.
                  "acquisition_metadata_file",
                  # #73 review item 65: renamed epoch_parameter_reader; the
                  # migrator emits the old name until DID-matlab moves.
                  "acquisition_metadata_reader",
                  # #73 review item 67: deleted; folded into item.control_item,
                  # which is itself deleted 2026-10-22: the control is the
                  # `control condition` covariate ([control as covariate]).
                  "control_designation",
                  # 2026-10-04 (signed, did_v2_study_plan.md): timed_sequence becomes
                  # `item`, its leaf `item_manipulation`. NDI's
                  # stimulusPresentationToTimedSequence.m still mints the old names;
                  # remove both when the NDI rename lands.
                  "timed_sequence", "timed_sequence_manipulation",
                  # 2026-10-08 (Jess Haley; did_v2_tenets.md, T2 amendment): the
                  # statement family drops `subject_` and `data_type` becomes
                  # `value`. The DID-matlab migrators (+migrators_j, the batch
                  # passes) and NDI's second pass (+migrate/+internal) still mint
                  # the old names: both are validated against the pinned pre-#73
                  # schema (`v_eta-pre73`), which has them, and move with the rest
                  # of #73 (the PR #76 checklist). did2.build follows the current
                  # schema already. Remove these when the migrators move.
                  "data_type", "subject_statement", "subject_assertion",
                  "subject_interaction", "subject_observation",
                  "subject_manipulation", "subject_calculation",
                  # 2026-10-08 (signed, did_v2_entity_composition_plan.md): the
                  # 39 direction-by-value join leaves go (a statement's value kind
                  # is a mixin on `observation` / `assertion` / ...), and 13 entity
                  # classes merge into one `entity` with a bound `type`. The pinned
                  # pre-#73 migrators and NDI's second pass still mint these names;
                  # remove them when the migrators move (PR #76 checklist).
                  *SUPERSEDED_BY_ENTITY_COMPOSITION,
                  # 2026-10-21 (Jess Haley, did_v2_method_plan.md, built ahead of
                  # signature): `method_parameters` is renamed `method` and
                  # `visual_grating` is deleted (a stimulus given as a recipe is a
                  # `method` document). DID-matlab's jMethodParameters.m and NDI's
                  # second pass (stimulusPresentationToTimedSequence.m,
                  # hartleyBasisGratings.m) still mint the old names against the
                  # pinned pre-#73 schema; remove both when the migrators move.
                  "method_parameters", "visual_grating"}

# v1 BODIES a migration pass BUILDS AS INPUT, which the class_name sweep in
# emitted_classes() reads like an emission. They are not V2 emissions and not
# targets, so they are kept apart from KNOWN_NON_VETA (which
# refresh_migration_targets.py also reads as an allowed self-target) and only
# the guardrail reads them.
V1_INPUT_BODIES = {
    # 2026-11-03 ([handed-on are v1 as written], Jess Haley,
    # did_v2_go_forward_class_audit.md): the `epochfiles_ingested` retire class
    # file is deleted. NDI's +migrate/+internal/navigatorEpochFiles.m builds a
    # TRANSIENT v1 `epochfiles_ingested` body (as ndi.file.navigator/ingest
    # writes one) that ndi.migrate.local feeds into did2.convert.v1_to_v2, which
    # hands it on as v1 (DID-matlab #374, HAND_ON_CLASSES) to
    # resolveEpochProbemap. Remove this entry if navigatorEpochFiles stops
    # writing it.
    "epochfiles_ingested": "navigatorEpochFiles.m",
}


# ---- THE #88 SPELLING OF A TARGET, AND WHAT TWO SPELLINGS HAVE TO AGREE ON ----
#
# On did-schema #88 a statement is a DIRECTION class with ONE value-kind mixin
# (did_v2_entity_composition_plan.md sec. 1): DID-matlab's did2.build makes an
# `observation` listing `intensity` whether the migrator says
# `did2.build.statement('observation', ..., 'ValueKind', 'intensity')` or the
# older leaf name `'intensity_observation'` (+did2/+build/private/resolveLeaf.m
# reads `<kind>_<direction>` as that direction with that kind). An entity is
# one `entity` class with a `type`. So a target is spelled:
#
#     observation + intensity      a statement: direction + value-kind mixin
#     entity (software)            an entity: the class, with its type
#     relative_time_reference      anything else: the class name
#
# and two spellings are THE SAME TARGET when `target_key` agrees. Comparing the
# raw strings is what made a correctly ported class read as SUPERSEDED: the
# migrator emits `observation + intensity` and the record said
# `intensity_observation`. The key keeps the information that a string compare
# was standing in for (direction AND kind both have to match), and drops only
# the spelling. An entity's type is NOT part of the key: the generated `targets`
# column cannot read a type (`did2.build.document('entity', ent)` carries it in
# a struct), so requiring it would fail every entity on a limitation of the
# reader rather than a fact about the migrator. That is stated, not hidden.
STATEMENT_DIRECTIONS = ("observation", "assertion", "manipulation", "calculation")
_COMPOSED_SPELLING = re.compile(r"^\s*([A-Za-z_]\w*)\s*\+\s*([A-Za-z_]\w*)\s*$")
_TYPED_ENTITY_SPELLING = re.compile(r"^\s*(entity)\s*\(\s*([A-Za-z_]\w*)\s*\)\s*$")
_VETA_NAMES_CACHE = []


def _veta_names(veta=None):
    if veta is not None:
        return set(veta)
    if not _VETA_NAMES_CACHE:
        try:
            _VETA_NAMES_CACHE.append(set(veta_index()))
        except (OSError, ValueError, KeyError, TypeError):
            _VETA_NAMES_CACHE.append(set())
    return _VETA_NAMES_CACHE[0]


def compose_target(cls, kind=None, veta=None):
    """The #88 spelling of the document did2.build makes from CLASS (+ VALUEKIND).

    Mirrors DID-matlab +did2/+build/private/resolveLeaf.m: with a kind, the
    class is that direction listing the kind; without one, a name the schema
    lacks of the form `<kind>_<direction>` is read as that direction + kind.
    A name the schema HAS is itself -- the eight named calculators
    (`tuning_curve_calculation`, ...) are classes and stay named.
    """
    cls = str(cls).strip()
    if kind:
        return f"{cls} + {str(kind).strip()}"
    m = _COMPOSED_SPELLING.match(cls)
    if m:
        return f"{m.group(1)} + {m.group(2)}"
    names = _veta_names(veta)
    if cls in names:
        return cls
    sup = SUPERSEDED_BY_ENTITY_COMPOSITION.get(cls)
    if sup and len(sup) == 2:
        return f"{sup[0]} + {sup[1]}"
    for d in STATEMENT_DIRECTIONS:
        suffix = "_" + d
        if cls.endswith(suffix) and cls[:-len(suffix)] in names:
            return f"{d} + {cls[:-len(suffix)]}"
    return cls


def target_key(name, veta=None):
    """The comparison identity of a target in any spelling (see above).

    `intensity_observation`, `observation+intensity` and
    `observation + intensity` share one key; `software`, `entity (software)`
    and `entity` share the key `entity`.
    """
    n = str(name).strip()
    m = _TYPED_ENTITY_SPELLING.match(n)
    if m:
        return m.group(1)
    sup = SUPERSEDED_BY_ENTITY_COMPOSITION.get(n)
    if sup and len(sup) == 1:
        return sup[0]
    return compose_target(n, veta=veta)


def target_parts(name, veta=None):
    """The V_eta classes a target needs built: both halves of a composition."""
    return [p.strip() for p in target_key(name, veta).split("+")]


def target_document_class(name, veta=None):
    """The `class_name` a document of this target carries (the direction)."""
    return target_parts(name, veta)[0]


def target_keys(names, veta=None):
    return {target_key(t, veta) for t in (names or [])}


def _target_built(name, veta):
    """A target class is built when it, or everything that replaced it, is in `veta`."""
    return all(x in veta for x in target_parts(name, veta))


def guardrail(veta, emitted):
    """Emitted classes that exist in neither the V_eta schema nor the known set.
    Returns (new_violations, acknowledged)."""
    missing = [(c, sorted(f)) for c, f in emitted.items() if c not in veta]
    def known(c, files):
        # a v1 input body is acknowledged only from the file that builds it
        return c in KNOWN_NON_VETA or (
            c in V1_INPUT_BODIES and set(files) <= {V1_INPUT_BODIES[c]})
    new = sorted((c, f) for c, f in missing if not known(c, f))
    ack = sorted((c, f) for c, f in missing if known(c, f))
    return new, ack


LEDGER_JSON = os.path.join(SCHEMA_ROOT, "schemas", "generated", "did_v2_coverage_ledger.json")


# ============================================================================
# NO TARGET IS A CLAIM. IT HAS TO BE MADE, NOT LEFT TO AN EMPTY LIST.
# ============================================================================
#
# Until 2026-08-11 a row with no target of any kind rendered as
#
#     · **will dissolve / be deleted** (no target by design)
#
# and that string was produced by `if dt else` -- an ASSERTION READ OFF AN
# EMPTY LIST. It is the project's own recurring error in its purest form: an
# absence turned into a reassuring conclusion, in the direction of "settled".
# It was printed for SEVEN rows, and it was wrong for at least one of them
# (`filter`, whose signed model makes it a `frequency_filter` document) and
# contested for another (`ngrid`).
#
# The two facts a blank cell was standing in for are opposites:
#
#   DISSOLVED   the class stops existing and no document class replaces it.
#               Naming no target is the CORRECT and FINAL answer.
#   GAP         the target is fixed in a signed plan and nobody wrote it down.
#               Naming no target is a MISSING RECORD.
#
# So dissolution is now stated POSITIVELY, here, with the sign-off that
# licenses it -- and a row that names no target and carries no entry below
# renders as `⚠ NO TARGET AND NO DISSOLUTION RECORDED`, a visible gap. "No
# target" is no longer expressible by omission alone, which is the whole point:
# forgetting to record a target produces a warning, not a settled-looking row.
#
# THESE ARE NOT DISPOSITIONS (operating rule 4). Every entry is TRANSCRIBED
# from a `TEAM-SIGN-OFF` line the team wrote, and the transcription is CHECKED
# by `check_decision_citations()` below: the named document must exist, must
# carry a line beginning `TEAM-SIGN-OFF`, and that line must contain the quoted
# fragment. A fabricated citation, a stale one, or a fragment that drifted
# after a plan edit fails the ledger build. Claude may fill these in; it cannot
# invent what they say.

# reason vocabulary for a row that names no target class
NO_TARGET_DISSOLVED = "dissolved"      # nothing replaces it; final
NO_TARGET_PASSTHROUGH = "passthrough"  # its decided target IS itself
NO_TARGET_DISPUTED = "disputed"        # the record says two incompatible things
NO_TARGET_UNRECORDED = "unrecorded"    # THE GAP -- no reason, no target
# its home is a dataset map a decision line names ([a class only a dataset map
# can settle is settled by the map], Jess Haley, 2026-12-15)
NO_TARGET_SETTLED_BY_MAP = "settled_by_map"
NO_TARGET_CARRIED = "carried"          # carried whole as v1, awaiting a v2 home

NO_TARGET_REASON_LABEL = {
    NO_TARGET_DISSOLVED:
        "DISSOLVES -- no target class, and that is the signed answer",
    NO_TARGET_PASSTHROUGH:
        "PASSES THROUGH as itself by decision -- the target is the class",
    NO_TARGET_DISPUTED:
        "DISPUTED -- the record states two incompatible dispositions",
    NO_TARGET_UNRECORDED:
        "NO TARGET AND NO DISSOLUTION RECORDED -- a gap, not a decision",
    NO_TARGET_SETTLED_BY_MAP:
        "SETTLED BY A DATASET MAP -- no generic v2 target; a decision line names "
        "the map as its home, and the run reports its documents as awaiting it",
    NO_TARGET_CARRIED:
        ("CARRIED WHOLE AS v1 by an awaiting_home carry register row -- no v2 "
         "home yet, not settled"),
}

# class -> (reason, plan document, fragment that must appear on its sign-off
#           line, one-line account written from that line)
NO_TARGET_BY_DECISION = {
    # "epochid is DROPPED, and a document reaches its epoch through the
    #  TIME_REFERENCE CHAIN" -- so the string mixin is replaced by an EDGE, and
    #  an edge is not a document class. This is the clean example of a genuine
    #  dissolution and it is what the previous inferred label was right about.
    "epochid": (
        NO_TARGET_DISSOLVED, "did_v2_epoch_plan.md",
        "epochid is DROPPED",
        ("DROPPED as a class. The `epoch_id` edge that replaces it is an edge, "
        "not a document class, so there is no target and that is final.")),

    # "stimulus_response and stimulus_response_scalar_parameters DELETE
    #  (superclass-only, 0 docs)". A class no document has ever been an
    #  instance of cannot have a migration target.
    "stimulus_response": (
        NO_TARGET_DISSOLVED, "did_v2_stimulus_response_model_plan.md",
        "stimulus_response and stimulus_response_scalar_parameters DELETE",
        ("DELETED. Superclass-only with zero documents in any corpus, so there "
        "is nothing to migrate and no target to name.")),
    "stimulus_response_scalar_parameters": (
        NO_TARGET_DISSOLVED, "did_v2_stimulus_response_model_plan.md",
        "stimulus_response and stimulus_response_scalar_parameters DELETE",
        ("DELETED. Superclass-only with zero documents in any corpus, so there "
        "is nothing to migrate and no target to name.")),

    # "A v1 `control_stimulus_ids` document becomes no V2 document" -- the
    #  control is a covariate on the presentation's item value (data_body plan
    #  AMENDMENT 6). Nothing replaces the DOCUMENT, so this is a dissolution of
    #  the class; its one fact moves onto another class's value.
    "control_stimulus_ids": (
        NO_TARGET_DISSOLVED, "did_v2_stimulus_response_model_plan.md",
        "A v1 `control_stimulus_ids` document becomes no V2 document",
        ("NO v2 DOCUMENT (Jess Haley, 2026-10-22 [control as covariate]). Its fact "
        "is the `control condition` covariate (XCO:0000099, logical) along the "
        "stimulus presentation's item value, written by NDI's stimulus second "
        "pass; a v1 NaN control gives all false, and responses point at the "
        "presentation only. Supersedes [control record is a calculation].")),

    # `binaryseries_parameters` WAS HERE, as the second row of the `ngrid`
    # shape, and is deliberately not, as of 2026-08-11. It is now in
    # DECIDED_TARGETS_BY_SIGNOFF with TWO targets -- see the entry there for the
    # team ruling that resolved it and why the count is two rather than one.

    # RESOLVED 2026-10-23. This row sat as DISPUTED because the plan's
    # [image / ngrid] sign-off says "ngrid is DISSOLVED (deleted, not
    # migrated)" while its R4 section says "`ngrid` -> phases into
    # `sampled_body`". The team ruled both are one answer: no document is an
    # ngrid, and the block's contents land in the carrying document's
    # sampled_body (hartley_calc, ontology_image via jNgridBody). So the class
    # has no target of its own: a dissolution.
    "ngrid": (
        NO_TARGET_DISSOLVED, "did_v2_image_model_plan.md",
        "is dissolved as a class",
        ("DISSOLVED as a class: no v2 document is an `ngrid`. The block's "
        "contents go into the `sampled_body` of the document that carried it "
        "(hartley_calc, ontology_image, via jNgridBody).")),

    # [rig v1 ids by own file; syncgraph rebuilt] (2) (Jess Haley, 2026-12-11):
    # "a v1 `syncgraph` keeps no id ...: its rule list is rebuilt as the
    # session's rig relations, its class name is not stored (T22) ... so
    # nothing in v2 references it". No v2 document replaces it.
    "syncgraph": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "a v1 `syncgraph` keeps no id",
        ("DISSOLVED: a v1 `syncgraph` keeps no id and no v2 document is one. "
        "Its rule list is rebuilt as the session's rig relations, and the "
        "clock pass (did2.convert.resolveClockAlignment) removes it ([rig v1 "
        "ids by own file; syncgraph rebuilt] (2), Jess Haley, 2026-12-11).")),

    # [section-only classes fold in] (Jess Haley, 2026-12-11), which governs
    # these five by [section-only governs the five registry classes] (Jess
    # Haley, 2026-12-18): "inside a document, the migrator of the containing
    # document folds its fields into what it writes; a standalone document of
    # such a class is malformed, stays in v1, and is reported by id with the
    # reason". No v2 document is one of them: a dissolution of the class, the
    # same shape as `ngrid` above (did-schema #522).
    "calculator": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "a standalone document of such a class is malformed",
        ("SECTION-ONLY, DISSOLVED as a class: no v2 document is a `calculator`. "
        "Inside its containing document that document's migrator folds its "
        "fields in; a standalone one is malformed, carried whole as v1 under "
        "carry-100 and reported by id ([section-only classes fold in], Jess "
        "Haley, 2026-12-11).")),
    "hartley_reverse_correlation": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "a standalone document of such a class is malformed",
        ("SECTION-ONLY, DISSOLVED as a class: no v2 document is a `hartley_reverse_correlation`. "
        "Inside its containing document that document's migrator folds its "
        "fields in; a standalone one is malformed, carried whole as v1 under "
        "carry-100 and reported by id ([section-only classes fold in], Jess "
        "Haley, 2026-12-11).")),
    "mock": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "a standalone document of such a class is malformed",
        ("SECTION-ONLY, DISSOLVED as a class: no v2 document is a `mock`. "
        "Inside its containing document that document's migrator folds its "
        "fields in; a standalone one is malformed, carried whole as v1 under "
        "carry-100 and reported by id ([section-only classes fold in], Jess "
        "Haley, 2026-12-11).")),
    "reverse_correlation": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "a standalone document of such a class is malformed",
        ("SECTION-ONLY, DISSOLVED as a class: no v2 document is a `reverse_correlation`. "
        "Inside its containing document that document's migrator folds its "
        "fields in; a standalone one is malformed, carried whole as v1 under "
        "carry-100 and reported by id ([section-only classes fold in], Jess "
        "Haley, 2026-12-11).")),
    "speed_tuning_bootstrap": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "a standalone document of such a class is malformed",
        ("SECTION-ONLY, DISSOLVED as a class: no v2 document is a `speed_tuning_bootstrap`. "
        "Inside its containing document that document's migrator folds its "
        "fields in; a standalone one is malformed, carried whole as v1 under "
        "carry-100 and reported by id ([section-only classes fold in], Jess "
        "Haley, 2026-12-11).")),

    # [fit classes kept; session list rebuilt] (Jess Haley, 2026-10-27):
    # "`dataset_session_info` ... is not retired and writes no V2 document:
    # the round trip rebuilds it from the session entities' `included_in`
    # relations to the dataset". One that does not rebuild exactly is carried
    # whole as v1 (carry-118, conditional).
    "dataset_session_info": (
        NO_TARGET_DISSOLVED, "did_v2_go_forward_class_audit.md",
        "is not retired and writes no V2 document",
        ("WRITES NO v2 DOCUMENT: the session list is rebuilt from the session "
        "entities' `included_in` relations to the dataset; one that does not "
        "rebuild exactly is carried whole as v1 (carry-118) ([fit classes "
        "kept; session list rebuilt], Jess Haley, 2026-10-27).")),
}

# The v1 classes CARRIED WHOLE AS v1 by decision: derived from the carry
# register (Jess Haley, 2026-12-15 [the carry register lists v1 passthroughs],
# did_v2_go_forward_class_audit.md; tools/veta_record.py carried_as_v1): every
# `awaiting_home` row whose `when` starts "always" and whose fields are the
# whole document. Each is reported "not done" when a corpus holds it
# ([generic migration means every class is settled] (2)) and "deferred" when
# none does ([corpora first]), from tools/corpus_class_census.json.
def _load_tool(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _carried_as_v1():
    return _load_tool("veta_record").carried_as_v1()


CORPUS_CENSUS = _load_tool("corpus_class_census")
CARRIED_AS_V1_ROWS = _carried_as_v1()
_CENSUS = CORPUS_CENSUS.load()


def _carried_as_v1_row(row):
    """A ledger row whose class is carried whole as v1 by decision: a decided
    passthrough with no v2 decided target."""
    return (row.get("no_target_reason") == NO_TARGET_PASSTHROUGH
            and not row.get("decided_targets"))


def carried_whole_as_v1(v1_class, census=None):
    """The carried-as-v1 record of one class, or None when the register does
    not carry it whole: its carry row, the corpora that hold it, and the
    verdict -- `not done` (a corpus holds it), `deferred` (no corpus does) or
    `not measured` (no usable census)."""
    row = CARRIED_AS_V1_ROWS.get(v1_class)
    if row is None:
        return None
    census = CORPUS_CENSUS.load() if census is None else census
    state, held = CORPUS_CENSUS.presence(v1_class, census)
    verdict = {CORPUS_CENSUS.HELD: "not done", CORPUS_CENSUS.ABSENT: "deferred"}.get(
        state, "not measured")
    why = {
        "not done": ("held by " + ", ".join(f"{c} ({n:,})" for c, n in sorted(held.items()))
                     + ": a v1 class the corpora contain needs a settled v2 home "
                     "([generic migration means every class is settled] (2))"),
        "deferred": ("no corpus holds it: it stays readable in v1 and the run "
                     "reports it by id ([corpora first])"),
        "not measured": "no corpus census was read (tools/corpus_class_census.json)",
    }[verdict]
    return {"carry_row": row["id"], "kind": row.get("kind"),
            "decision": row.get("decision"), "corpora": state, "held_by": held,
            "census_denominator": CORPUS_CENSUS.denominator(census),
            "verdict": verdict, "why": why}



# [a class only a dataset map can settle is settled by the map] (Jess Haley,
# 2026-12-15, did_v2_go_forward_class_audit.md): a corpus class that only a
# dataset map can settle, where a decision line names that map as its home,
# counts as settled by the map, and the generic run reports its documents by id
# as awaiting it. Read from the carry register: a class every whole-document
# row of which carries `settled_by_map` {map, corpora}. The transcription cites
# each row's own decision line by its tag, which check_decision_citations()
# re-checks; a class with any whole-document row without the key is not
# settled by a map, and keeps whatever else the ledger says of it. A
# `malformed` row (input no writer produces) does not stand in the way: such a
# document is one that does not migrate and is reported by id with its reason
# (point (3) of [generic migration means every class is settled]), not a class
# waiting for a home. This is what lets [settled-by-map covers distance and
# labels] (Jess Haley, 2026-12-16) settle `ontologyLabel` (carry-096) beside
# its malformed row carry-097. Proposed (not decided): reading point (3) so.
def _settled_by_map(path=None):
    """{v1 class: (map, corpora, document, tag, row ids)} from the carry register."""
    try:
        with open(path or schema_paths.CARRY_REGISTER) as fh:
            rows = json.load(fh).get("rows") or []
    except (OSError, ValueError):
        return {}
    by_cls = {}
    for r in rows:
        if (isinstance(r, dict) and r.get("scope", "document") == "document"
                and r.get("kind") != "malformed"):
            by_cls.setdefault(r.get("v1_class"), []).append(r)
    out = {}
    for cls, rs in by_cls.items():
        # `settled_by_map` is {map, corpora} or a list of them (one map per
        # corpus). An entry that names its `basis` transcribes, for the
        # documents that row carries in the named corpora, the decision lines
        # that name that dataset's map (the 2026-12-16 corpus carries round:
        # carry-191's one Dab archive, carry-034's JH groups); it does not say
        # that the whole CLASS has no home but the map, which is what this
        # ledger records. Only a class whose rows all carry the key without a
        # `basis` (the class-level form of [a class only a dataset map can
        # settle is settled by the map] and [settled-by-map covers distance
        # and labels]) is settled by a map here; bar2_gap.py reads both forms
        # per corpus.
        sbm = [r.get("settled_by_map") for r in rs]
        sbm = [v if isinstance(v, list) and v else [v] for v in sbm]
        if cls in (None, "*") or not all(isinstance(e, dict) and e.get("map")
                                         and "basis" not in e
                                         for v in sbm for e in v):
            continue
        maps = sorted({e["map"] for v in sbm for e in v})
        corpora = sorted({c for v in sbm for e in v for c in (e.get("corpora") or [])})
        decs = sorted({((r.get("decision") or {}).get("document"),
                        (r.get("decision") or {}).get("tag")) for r in rs})
        out[cls] = (" and ".join(maps), corpora, decs[0][0], decs[0][1],
                    [r.get("id") for r in rs])
    return out


SETTLED_BY_MAP = _settled_by_map()
for _cn, (_map, _corpora, _doc, _tag, _ids) in SETTLED_BY_MAP.items():
    NO_TARGET_BY_DECISION[_cn] = (
        NO_TARGET_SETTLED_BY_MAP, _doc, f"[{_tag}]",
        (f"SETTLED BY A DATASET MAP ([{_tag}]): its v2 home is {_map} "
         f"({', '.join(_corpora)}); the generic run carries its documents as v1 "
         f"({', '.join(_ids)}) and reports them by id as awaiting {_map}."))

# class -> (targets, plan document, fragment on the sign-off line, the mapping
#           sentence in the same document, one-line account)
#
# ONLY where a signed line names the target class. A row whose decision is
# unsigned, or whose sign-off names a MODEL rather than a class, is left out
# and shows up as a gap -- which is the honest state, and it is recoverable.
# An unsigned target entered here would be Claude recording a decision.
DECIDED_TARGETS_BY_SIGNOFF = {
    # [filters are methods] (Decided by Jess Haley, 2026-10-22,
    # did_v2_frequency_filter_model_plan.md) SUPERSEDES the 2026-07-30 model
    # this row used to cite ("a separate `frequency_filter` document plus a
    # `filter_id` edge"): `frequency_filter` is deleted with no tombstone, the
    # filter is a `method` document, and a body's `filter_id` is `method_id`.
    # The class mapping is on the decision line itself.
    "filter": (
        ["method"], "did_v2_frequency_filter_model_plan.md",
        "jFrequencyFilter writes a `method` document",
        "jFrequencyFilter writes a `method` document",
        ("Becomes a `method` document (term the filter design; parameters the "
        "band, the passband edges in Hz, the order as a count, ripple and "
        "attenuation in dB), named by the bodies' `method_id` edge. Was a "
        "`frequency_filter` document plus `filter_id` until [filters are "
        "methods], 2026-10-22.")),

    # SUPERSEDED target: the [epoch] sign-off (did_v2_epoch_plan.md, 2026-08-08)
    # said "epochfiles_ingested becomes `ingestion_manifest`"; that line stays
    # in its plan as history. Two later decisions replace it (did-schema#705):
    # "Decided by Jess Haley, 2026-12-27 [files belong to the data they hold]:
    # ... files are attached only to the documents whose data they hold; ...
    # `ingestion_manifest` retires", and "Decided by Jess Haley, 2026-12-29
    # [ingested epochs keep their source files]: ... an ingested epoch keeps
    # every original file it was ingested from as one of its own by-location
    # `opaque_body` documents". The fragment is on the second line; the
    # mapping sentence is the first line's.
    "epochfiles_ingested": (
        ["opaque_body"], "did_v2_go_forward_class_audit.md",
        ("an ingested epoch keeps every original file it was ingested from as "
         "one of its own by-location `opaque_body` documents"),
        "files are attached only to the documents whose data they hold",
        ("Its files become by-location `opaque_body` documents of the epoch "
         "whose data they hold ([files belong to the data they hold], "
         "[ingested epochs keep their source files]); `ingestion_manifest`, "
         "its target under the [epoch] sign-off of 2026-08-08, retires.")),

    # The sign-off names both classes and says the presentation is DECOMPOSED
    # around its preserved id rather than dissolved. Which of the two carries
    # the id is stated in the plan:
    #   :102 "the v1 `stimulus_presentation` id is preserved on the
    #         body-of-record it becomes (the `timed_sequence`)"
    #   :99  "mint the `timed_sequence` + (per resolved subject) a
    #         `timed_sequence_manipulation`"
    # The N standalone stimulus `data_type` documents the same paragraph names
    # are deliberately NOT listed: their classes depend on the stimulus
    # (`visual_grating`, `image`, ...) and no fixed set is signed.
    "stimulus_presentation": (
        # renamed `item` / `item_manipulation` 2026-10-04 (did_v2_study_plan.md,
        # "`timed_sequence` becomes `item`", signed); the quotes below are the
        # stimulus plan's own words, as signed.
        ["item", "manipulation + item"],   # #88 spelling of item_manipulation
        "did_v2_stimulus_model_plan.md",
        "stimulus_presentation is DECOMPOSED around its preserved id",
        ("the v1 `stimulus_presentation` id is preserved on the body-of-record "
        "it becomes (the `timed_sequence`)"),
        ("DECOMPOSED around its preserved id: the id rides on the "
        "`item` (was `timed_sequence`), with one `item_manipulation` per resolved "
        "subject. The deduped stimulus `data_type` documents it also mints are "
        "not a fixed class set and are not listed.")),

    # stimulus_bath is DEFERRED in pass 1 (needsSessionContext, by design) and
    # assembled by the resolveDeferredBaths batch pass. The 2026-08-22 TEAM-SIGN-OFF
    # named a `dose_manipulation`; Jess Haley changed that on 2026-10-21 (the
    # "Decided by" line under it in the same document): a bath is a `manipulation`
    # whose value kind is `formulation`, its value taken through `value_id` from
    # the bath's `formulation` document, because a dose always has an amount and a
    # bath gives none. The anchor is shared infra and the location
    # term_observation is conditional, so neither is listed.
    "stimulus_bath": (
        # #88 spelling: the row's own `how` records "a `manipulation` whose
        # value kind is `formulation`", plus the `formulation` document.
        ["manipulation + formulation", "formulation"], "did_v2_go_forward_class_audit.md",
        "A bath is a manipulation whose value is the formulation",
        "A bath is a manipulation whose value is the formulation",
        ("Deferred in pass 1 (needsSessionContext), assembled by "
        "resolveDeferredBaths into a `manipulation` with value kind "
        "`formulation` and a `value_id` edge to the bath's `formulation` "
        "document, + a session anchor + a conditional `term_observation`; not "
        "a dose, since a dose always has an amount (Jess Haley, 2026-10-21).")),

    # RESOLVED 2026-08-11, and it moved OUT of NO_TARGET_BY_DECISION to get
    # here. It sat as DISPUTED because `did_v2_go_forward_class_audit.md` says two
    # things about this class:
    #
    #   :459  a SECTION HEADING -- "## `binaryseries_parameters` -- folds into
    #         `sampled_body`, no new decision"
    #   :3    the TEAM-SIGN-OFF [misc singletons] line, in full --
    #         "`binaryseries_parameters` folds into the data_body model and is
    #          retired (its `time_type` is the time axis's new `datum_type`, its
    #          `data_type` the statement's, `data_dim` the axis count,
    #          `samples_regular_intervals` the axis `regular` flag)"
    #
    # THE TEAM RULED (2026-08-11) THAT THE SIGNATURE IS WHAT IS INTENDED. That
    # settles which sentence governs; it does NOT by itself say how many targets
    # to record, and the answer is TWO, not the heading's one:
    #
    #   `data_type`                -> "the statement's"        -> subject_statement
    #   `time_type`                -> the time axis's datum_type   |
    #   `data_dim`                 -> the axis count               |- the AXIS ENTRY
    #   `samples_regular_intervals`-> the axis `regular` flag      |
    #
    # and the axis entry is not a class of its own: it MOUNTS, on
    # `subject_statement` (inline) or on `sampled_body` (body), selected by
    # `storage_mode` and mutually exclusive -- did_v2_data_body_model_plan.md:136
    # "storage_mode: inline -> subject_statement.axes[] populated; no bodies" /
    # :137 "storage_mode: body -> each sampled_body.axes[] populated;
    # statement.axes[] EMPTY". So a document of this class reaches ONE of the two
    # mounts, and WHICH one is per-document data, not a modelling choice anybody
    # can make once. Recording only `sampled_body` (the heading's reading) drops
    # the mount the signature names OUTRIGHT and unconditionally -- `data_type`
    # goes to the statement whatever `storage_mode` says.
    #
    # Note what is NOT claimed: no migrator emits either target today. The fold
    # is gated on the data_body tier (#45, BLOCKED ON #32) -- `axes[]`,
    # `datum_type` and `regular` do not exist yet. These are DECIDED targets, and
    # the ledger renders them in the future voice for exactly that reason.
    #
    # The cited document is the one carrying the signature. The mount rule lives
    # in did_v2_data_body_model_plan.md, which carries NO sign-off line at all --
    # so it is quoted above as the mechanism, and is not the citation.
    "binaryseries_parameters": (
        ["statement", "sampled_body"],  # `subject_statement` until 2026-10-08
        "did_v2_go_forward_class_audit.md",
        "`binaryseries_parameters` folds into the data_body model and is retired",
        ("its `time_type` is the time axis's new `datum_type`, its `data_type` "
        "the statement's, `data_dim` the axis count, `samples_regular_intervals` "
        "the axis `regular` flag"),
        ("RETIRED into the data_body model, field by field, per the signature -- "
        "which the team ruled (2026-08-11) is what is intended, over the same "
        "document's section heading (:459) naming `sampled_body` alone. TWO "
        "targets, because the signature routes to two mounts: `data_type` goes "
        "to the STATEMENT unconditionally, while `time_type` / `data_dim` / "
        "`samples_regular_intervals` become an AXIS ENTRY, which mounts on "
        "`subject_statement` when storage_mode is inline and on `sampled_body` "
        "when it is body (did_v2_data_body_model_plan.md:136-137, mutually "
        "exclusive). Recording one mount would drop the other. NOT BUILT: the "
        "fold is gated on the data_body tier (#45, blocked on #32), since "
        "`axes[]`, `datum_type` and `regular` do not exist yet. (data_body plan "
        "AMENDMENT 6, 2026-10-22: the axis is now a `dimension`, and `regular` is "
        "deleted -- the presence of a covariate's `origin` + `spacing` says it.)")),

    # ---- spatial-transcriptomics family: the eight SIGNED PASSTHROUGHS that stood
    # here (Corrected Option C, did_v2_go_forward_class_audit.md:796, signed
    # 2026-09-22 -- each v1 class decided to persist as its own snake_cased copy)
    # are REMOVED, 2026-09-25. The #73 review (jess) replaced that decision:
    # "none of these carry forward into V_eta; they all need to be migrated"
    # (did_v2_spatial_transcriptomics_plan.md item 18). The new decided targets are
    # CURATED in did_v2_migration_targets.json -- one fact, one place -- and this
    # table only transcribes SIGNED lines, so it cannot carry them until the team
    # adds the review's TEAM-SIGN-OFF line (Operating Rule 4). Until then those
    # rows read "decided, unsigned", which is the truth. `geneExpression`
    # DISSOLVES (assay -> method, count_units -> variable, count_type -> the
    # statement's class; item 26) and has no target to record.
}


DECIDED_BY = dc.KIND_DECIDED_BY   # "Decided by"


def _signoff_lines(plan):
    """(line_number, joined_text) for every TEAM-SIGN-OFF paragraph in a plan.

    THE UNIT IS A PARAGRAPH, NOT A LINE. Most sign-offs in this tree fit on one
    physical line, but some -- e.g. the 2026-09-22 spatial_transcriptomics_family
    signature at did_v2_go_forward_class_audit.md:796 -- run to a full paragraph
    with the decision spread across a dozen continuation lines. status_board.py's
    parser already handles that (see status_board.SIGNOFF handling around
    :877-914 and the note about `TEAM-SIGN-OFF [tuning_curve ...]:` being a
    header-line followed by decision text). Reading only the header line here
    made every check_decision_citations fragment for a multi-line sign-off fail,
    even when the fragment is genuinely on the very next line.

    Rule: a paragraph starts at a line-initial `TEAM-SIGN-OFF` and continues
    across non-blank following lines, stopping at the first blank line, the next
    `TEAM-SIGN-OFF` marker, or an obviously-structural line (a markdown table
    row, heading, or list marker), and capped at 40 lines total so a stray
    unterminated paragraph cannot run away. The returned text is the WHOLE
    paragraph joined by spaces, so `fragment in joined` works whether the
    fragment sits on the header line or a continuation.

    HTML comments are stripped first, for the same reason `status_board.py`
    strips them: a plan document that TELLS the team how to sign off carries
    the marker inside a comment, and counting it once let Claude's own
    instruction text validate a citation.
    """
    path = doc_paths.path_for(plan)
    if not os.path.exists(path):
        return []
    with open(path) as fh:
        text = re.sub(r"<!--.*?-->", "", fh.read(), flags=re.DOTALL)
    all_lines = text.splitlines()
    out = []
    # The same two non-signatures status_board.scan_signoff_lines rejects
    # (2026-09-29): a line inside a fenced code block is a QUOTATION, and a
    # `SIGN-OFF SUPERSEDED [tag]` line retires the next `TEAM-SIGN-OFF [tag]` in the
    # document. Neither may validate a citation.
    in_fence = False
    superseded = set()
    for i, ln in enumerate(all_lines, 1):
        s = ln.lstrip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        m_sup = re.match(r"SIGN-OFF SUPERSEDED\s*\[([^\]]+)\]", s)
        if m_sup and not in_fence:
            superseded.add(m_sup.group(1).strip())
            continue
        # A decision a team member makes in conversation is recorded as a line
        # "Decided by <name>, <date> [<tag>]: ..." (CLAUDE.md Operating Rule 4),
        # and a tool reading decision state reads either form. The form is
        # parsed by decision_citations' own parser, so the two readers cannot
        # disagree about what counts as one: a line by someone outside the
        # TEAM, or with no [tag], is not a decision here either.
        m_dec = dc.match_decided_by(s)
        if m_dec and not (m_dec["team"] and m_dec["tag"]):
            continue
        if not (s.startswith("TEAM-SIGN-OFF") or m_dec) or in_fence:
            continue
        if m_dec:
            _tg = m_dec["tag"]
        else:
            m_tag = re.match(r"TEAM-SIGN-OFF\s*\[([^\]]+)\]", s)
            _tg = m_tag.group(1) if m_tag else None
        if _tg and _tg.strip() in superseded:
            superseded.discard(_tg.strip())
            continue
        joined = [ln.rstrip()]
        # Walk continuation lines. `all_lines[i:]` gives us the lines after the
        # 1-indexed header at position i, exactly what we want.
        for j, cont in enumerate(all_lines[i:], start=i + 1):
            stripped = cont.strip()
            if not stripped:
                break
            if stripped.startswith(("TEAM-SIGN-OFF", DECIDED_BY)):
                break
            if stripped[0] in "|#-*":
                break
            joined.append(stripped)
            if len(joined) >= 40:
                break
        out.append((i, " ".join(joined)))
    return out


def check_decision_citations():
    """Verify every transcription above against the document it cites.

    RULE 2 MADE MECHANICAL. Each entry claims a team sign-off says something;
    this opens the document and checks that a line beginning `TEAM-SIGN-OFF`
    contains the quoted fragment. It is the difference between a citation and a
    recollection -- and this repository has already paid for the difference
    twice (a `demo_ndi` grep that could not match, six plan headers denying
    sign-offs they carried).

    Returns (denominator_lines, failures). Failures are fatal for the caller.
    """
    checks, fails = [], []
    for cls, (_reason, plan, frag, _note) in sorted(NO_TARGET_BY_DECISION.items()):
        checks.append(("no-target", cls, plan, frag, None))
    for cls, (_t, plan, frag, mapping, _note) in sorted(
            DECIDED_TARGETS_BY_SIGNOFF.items()):
        checks.append(("decided-target", cls, plan, frag, mapping))

    lines = [f'DENOMINATOR: {len(checks)} transcribed decision(s) checked against {len({c[2] for c in checks})} plan document(s); every one must quote a real TEAM-SIGN-OFF line']
    for kind, cls, plan, frag, mapping in checks:
        path = doc_paths.path_for(plan)
        if not os.path.exists(path):
            fails.append(f"{kind} {cls}: cited document {plan} does not exist")
            continue
        hits = [n for n, ln in _signoff_lines(plan) if frag in ln]
        if not hits:
            fails.append(f"{kind} {cls}: no TEAM-SIGN-OFF line in {plan} contains {frag!r}")
            continue
        # The MAPPING sentence need not be on the sign-off line -- a sign-off
        # routinely approves "the model as written below". It must be in the
        # document, though, or the class mapping is unsourced.
        if mapping is not None:
            with open(path) as fh:
                body = re.sub(r"\s+", " ", fh.read())
            if re.sub(r"\s+", " ", mapping) not in body:
                fails.append(f"{kind} {cls}: {plan} does not contain the mapping sentence "
                             f"{mapping!r}")
                continue
        lines.append(f'  [ok] {kind:<14} {cls:<28} {plan}:{hits[0]}')

    # ---- THE TWO RECORDS RECONCILED, which is the whole reason the tables
    # above survive the signature join at all.
    #
    # The join DERIVES that a class is decided; these tables ALSO carry
    # something it cannot derive -- the TARGET CLASSES a signature names, and
    # the reason a signed row has no target. So they stay. What must not
    # survive is the two records DISAGREEING: a transcription citing document A
    # while the class's own decision citation (tools/decision_citations.py)
    # names only document B means one of them is pointing at the wrong
    # decision. Hand-editing either side into a contradiction is fatal, in the
    # same run, with both citations printed.
    #
    # NOT an error: a transcribed class that cites nothing. Counted, not failed.
    reconciled, uncited = 0, []
    for kind, cls, plan, _frag, _mapping in checks:
        hits = [c for c in dc.decision_for([cls, snake(cls)])["citations"]
                if c["resolved"]]
        if not hits:
            uncited.append(cls)
            continue
        docs = {c["document"] for c in hits}
        if plan not in docs:
            fails.append(
                f"{kind} {cls}: the transcription cites {plan}, but the class's "
                f'decision citation(s) resolve in {", ".join(sorted(docs))}. '
                "Two records of one decision, pointing at different documents "
                "-- fix whichever is wrong; do not keep both.")
            continue
        reconciled += 1
    lines.append(
        f'  DENOMINATOR: {len(checks)} transcription(s) reconciled against the '
        f'classes\' own decision citations -- {reconciled} cite the same '
        f'document, {len(uncited)} cite no decision line (not an error)'
        + (": " + ", ".join(sorted(uncited)) if uncited else ""))
    return lines, fails

# ============================================================================
# THE CITATION JOIN -- governance, DERIVED from each class's own citation.
# ============================================================================
#
# A ledger row is DECIDED when the row's class CITES a decision line that
# exists (tools/decision_citations.py): `CITATIONS[<v1 name or V_eta name>]`
# names a document and a tag, and that document holds an accepted
# `TEAM-SIGN-OFF [tag]` line or a `Decided by <team member>, <date> [<tag>]:` line the tag
# names. Re-derived on every build; nothing here is transcribed.
#
# This REPLACED the decision-FAMILY join on 2026-10-21. The family join went
# row -> the family naming the row -> that family's signature, so a signature
# whose tag named no family reached nothing (47 such lines that day), and every
# row a signed line named but no family claimed read "no signature found".
#
# THREE PROPERTIES, KEPT FROM THE FAMILY JOIN, EACH CHOSEN AGAINST A FAILURE:
#
# 1. IT JOINS ON A RESOLVED CITATION, NEVER ON THE CITATION ALONE. A citation
#    that names no accepted line decides nothing; it is reported as
#    `citation UNRESOLVED`, never as decided.
#
# 2. IT JOINS ON THE ROW'S OWN IDENTITY, NEVER ON WHAT ITS MIGRATOR EMITS. A
#    signature on the time model decides the time model; it says nothing about
#    the class that happens to emit a time anchor.
#
# 3. IT MATCHES EXACTLY, IN BOTH NAMESPACES, AND NORMALISES NOTHING. The row's
#    v1 (camelCase) name and its V_eta class name are each looked up unchanged.
#    Names that match only after normalisation are REPORTED as near misses.


def _normalised(name):
    """CLAUDE.md's own spelling sweep: lowercase, strip underscores.

    Used ONLY to REPORT a near miss. Never to join -- a join on this would make
    `demo_ndi` and `demoNDI` the same class, which is a fact about spelling and
    not about identity.
    """
    return name.lower().replace("_", "")


def citation_for_row(v1_class, veta_class, table=None):
    """The decision state of one ledger row, from its own citations. Pure.

    Returns (decided_by, citations): `decided_by` is the first citation that
    RESOLVES, with which name matched (`matched_on` is `v1_class` or
    `veta_class`), or None; `citations` is every citation, resolved or not.
    """
    d = dc.decision_for([n for n in (v1_class, veta_class) if n], table)
    cites = []
    for c in d["citations"]:
        rec = dict(c)
        rec["matched_on"] = ("v1_class" if c["matched_name"] == v1_class
                             else "veta_class")
        cites.append(rec)
    hit = next((c for c in cites if c["resolved"]), None)
    return hit, cites


# The gap buckets, named so "nothing to see" and "nobody looked" cannot print
# the same way. Every row with no resolved citation carries exactly one.
GAP_CITATION_UNRESOLVED = ("the class cites a decision line that does not "
                           "resolve")
GAP_TARGET_ONLY = ("no citation names this class; a class it EMITS cites a "
                   "decision")
GAP_NOTHING_TO_JOIN = ("no citation names this class, and the row has no V_eta "
                       "class and no target either")
GAP_NO_CITATION = "no decision citation names this class"


def governance_gap(row, table=None):
    """Why no decision is FINDABLE for this row, in ONE named bucket, or None."""
    table = dc.CITATIONS if table is None else table
    if row.get("decided_signoff") or row.get("no_target_signoff") \
            or row.get("decided_by_citation"):
        return None
    if row.get("decision_citations"):
        return GAP_CITATION_UNRESOLVED
    emitted = list(row.get("targets") or []) + list(row.get("decided_targets") or [])
    if any(t in table and dc.decision_for([t], table)["state"] == dc.DECIDED
           for t in emitted):
        return GAP_TARGET_ONLY
    if not row.get("veta_class") and not emitted:
        return GAP_NOTHING_TO_JOIN
    return GAP_NO_CITATION


def citation_join_census(rows, table=None):
    """RULE 5 for the join: what it inspected, what it moved, what it did not."""
    from collections import Counter
    table = dc.CITATIONS if table is None else table
    matched = [r for r in rows if r.get("decided_by_citation")]
    gaps = Counter()
    gap_rows = {}
    for r in rows:
        g = r.get("governance_gap")
        if g:
            gaps[g] += 1
            gap_rows.setdefault(g, []).append(r["v1_class"])
    via = Counter()
    for r in rows:
        if r.get("governance_gap") != GAP_TARGET_ONLY:
            continue
        for t in list(r.get("targets") or []) + list(r.get("decided_targets") or []):
            if t in table:
                via[t] += 1

    row_names = {n for r in rows for n in (r["v1_class"], r.get("veta_class")) if n}
    near = []
    for cited in sorted(table):
        if cited in row_names:
            continue
        for n in sorted(row_names):
            if _normalised(cited) == _normalised(n):
                near.append({"cited_class": cited, "ledger_name": n})
    unmatched = sorted(m for m in table if m not in row_names)
    return {
        "rows_inspected": len(rows),
        "rows_with_a_resolved_citation": len(matched),
        "matched_on": dict(Counter(r["decided_by_citation"]["matched_on"]
                                   for r in matched)),
        "decided_by_document": dict(Counter(
            r["decided_by_citation"]["document"] for r in matched)),
        "unmoved_by_cause": {k: gaps.get(k, 0) for k in (
            GAP_CITATION_UNRESOLVED, GAP_TARGET_ONLY, GAP_NOTHING_TO_JOIN,
            GAP_NO_CITATION)},
        "unmoved_rows_by_cause": {k: sorted(v) for k, v in gap_rows.items()},
        "target_only_reached_via": dict(via.most_common()),
        # A cited class that names no ledger row is NORMAL -- an open V_eta
        # class (`acquisition_epoch`) is cited too. Counted, with the spelling
        # near misses split out.
        "cited_classes_matching_no_ledger_row": len(unmatched),
        "spelling_near_misses": near,
    }



LEDGER_BLURB = (
    "One row per did_v1 SOURCE class, from BOTH v1 writers: the NDI production "
    "templates (read from NDI-matlab `origin/main`, not a lagging feature branch) "
    "AND the vhlab app/calculator classes that appear in real corpora but ship no "
    "NDI template (footprint = a bespoke migrator that consumes them). Post-v1 DID "
    "intermediate classes (zarr, directory, the `*_observation` leaves, ...) are "
    "V_eta TARGETS, not v1 sources, and are excluded."
)


def build_ledger():
    """Return (veta_index, v1_dict, rows) where each row is a dict:
    {v1_class, veta_class|None, disposition, migrator(bool), source(ndi|app), gap(bool)}.
    A `gap` is a v1 class with NO V_eta class and NO bespoke migrator -- unmapped,
    the actionable coverage hole (e.g. classes NDI/main added after V_eta forked)."""
    # THE THIRD CONSUMPTION CHANNEL, read HERE rather than in main() so every
    # caller that builds rows -- the tool, the tests, the board -- reads the
    # same declarations. It cannot promote a row on its own: a failed read
    # leaves the index empty and every rung exactly where it was.
    batch_pass_declarations()
    # THE FOURTH, read in the same place and for the same reason.
    helper_declarations()
    veta = veta_index()
    v1 = v1_classes()
    # D. Every class of the committed NDI ground truth gets a row, even one
    #    the template reads above did not capture (did-schema #522). Matched
    #    ignoring case and underscores, as part C is.
    GROUND_TRUTH_SCAN["added"] = []
    _gt = ground_truth_classes()
    if v1 and _gt:
        _held = {_class_key(c) for c in v1}
        for _c, _src in sorted(_gt.items()):
            if _class_key(_c) not in _held:
                v1[_c] = f"NDI ground truth only ({_src}; no template read by coverage.py)"
                _held.add(_class_key(_c))
                GROUND_TRUTH_SCAN["added"].append(_c)
    migs = migrator_files()
    vz = vzeta_classes()
    tmap = targets_map()
    # THE RENAME JOIN, computed over the WHOLE universe before any row is built
    # (see `rename_target_owner`: uniqueness cannot be accumulated per row).
    RENAME_OWNER.clear()
    RENAME_OWNER.update(rename_target_owner({
        _cn: list((tmap.get(snake(_cn)) or tmap.get(_cn) or {}).get("targets", []))
        for _cn in sorted(v1)}))
    rows = []
    for cn in sorted(v1):
        sn = snake(cn)
        # find its V_eta class: by snake name, else by raw name
        vname = sn if sn in veta else (cn if cn in veta else None)
        mig = bool(cn in migs or sn in migs)
        # emitted V_eta targets: prefer the curated map (real decomposition), else the
        # same-name class (passthrough/rename). Keyed by snake source name.
        tinfo = tmap.get(sn) or tmap.get(cn) or {}
        targets = list(tinfo.get("targets", []))
        carried = list(tinfo.get("carried", []))
        second_pass = list(tinfo.get("second_pass", []))
        how = tinfo.get("how", "")
        tflags = tinfo.get("flags", "")
        # WHERE THE TARGET COLUMN COMES FROM, stated per row instead of implied.
        #
        # This line used to be `targets = [vname]` with the comment
        # "passthrough/rename: same-name class is the target" -- and that is an
        # ASSERTION, not an observation. For 34 of 102 rows there is no curated
        # entry at all, and the fallback rendered every one of them as
        # `X -> X`: indistinguishable from a measured 1:1 migration. Fifteen of
        # those carry a SIGNED decision saying the class becomes something else
        # (filenavigator -> epoch_file_pattern, daqsystem -> acquisition_system,
        # and so on), so the ledger was quietly contradicting the plan documents.
        #
        # It is the same failure already paid for twice here: the old
        # "dissolved (rename/decompose)" label on 32 rows, and chunk (a)'s
        # "all 0-usage, safe to delete". A default that reads as a finding.
        #
        # Three states now, and they are different claims:
        #   emitted      a migrator really emits these (the curated map)
        #   passthrough  no migrator: the document reaches validation UNDER THE
        #                SAME-NAME CLASS. True today, and NOT a statement about
        #                where the class is going.
        #   unknown      no migrator and no same-name class to land on.
        # FOUR states, not three. The first draft of this split had only
        # `passthrough` for "no curated entry", and its own test caught the
        # error immediately: `control_stimulus_ids` HAS a migrator, so labelling
        # it "no migrator; passes through" replaced one false statement with
        # another. A migrator with no curated entry is not a passthrough -- it
        # emits something nobody has written down.
        # FIVE states as of 2026-08-10, and the fifth exists because writing the
        # 28 per-class accounts broke the fourth. A curated entry USED TO mean
        # "we know what a migrator emits" -- so simply describing a class flipped
        # its row to `emitted`, and
        # test_no_passthrough_row_claims_a_migrator_emits_it caught it on the
        # first run, exactly as its docstring predicted ("marking a row emitted
        # because a decision says so ... would make the ledger claim a migration
        # nobody wrote").
        #
        # The two things had been conflated: an entry can record WHAT WILL HAPPEN
        # (a signed decision, in `decided_targets`) without claiming anything is
        # produced today. So an entry that names no `targets` and no
        # `second_pass` is a DECISION, not an emission:
        #   decided      the disposition is recorded and signed; NO migrator
        #                emits it yet. Includes dissolutions and deletions, which
        #                legitimately have no target at all.
        _claims_emission = bool((tinfo or {}).get("targets")
                                or (tinfo or {}).get("second_pass"))
        if tinfo and not _claims_emission:
            target_source = "decided"        # recorded + signed; nothing emits it yet
            targets = []
        elif tinfo:
            target_source = "emitted"        # curated: we know what it emits
        elif mig:
            target_source = "uncurated"      # a migrator runs; its output is unrecorded
            targets = [vname] if vname else []
        elif vname:
            target_source = "passthrough"    # no migrator: lands on the same-name class
            targets = [vname]
        else:
            target_source = "unknown"        # no migrator, nothing to land on
        note = v1[cn]
        source = "app" if str(note).startswith("app-generated") else "ndi"
        nonprod = cn in _NONPROD_CLASSES
        reviewed = (cn in vz or sn in vz or cn in _PRE_ZETA_DISSOLVED)
        # A genuine gap: no V_eta home, no migrator, never reviewed (absent from the
        # V_zeta base), and not test/demo scaffolding. Catches classes NDI added
        # after V_eta forked (ensemble, kilosort_clusters, ...) without false-flagging
        # the many classes the migration reviewed and deliberately dissolved.
        gap = vname is None and not mig and not reviewed and not nonprod
        if vname:
            disp = veta[vname]
        elif gap:
            disp = "UNMAPPED (needs a V_eta home)"
        elif cn in _PRE_ZETA_DISSOLVED:
            disp = "dissolved → " + _PRE_ZETA_DISSOLVED[cn]
        elif nonprod:
            disp = "test/demo fixture (non-production)"
        elif mig:
            # No V_eta class, but a bespoke migrator CONSUMES this class -- the
            # documents are transformed into other classes and the source schema is
            # deliberately phase-8 deleted. Genuinely accounted for; the migrator is
            # the evidence (treatment, virus_injection, image_stack, subject_group...).
            disp = "consumed by migrator (no tombstone)"
        else:
            # No V_eta class AND no migrator, but present in the V_zeta base -- so the
            # migration SAW this class at some point. That is ALL we know: nothing
            # here says the documents went anywhere.
            #
            # This used to read "dissolved (rename/decompose)" for both this case and
            # the `mig` case above, which asserted a deliberate decision from the mere
            # absence of evidence and turned an unknown into a reassuring claim. It
            # was wrong at least twice: `imageCollection` (no class, no migrator, and
            # `image.imageCollection_id` still points at it) and `subjectmeasurement`
            # (still actively written by four NDI emitters). Both read as
            # accounted-for while in fact having nowhere to go.
            #
            # The honest label names the evidence, not a conclusion. Promote a row out
            # of this state by recording WHERE the class went -- in _PRE_ZETA_DISSOLVED
            # with a verification note -- or by giving it a home or a migrator.
            disp = "no V_eta home, no migrator -- UNVERIFIED"

        # ---- decided targets: the curated file, PLUS the signed transcriptions
        # ONE FACT, ONE PLACE. `did_v2_migration_targets.json` is the curated
        # home for `decided_targets`; the table above fills rows it never got.
        # If both ever name the same class the ledger stops rather than picking
        # one -- two records of one fact that agree by coincidence is the
        # binding-strength defect this repository already has open (#32), and
        # it is not worth reproducing for a target list.
        curated_decided = list((tinfo or {}).get("decided_targets") or [])
        # ---- THE ANSWER SINK, added 2026-08-13 -------------------------------
        # The confirm sheet asks 69 classes "is what the migrator ALREADY emits
        # the answer we want?" and until today a YES had nowhere to go. The two
        # existing keys both mean something else: `targets` is GENERATED from the
        # call graph and cannot be hand-set, and `decided_targets` is defined by
        # the map's own header as "a signed decision NO MIGRATOR IMPLEMENTS YET"
        # -- the exact opposite of a confirmed emission. So five classes signed
        # on 2026-08-13 stayed at stage 1 with rung 2 reading `not measured`,
        # and every other answered row would have done the same.
        #
        # `confirmed_targets` is that sink, and it is a THIRD key rather than a
        # reuse of `decided_targets` on purpose: collapsing "already right" into
        # "still owed" would make the ladder report finished work as a gap, and
        # this repository has paid for exactly that kind of conflation before.
        #
        # IT IS NOT A FREE PASS. The confirmed set is fed through the SAME rung 2
        # and rung 3 machinery as any other decided set -- so if a migrator later
        # stops emitting one of these classes, rung 3 goes `no` and the stale
        # confirmation becomes visible instead of silently standing.
        confirmed = (tinfo or {}).get("confirmed_targets") or {}
        confirmed_list = list(confirmed.get("targets") or [])
        signed = DECIDED_TARGETS_BY_SIGNOFF.get(cn) or \
            DECIDED_TARGETS_BY_SIGNOFF.get(sn)
        decided_cite = None
        if confirmed_list and (curated_decided or signed):
            raise SystemExit(
                f"coverage: `{cn}` carries BOTH `confirmed_targets` and a "
                "decided-target record. `confirmed_targets` means the EMITTED "
                "set is the end state; `decided_targets` means a signed "
                "decision no migrator implements yet. A class cannot be both -- "
                "delete whichever is wrong.")
        if signed and curated_decided:
            raise SystemExit(
                f"coverage: `{cn}` has decided_targets in BOTH "
                f"did_v2_migration_targets.json ({curated_decided}) and "
                f"DECIDED_TARGETS_BY_SIGNOFF ({signed[0]}). One fact, one place -- "
                "delete whichever is the copy.")
        if signed:
            decided_targets = list(signed[0])
            decided_source = "signoff_transcription"
            decided_cite = {"document": signed[1], "signoff_fragment": signed[2],
                            "mapping_fragment": signed[3], "account": signed[4]}
        elif confirmed_list:
            decided_targets = confirmed_list
            decided_source = "confirmed_emission"
            # `decided_cite` STAYS None, and that is load-bearing rather than an
            # omission: this field becomes the row's GOVERNANCE citation, and a
            # confirmation of a target set is not a signature. Setting it here
            # overrode the family-derived citation on all five confirmed rows,
            # leaving them `signed` while citing a document-less record --
            # caught by test_every_signed_row_cites_a_real_team_signoff. The
            # confirmation's own provenance lives in the map beside the
            # confirmed set, where it describes what it actually is.
        else:
            decided_targets = curated_decided
            decided_source = "curated_targets_file" if curated_decided else None

        # ---- why the DECIDED state names no target, stated rather than inferred
        #
        # This is a fact about the DECISION, not about today's emission, and the
        # first draft of it conflated the two: it only looked at the table when
        # a row had no targets at all, so `binaryseries_parameters` -- signed
        # "folds into the data_body model and is retired", but emitting itself
        # through a guarded passthrough today -- recorded no reason at all. Its
        # own test caught that on the first run. What a migrator emits today and
        # what the team signed are different columns; a recorded dissolution
        # governs the second one whatever the first says.
        no_target_cite, no_target_account = None, None
        entry = NO_TARGET_BY_DECISION.get(cn) or NO_TARGET_BY_DECISION.get(sn)
        carried_row = CARRIED_AS_V1_ROWS.get(cn) or CARRIED_AS_V1_ROWS.get(sn)
        if entry:
            no_target_reason, plan, frag, no_target_account = entry
            no_target_cite = {"document": plan, "signoff_fragment": frag}
        elif carried_row and not (targets or decided_targets):
            # [the carry register lists v1 passthroughs] (Jess Haley,
            # 2026-12-15): carried whole as v1 by an `awaiting_home` carry row.
            # NOT a settled passthrough ([generic migration means every class
            # is settled]) and not an unrecorded gap: the row says why. It
            # names no target, so rungs 2 and 3 stay unmeasured; no rung is
            # `n/a` for it. Its verdict (not done / deferred) is
            # `carried_whole_as_v1`.
            no_target_reason = NO_TARGET_CARRIED
            no_target_account = "CARRIED WHOLE AS v1 (%s, kind awaiting_home): %s." % (
                carried_row["id"],
                str(carried_row.get("home") or "no v2 home yet").rstrip("."))
        elif decided_targets and (target_keys(decided_targets, veta)
                                  == target_keys([cn if cn in veta else vname], veta)):
            # Its decided target IS itself: a deliberate passthrough, which is
            # neither a dissolution nor a gap. Downstream consumers strip a
            # self-target (`open_class_state` does, correctly -- a passthrough
            # is not build evidence), so without this the row would arrive at
            # the board looking blank.
            no_target_reason = NO_TARGET_PASSTHROUGH
        elif targets or second_pass or decided_targets:
            no_target_reason = None
        elif nonprod or cn in _PRE_ZETA_DISSOLVED:
            # Not a gap in the DECISION record: test scaffolding and pre-V_zeta
            # dissolutions carry their own honest label in the `disposition`
            # column. Flagging them here would drown the rows really missing a
            # target. An UNMAPPED row is NOT excused -- `unmapped` says nobody
            # gave it a home, which is precisely a missing decision.
            no_target_reason = None
        else:
            no_target_reason = NO_TARGET_UNRECORDED
        # NO REGISTRY ROW (did-schema #522): nothing in
        # did_v2_migration_decisions.json says what happens to this class. A
        # reason recorded elsewhere (a carry row, a signed dissolution) stands;
        # with none, the row is a gap, test scaffolding included.
        registry_row = bool(tinfo)
        if not registry_row and no_target_reason is None:
            no_target_reason = NO_TARGET_UNRECORDED

        # ---- build state, SPLIT. Schema and migrator are different halves and
        # a single flag reads as neither. The authored `flags` prose says
        # "DECIDED AND SIGNED, BUILD NOT DONE" on 8 rows -- true of the
        # migrator, and false of the schema for 3 of them (`app`'s `software`
        # is built and shipping). A reader acting on the undifferentiated
        # sentence re-authors schema that already exists.
        #
        # CORRECTED 2026-08-17: "true of the migrator" IS NOT TRUE OF `app`,
        # and that is the example this comment leads with. `app`'s migrator
        # half is done -- `+migrators_j/private/jSoftwareFromApp.m` folds it
        # into a `software` entity at six call sites -- and it read as
        # outstanding because all three consumption channels ask about a NAME
        # and that helper is named after neither the source nor the target.
        # The SPLIT this comment argues for is unaffected and is the reason the
        # error was findable at all; what was wrong was the assumption that the
        # migrator half is the reliable one. It was the schema half that
        # happened to be right about `app`. See `helper_declarations()`.
        _named = list(decided_targets)
        # THE THIRD CONSUMPTION CHANNEL, carried as its own two fields so the
        # credit is never mistaken for a per-class migrator's. `_consumers` is
        # every batch post-pass DECLARING it reads this class; `_emits` is only
        # the ATTRIBUTED emissions -- an `UNATTRIBUTED` line and the `nothing`
        # form contribute an empty list, deliberately.
        # `targets` is what the DERIVATION could read. A row may also carry
        # `unread_targets` -- classes it provably emits whose names the walker
        # cannot resolve (a struct field carried across two files), authored
        # with a citation. Rung 3 asks whether the migrator EMITS the decided
        # classes, and those are emitted; excluding them would fail the rung for
        # a limitation of the reader rather than a fact about the migrator.
        _unread = list(((tinfo or {}).get("unread_targets") or {}).get("targets")
                       or [])
        _emitted_known = set(targets) | set(_unread)
        # Compared by TARGET KEY, never by string (see `target_key`): a
        # migrator emitting `observation + intensity` emits the decided
        # `intensity_observation`; the two are one target spelled twice.
        def _K(ts):
            return target_keys(ts, veta)
        _named_k = _K(_named)
        _known_k = _K(_emitted_known)
        _targets_k = _K(targets)
        _bp = batch_pass_entries(cn, vname)
        # The rename spelling, added last so it can only ADD a pass, never
        # displace one already matched by a direct spelling.
        for _re in rename_entries(cn):
            if _re["pass"] not in {x["pass"] for x in _bp}:
                _bp.append(_re)
        _bp_targets = sorted({t for e in _bp for t in e["targets"]})
        _bp_k = _K(_bp_targets)
        # THE FOURTH CHANNEL, carried apart from the third for the same reason
        # the third is carried apart from the first: a reader must be able to
        # tell WHICH mechanism earned the rung. A batch post-pass runs once
        # over the whole corpus; a shared helper runs inside a migrator that
        # is named after some OTHER class. Summing them would hide the `app`
        # shape, which is the shape this channel exists to surface.
        _hp = helper_entries(cn, vname)
        _hp_targets = sorted({t for e in _hp for t in e["targets"]})
        _hp_k = _K(_hp_targets)
        _eb = tinfo.get("emitted_by")
        build_state = {
            "schema_targets_named": len(_named),
            # A target retired by the 2026-10-08 composition (signed) is built when
            # what replaced it is (`time_observation` -> `observation` + `time`,
            # `software` -> `entity`): the decision names a shape, and the shape
            # is now spelled as a direction plus a mixin, or an entity type.
            "schema_targets_built": sorted(t for t in _named if _target_built(t, veta)),
            "schema_targets_missing": sorted(t for t in _named if not _target_built(t, veta)),
            # A migrator implements the decision only when it EMITS the decided
            # class. Emitting the source class back out is a passthrough.
            "migrator_emits_decided_targets": bool(
                _named and _named_k <= _known_k),
            "has_per_class_migrator": mig,
            "batch_pass_consumers": [e["pass"] for e in _bp],
            "batch_pass_emits": {e["pass"]: e["targets"] for e in _bp
                                 if e["targets"]},
            "batch_pass_emits_decided_targets": bool(
                _named and not _named_k <= _targets_k
                and _named_k <= (_targets_k | _bp_k)),
            "helper_consumers": [e["helper"] for e in _hp],
            "helper_emits": {e["helper"]: e["targets"] for e in _hp
                             if e["targets"]},
            # Credit only where the decided set is NOT already satisfied by the
            # per-class migrator, so a row cannot be credited twice and the
            # rollup's "rows this channel moved" stays a true count.
            "helper_emits_decided_targets": bool(
                _named
                and not _named_k <= _known_k
                and _named_k <= (_known_k | _bp_k | _hp_k)),
            # THE FIRST EMISSION SHAPE OF ROW 107, and the last to get a home.
            # A SUPERCLASS-ONLY v1 class has no documents of its own -- its
            # content rides as a BLOCK on another class's document -- so no
            # migrator can ever be named after it, and rung 3's question is
            # unanswerable in the form it asks. `filter` is the case: its fold
            # is real and tested, carried by `pyraview`'s migrator.
            #
            # AUTHORED, NOT DERIVED, AND DELIBERATELY SO. The derivation was
            # measured and does not exist: 9 rows have a decided target that
            # some other row's migrator emits, and 8 of them name a SHARED
            # target (`sampled_body` has 6 emitters, `subject` 5) where the
            # standing attribution limit forbids any conclusion. Inferring
            # would credit 8 rows on no evidence to reach the 1 that deserves
            # it. So the map states the emitter by name, with its citation, the
            # same way `_EDGE_REFERENT_UNIQUE` is declared rather than derived.
            "emitted_by_migrator": (_eb or {}).get("migrator"),
            "emitted_by_targets": sorted((_eb or {}).get("targets") or []),
            # THE UNION HERE IS DELIBERATELY NARROWER THAN THE BATCH-PASS ONE
            # ABOVE, and the first draft got it wrong by copying that line: it
            # left `_bp_targets` in, so a class covered by a BATCH PASS also
            # set this flag. The rung was unaffected (the batch branch is
            # evaluated first) which is exactly why it would have gone
            # unnoticed -- a flag that lies while the behaviour looks right.
            # Caught by `test_only_rows_with_an_authored_emitted_by_are_credited`.
            "emitted_by_emits_decided_targets": bool(
                _eb and _named and not _named_k <= _targets_k
                and _named_k <= (_targets_k
                                 | _K((_eb or {}).get("targets") or []))),
        }

        rows.append({
            "v1_class": cn,
            "veta_class": vname,
            "disposition": disp,
            "migrator": mig,
            "source": source,
            "nonprod": nonprod,
            "gap": gap,
            "targets": targets,
            # The DECIDED target, carried separately so it can never be mistaken
            # for an emitted one. `targets` means "a migrator produces this";
            # this means "the team signed that it will". The viewer renders them
            # in different voices for that reason.
            "decided_targets": decided_targets,
            "decided_targets_source": decided_source,
            "decided_signoff": decided_cite,
            "target_source": target_source,
            "no_target_reason": no_target_reason,
            "no_target_reason_label": NO_TARGET_REASON_LABEL.get(no_target_reason),
            "no_target_account": no_target_account,
            "no_target_signoff": no_target_cite,
            "target_gap": no_target_reason == NO_TARGET_UNRECORDED,
            "registry_row": registry_row,
            "build_state": build_state,
            "carried": carried,
            "second_pass": second_pass,
            "how": how,
            "target_flags": tflags,
            # [the carry register lists v1 passthroughs] (Jess Haley, 2026-12-15):
            # carried whole as v1 by an `awaiting_home` carry row, and whether
            # that is `not done` (a corpus holds it) or `deferred` (none does)
            "carried_whole_as_v1": (carried_whole_as_v1(cn, _CENSUS)
                                    or carried_whole_as_v1(sn, _CENSUS)),
        })
    # THE DERIVED COLUMNS, added last because they read the finished row. Each
    # is a function of fields already on that row -- there is no list here to
    # hand-set and nothing to override any of them with.
    #
    # ORDER IS LOAD-BEARING: the citation join fills `decided_by_citation`, the
    # gap bucket reads it, `governance_state` reads both, and the completion
    # ladder reads NONE of them. That last clause is the restructure of
    # 2026-08-12 in one line -- a decision can no longer cap a build stage.
    for r in rows:
        hit, cites = citation_for_row(r["v1_class"], r["veta_class"])
        r["decided_by_citation"] = hit
        r["decision_citations"] = cites
        r["governance_gap"] = governance_gap(r)
        r["governance"] = governance_state(r)
        r["stage"] = stage_ladder(r, CORPUS_SCAN)
        r["stage"]["registry_row"] = r["registry_row"]
    # sanity: every named target class should exist in the built V_eta schema
    unknown = sorted({t for r in rows
                      for t in (r["targets"] + r["second_pass"] + r["decided_targets"])
                      if not _target_built(t, veta)})
    if unknown:
        print("  WARNING: target classes not in V_eta schema: " + ", ".join(unknown))
    return veta, v1, rows


# ============================================================================
# TWO QUANTITIES, NEVER SUMMED: what a class has BUILT, and whether we can
# PROVE the team agreed to it.
# ============================================================================
#
# THE DESIGN ERROR THIS REPLACES, stated plainly because it was expensive.
# Until 2026-08-12 there was ONE ladder and its first rung was `disposition
# DECIDED`. Every completion rung was gated behind it, so a class with a
# working migrator reported stage 0 whenever no sign-off could be machine-found
# for it. That measures our BOOKKEEPING and renders it as the migration's
# progress -- 95 of 102 rows read "stage 0" while 86 of them had a migrator
# consuming their documents. It is the reassuring-direction error inverted:
# the number was pessimistic, and a pessimistic number that nobody can act on
# is just as useless as an optimistic one.
#
# DECIDEDNESS AND BUILTNESS ARE ORTHOGONAL. A migrator exists or does not,
# whatever any document says; a signature exists or does not, whatever any
# migrator does. So:
#
#   `stage`       THE COMPLETION LADDER. What has been BUILT for this class,
#                 rungs 1..4, strictly ordered among themselves. Governance
#                 cannot cap it.
#   `governance`  A FLAG BESIDE IT, never in the chain: can this tool find the
#                 team's signature for this class's disposition? Its states are
#                 about the RECORD, and none of them is progress.
#
# The two are printed as two columns and must never be added together. A class
# can be fully built and unsigned (`valid_interval` was, in this repository's
# own words: BUILT AHEAD OF THE DECISION) or signed and unbuilt (most of the
# decided families). Those are different problems for different people.
#
# THE COMPLETION LADDER IS DERIVED. Never hand-set, never overridable by a list
# beside a paragraph. Every boundary below reads a field that already exists on
# the row, and the `why` string on each rung names the field it read, so a stage
# can be audited without reading this file.
#
# FOUR STATES PER RUNG, NOT TWO. This is the whole design, and it is the
# difference between an instrument and a reassurance:
#
#   yes           the evidence is on the row
#   no            POSITIVE evidence the rung is not met (a target named and not
#                 built; a migrator that does not emit what was decided)
#   n/a           the rung cannot apply, and a SIGNED line says why (a class
#                 signed to dissolve has no target class to build)
#   not measured  this tool cannot see the answer. NOT a `no`.
#
# `not measured` exists because of operating rule 3, and it is why rung 4 reads
# `not measured` on every row in a run with no corpus report rather than `no`:
# "no corpus proved it" and "nobody looked" are different facts.
#
# THE RUNG ORDER, AND THE ONE PLACE IT IS A JUDGEMENT CALL. Rung 3 (the
# migrator emits the decided targets) genuinely requires both rung 1 (something
# consumes the class) and rung 2 (the target classes exist), so it sits above
# both. Rungs 1 and 2 do not imply each other in either direction -- a schema
# can be built before its migrator and a migrator can run before its target is
# named -- so their order is a TIE, and it is broken toward the rung that is
# FULLY MEASURED. `a migrator CONSUMES it` has an answer on all 102 rows (86
# yes, 16 no); `target classes EXIST` reads `not measured` on 74, because no
# target is recorded for them. Putting the unmeasured rung first would cap 74
# rows below a fact this tool knows for certain, which is the burial this
# restructure exists to end. The tie-break is stated here so it is a choice on
# the record rather than an accident of declaration order.
#
# THE ANTI-VACUITY RULE. A rung is `yes` only on evidence PRESENT, never on an
# empty list. `schema_targets_missing == []` is TRUE for all 102 rows, and for
# 77 of them it is true because no target was ever named -- an empty list
# reading as "everything is built". The targets rung therefore requires
# `schema_targets_named > 0` as well, which is why it is satisfied by 25 rows
# and not by 102. The same trap is what `_no_target_cell` above was written to
# close one column over.
STAGE_NAMES = {
    0: "source identified",
    1: "a migrator CONSUMES it",
    2: "its decided target classes EXIST in the build",
    3: "the migrator emits THE DECIDED targets",
    4: "CORPUS-PROVEN",
}
COMPLETION_RUNGS = (1, 2, 3, 4)
S_YES = "yes"
S_NO = "no"
S_NA = "n/a"
S_NOT_MEASURED = "not measured"
# States that let the ladder continue upward. `not measured` deliberately does
# NOT: a class cannot be reported as having climbed past a rung nobody read.
_STAGE_PASSING = (S_YES, S_NA)


class StageDataError(Exception):
    """A row whose fields cannot carry the classifier.

    Raised, caught, and REPORTED as an unclassifiable row -- never swallowed.
    A row that cannot be placed is the one row a reader most needs to see, and
    dropping it would shrink the denominator silently, which is the failure
    mode operating rule 5 exists for.
    """


_MISSING = object()


def _need(row, key, kinds):
    val = row.get(key, _MISSING)
    if val is _MISSING:
        raise StageDataError(f"row has no `{key}` field")
    if not isinstance(val, kinds):
        raise StageDataError(
            f"`{key}` is {type(val).__name__}, expected "
            + "/".join(k.__name__ for k in (kinds if isinstance(kinds, tuple) else (kinds,))))
    return val


# ---------------------------------------------------------------------------
# GOVERNANCE -- a FLAG, not a rung. Nothing here may cap a completion stage.
# ---------------------------------------------------------------------------
G_SIGNED = dc.DECIDED                     # "decided"
G_DISPUTED = "DISPUTED"
G_UNSIGNED = "citation UNRESOLVED"
G_NOT_FOUND = dc.PROPOSED                 # "proposed (not decided)"

# The order matters and is asserted by a test: DISPUTED outranks a derived
# citation. `ngrid` cites the signed `[image / ngrid]` line AND
# carries a transcription saying `did_v2_image_model_plan.md` states two
# incompatible dispositions. Letting the citation join answer first would erase a
# recorded contradiction with a lookup -- the disagreement is the finding.
GOVERNANCE_STATES = (G_SIGNED, G_DISPUTED, G_UNSIGNED, G_NOT_FOUND)


def governance_state(row):
    """Is this class DECIDED -- does it cite a decision line? A flag, not progress.

    NONE OF THESE FOUR STATES IS AN ACHIEVEMENT AND NONE OF THEM IS A STAGE.
    `decided` says the decision line is findable, not that anything was built;
    `proposed (not decided)` says no citation of this class resolves -- which
    is what Operating Rule 4 calls anything the team has not decided.

    Two independent sources, in this order:
      1. a CHECKED TRANSCRIPTION on the row (`DECIDED_TARGETS_BY_SIGNOFF` /
         `NO_TARGET_BY_DECISION`), re-verified against its document on every
         build by check_decision_citations();
      2. the class's own DECISION CITATION (tools/decision_citations.py),
         resolved against the cited document on every build.
    """
    reason = row.get("no_target_reason")
    if reason == NO_TARGET_DISPUTED:
        doc = (row.get("no_target_signoff") or {}).get("document", "?")
        return {"state": G_DISPUTED, "signoff": row.get("no_target_signoff"),
                "why": (f"the transcription on this row says `{doc}` states two "
                        "incompatible dispositions. POSITIVE evidence that the "
                        "record disagrees with itself -- not an absence")}
    cite = row.get("decided_signoff") or row.get("no_target_signoff")
    if cite:
        doc = cite.get("document", "?")
        return {"state": G_SIGNED, "signoff": cite,
                "why": (f"a decision line in `{doc}` is transcribed onto this "
                        "row and re-checked against that document by "
                        "check_decision_citations() on every ledger build")}
    hit = row.get("decided_by_citation")
    if hit:
        return {"state": G_SIGNED, "signoff": hit,
                "why": ("the class cites `{}` [{}] (as `{}`), which resolves to "
                        "the {} line at `{}`:{}. Re-resolved on every build "
                        "(tools/decision_citations.py)").format(
                            hit["document"], hit["tag"], hit["matched_name"],
                            hit["kind"], hit["document"], hit["line"])}
    gap = row.get("governance_gap")
    if gap == GAP_CITATION_UNRESOLVED:
        bad = row.get("decision_citations") or []
        return {"state": G_UNSIGNED, "signoff": None,
                "why": ("the class cites "
                        + "; ".join("`{}` [{}]: {}".format(c["document"], c["tag"],
                                                         c["why"]) for c in bad)
                        + ". A citation that names no decision line decides "
                          "nothing")}
    claim = row.get("decided_targets_source") == "curated_targets_file"
    extra = ("; did_v2_migration_targets.json DOES claim a signed decision for "
             "this class (`decided_targets`), but that claim is authored and "
             "UNCHECKED" if claim else "")
    return {"state": G_NOT_FOUND, "signoff": None,
            "why": ((gap or GAP_NO_CITATION) + ". Proposed (not decided): no "
                    "decision line is cited for this class. If one exists, the "
                    "class should cite it in tools/decision_citations.py" + extra)}


def _rung_targets_built(row):
    """Named target classes, all present in the built V_eta set."""
    bs = _need(row, "build_state", dict)
    named = _need(bs, "schema_targets_named", int)
    missing = _need(bs, "schema_targets_missing", list)
    if named > 0:
        if missing:
            return S_NO, ("`build_state.schema_targets_missing` names "
                          + ", ".join(f"`{t}`" for t in missing)
                          + f" -- {len(missing)} of {named} decided target class(es) "
                          "are absent from the built V_eta set")
        return S_YES, (f"all {named} decided target class(es) are present in the "
                       "built V_eta set (`build_state.schema_targets_missing` is "
                       "empty AND `schema_targets_named` is non-zero)")
    if row.get("no_target_reason") == NO_TARGET_DISSOLVED:
        doc = (row.get("no_target_signoff") or {}).get("document", "?")
        return S_NA, (f"signed to DISSOLVE in `{doc}`: there is no target class "
                      "to build, so the rung cannot apply")
    if _carried_as_v1_row(row):
        doc = (row.get("no_target_signoff") or {}).get("document", "?")
        return S_NA, (f"decided in `{doc}` to be CARRIED WHOLE AS v1: there is no "
                      "v2 target class to build, so the rung cannot apply")
    return S_NOT_MEASURED, (
        "`build_state.schema_targets_named` is 0 -- no target class is named for "
        "this row, so there is nothing to look for in the built set. This is NOT "
        "'all targets present': an empty `schema_targets_missing` is empty here "
        "because the question was never asked")


def _rung_consumed(row):
    """Something in the migration consumes documents of this class."""
    bs = _need(row, "build_state", dict)
    if _need(bs, "has_per_class_migrator", bool):
        return S_YES, ("`build_state.has_per_class_migrator` -- a per-class "
                       "migrator file named after this class exists in one of the "
                       "three convert packages")
    sp = _need(row, "second_pass", list)
    if sp:
        return S_YES, ("no per-class migrator, but `second_pass` records "
                       + ", ".join(f"`{t}`" for t in sp)
                       + " minted for this class in the NDI second pass")
    # THE THIRD CHANNEL. A DID BATCH POST-PASS (+did2/+convert) is neither a
    # per-class migrator file nor an NDI second-pass mint, and until row 107
    # this function had no field to read for it -- `generic_file` is folded by
    # `foldGenericFiles` and reported `no`. The credit is DECLARED by the pass,
    # not grepped: a bare name sweep over the convert package matches `base` in
    # 9 of the 9 passes and `app` in universalRenames, which is noise a stage
    # cannot be built on. The `why` names the pass, so a reader can always see
    # that this rung was climbed by a batch pass rather than by a migrator.
    consumers = _need(bs, "batch_pass_consumers", list)
    if consumers:
        return S_YES, ("no per-class migrator and no `second_pass` entry, but "
                       "`build_state.batch_pass_consumers` records the DID "
                       "BATCH POST-PASS(es) "
                       + ", ".join(f"`did2.convert.{p}`" for p in consumers)
                       + " DECLARING that they consume this class")
    # THE FOURTH CHANNEL. A SHARED HELPER (+migrators_j/private) runs inside a
    # migrator named after some OTHER class, so it is invisible to all three
    # questions above -- every one of which asks about a NAME. `app` read `no`
    # here while `jSoftwareFromApp` folded it at six call sites. Declared, not
    # derived: a call-graph walk was written and rejected because it credits
    # `valid_interval`, whose mint site sits behind a guard that is off by team
    # decision. Reachability cannot see dormancy; a declaration states it.
    helpers = _need(bs, "helper_consumers", list)
    if helpers:
        return S_YES, ("no per-class migrator, no `second_pass` entry and no "
                       "batch post-pass, but `build_state.helper_consumers` "
                       "records the SHARED HELPER(s) "
                       + ", ".join(f"`{h}`" for h in helpers)
                       + " DECLARING that they consume this class")
    # THE FIFTH CHANNEL. A SUPERCLASS-ONLY class has no document of its own:
    # its block rides on another class's document, and that class's migrator
    # reads it. Until 2026-10-27 a superclass block migrator named after the
    # class (+migrators/filter.m) answered this rung; [unreached superclass
    # migrators deleted] (Jess Haley, 2026-10-27) removed it, and the block is
    # now read raw by the migrator the target map's authored `emitted_by` names.
    # `.get`, as in _rung_emits_decided: the channel is authored and optional.
    eb = bs.get("emitted_by_migrator")
    if eb:
        return S_YES, ("no per-class migrator, no `second_pass` entry, no "
                       "batch post-pass and no shared helper, but the class is "
                       "SUPERCLASS-ONLY and the target map's authored "
                       "`emitted_by` names `" + str(eb) + "`, whose migrator "
                       "reads its block")
    s = BATCH_PASS_SCAN
    if not s["measured"]:
        unread = (" The batch post-pass declarations were NOT READ in this run "
                  "(" + str(s["why"]) + "), so a class consumed only by one "
                  "still reads `no` here -- an UNDERSTATEMENT, not a "
                  "measurement.")
    elif s["missing"]:
        unread = (" " + str(len(s["missing"])) + " pass(es) in the derived "
                  "chain carry NO DECLARATION (" + ", ".join(s["missing"])
                  + "), so a class consumed only by one of those is not "
                  "measured here.")
    else:
        unread = (" All " + str(s["chain_size"]) + " batch post-pass(es) in "
                  "the derived chain were read and none declares this class.")
    return S_NO, ("neither `build_state.has_per_class_migrator`, a "
                  "`second_pass` entry, nor a batch post-pass declaring it."
                  + unread)


def _rung_emits_decided(row):
    """The migrator emits the classes the decision names."""
    bs = _need(row, "build_state", dict)
    named = _need(bs, "schema_targets_named", int)
    if named > 0:
        if _need(bs, "migrator_emits_decided_targets", bool):
            return S_YES, ("`build_state.migrator_emits_decided_targets` -- every "
                           "decided target class is among the classes the "
                           "generated target map records this migrator emitting")
        want = row.get("decided_targets") or []
        have = row.get("targets") or []
        # THE SECOND AND THIRD EMISSION SHAPES OF ROW 107, and the reason this
        # branch sits BELOW the migrator one: a per-class migrator that already
        # emits the decided target needs no help, and reading the declaration
        # first would attribute a migrator's work to a batch pass.
        if _need(bs, "batch_pass_emits_decided_targets", bool):
            em = _need(bs, "batch_pass_emits", dict)
            return S_YES, (
                "the migrator named after this class does not emit the decided "
                "target(s), but `build_state.batch_pass_emits` records the DID "
                "BATCH POST-PASS(es) "
                + "; ".join(f"`did2.convert.{p}` -> "
                            + ", ".join(f"`{t}`" for t in sorted(ts))
                            for p, ts in sorted(em.items()))
                + " DECLARING the emission. A declared emission is a fact about "
                  "code the pass's own header states; it is NOT a corpus proof")
        # SHAPE (1): a SUPERCLASS-ONLY class, whose fold is carried by the
        # migrator of the class its block rides on. Last in the order for the
        # same reason as the batch-pass branch: it may not shadow work the
        # class's own migrator does.
        # `.get`, NOT `_need`, and the distinction is the shape rule this file
        # enforces everywhere else. `_need` says "this key must exist or the row
        # is malformed", which is right for the fields every row carries. This
        # channel is AUTHORED and OPTIONAL: 101 of 102 rows have no `emitted_by`,
        # so demanding the key would declare every one of them malformed and
        # force every constructed row in every test to carry a key meaning "no".
        # It did exactly that on first write -- three batch-pass tests went red
        # with an EMPTY ladder, because the raise made the row unclassifiable.
        if bs.get("emitted_by_emits_decided_targets"):
            return S_YES, (
                "no migrator can be named after this class -- it is "
                "SUPERCLASS-ONLY and its content rides as a block on another "
                "class's document -- and the target map DECLARES the emission "
                "carried by `"
                + str(bs.get("emitted_by_migrator"))
                + "`'s migrator: "
                + ", ".join(f"`{t}`" for t in (bs.get("emitted_by_targets") or []))
                + ". Authored with its citation, not inferred: 8 of the 9 rows "
                  "whose decided target another migrator emits name a SHARED "
                  "target, where nothing is attributable. NOT a corpus proof")
        # SHAPE (4): a SHARED HELPER. Last, with the other two, and for the
        # same reason -- it may not shadow the class's own migrator.
        if _need(bs, "helper_emits_decided_targets", bool):
            em = _need(bs, "helper_emits", dict)
            return S_YES, (
                "the migrator named after this class does not emit the decided "
                "target(s) -- there is no migrator named after it -- but "
                "`build_state.helper_emits` records the SHARED HELPER(s) "
                + "; ".join(f"`{h}` -> " + ", ".join(f"`{t}`" for t in sorted(ts))
                            for h, ts in sorted(em.items()))
                + " DECLARING the emission. Declared, not derived: a call-graph "
                  "walk credits `valid_interval` from a mint site behind a guard "
                  "that is OFF by team decision. NOT a corpus proof")
        hs = HELPER_SCAN
        if not hs["measured"]:
            hunread = (" The shared-helper declarations were NOT READ in this "
                       "run (" + str(hs["why"]) + "), so a target emitted only "
                       "by a helper still reads `no` -- an UNDERSTATEMENT.")
        else:
            hunread = (" %d of %d shared helper(s) declare; %d MINT a document "
                       "while declaring nothing (%s), so a target emitted only "
                       "by one of those is not measured here."
                       % (len(hs["declared"]), hs["candidates"],
                          len(hs["minting_undeclared"]),
                          ", ".join(hs["minting_undeclared"]) or "none"))
        return S_NO, ("the decided target(s) "
                      + ", ".join(f"`{t}`" for t in want)
                      + " are not all among what the migrator emits today ("
                      + (", ".join(f"`{t}`" for t in have) if have else "nothing")
                      + ")"
                      + (", nor among what any batch post-pass declares it emits"
                         if _need(bs, "batch_pass_consumers", list) else "")
                      + "." + hunread)
    if row.get("no_target_reason") == NO_TARGET_DISSOLVED:
        doc = (row.get("no_target_signoff") or {}).get("document", "?")
        return S_NA, (f"signed to DISSOLVE in `{doc}`: no target class is decided, "
                      "so there is no emission to check")
    if _carried_as_v1_row(row):
        doc = (row.get("no_target_signoff") or {}).get("document", "?")
        return S_NA, (f"decided in `{doc}` to be CARRIED WHOLE AS v1: no v2 target "
                      "class is decided, so there is no emission to check")
    return S_NOT_MEASURED, (
        "`build_state.schema_targets_named` is 0 -- no decided target to check an "
        "emission against")


def _rung_corpus_proven(row, evidence):
    """CORPUS-PROVEN. NOT MEASURED unless a corpus report was supplied.

    This container has no MATLAB and cannot download run artifacts, so on every
    run today this returns `not measured` WITH THOSE WORDS. It must never return
    `no`: "no corpus proved it" and "nobody looked" are different facts, and
    collapsing them is the defect `silentLoss` shipped for two days.

    `load_corpus_evidence()` below is what turns this on. It is written and
    tested against constructed reports, so the day a real corpus artifact is in
    reach the stage is COMPUTED -- no new code.
    """
    if not evidence or not evidence.get("measured"):
        why = (evidence or {}).get(
            "why", "no corpus report was supplied to this run")
        return S_NOT_MEASURED, "*** NOT MEASURED *** -- " + why
    return corpus_verdict(row, evidence)


def stage_ladder(row, evidence=None):
    """The COMPLETION ladder for one row: per-rung state, stage REACHED, anomalies.

    THE RULE, and it is not negotiable: a class lands on EXACTLY ONE stage, and
    that stage is the highest N for which every rung 1..N is `yes` or `n/a`. A
    rung that is `no` or `not measured` STOPS the climb -- including when a
    higher rung is satisfied.

    NOTHING ABOUT A SIGNATURE ENTERS THIS FUNCTION. Governance is a flag beside
    the stage (`governance_state`), never a rung, so a class with a working
    migrator can no longer report stage 0 because a sign-off was not findable.

    A higher rung satisfied over a stopped one is not a promotion and not an
    error to be smoothed away. It is a REAL CONDITION with a name in this
    repository -- `valid_interval` is "BUILT AHEAD OF THE DECISION" in
    CLAUDE.md's own words -- so it is reported as an anomaly, counted, and the
    class is named. Two kinds are counted separately because they mean opposite
    things:

      over_failed      a lower rung has POSITIVE evidence against it. A real
                       contradiction: something was built past a rung that is
                       measurably not met.
      over_unmeasured  a lower rung could not be read. Evidence exists above a
                       hole in the RECORD, which is a transcription job, not a
                       build job.

    TWO QUANTITIES COME OUT, AND THE SECOND ONE IS WHY:

      reached                              the strict, ordered stage. UNCHANGED
                                           by anything below -- a capped row is
                                           not promoted.
      highest_rung_satisfied_independently the highest rung that is `yes` at
                                           all, order ignored. It is NOT a
                                           stage, it is NOT progress, and it is
                                           deliberately named for what it is: a
                                           rung that holds somewhere above a
                                           rung that does not.

    Reporting only the first made "capped at 0 by an unread rung" and "nothing
    has happened here" print the same number, which is the defect this pair
    closes. `capped` is the flag that separates them and `nothing_satisfied`
    names the genuinely untouched rows -- the ones where no rung is `yes` at
    all, which is a real and much smaller set.
    """
    rungs = []
    try:
        for n, fn in ((1, _rung_consumed), (2, _rung_targets_built),
                      (3, _rung_emits_decided)):
            state, why = fn(row)
            rungs.append({"stage": n, "name": STAGE_NAMES[n],
                          "state": state, "why": why})
        state, why = _rung_corpus_proven(row, evidence)
        rungs.append({"stage": 4, "name": STAGE_NAMES[4],
                      "state": state, "why": why})
    except StageDataError as exc:
        return {
            "unclassifiable": True,
            "unclassifiable_why": str(exc),
            "reached": None,
            "reached_name": None,
            "blocked_by": None,
            "blocked_by_state": None,
            "ladder": rungs,
            "anomalies": [],
            "highest_rung_satisfied_independently": None,
            "capped": None,
            "nothing_built": None,
            "nothing_satisfied": None,
            "only_excused": None,
            "corpus_rung_state": S_NOT_MEASURED,
        }

    reached, blocked_by, blocked_state = 0, None, None
    for rung in rungs:
        if rung["state"] in _STAGE_PASSING:
            reached = rung["stage"]
        else:
            blocked_by, blocked_state = rung["stage"], rung["state"]
            break

    anomalies = []
    for rung in rungs:
        if rung["stage"] > reached and rung["state"] == S_YES:
            anomalies.append({
                "stage": rung["stage"],
                "stage_name": STAGE_NAMES[rung["stage"]],
                "satisfied_over": blocked_by,
                "satisfied_over_name": STAGE_NAMES[blocked_by] if blocked_by else None,
                "kind": ("over_failed" if blocked_state == S_NO
                         else "over_unmeasured"),
            })
    satisfied = [r["stage"] for r in rungs if r["state"] == S_YES]
    excused = [r["stage"] for r in rungs if r["state"] == S_NA]
    highest = max(satisfied) if satisfied else 0
    return {
        "unclassifiable": False,
        "unclassifiable_why": None,
        "reached": reached,
        "reached_name": STAGE_NAMES[reached],
        "blocked_by": blocked_by,
        "blocked_by_state": blocked_state,
        "ladder": rungs,
        "anomalies": anomalies,
        # NOT A STAGE. See the docstring: this is the highest rung that holds
        # on its own, and it exists only so a capped row can say so.
        "highest_rung_satisfied_independently": highest,
        "capped": highest > reached,
        # NOTHING IS BUILT for this class: no rung is `yes`.
        "nothing_built": not satisfied,
        # GENUINELY UNTOUCHED is stricter, and the difference is a real class
        # of row rather than a nicety. `epochid` is signed to DISSOLVE, so its
        # target and emission rungs are `n/a` -- the record says those rungs
        # cannot apply, which is a fact about the class and not silence about
        # it. Counting it as untouched would put a settled dissolution in the
        # same bucket as `base`, which nobody has looked at at all.
        "nothing_satisfied": not satisfied and not excused,
        "only_excused": bool(excused) and not satisfied,
        "corpus_rung_state": rungs[-1]["state"],
    }


# ---------------------------------------------------------------------------
# STAGE 5's INPUT. Written now so the stage is COMPUTED, not coded, on the day
# a corpus artifact is in reach.
# ---------------------------------------------------------------------------
#
# WHAT WOULD LIGHT IT UP: the corpus run reports DID-matlab's harness writes --
# `<corpus>-summary.json`, the same files `tools/census_digest.py` digests --
# reachable from this repo, either via `--corpus-reports DIR` or the
# `V_ETA_CORPUS_REPORTS` environment variable (os.pathsep-separated roots).
# The search is RECURSIVE over any number of roots, for the reason CLAUDE.md
# records: a one-level glob matched neither copy of the reports in corpus run
# #3, and the digest printed NO CORPUS REPORTS FOUND after an hour of green.
#
# WHAT IS READ OUT OF ONE REPORT, and which half of the claim each part carries:
#
#   source_census.by_class      PER-CLASS, keyed by the v1 SOURCE class -- the
#                               only block that can say "documents OF THIS CLASS
#                               were in the batch". Keys are normalised
#                               (lowercase, underscores stripped) exactly as
#                               did2.validate.sourceCensus normalises them; the
#                               pretty spelling returns nothing, which is the
#                               `demo_ndi` failure.
#   quarantine_count            CORPUS-LEVEL, and SOUND as an upper bound: a
#   fragment_count              corpus with 0 quarantined documents has 0 for
#   reference_integrity         every class in it. A corpus-level ZERO therefore
#     .orphan_count             proves the per-class zero; a corpus-level
#                               NON-zero does not disprove it, so a non-zero
#                               falls back to the per-class tables below and
#                               fails the rung if it cannot be attributed.
#   fragment_by_class           PER-TARGET-CLASS.
#   reference_integrity.orphans PER-TARGET-CLASS via `doc_class`.
#   silent_loss                 PER-TARGET-CLASS via `class_name`.
#     .empty_required_dependency
#
# A class with ZERO documents across every readable report is NOT proven and NOT
# refuted: `not measured`, because THE CORPORA ARE A SAMPLE OF DATASETS, NOT THE
# UNIVERSE. Reading "absent from the six corpora" as "clean" is the standing
# error this repository has paid for four times.
CORPUS_REPORT_GLOB = "*-summary.json"
CORPUS_REPORTS_ENV = "V_ETA_CORPUS_REPORTS"


def norm_class(name):
    """lowercase + underscores stripped -- did2.validate.sourceCensus's normClass."""
    return str(name).replace("_", "").lower()


def load_corpus_evidence(roots):
    """Read corpus run reports into the shape `corpus_verdict()` consumes.

    Returns a dict that ALWAYS carries `measured` and a denominator. When
    nothing was read it carries `why` -- and `why` is printed, so "found
    nothing" and "looked in the wrong place" are distinguishable from the
    output alone.
    """
    den = {"roots_named": list(roots), "roots_missing": [], "files_matched": 0,
           "files_unreadable": 0, "files_unparseable": 0,
           "reports_with_source_census": 0, "reports_read": 0}
    if not roots:
        return {"measured": False, "denominator": den,
                "why": ("no corpus report root was supplied (pass "
                        f"--corpus-reports DIR or set {CORPUS_REPORTS_ENV})")}
    paths = []
    for root in roots:
        if not os.path.isdir(root):
            den["roots_missing"].append(root)
            continue
        paths.extend(sorted(glob.glob(os.path.join(root, "**", CORPUS_REPORT_GLOB),
                                      recursive=True)))
    den["files_matched"] = len(paths)
    reports = []
    for p in paths:
        try:
            blob = Path(p).read_text()
        except OSError:
            den["files_unreadable"] += 1
            continue
        try:
            reports.append((os.path.basename(p), json.loads(blob)))
        except json.JSONDecodeError:
            den["files_unparseable"] += 1
    den["reports_read"] = len(reports)

    by_class, corpora = {}, []
    for name, rep in reports:
        if not isinstance(rep, dict):
            den["files_unparseable"] += 1
            continue
        sc = rep.get("source_census")
        corpus = str(rep.get("corpus") or name)
        entry = {
            "corpus": corpus,
            "quarantine_count": rep.get("quarantine_count"),
            "fragment_count": rep.get("fragment_count"),
            "fragment_by_class": {norm_class(k): v for k, v in
                                  (rep.get("fragment_by_class") or {}).items()},
            "orphan_count": None,
            "orphan_classes": set(),
            "empty_edge_classes": set(),
        }
        ri = rep.get("reference_integrity")
        if isinstance(ri, dict):
            entry["orphan_count"] = ri.get("orphan_count")
            for o in (ri.get("orphans") or []):
                if isinstance(o, dict) and o.get("doc_class"):
                    entry["orphan_classes"].add(norm_class(o["doc_class"]))
        sl = rep.get("silent_loss")
        if isinstance(sl, dict):
            erd = sl.get("empty_required_dependency")
            if isinstance(erd, dict):
                erd = [erd]
            for e in (erd or []):
                if isinstance(e, dict) and e.get("class_name"):
                    entry["empty_edge_classes"].add(norm_class(e["class_name"]))
        corpora.append(entry)
        if not isinstance(sc, dict) or "audit_failed" in sc \
                or not isinstance(sc.get("total_docs"), int) \
                or sc["total_docs"] <= 0:
            continue
        den["reports_with_source_census"] += 1
        for key, val in (sc.get("by_class") or {}).items():
            try:
                n = int(val)
            except (TypeError, ValueError):
                continue
            slot = by_class.setdefault(norm_class(key), {})
            slot[corpus] = slot.get(corpus, 0) + n

    if not den["reports_with_source_census"]:
        return {"measured": False, "denominator": den,
                "why": (f'{den["files_matched"]} file(s) matched '
                        f'{CORPUS_REPORT_GLOB}, {den["reports_read"]} parsed, and '
                        "NONE carried a readable v1 source census "
                        "(`source_census.by_class` with a non-zero `total_docs`)")}
    return {"measured": True, "denominator": den,
            "by_class": by_class, "corpora": corpora}


def corpus_verdict(row, ev):
    """Stage 5 for one row, given readable corpus evidence.

    The gate is the project's own: 0 quarantine + 0 orphans, plus no empty
    required edge and not a fragment. It is evaluated ONLY over corpora that
    actually held documents of this v1 class -- a corpus that never saw the
    class cannot vouch for it.
    """
    seen = ev["by_class"].get(norm_class(row["v1_class"]), {})
    total = sum(seen.values())
    if total <= 0:
        return S_NOT_MEASURED, (
            "*** NOT MEASURED *** -- 0 document(s) of this class across "
            f'{ev["denominator"]["reports_with_source_census"]} readable source '
            "census(es). THE CORPORA ARE A SAMPLE OF DATASETS, NOT THE UNIVERSE, "
            "so this is untested, not clean")
    # The classes a defect would be attributed to: what the migrator emits, plus
    # the decided targets, plus the source class itself (a guarded passthrough
    # validates under its own name).
    # A target is attributed under BOTH names a report can file it by: its
    # recorded spelling (a pre-#88 report files `image_observation`) and the
    # class its document carries on #88 (`observation + intensity` is filed
    # under `observation`). The second over-attributes on purpose -- every
    # #88 statement of one direction shares a class_name -- which can only
    # surface a fault, never hide one.
    mine = set()
    for _t in (list(row.get("targets") or []) + list(row.get("decided_targets") or [])
               + list(row.get("second_pass") or [])):
        mine.add(norm_class(_t))
        mine.add(norm_class(target_document_class(_t)))
    mine.add(norm_class(row["v1_class"]))
    faults, checked, blind = [], [], []
    for c in ev["corpora"]:
        if not seen.get(c["corpus"]):
            continue
        # A COUNTER THAT IS ABSENT IS `not measured` FOR THIS CORPUS. IT IS NOT A
        # FAULT. This branch used to append the absence to `faults`, which made
        # any class present in a corpus whose report omits a counter come back
        # rung `no` -- "we proved it broken" for what is actually "nobody
        # looked". That is the `not measured` / `no` collapse this ladder exists
        # to prevent, arriving inside the ladder itself. It fired for real:
        # corpus run 31587869672 reported 10 FAILED classes, and every one named
        # the same cause -- testCorpusPRED is a hard 0-quarantine GATE rather
        # than a discovery run, so its report carries no `orphan_count` at all.
        # Nothing had failed.
        #
        # The corpus is recorded as BLIND and named in the verdict text instead.
        # Absence is not allowed to become a PASS either: a blind corpus never
        # enters `checked`, so it can never be the thing that proves a class, and
        # a class seen ONLY in blind corpora comes back `not measured`.
        #
        # Counters that ARE present are still read on a blind corpus. Suppressing
        # them would be the reassuring direction: a report missing `orphan_count`
        # can still record a quarantine attributable to this class, and that is a
        # real fault whatever else the report omits.
        missing = [k for k in ("quarantine_count", "fragment_count",
                               "orphan_count") if c.get(k) is None]
        if missing:
            blind.append(f'{c["corpus"]} (' + ", ".join("`%s`" % k for k in missing)
                         + " absent from the report)")
        else:
            checked.append(c["corpus"])
        for key, label in (("quarantine_count", "quarantined document(s)"),
                           ("fragment_count", "fragment(s)"),
                           ("orphan_count", "orphan edge(s)")):
            n = c.get(key)
            if n is None:
                continue
            if n:
                per_class = (c["fragment_by_class"] if key == "fragment_count"
                             else c["orphan_classes"] if key == "orphan_count"
                             else None)
                if per_class is None or (mine & set(per_class)):
                    faults.append(f'{c["corpus"]}: {n} {label} and the report '
                                  "does not clear this class of them")
        if mine & c["empty_edge_classes"]:
            faults.append(f'{c["corpus"]}: an empty required edge is recorded on '
                          + ", ".join(sorted(mine & c["empty_edge_classes"])))
    # The document count quoted by a verdict is the count over the corpora that
    # verdict actually rests on -- never the class total, which would let a
    # blind corpus's documents inflate a figure nothing inspected.
    n_checked = sum(n for c, n in seen.items() if c in checked)
    n_blind = total - n_checked
    blind_note = ("" if not blind else
                  "; NOT EVALUABLE in " + ", ".join(sorted(blind))
                  + f" -- {n_blind} document(s) there are UNINSPECTED, not clean")
    if faults:
        return S_NO, ("; ".join(faults)
                      + f' (over {total} document(s) in '
                      f'{len(checked) + len(blind)} corpus(es))')
    if not checked:
        return S_NOT_MEASURED, (
            f"*** NOT MEASURED *** -- {total} document(s) in "
            f'{len(blind)} corpus(es), and EVERY one of them is blind: '
            + ", ".join(sorted(blind))
            + ". No corpus that holds this class carries the counters the rung "
            "reads, so it is UNEVALUATED here -- neither clean nor failed")
    return S_YES, (f"{n_checked} document(s) across {len(checked)} corpus(es) "
                   f'({", ".join(checked)}) migrated with 0 quarantine, 0 '
                   "orphans, no empty required edge and no fragment" + blind_note)


def _stage_rollup(rows, evidence):
    """The rollup, DENOMINATOR FIRST. Reports what it could not place.

    IT LEADS WITH WHAT IS MEASURED. The first figure out of this function is
    rung 1 -- `a migrator CONSUMES it` -- because it is the only rung with an
    answer on every row, and because the question a reader actually arrives
    with is "how much is left". Leading with a capped stage histogram answered
    a different question (how much of our bookkeeping is findable) in a voice
    that sounded like the first one.
    """
    from collections import Counter
    # Keyed for the untouched-bucket detail below; the rows are the same
    # objects, read never written.
    by_name = {r["v1_class"]: r for r in rows}
    reached = Counter()
    per_stage_state = {n: Counter() for n in COMPLETION_RUNGS}
    anomalies, unclassifiable, with_na = [], [], []
    capped, untouched, excused_only = [], [], []
    highest = Counter()
    for r in rows:
        st = r["stage"]
        if st["unclassifiable"]:
            unclassifiable.append({"v1_class": r["v1_class"],
                                   "why": st["unclassifiable_why"]})
            continue
        reached[st["reached"]] += 1
        highest[st["highest_rung_satisfied_independently"]] += 1
        if st["capped"]:
            capped.append(r["v1_class"])
        if st["nothing_satisfied"]:
            untouched.append(r["v1_class"])
        if st["only_excused"]:
            excused_only.append(r["v1_class"])
        for rung in st["ladder"]:
            per_stage_state[rung["stage"]][rung["state"]] += 1
        if any(rung["state"] == S_NA for rung in st["ladder"]
               if rung["stage"] <= (st["reached"] or 0)):
            with_na.append(r["v1_class"])
        for a in st["anomalies"]:
            anomalies.append(dict(a, v1_class=r["v1_class"]))

    placed = [r for r in rows if not r["stage"]["unclassifiable"]]
    # THE UNDERSTATEMENT, NAMED RATHER THAN FIXED BY GUESSING. Rungs 2 and 3
    # both read `not measured` on every row whose `decided_targets` is empty:
    # there is no target to look for in the build and none to check an emission
    # against. That is the missing-transcription problem one level down from
    # governance, and it is NOT evidence that no target exists. The signature
    # join cannot repair it -- a family signature names a FAMILY, not a
    # per-class target list -- so the count it moves is zero, stated here rather
    # than left for a reader to assume either way.
    no_target_recorded = sorted(
        r["v1_class"] for r in placed
        if not (r.get("build_state") or {}).get("schema_targets_named"))
    return {
        # RULE 5, positionally: how many were classified and how many were not,
        # before any figure that depends on either.
        "classified": len(rows) - len(unclassifiable),
        "unclassifiable": len(unclassifiable),
        "unclassifiable_rows": unclassifiable,
        # THE HEADLINE, and it is deliberately the first content key: the one
        # rung with no unmeasured rows.
        "headline": {
            "rung": 1,
            "name": STAGE_NAMES[1],
            "denominator": len(placed),
            "yes": per_stage_state[1][S_YES],
            "no": per_stage_state[1][S_NO],
            "n/a": per_stage_state[1][S_NA],
            "not measured": per_stage_state[1][S_NOT_MEASURED],
        },
        "by_stage_reached": {str(n): reached.get(n, 0) for n in range(5)},
        "reached_with_an_n_a_in_the_chain": sorted(with_na),
        # Each rung on its own, ignoring the ladder order. The GAP between this
        # and `by_stage_reached` is the anomaly story, and printing only the
        # first would hide how much is built above an unreadable record.
        "per_stage_state_counts": {str(n): dict(c)
                                   for n, c in per_stage_state.items()},
        "per_stage_satisfied_independently": {
            str(n): per_stage_state[n][S_YES] for n in COMPLETION_RUNGS},
        # CAPPED vs UNTOUCHED. One bucket of "stage 0" made these identical,
        # and they are the difference between "evidence exists above a hole"
        # and "nothing has happened to this class".
        "capped": {
            "denominator": len(placed),
            "rows": len(capped),
            "row_names": sorted(capped),
            "highest_rung_satisfied_independently_histogram": {
                str(n): highest.get(n, 0) for n in range(5)},
            "genuinely_untouched": len(untouched),
            "genuinely_untouched_rows": sorted(untouched),
            # WHAT THE RECORD ALREADY SAYS ABOUT EACH UNTOUCHED CLASS.
            #
            # "no rung satisfied" is a statement about the LADDER, and it was
            # being read as a statement about the WORK. Every one of these rows
            # already carries a recorded `disposition` and `target_source`, and
            # for some of them no per-class migrator is expected AT ALL: a
            # PASSTHROUGH carries the document through unchanged, which is why
            # `projectvar` is documented as "PASSTHROUGH -- deliberately no
            # migrator". Reporting the bucket as a bare list of six names made a
            # settled passthrough and an unexamined class look identical, which
            # is the same collapse this file keeps having to undo one layer up.
            #
            # NOTHING HERE IS A DISPOSITION THIS TOOL DECIDES. The fields are
            # copied verbatim from the row, and `passthrough` is counted apart
            # only because it is a RECORDED, machine-set value with a defined
            # meaning -- not because this tool judges the class settled. A row
            # whose disposition is absent shows as `None` and stands out, which
            # is the point.
            "genuinely_untouched_detail": [
                {"v1_class": n,
                 "disposition": (by_name.get(n) or {}).get("disposition"),
                 "target_source": (by_name.get(n) or {}).get("target_source"),
                 "governance": ((by_name.get(n) or {}).get("governance")
                                or {}).get("state")}
                for n in sorted(untouched)],
            "genuinely_untouched_recorded_passthrough": sum(
                1 for n in untouched
                if (by_name.get(n) or {}).get("target_source") == "passthrough"),
            # Nothing is BUILT, but the record excuses the rungs above: a
            # signed dissolution. Counted apart from the untouched rows so a
            # settled class and an unexamined one are never one figure.
            "nothing_built_but_excused_by_a_signed_dissolution": len(excused_only),
            "nothing_built_but_excused_rows": sorted(excused_only),
        },
        "no_target_recorded": {
            "denominator": len(placed),
            "rows": len(no_target_recorded),
            "row_names": no_target_recorded,
            "rungs_it_makes_unreadable": [2, 3],
            "cause": ("`decided_targets` is empty, so rung 2 has nothing to look "
                      "for in the built set and rung 3 has nothing to check an "
                      "emission against. NOT evidence that no target exists"),
            "moved_by_the_signature_join": 0,
            "why_the_join_moves_none_of_them": (
                "a decision citation names a decision LINE, not a per-class "
                "target list. The join can say a class is decided; it cannot "
                "say WHAT it becomes. Naming a target from it would be "
                "inventing one"),
        },
        "anomalies": {
            # BOTH counts, because they answer different questions and one
            # without the other misleads in opposite directions. A class stopped
            # at rung 1 with rungs 2, 3 and 4 all satisfied contributes THREE
            # anomalies and is ONE class; quoting only `total` inflates the
            # number of affected classes, quoting only `classes` hides how far
            # above the stopped rung the evidence reaches.
            "total": len(anomalies),
            "classes": len({a["v1_class"] for a in anomalies}),
            "by_kind": dict(Counter(a["kind"] for a in anomalies)),
            "by_stage": {str(n): sum(1 for a in anomalies if a["stage"] == n)
                         for n in COMPLETION_RUNGS},
            "rows": anomalies,
        },
        "corpus_rung": {
            "rung": 4,
            "measured": bool(evidence and evidence.get("measured")),
            "state": (S_NOT_MEASURED
                      if not (evidence and evidence.get("measured")) else "computed"),
            "why": (evidence or {}).get(
                "why", "no corpus report was supplied to this run"),
            "denominator": (evidence or {}).get("denominator"),
            "what_would_light_it_up": (
                "a DID-matlab corpus run's `<corpus>-summary.json` reports "
                f"reachable from this repo -- pass --corpus-reports DIR or set "
                f"{CORPUS_REPORTS_ENV}. Each report must carry "
                "`source_census.by_class` (per v1 SOURCE class) plus "
                "`quarantine_count`, `fragment_count`, `reference_integrity."
                "orphan_count` and `silent_loss.empty_required_dependency`."),
        },
        # GOVERNANCE, REPORTED BESIDE THE LADDER AND NEVER SUMMED WITH IT.
        # Nothing in this block caps a stage; it answers a different question,
        # for different people. `signed` here means A SIGNATURE IS FINDABLE,
        # not that anything was built.
        "governance": _governance_rollup(rows),
        "decision_claimed_but_unchecked": sorted(
            r["v1_class"] for r in rows
            if not r["stage"]["unclassifiable"]
            and (r.get("governance") or {}).get("state") == G_NOT_FOUND
            and r.get("decided_targets_source") == "curated_targets_file"),
    }


def _governance_rollup(rows):
    """Is each class DECIDED -- and where the gaps are.

    THREE OUTPUTS: the per-state histogram over every row, denominator first;
    the citation join's own census (what it moved, every unmoved row bucketed
    by CAUSE); and the DECISION-LINE census (tools/decision_citations.py):
    every accepted decision line, which of them a class cites, and every
    citation that does not resolve.
    """
    from collections import Counter
    states = Counter((r.get("governance") or {}).get("state") for r in rows)
    by_source = Counter()
    for r in rows:
        g = r.get("governance") or {}
        if g.get("state") != G_SIGNED:
            continue
        by_source["cited by the class" if r.get("decided_by_citation")
                  and not (r.get("decided_signoff") or r.get("no_target_signoff"))
                  else "checked transcription on the row"] += 1
    return {
        "denominator": len(rows),
        "by_state": {k: states.get(k, 0) for k in GOVERNANCE_STATES},
        "signed_by": dict(by_source),
        "join": citation_join_census(rows),
        "census": dc.decision_census(),
    }


def batch_pass_rollup(rows):
    """How much the batch-post-pass declarations moved, and which rows.

    DENOMINATOR FIRST AND UNCONDITIONALLY, and it is a THREE-PART one, because
    "the declarations said nothing" and "nobody read the declarations" and "a
    pass forgot to declare" are three different facts that a single count would
    fuse:

        measured        the chain was derived and the sources were read
        chain_size      how many passes were in reach
        missing         passes in the chain carrying NO declaration

    `credited_rung_1` / `credited_rung_3` name the rows this channel moved, and
    each row carries the pass that moved it -- so no number here can be read
    without seeing what produced it. `declared_matching_no_row` is the honest
    other side: a declared name that is not a did_v1 source class (every
    `session_*_reference`, for one) credits nothing and is REPORTED rather than
    dropped, because a silent non-match is how a typo becomes an absent credit.
    """
    s = BATCH_PASS_SCAN
    out = {
        "measured": s["measured"], "why": s["why"],
        "chain_size": s["chain_size"], "declared": sorted(s["declared"]),
        "missing": sorted(s["missing"]), "invalid": sorted(s["invalid"]),
        # AN INSTRUMENT FAULT, NOT A MIGRATION FACT. Non-empty means the scan's
        # summary lists disagree with its own per-pass verdicts, so no count
        # below can be trusted -- reported separately from `missing` for that
        # reason.
        "accounting_disagreement": sorted(s["accounting_disagreement"]),
        "denominator_rows": len(rows),
        "credited_rung_1": [], "credited_rung_3": [],
        "rows_naming_a_pass": [], "declared_matching_no_row": [],
        "unattributed_or_nothing": [],
    }
    matched = set()
    for r in rows:
        bs = r.get("build_state") or {}
        consumers = bs.get("batch_pass_consumers") or []
        if not consumers:
            continue
        matched.update(consumers)
        out["rows_naming_a_pass"].append(
            {"v1_class": r["v1_class"], "passes": list(consumers)})
        lad = {x["stage"]: x for x in (r.get("stage") or {}).get("ladder", [])}
        if (not bs.get("has_per_class_migrator")
                and not r.get("second_pass")
                and lad.get(1, {}).get("state") == S_YES):
            out["credited_rung_1"].append(
                {"v1_class": r["v1_class"], "passes": list(consumers),
                 "stage_reached": (r.get("stage") or {}).get("reached")})
        if bs.get("batch_pass_emits_decided_targets") and \
                lad.get(3, {}).get("state") == S_YES:
            out["credited_rung_3"].append(
                {"v1_class": r["v1_class"],
                 "emits": bs.get("batch_pass_emits") or {},
                 "decided_targets": list(r.get("decided_targets") or []),
                 "stage_reached": (r.get("stage") or {}).get("reached")})
        if not (bs.get("batch_pass_emits") or {}):
            out["unattributed_or_nothing"].append(
                {"v1_class": r["v1_class"], "passes": list(consumers)})
    for name, entries in sorted(s["index"].items()):
        # The RENAME spelling counts as a hit here for the same reason it
        # counts in `batch_pass_entries`: `acquisition_epoch` is the migrated
        # form of `element_epoch` and that row IS credited. Omitting it would
        # put the name in `declared_matching_no_row` -- "matched nothing" --
        # while the row it matched carries the pass in its own build_state.
        # The two accountings in this function exist to be COMPARED, so a
        # disagreement between them is worse than either being wrong alone.
        hit = (RENAME_OWNER.get(name) is not None
               or any(name in (r["v1_class"], r["veta_class"],
                               snake(r["v1_class"] or ""))
                      for r in rows))
        if not hit:
            out["declared_matching_no_row"].append(
                {"name": name, "passes": [e["pass"] for e in entries]})
    return out


def _print_batch_pass_rollup(bp):
    print("  BATCH POST-PASS DECLARATIONS (the third consumption channel)")
    print("    DENOMINATOR: %d ledger row(s); chain of %d pass(es), "
          "%d declared, %d MISSING A DECLARATION, %d INVALID"
          % (bp["denominator_rows"], bp["chain_size"], len(bp["declared"]),
             len(bp["missing"]), len(bp["invalid"])))
    if not bp["measured"]:
        print("    *** NOT MEASURED: " + str(bp["why"]))
        print("    Every rung below is therefore an UNDERSTATEMENT, not a "
              "measurement -- no row was credited by this channel.")
        return
    if bp.get("accounting_disagreement"):
        print("    *** INSTRUMENT FAULT -- the scan's declared/missing lists "
              "disagree with its own per-pass verdicts for: "
              + ", ".join(bp["accounting_disagreement"])
              + ". No count in this section can be trusted.")
    if bp["missing"]:
        print("    *** MISSING A DECLARATION: " + ", ".join(bp["missing"])
              + " -- a class consumed only by one of those is NOT measured. "
                "This is an absence, never an empty set.")
    if bp["invalid"]:
        print("    *** INVALID DECLARATION: " + ", ".join(bp["invalid"]))
    print("    rung 1 (`a migrator CONSUMES it`) credited via a batch pass: %d"
          % len(bp["credited_rung_1"]))
    for e in bp["credited_rung_1"]:
        print("      %-42s <- %s (now stage %s)"
              % (e["v1_class"], ", ".join(e["passes"]), e["stage_reached"]))
    print("    rung 3 (`the migrator emits THE DECIDED targets`) credited via "
          "a batch pass: %d" % len(bp["credited_rung_3"]))
    for e in bp["credited_rung_3"]:
        print("      %-42s <- %s (decided %s; now stage %s)"
              % (e["v1_class"],
                 "; ".join("%s -> %s" % (p, ", ".join(t))
                           for p, t in sorted(e["emits"].items())),
                 ", ".join(e["decided_targets"]), e["stage_reached"]))
    print("    rows naming a pass but credited NOTHING by it (an "
          "`UNATTRIBUTED` or `nothing` emission, or a rung already climbed): %d"
          % len(bp["unattributed_or_nothing"]))
    for e in bp["unattributed_or_nothing"]:
        print("      %-42s <- %s" % (e["v1_class"], ", ".join(e["passes"])))
    print("    declared names matching NO ledger row (not a did_v1 source "
          "class, so nothing to credit): %d" % len(bp["declared_matching_no_row"]))
    for e in bp["declared_matching_no_row"]:
        print("      %-42s <- %s" % (e["name"], ", ".join(e["passes"])))


def _print_emitted_by_rollup(rows):
    """Shape (1) of row 107, printed SEPARATELY and on purpose.

    This lived inside `_print_batch_pass_rollup` for ten minutes and was wrong
    there: that function RETURNS EARLY when the batch-pass scan is not measured
    (no DID-matlab checkout), and this credit does not depend on DID-matlab at
    all -- it is authored in the target map. So on a runner without the sibling
    the rung would have been credited in the artifact and invisible in the
    output, which is the asymmetry between what a tool does and what it says
    that this repository keeps paying for.
    """
    # A row is listed ONLY if its own migrator does not already emit the
    # decided target, so the count is the credit, not the population.
    eb = [r for r in rows if (r.get("build_state") or {}).get("emitted_by_migrator")]
    credited = [r for r in eb
                if (r["build_state"].get("emitted_by_emits_decided_targets"))]
    print("    rung 3 credited via ANOTHER CLASS'S MIGRATOR (superclass-only "
          "sources, authored in the target map with a citation): %d of %d "
          "row(s) carrying an `emitted_by`" % (len(credited), len(eb)))
    for r in credited:
        print("      %-42s <- %s -> %s (now stage %s)"
              % (r["v1_class"], r["build_state"]["emitted_by_migrator"],
                 ", ".join(r["build_state"]["emitted_by_targets"]),
                 r["stage"]["reached"]))
    for r in eb:
        if r not in credited:
            print("      %-42s <- %s, but it credits NOTHING (its own migrator "
                  "already emits the decided target, or the declared targets do "
                  "not cover it)"
                  % (r["v1_class"], r["build_state"]["emitted_by_migrator"]))


def _summary(rows):
    from collections import Counter
    return {
        "total": len(rows),
        "batch_pass": batch_pass_rollup(rows),
        "by_disposition": dict(Counter(r["disposition"] for r in rows)),
        "by_source": dict(Counter(r["source"] for r in rows)),
        "with_migrator": sum(1 for r in rows if r["migrator"]),
        "gaps": sum(1 for r in rows if r["gap"]),
        # RULE 5. The no-target census reports what it inspected, and reports
        # every bucket including the empty ones -- a missing key would make
        # "no gaps" and "never counted" identical, which is the whole defect
        # this field exists to close.
        "no_target": {
            "rows_naming_no_target": sum(
                1 for r in rows
                if not (r["targets"] or r["second_pass"] or r["decided_targets"])),
            "by_reason": {k: sum(1 for r in rows if r.get("no_target_reason") == k)
                          for k in (NO_TARGET_DISSOLVED, NO_TARGET_DISPUTED,
                                    NO_TARGET_PASSTHROUGH, NO_TARGET_SETTLED_BY_MAP,
                                    NO_TARGET_CARRIED,
                                    NO_TARGET_UNRECORDED)},
            "settled_by_map": sorted(
                r["v1_class"] for r in rows
                if r.get("no_target_reason") == NO_TARGET_SETTLED_BY_MAP),
            "target_gaps": sorted(r["v1_class"] for r in rows if r.get("target_gap")),
        },
        "decided_targets_from_signoff_transcription": sorted(
            r["v1_class"] for r in rows
            if r.get("decided_targets_source") == "signoff_transcription"),
        "stage_rollup": _stage_rollup(rows, CORPUS_SCAN),
        "carried_whole_as_v1": _carried_rollup(rows),
        "registry_rows": registry_row_census(rows, ground_truth_classes()),
    }


def _carried_rollup(rows):
    """The classes carried whole as v1 ([the carry register lists v1
    passthroughs]), by verdict, denominator first: the register's rows, the
    ledger rows they match, and the corpora read."""
    cw = [r for r in rows if r.get("carried_whole_as_v1")]
    by = {v: sorted(r["v1_class"] for r in cw
                    if r["carried_whole_as_v1"]["verdict"] == v)
          for v in ("not done", "deferred", "not measured")}
    return {
        "register_rows": len(CARRIED_AS_V1_ROWS),
        "ledger_rows": len(cw),
        "register_classes_with_no_ledger_row": sorted(
            set(CARRIED_AS_V1_ROWS) - {r["v1_class"] for r in cw}),
        "census_denominator": CORPUS_CENSUS.denominator(_CENSUS),
        "by_verdict": by,
        "held_by": {r["v1_class"]: r["carried_whole_as_v1"]["held_by"] for r in cw
                    if r["carried_whole_as_v1"]["held_by"]},
    }


def _carried_clause(cw):
    """'**CARRIED WHOLE AS v1** (carry-NNN, awaiting its v2 home): **deferred** -- why'."""
    if not cw:
        return "**CARRIED WHOLE AS v1**, awaiting its v2 home"
    return "{w}**CARRIED WHOLE AS v1** ({row}, awaiting its v2 home): **{v}** -- {why}".format(
        w="⚠ " if cw["verdict"] != "deferred" else "", row=cw["carry_row"],
        v=cw["verdict"].upper() if cw["verdict"] == "not done" else cw["verdict"],
        why=cw["why"])


def _no_target_cell(r):
    """The target cell for a row that names no target class.

    Four different sentences, because the four states are four different facts.
    The one that matters is the last: a row with no target and no recorded
    reason says so, loudly, instead of borrowing the settled-sounding wording
    that used to be printed for all of them.
    """
    reason = r.get("no_target_reason")
    if reason == NO_TARGET_DISSOLVED:
        return "· **DISSOLVES** -- no target class, per `{}`".format((r.get("no_target_signoff") or {}).get("document"))
    if reason == NO_TARGET_DISPUTED:
        return "· ⚠ **DISPUTED** -- the record states two dispositions; see `{}`".format((r.get("no_target_signoff") or {}).get("document"))
    if reason == NO_TARGET_CARRIED:
        return "· " + _carried_clause(r.get("carried_whole_as_v1"))
    if reason == NO_TARGET_PASSTHROUGH:
        doc = (r.get("no_target_signoff") or {}).get("document")
        if doc and not r.get("decided_targets"):
            # its tombstone was deleted: no v2 class, carried whole as v1
            return f"· **CARRIED AS v1** -- no v2 class, per `{doc}`"
        return "· **passes through as itself** by decision"
    if reason == NO_TARGET_SETTLED_BY_MAP:
        m = SETTLED_BY_MAP.get(r.get("v1_class"))
        return "· **SETTLED BY A DATASET MAP** -- awaiting {}, per `{}`".format(
            m[0] if m else "its map",
            (r.get("no_target_signoff") or {}).get("document"))
    return "· ⚠ **NO TARGET AND NO DISSOLUTION RECORDED** -- a gap, not a decision"


def _stage_cell(r):
    """One class's stage, plus the rung that stopped it and any anomaly.

    The stopping rung is printed BESIDE the number, always. A bare `stage 0`
    says only "not far"; `stage 0 (stops at 2, not measured)` says WHICH
    question is unanswered and whether it is unanswered or answered NO. The
    two are different facts and the cell must not merge them: `no` is a
    measurement, `not measured` is a hole.

    THE COUNT THAT USED TO BE QUOTED HERE IS GONE ON PURPOSE. This docstring
    said "for 94 of these rows the honest word is `not measured`" -- a number
    produced by the governance rung that no longer exists in this ladder, and
    the kind of figure CLAUDE.md has three separate corrections about. The
    live counts are in the rollup, which prints them.
    """
    st = r.get("stage") or {}
    if st.get("unclassifiable"):
        return "⚠ **UNCLASSIFIABLE** -- " + str(st.get("unclassifiable_why", "?"))
    cell = f'**{st.get("reached")}** {STAGE_NAMES.get(st.get("reached"), "?")}'
    if r.get("registry_row") is False:
        cell = "⚠ **no registry row** · " + cell
    if st.get("blocked_by"):
        cell += (f' · stops at {st["blocked_by"]}'
                 f' ({st.get("blocked_by_state")})')
    anom = st.get("anomalies") or []
    if anom:
        cell += (" · ⚠ but "
                 + "+".join(str(a["stage"]) for a in anom)
                 + " satisfied ("
                 + ("CONTRADICTION"
                    if any(a["kind"] == "over_failed" for a in anom)
                    else "above an unread rung") + ")")
    # BOTH QUANTITIES, IN THE CELL. A capped row says which rung holds above
    # its cap; a row where nothing holds says THAT, in words. Printing only the
    # stage made "capped at 0 by an unread rung" and "nothing has happened
    # here" the same number, which is what a reader was misled by.
    if st.get("capped"):
        cell += (" · highest rung satisfied on its own: "
                 f'{st["highest_rung_satisfied_independently"]} (NOT a stage)')
    elif st.get("nothing_satisfied"):
        cell += " · nothing above it satisfied either"
    elif st.get("only_excused"):
        cell += (" · nothing BUILT; the rungs above are `n/a` by a signed "
                 "dissolution")
    # WHICH KIND OF CODE CLIMBED IT (row 107). A rung reached through a DID
    # batch post-pass rather than through a migrator NAMED AFTER the class is
    # marked here, in the cell, so the reader of the artifact -- not only the
    # reader of the rollup on stdout -- can see the channel. Silently improving
    # a number is the failure this whole mechanism is a correction for.
    bs = r.get("build_state") or {}
    passes = bs.get("batch_pass_consumers") or []
    if passes and not bs.get("has_per_class_migrator") \
            and not (r.get("second_pass") or []):
        cell += (" · rung 1 via DID BATCH POST-PASS "
                 + ", ".join(f"`did2.convert.{p}`" for p in passes))
    if bs.get("batch_pass_emits_decided_targets"):
        cell += (" · rung 3 via DID BATCH POST-PASS "
                 + ", ".join(f"`did2.convert.{p}`"
                             for p in sorted(bs.get("batch_pass_emits") or {})))
    return cell


def _governance_cell(r):
    """The governance flag, printed as its own column. Never a stage."""
    g = r.get("governance") or {}
    state = g.get("state", G_NOT_FOUND)
    cite = g.get("signoff") or {}
    where = ""
    if cite.get("document"):
        where = " `{}`{}".format(cite["document"],
                                 ":" + str(cite["line"]) if cite.get("line") else "")
    if state == G_SIGNED:
        # `tag` (document:line): the backticked tag is the ANCHOR that
        # tools/check_citations.py verifies on the cited line, so this cell is
        # a citation that can be checked, not just a pointer.
        if cite.get("anchor") and cite.get("document") and cite.get("line"):
            return "**decided** [{}]{}".format(cite["tag"], dc.cite_md(
                cite["document"], cite["line"], cite["anchor"]).rstrip())
        return f"**decided** (transcribed){where}"
    if state == G_DISPUTED:
        return f"⚠ **DISPUTED**{where}"
    if state == G_UNSIGNED:
        return "⚠ **citation UNRESOLVED** -- " + ", ".join(
            "`{}` `[{}]`".format(c["document"], c["tag"])
            for c in (r.get("decision_citations") or []))
    return "· proposed (not decided)"


def _stage_rollup_md(s):
    """The stage rollup table, DENOMINATOR FIRST and unconditionally.

    Two columns, not one, and the gap between them is the point. `classes AT
    this stage` is the strict ladder -- a class counts once, at the highest rung
    it reached with every rung below it satisfied. `rung satisfied on its own`
    ignores the order. A migration that has built far ahead of its written
    record shows up as a large second column over a small first one, which is
    exactly what it does today.
    """
    sr = s["stage_rollup"]
    reach, ind, states = (sr["by_stage_reached"],
                          sr["per_stage_satisfied_independently"],
                          sr["per_stage_state_counts"])
    hl, cap, ntr = sr["headline"], sr["capped"], sr["no_target_recorded"]
    out = [
        # THE HEADLINE FIRST, and it is a BUILD fact rather than a bookkeeping
        # one. Until 2026-08-12 this section opened with a stage histogram in
        # which 95 of 102 rows read `0` because a signature could not be
        # machine-found for them -- a number that answered "how findable is our
        # paperwork" while looking like an answer to "how much is left".
        "**How much is built.** DENOMINATOR: {d} of {t} row(s) classified, {u} "
        "UNCLASSIFIABLE{ulist}. **{yes} of {d} v1 source classes have something "
        "in the migration that CONSUMES them; {no} do not.** That rung has an "
        "answer on every row -- {nm} unmeasured -- which is why it leads. "
        "Governance is NOT part of this ladder: whether a sign-off can be found "
        "for a class is reported in its own column and never caps a build "
        "stage.".format(
            d=hl["denominator"], t=s["total"], u=sr["unclassifiable"],
            yes=hl["yes"], no=hl["no"], nm=hl["not measured"],
            ulist=(" (" + ", ".join("`" + u["v1_class"] + "`"
                                    for u in sr["unclassifiable_rows"]) + ")"
                   if sr["unclassifiable_rows"] else "")),
        "",
        ("**Completion ladder.** A class lands on EXACTLY ONE stage -- the "
        "highest rung for which every rung below it is satisfied -- so a rung "
        "that is `no` or `not measured` stops the climb even when a higher one "
        "holds. The stage is DERIVED from fields on the row; there is no list "
        "to hand-set. `not measured` is not `no`. Rungs 1 and 2 do not imply "
        "each other, so their order is a tie broken toward the FULLY MEASURED "
        "one -- putting the unread rung first would cap "
         f'{ntr["rows"]} rows below a fact this tool knows for certain.'),
        "",
        "| stage | what it means | classes AT this stage | rung satisfied on its own | yes / no / n/a / not measured |",
        "|---|---|---:|---:|---|",
        f'| 0 | {STAGE_NAMES[0]} | {reach["0"]} | {s["total"]} (by construction) | — |',
    ]
    for n in COMPLETION_RUNGS:
        st = states[str(n)]
        out.append(
            f'| {n} | {STAGE_NAMES[n]} | {reach[str(n)]} | {ind[str(n)]} | '
            f'{st.get(S_YES, 0)} / {st.get(S_NO, 0)} / {st.get(S_NA, 0)} / '
            f'{st.get(S_NOT_MEASURED, 0)} |')
    an = sr["anomalies"]
    out += [
        "",
        # CAPPED vs UNTOUCHED, IMMEDIATELY UNDER THE HISTOGRAM, because the
        # histogram is what made them indistinguishable.
        "**Capped, or untouched? DENOMINATOR: {d} classified row(s).** {c} are "
        "CAPPED -- a rung above their stage is satisfied while a lower one is "
        "unread or unmet -- and **{u} are GENUINELY UNTOUCHED: no rung is "
        "satisfied at all**{ulist}. A further {e} have nothing built while the "
        "rungs above them are `n/a` by a SIGNED DISSOLUTION{elist} -- counted "
        "apart, because a settled class and an unexamined one must never be one "
        "figure. The untouched number is the honest floor. "
        "`highest rung satisfied on its own` is NOT a stage and must never be "
        "quoted as one; it exists so a capped row can say which rung holds "
        "above its cap.".format(
            d=cap["denominator"], c=cap["rows"], u=cap["genuinely_untouched"],
            e=cap["nothing_built_but_excused_by_a_signed_dissolution"],
            ulist=(" (" + ", ".join("`" + c + "`"
                                    for c in cap["genuinely_untouched_rows"]) + ")"
                   if cap["genuinely_untouched_rows"] else ""),
            elist=(" (" + ", ".join("`" + c + "`"
                                    for c in cap["nothing_built_but_excused_rows"]) + ")"
                   if cap["nothing_built_but_excused_rows"] else "")),
        "",
        # THE UNDERSTATEMENT, NAMED. Asked for by the team rather than patched.
        "**{n} of {d} rows record NO TARGET CLASS**, which makes rungs 2 and 3 "
        "unreadable for them: {cause}. The signature join moves **{moved}** of "
        "them, and that zero is structural, not a shortfall -- {why}.".format(
            n=ntr["rows"], d=ntr["denominator"], cause=ntr["cause"],
            moved=ntr["moved_by_the_signature_join"],
            why=ntr["why_the_join_moves_none_of_them"]),
        "",
        ("**Stage 4 (CORPUS-PROVEN) is NOT MEASURED on all {t} rows** -- {why}. "
         "It is not `no` and it is not skipped: \"no corpus proved it\" and "
         "\"nobody looked\" are different facts, and this container has no "
         "MATLAB and cannot download run artifacts. It is the only honest "
         "\"done\" measure this ledger has. WHAT WOULD LIGHT IT UP: {light}"
         if not sr["corpus_rung"]["measured"] else
         "**Stage 4 (CORPUS-PROVEN) is COMPUTED** from the corpus reports "
         "supplied to this run.{why}{light}").format(
            t=s["total"],
            why=sr["corpus_rung"]["why"] if not sr["corpus_rung"]["measured"] else "",
            light=sr["corpus_rung"]["what_would_light_it_up"]
            if not sr["corpus_rung"]["measured"] else ""),
        "",
        "**Anomalies: {n} across {k} class(es).** A rung satisfied above the "
        "stage a class reached. "
        "Not smoothed away and not promoted -- `over_failed` ({f}) means a lower "
        "rung has POSITIVE evidence against it, a real contradiction; "
        "`over_unmeasured` ({u}) means evidence exists above a hole in the "
        "record, which is a transcription job and not a build job.{rows}".format(
            n=an["total"], k=an["classes"],
            f=an["by_kind"].get("over_failed", 0),
            u=an["by_kind"].get("over_unmeasured", 0),
            rows=("" if not an["by_kind"].get("over_failed") else
                  " CONTRADICTIONS: " + ", ".join(
                      "`" + a["v1_class"] + "` (stage " + str(a["stage"]) + ")"
                      for a in an["rows"] if a["kind"] == "over_failed") + ".")),
        "",
    ]
    if sr["decision_claimed_but_unchecked"]:
        out += [
            "**{n} row(s) claim a decision this tool cannot find** "
            "-- `did_v2_migration_targets.json` gives them `decided_targets`, "
            "which its own header calls \"a signed decision no migrator "
            "implements yet\", but no decision line is quoted and checked "
            "for them and the class cites none. This caps NOTHING (the "
            "completion ladder no longer reads governance); it is a hole in the "
            "RECORD: {lst}.".format(n=len(sr["decision_claimed_but_unchecked"]),
                                    lst=", ".join("`" + c + "`" for c in
                                                  sr["decision_claimed_but_unchecked"])),
            "",
        ]
    out += _carried_md(s.get("carried_whole_as_v1"))
    out += _governance_md(sr["governance"])
    return out


def _carried_md(c):
    """The classes carried whole as v1, by verdict, denominator first
    ([the carry register lists v1 passthroughs], Jess Haley, 2026-12-15)."""
    if not c:
        return []
    by = c["by_verdict"]

    def names(v):
        return ", ".join("`" + n + "`" for n in by[v]) or "none"
    return [
        "**Carried whole as v1: {n} class(es)**, from {reg} `awaiting_home` carry "
        "register row(s) whose `when` says always ({miss}); corpora read: {den}. "
        "**Not done** (a corpus holds it; [generic migration means every class "
        "is settled] (2)): {nd} -- {nds}. **Deferred** (no corpus holds it; "
        "[corpora first]): {d} -- {ds}. Not measured: {nm}.".format(
            n=c["ledger_rows"], reg=c["register_rows"],
            miss=("every one has a ledger row" if not c["register_classes_with_no_ledger_row"]
                  else "no ledger row: " + ", ".join(
                      "`" + x + "`" for x in c["register_classes_with_no_ledger_row"])),
            den=c["census_denominator"],
            nd=len(by["not done"]), nds=names("not done"),
            d=len(by["deferred"]), ds=names("deferred"),
            nm=len(by["not measured"])),
        "",
    ]


def _governance_md(g):
    """The decision flag + the citation gaps, as their own section.

    A FIRST-CLASS OUTPUT WITH A DENOMINATOR: "nothing to see" and "nobody
    looked" must not print the same way. Nothing here is summed with a stage
    and nothing here is resolved -- an uncited decision line is listed for a
    reader to judge, never joined to a class by this tool.
    """
    j, c = g["join"], g["census"]
    st = g["by_state"]
    out = [
        "**Decisions -- is each class DECIDED? A FLAG, NOT A STAGE, and never "
        "added to one.** DENOMINATOR: {d} row(s) classified. **{signed} "
        "decided** ({by}), **{disputed} DISPUTED** (the record states two "
        "incompatible dispositions), **{unsigned} citing a decision line that "
        "does not resolve**, **{none} proposed (not decided)** -- no decision "
        "line is cited for the class (`tools/decision_citations.py`). A class "
        "is decided only when it cites a `TEAM-SIGN-OFF [tag]` line or a "
        "`Decided by <team member>, <date> [<tag>]:` line that exists.".format(
            d=g["denominator"], signed=st[G_SIGNED], disputed=st[G_DISPUTED],
            unsigned=st[G_UNSIGNED], none=st[G_NOT_FOUND],
            by=", ".join(f"{v} {k}" for k, v in sorted(g["signed_by"].items()))
            or "none"),
        "",
        "**The citation join, measured.** DENOMINATOR: {n} row(s) inspected; "
        "{m} carry a citation that resolves ({how}). It matches the row's OWN "
        "identity (its v1 name or its V_eta class, EXACTLY, with no "
        "normalisation), never what its migrator emits.".format(
            n=j["rows_inspected"], m=j["rows_with_a_resolved_citation"],
            how=", ".join(f"{v} on {k}" for k, v in sorted(j["matched_on"].items()))
            or "none"),
        "",
        "| rows with no resolved citation | cause |",
        "|---:|---|",
    ]
    for cause, n in j["unmoved_by_cause"].items():
        out.append(f"| {n} | {cause} |")
    if j["spelling_near_misses"]:
        out += [
            "",
            "⚠ **{n} cited class(es) match a ledger name ONLY after "
            "normalisation** (lowercase + strip underscores): {lst}. These are "
            "NOT joined; fix the spelling in `tools/decision_citations.py` or "
            "confirm they are different things.".format(
                n=len(j["spelling_near_misses"]),
                lst=", ".join("`{}` ~ `{}`".format(m["cited_class"],
                                                   m["ledger_name"])
                              for m in j["spelling_near_misses"])),
        ]
    out += [
        "",
        "**Where the decision lines are. DENOMINATOR: {d} document(s) read "
        "({x} generated artifact(s) excluded, carrying {xm} marker(s) between "
        "them -- a generated file quotes decisions, it does not hold them); "
        "{a} decision line(s) accepted ({kinds}), {r} rejected; {lc} cited by "
        "a class, {lu} cited by none. {ct} citation(s) from {cc} class(es); "
        "{cu} do not resolve.**".format(
            d=c["documents_read"], x=len(c["documents_excluded_as_generated"]),
            xm=c["markers_inside_excluded_documents"],
            a=c["accepted_lines"],
            kinds=", ".join(f"{v} {k}" for k, v in
                            c["accepted_lines_by_kind"].items()) or "none",
            r=len(c["rejected_lines"]), lc=c["lines_cited"],
            lu=len(c["uncited_lines"]), ct=c["citations_total"],
            cc=c["classes_citing"], cu=len(c["citations_unresolved"])),
        "",
    ]
    if c["citations_unresolved"]:
        out += [
            "⚠ **{n} citation(s) do not resolve**: {lst}. Each class renders "
            "as `citation UNRESOLVED`, never decided.".format(
                n=len(c["citations_unresolved"]),
                lst="; ".join("`{}` -> `{}` `[{}]`".format(
                    u["class"], u["document"], u["tag"])
                    for u in c["citations_unresolved"])),
            "",
        ]
    if c["uncited_lines"]:
        out += [
            "**{n} decision line(s) are cited by no class.** Most decide "
            "something that is not one class's disposition (a tenet, a naming "
            "rule, a field); if one does decide a class, that class should cite "
            "it: {lst}.".format(
                n=len(c["uncited_lines"]),
                # `tag` (document:line) -- the tag (or, untagged, the date)
                # is the anchor tools/check_citations.py verifies on the line.
                lst=" ".join("{}{}".format(
                    e["tag"] or e["date"] or "undated",
                    dc.cite_md(e["document"], e["line"], e["anchor"]).rstrip())
                    for e in c["uncited_lines"])),
            "",
        ]
    quiet = [r for r in c["rejected_lines"] if r["tag"]
             and not r["why"].startswith(("SUPERSEDED",
                                          "inside a fenced code block"))]
    if quiet:
        out += [
            "⚠ **{n} rejected line(s) carry a tag and read as a real decision**: "
            "{lst}. The direction is safe (less decided than reality, never "
            "more); changing which lines count is the team's call.".format(
                n=len(quiet),
                lst="; ".join("`{}` ({}:{}, cited by {})".format(
                    r["tag"], r["document"], r["line"],
                    ", ".join(r["cited_by_classes"]) or "no class")
                    for r in quiet)),
            "",
        ]
    return out


def _build_state_clause(r):
    """`SCHEMA: ... MIGRATOR: ...` -- never one undifferentiated verdict.

    The authored `flags` prose says "DECIDED AND SIGNED, BUILD NOT DONE" on
    eight rows. For `app` that is half true and misleading in the direction
    that costs work: `software` IS built and shipping, and only the migrator is
    outstanding, so a reader acting on the sentence re-authors existing schema.
    This clause is DERIVED from the built index and the emitted-target list, so
    it cannot drift from either.
    """
    bs = r.get("build_state") or {}
    if not bs.get("schema_targets_named"):
        return None
    built, missing = bs["schema_targets_built"], bs["schema_targets_missing"]
    schema = (f'SCHEMA: {len(built)} of {bs["schema_targets_named"]} decided target class(es) present in the built set')
    if built:
        schema += " (" + ", ".join(f"`{t}`" for t in built) + ")"
    if missing:
        schema += "; NOT built: " + ", ".join(f"`{t}`" for t in missing)
    # THREE STATES, NOT TWO. Until row 107 this clause said "does NOT emit them
    # yet" for a class whose emission is done by a BATCH POST-PASS -- and the
    # stage cell beside it now reads 3, so the artifact contradicted itself in
    # its own row. The batch-pass case is spelled out, with the pass named, so
    # a reader can see WHICH kind of code emits the decided target.
    if bs.get("migrator_emits_decided_targets"):
        migr = "MIGRATOR: emits them today"
    elif bs.get("batch_pass_emits_decided_targets"):
        em = bs.get("batch_pass_emits") or {}
        migr = ("MIGRATOR: the per-class migrator does NOT emit them; the DID "
                "BATCH POST-PASS(es) "
                + "; ".join(f"`did2.convert.{p}` -> "
                            + ", ".join(f"`{t}`" for t in sorted(ts))
                            for p, ts in sorted(em.items()))
                + " DECLARE the emission")
    else:
        migr = "MIGRATOR: does NOT emit them yet"
    return "⚑ " + schema + ". " + migr + "."


def _registry_rows_md(rr):
    """The ground-truth registry census, one paragraph, with its denominator
    first (rule 5). NOT MEASURED when the ground truth could not be read."""
    if not rr.get("measured"):
        return ("**No-registry-row census.** NOT MEASURED -- the NDI ground truth "
                "was not read (" + str(rr.get("why")) + ").")
    def names(v):
        return ", ".join(f"`{c}`" for c in v) if v else "none"
    return ("**No-registry-row census.** DENOMINATOR: {n} v1 classes in the NDI "
            "ground truth (`schemas/generated/did_v2_ndi_ground_truth.json`, NDI "
            "and NDIcalc-vis-matlab templates). {w} have a row in "
            "`schemas/registry/did_v2_migration_decisions.json`; **{r} have a "
            "ledger row but NO REGISTRY ROW** ({rl}): nothing in the registry "
            "says what happens to them, and their build stage reads \"no registry "
            "row\". {l} have no ledger row ({ll}).".format(
                n=rr["ground_truth_classes"], w=rr["with_registry_row"],
                r=len(rr["without_registry_row"]),
                rl=names(rr["without_registry_row"]),
                l=len(rr["without_ledger_row"]),
                ll=names(rr["without_ledger_row"])))


def write_ledger(veta, v1, rows):
    s = _summary(rows)
    lines = [
        "# V_eta migration coverage ledger",
        "",
        "*Generated by `tools/coverage.py` -- do NOT hand-edit; re-run after a schema "
        "or migrator change. " + LEDGER_BLURB + " Each row shows the V_eta document "
        "class(es) the v1 class MIGRATES INTO (from the curated `did_v2_migration_targets."
        "json`), its disposition, and its writer.*",
        "",
        f"**{s['total']} v1 source classes** ({s['by_source'].get('ndi', 0)} NDI/main "
        f"+ {s['by_source'].get('app', 0)} vhlab app) | by V_eta disposition: "
        + ", ".join(f"{k}={v}" for k, v in sorted(s["by_disposition"].items()))
        + f" | {s['with_migrator']} have a bespoke migrator"
        + (f" | ⚠ {s['gaps']} UNMAPPED (no V_eta class, no migrator)" if s["gaps"] else "")
        + ".",
        "",
        # THE NO-TARGET CENSUS, UNCONDITIONALLY AND WITH ITS DENOMINATOR. It
        # prints every bucket including the zeroes: an omitted line would make
        # "none of these" and "not counted" the same output, and a blank target
        # cell reading as settled is precisely the defect being closed.
        "**No-target census.** DENOMINATOR: {n} rows inspected; {b} name no target "
        "class of any kind. Across ALL {n} rows the recorded no-target dispositions "
        "are **{dis} dissolved** (signed, final -- note a dissolution is a fact "
        "about the DECISION, so a row can carry one while its migrator still emits "
        "the class today), **{disp} DISPUTED**, **{pt} signed passthroughs** whose "
        "decided target is the class itself, **{sbm} settled by a dataset map** "
        "whose decision line names the map as the class's home, awaiting it{sbmlist}, "
        "**{car} carried whole as v1** by an "
        "`awaiting_home` carry register row (no v2 home yet; see \"Carried whole "
        "as v1\" for each one's not done / deferred), and **{gap} with NO TARGET "
        "AND NO DISSOLUTION RECORDED**{gaplist}. Only the last is a missing record; the "
        "blank rows not otherwise accounted for are test/demo scaffolding or "
        "pre-V_zeta dissolutions, already labelled in the disposition column. A "
        "blank cell is no longer expressible: a row with no target must carry a "
        "transcribed sign-off saying so, or it renders as a gap.".format(
            n=s["total"], b=s["no_target"]["rows_naming_no_target"],
            dis=s["no_target"]["by_reason"][NO_TARGET_DISSOLVED],
            disp=s["no_target"]["by_reason"][NO_TARGET_DISPUTED],
            pt=s["no_target"]["by_reason"][NO_TARGET_PASSTHROUGH],
            car=s["no_target"]["by_reason"][NO_TARGET_CARRIED],
            gap=s["no_target"]["by_reason"][NO_TARGET_UNRECORDED],
            sbm=s["no_target"]["by_reason"][NO_TARGET_SETTLED_BY_MAP],
            sbmlist=(" (" + ", ".join(f"`{c}`"
                                      for c in s["no_target"]["settled_by_map"]) + ")"
                     if s["no_target"]["settled_by_map"] else ""),
            gaplist=(" (" + ", ".join(f"`{c}`"
                                      for c in s["no_target"]["target_gaps"]) + ")"
                     if s["no_target"]["target_gaps"] else "")),
        "",
        _registry_rows_md(s["registry_rows"]),
        "",
    ]
    lines += _stage_rollup_md(s)
    lines += [
        # TWO COLUMNS, TWO QUANTITIES, NEVER SUMMED. `build stage` is what
        # exists for this class; `governance` is whether the team's agreement
        # can be found. A single column merging them is the shape that reported
        # 95 of 102 classes as "no progress".
        "| v1 class | build stage | governance | → V_eta target(s) | what happens to it | disposition | source |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        chips = ["`" + t + "`" for t in r["targets"]]
        chips += ["`" + t + "`*" for t in r["second_pass"]]  # * = NDI second pass
        # ORDER MATTERS, and getting it wrong is silent. `decided` rows have NO
        # chips by construction, so this must be tested BEFORE the empty case --
        # placed after it, the branch below never fires and every signed-unbuilt
        # row prints "—". Caught by reading the rendered table, not the code.
        # THE REASON OUTRANKS THE BRANCH, and this order is not cosmetic.
        # `imageCollection` has no curated entry at all, so it never reached the
        # `decided` branch and rendered as a bare "—" while the census counted
        # it as a gap: the artifact and its own summary line disagreed, and the
        # dash was the reassuring half. A row carrying a recorded reason and no
        # target of any kind now states that reason first, whatever produced it.
        if (r.get("no_target_reason")
                and not (r["targets"] or r["second_pass"] or r["decided_targets"])):
            tgt = _no_target_cell(r)
        elif r.get("target_source") == "decided":
            dt = r.get("decided_targets") or []
            # THE `else` BRANCH USED TO READ "· **will dissolve / be deleted**
            # (no target by design)" -- an assertion produced by an empty list.
            # It was printed for seven rows and it was wrong for `filter`,
            # whose signed model makes it a `frequency_filter` document. A
            # dissolution now has to be SAID (NO_TARGET_BY_DECISION, with the
            # sign-off quoted); anything else renders as the gap it is.
            if r.get("no_target_reason") == NO_TARGET_PASSTHROUGH:
                # "will become `projectvar`" was the previous rendering of a
                # class whose decided target is ITSELF, and it reads as pending
                # work. It is the opposite: the decision is that nothing
                # happens to it, and that decision is made and signed.
                tgt = _no_target_cell(r)
            else:
                tgt = ("· **will become** " + " + ".join("`" + t + "`" for t in dt)
                       # Present tense here read as ALREADY DONE while the sibling
                       # branch above says "will become" -- and `ngrid` is signed to
                       # dissolve but CANNOT be (two consumers remain). The status
                       # column carries completion; the tense must not contradict it.
                       if dt else _no_target_cell(r))
        elif not chips:
            tgt = "⚠ **unmapped**" if r["gap"] else "—"
        elif r.get("target_source") == "uncurated":
            # A migrator runs but nothing records what it emits. Distinct from
            # both a measured target and a passthrough, and actionable: it is a
            # missing row in did_v2_migration_targets.json.
            tgt = "⚠ migrator runs, **output unrecorded**"
        elif r.get("target_source") == "passthrough":
            # NOT rendered as a migration. No migrator emits this; the document
            # simply reaches validation under the same-name class. Fifteen of
            # these carry a signed decision naming a DIFFERENT target, so
            # printing `X -> X` here read as a contradiction of the plan.
            tgt = "· passes through as `{}` (no migrator; target unrecorded)".format(r["targets"][0])
        else:
            tgt = " + ".join(chips)
            if r["carried"]:
                tgt += " · on " + ", ".join("`" + c + "`" for c in r["carried"])
            # A row that EMITS something today can still carry a signed target
            # it does not emit yet, and until now that never reached the table:
            # only the `decided` branch above printed `decided_targets`, so
            # `epochfiles_ingested -> ingestion_manifest` and the four
            # `method_parameters` folds were invisible in the rendered ledger
            # while sitting in the JSON. Emitted and decided are different
            # voices, printed as different clauses, never merged.
            _have = target_keys(r["targets"])
            dt = [t for t in (r.get("decided_targets") or [])
                  if target_key(t) not in _have]
            if dt:
                tgt += " · **will become** " + " + ".join("`" + t + "`" for t in dt)
            # A SIGNED DISSOLUTION ON A ROW THAT STILL EMITS ITSELF. Emitting
            # the source class back out is what a guarded passthrough does; it
            # is TODAY, and it must not hide a decision that the class goes
            # away. `binaryseries_parameters` is exactly this shape, and
            # rendering only the emitted chip made a retired class read as a
            # settled 1:1 migration.
            elif r.get("no_target_reason") == NO_TARGET_DISSOLVED:
                tgt += " · **but is SIGNED TO DISSOLVE** -- no target class"
            elif r.get("no_target_reason") == NO_TARGET_DISPUTED:
                tgt += " · ⚠ **DISPUTED disposition**"
        if r.get("carried_whole_as_v1") and "**CARRIED WHOLE AS v1** (" not in tgt:
            tgt += " · " + _carried_clause(r["carried_whole_as_v1"])
        # THE ACCOUNT, IN THE TABLE. This footer used to say "see
        # did_v2_migration_targets.json for the per-class `how`" -- which is to say,
        # the one field that answers the question was in a different file, behind
        # a git checkout. That is exactly why the question could not be answered
        # for a team. Pipes and newlines are escaped so a long sentence cannot
        # break the table.
        acct = (r.get("how") or "").strip()
        if r.get("no_target_account"):
            acct = (acct + " " if acct else "") + r["no_target_account"].strip()
        if r.get("target_flags"):
            acct = (acct + " " if acct else "") + "⚠ " + r["target_flags"].strip()
        # LAST, DELIBERATELY. It is the measured half, and it must be readable
        # as a correction to whatever the authored prose above it claimed.
        _bsc = _build_state_clause(r)
        if _bsc:
            acct = (acct + " " if acct else "") + _bsc
        acct = acct.replace("|", "\\|").replace("\n", " ") or "—"
        lines.append(
            f"| `{r['v1_class']}` | {_stage_cell(r)} | {_governance_cell(r)} "
            f"| {tgt} | {acct} "
            f"| {r['disposition']} | {r['source']} |")
    lines.append("")
    lines.append("*`class`\\* = minted in the NDI second pass. "
                 "\"on `subject`\" = the pre-existing class the statements attach to. "
                 "**will become** = a signed decision that no migrator implements yet. "
                 "The `what happens to it` column is the authored per-class account; "
                 "`⚠` prefixes its caveat; `⚑` prefixes the DERIVED build state, "
                 "which states the SCHEMA half and the MIGRATOR half separately and "
                 "may correct an authored `BUILD NOT DONE` beside it.*")
    lines.append("")
    Path(LEDGER).write_text("\n".join(lines))


def write_ledger_json(rows):
    """Machine-readable ledger for the web viewer (Coverage panel)."""
    doc = {
        "title": "V_eta migration coverage ledger",
        "description": LEDGER_BLURB.replace(" -- ", " — "),
        "summary": _summary(rows),
        "rows": rows,
    }
    Path(LEDGER_JSON).write_text(json.dumps(doc, indent=2) + "\n")


def _print_stage_rollup(s):
    """The stage histogram on the console, denominator first.

    `gates.py` matches a HEADLINE COUNT per step and fails a step that exits 0
    while printing none, so this line is also the step's evidence that the
    classifier ran at all.
    """
    sr = s["stage_rollup"]
    hl, cap, ntr, gov = (sr["headline"], sr["capped"],
                         sr["no_target_recorded"], sr["governance"])
    # LEADS WITH THE MEASURED RUNG. `gates.py` matches the first headline count
    # per step, so this line is also what CI sees -- and what it should see is
    # the build fact, not the bookkeeping one.
    print("  build ladder: DENOMINATOR %d row(s) classified, %d UNCLASSIFIABLE%s"
          % (sr["classified"], sr["unclassifiable"],
             ("" if not sr["unclassifiable_rows"] else
              " (" + ", ".join(u["v1_class"]
                               for u in sr["unclassifiable_rows"]) + ")")))
    print("      rung 1 %-42s %d yes / %d no / %d n/a / %d NOT MEASURED  <- fully measured, so it leads"
          % (hl["name"], hl["yes"], hl["no"], hl["n/a"], hl["not measured"]))
    for n in range(5):
        print("      stage %d  %-46s %4d at this stage | %s satisfied on its own"
              % (n, STAGE_NAMES[n], sr["by_stage_reached"][str(n)],
                 (str(s["total"]) + " (by construction)") if n == 0
                 else str(sr["per_stage_satisfied_independently"][str(n)])))
    print("      capped by a lower rung: %d | GENUINELY UNTOUCHED (no rung satisfied at all): %d%s"
          % (cap["rows"], cap["genuinely_untouched"],
             (" (" + ", ".join(cap["genuinely_untouched_rows"]) + ")")
             if cap["genuinely_untouched_rows"] else ""))
    # The untouched names alone read as six units of unbuilt work. Every one
    # carries a recorded disposition, and for a PASSTHROUGH no per-class
    # migrator is expected at all -- so the reason is printed beside the name
    # rather than left for a reader to look up six times.
    if cap.get("genuinely_untouched_detail"):
        print("        -- of those, %d are a RECORDED PASSTHROUGH (a passthrough "
              "carries the document through unchanged, so no per-class migrator "
              "is expected):" % cap["genuinely_untouched_recorded_passthrough"])
        for u in cap["genuinely_untouched_detail"]:
            print("             %-22s disposition=%-32s target_source=%s"
                  % (u["v1_class"], u["disposition"], u["target_source"]))
    print("      nothing built but EXCUSED by a signed dissolution: %d%s"
          % (cap["nothing_built_but_excused_by_a_signed_dissolution"],
             (" (" + ", ".join(cap["nothing_built_but_excused_rows"]) + ")")
             if cap["nothing_built_but_excused_rows"] else ""))
    print("      no target recorded on %d row(s) -- rungs 2+3 unreadable for them, "
          "and the signature join moves %d of them (a decision citation names a LINE, "
          "not a target)" % (ntr["rows"], ntr["moved_by_the_signature_join"]))
    an = sr["anomalies"]
    print("      anomalies: %d across %d class(es) (%d over a FAILED rung, "
          "%d over an UNMEASURED rung)"
          % (an["total"], an["classes"], an["by_kind"].get("over_failed", 0),
             an["by_kind"].get("over_unmeasured", 0)))
    print("      stage 4: *** NOT MEASURED *** -- " + sr["corpus_rung"]["why"]
          if not sr["corpus_rung"]["measured"] else
          "      stage 4: computed from corpus reports")
    # GOVERNANCE, PRINTED SEPARATELY AND AFTER. It is not part of the ladder and
    # it is not summed with it.
    gst, gj, gc = gov["by_state"], gov["join"], gov["census"]
    print("  decisions (a FLAG, never a stage): DENOMINATOR %d row(s) -- "
          "%d decided, %d DISPUTED, %d citation UNRESOLVED, %d proposed (not "
          "decided)"
          % (gov["denominator"], gst[G_SIGNED], gst[G_DISPUTED],
             gst[G_UNSIGNED], gst[G_NOT_FOUND]))
    print("      citation join: %d of %d row(s) carry a citation that resolves"
          % (gj["rows_with_a_resolved_citation"], gj["rows_inspected"]))
    for cause, n in gj["unmoved_by_cause"].items():
        print("        %4d  %s" % (n, cause))
    print("      decision lines: %d document(s) read, %d accepted, %d rejected; "
          "%d cited by a class, %d by none; %d citation(s), %d unresolved"
          % (gc["documents_read"], gc["accepted_lines"],
             len(gc["rejected_lines"]), gc["lines_cited"],
             len(gc["uncited_lines"]), gc["citations_total"],
             len(gc["citations_unresolved"])))
    for u in gc["citations_unresolved"]:
        print("      *** UNRESOLVED citation: %s -> %s [%s] -- %s"
              % (u["class"], u["document"], u["tag"], u["why"]))
    if gj["spelling_near_misses"]:
        print("      *** %d cited class(es) match a ledger name ONLY after "
              "normalisation: %s"
              % (len(gj["spelling_near_misses"]),
                 ", ".join("%s ~ %s" % (m["cited_class"], m["ledger_name"])
                           for m in gj["spelling_near_misses"])))


def _corpus_roots(argv):
    """Corpus report roots from --corpus-reports and the environment.

    Both, not one: a CI job sets the variable, a human passes the flag, and a
    tool that reads only one of them reports NOT MEASURED at the exact moment
    the evidence is on disk.
    """
    roots = []
    for i, a in enumerate(argv):
        if a == "--corpus-reports" and i + 1 < len(argv):
            roots.append(argv[i + 1])
        elif a.startswith("--corpus-reports="):
            roots.append(a.split("=", 1)[1])
    env = os.environ.get(CORPUS_REPORTS_ENV)
    if env:
        roots.extend(p for p in env.split(os.pathsep) if p)
    return roots


def main():
    check_only = "--check" in sys.argv
    # RULE 5, BEFORE ANYTHING ELSE: this tool's universe is two sibling
    # checkouts, and until 2026-08-12 it never said whether it had them. On a
    # GitHub runner `/home/user` does not exist and did-schema sits at
    # $GITHUB_WORKSPACE/did-schema, so `find_repo`'s third candidate for
    # DID-matlab is $GITHUB_WORKSPACE/DID-matlab -- which is not the checkout,
    # because the WORKSPACE DIRECTORY IS the DID-matlab checkout. So DIDM came
    # back None, the migrator scan was skipped whole (`migrator_files` returns
    # an empty set), the 11 vhlab app classes that have no NDI template were
    # dropped, and the tool wrote a 91-row ledger reporting `10 yes / 81 no` on
    # rung 1 -- against 102 rows and `86 yes / 16 no` locally. It exited 0 and
    # said nothing. A tool whose answer depends on a path it silently failed to
    # find must announce the path first.
    print("DENOMINATOR: sibling checkouts this ledger is derived from -- "
          + ", ".join(f"{n}: {p or '*** NOT FOUND'}"
                      for n, p in (("NDI-matlab", NDI), ("DID-matlab", DIDM))))
    if not DIDM:
        print("  *** DID-matlab NOT FOUND: the migrator scan cannot run, so "
              "rung 1 reads `no` for every class and app classes with no NDI "
              "template are absent from the ledger entirely. Set DID_MATLAB.")
    if not NDI:
        print("  *** NDI-matlab NOT FOUND: the did_v1 template universe is "
              "unreadable. Set NDI_MATLAB.")
    # FIRST, UNCONDITIONALLY, AND FATAL. Every transcribed sign-off is
    # re-read from the document it cites before a single row is built, so a
    # citation that has gone stale (a plan reworded, a document renamed) stops
    # the ledger instead of being carried forward as a quotation nobody
    # rechecked. `--check` runs it too: a stale citation is a CI failure.
    cite_lines, cite_fails = check_decision_citations()
    for ln in cite_lines:
        print(ln)
    if cite_fails:
        for f in cite_fails:
            print("  FAIL: " + f)
        sys.exit(f'coverage: {len(cite_fails)} transcribed decision(s) no longer match the document they cite.')

    veta = veta_index()
    emitted = emitted_classes()
    new, ack = guardrail(veta, emitted)

    print(f"guardrail: {len(emitted)} emitted class_names checked against V_eta schema")
    for c, f in ack:
        print(f"  [known] {c:30} <- {', '.join(f)}")
    if new:
        print("  NEW VIOLATIONS (emitted but not in V_eta schema -- revived/invented):")
        for c, f in new:
            print(f"    {c:30} <- {', '.join(f)}")
    else:
        print("  OK: no new revived/invented classes.")

    if check_only:
        sys.exit(1 if new else 0)

    # STAGE 5's INPUT, read before the rows are built so the stage is computed
    # rather than back-filled. Absent on this container and in CI today; the
    # rollup says so in those words rather than defaulting to "not reached".
    CORPUS_SCAN.clear()
    CORPUS_SCAN.update(load_corpus_evidence(_corpus_roots(sys.argv)))

    veta, v1, rows = build_ledger()
    # THE LEFT-HAND SIDE'S OWN DENOMINATORS, printed before the ledger line that
    # quotes `N v1 classes`. Both reads below feed that number and both used to
    # swallow their failures, so `102 v1 classes` could have read 101 with
    # nothing to compare it against.
    ts = TEMPLATE_SCAN
    print(f'  DENOMINATOR: NDI templates from {ts["source"]} -- '
          f'{ts["candidates"]} candidate(s), {ts["classes"]} class(es) captured, '
          f'{ts["unreadable"]} UNREADABLE, {ts["unparseable"]} unparseable, '
          f'{ts["not_a_document_class"]} not a document class')
    if ts["refs_tried"]:
        print("  *** FELL BACK: " + "; ".join(ts["refs_tried"])
              + f' -- read {ts["source"]} instead. A lagging NDI branch or the '
                "working tree ships FEWER classes than origin/main.")
    if ts["unreadable"] or ts["unparseable"]:
        print("  *** SOME TEMPLATES WERE NOT CAPTURED. The v1 universe below is "
              "over the survivors.")
    nc = NDICALC_SCAN
    if nc["measured"]:
        print(f'  DENOMINATOR: NDIcalc-vis-matlab templates from {nc["source"]} -- '
              f'{nc["candidates"]} candidate(s), {nc["classes"]} class(es); '
              f'{len(nc["added"])} not already a v1 class (by name, ignoring case and underscores), added: '
              + (", ".join(sorted(nc["added"])) or "none"))
    else:
        print("  NDIcalc-vis-matlab templates: NOT MEASURED -- " + str(nc["why"]))
    tm = TARGETS_SCAN
    print("  DENOMINATOR: curated target map -- "
          + (f'{tm["rows"]} class row(s) read from '
             f'{os.path.basename(TARGETS)}' if tm["read"]
             else f'NOT READ ({tm["why"]})'))
    if not tm["read"]:
        print("  *** EVERY ROW'S `targets` COLUMN IS EMPTY BECAUSE OF THAT, not "
              "because no migrator emits anything.")
    if v1:
        write_ledger(veta, v1, rows)
        write_ledger_json(rows)
        s = _summary(rows)
        print(f"ledger: wrote {os.path.relpath(LEDGER, SCHEMA_ROOT)} + "
              f"{os.path.relpath(LEDGER_JSON, SCHEMA_ROOT)} ({len(v1)} v1 classes"
              + (f", {s['gaps']} UNMAPPED" if s["gaps"] else "") + ")")
        nt = s["no_target"]
        print('  no-target census: DENOMINATOR %d rows, %d naming no target -- %d dissolved, %d DISPUTED, %d settled by a dataset map, %d carried whole as v1, %d GAP%s (+%d self-target passthroughs, which do name a target)'
              % (s["total"], nt["rows_naming_no_target"],
                 nt["by_reason"][NO_TARGET_DISSOLVED],
                 nt["by_reason"][NO_TARGET_DISPUTED],
                 nt["by_reason"][NO_TARGET_SETTLED_BY_MAP],
                 nt["by_reason"][NO_TARGET_CARRIED],
                 nt["by_reason"][NO_TARGET_UNRECORDED],
                 (" (" + ", ".join(nt["target_gaps"]) + ")")
                 if nt["target_gaps"] else "",
                 nt["by_reason"][NO_TARGET_PASSTHROUGH]))
        _print_batch_pass_rollup(s["batch_pass"])
        _print_emitted_by_rollup(rows)
        _print_stage_rollup(s)
        cw = s["carried_whole_as_v1"]
        print("  carried whole as v1: DENOMINATOR %d register row(s), %d ledger row(s); "
              "corpora read: %s" % (cw["register_rows"], cw["ledger_rows"],
                                    cw["census_denominator"]))
        for v in ("not done", "deferred", "not measured"):
            print("      %-13s %2d  %s" % (v, len(cw["by_verdict"][v]),
                                         ", ".join(cw["by_verdict"][v])))
        if _print_registry_rows(s["registry_rows"]):
            sys.exit("coverage: a v1 class in the NDI ground truth has no ledger "
                     "row, or no registry row and is not in KNOWN_NO_REGISTRY_ROW.")
    else:
        print("ledger: SKIPPED (NDI-matlab sibling not found)")


def _print_registry_rows(rr):
    """Print the no-registry-row census, denominator first. Returns True when
    it must fail: a ground-truth class with no ledger row, or with no registry
    row and not in KNOWN_NO_REGISTRY_ROW."""
    if not rr.get("measured"):
        print("  no-registry-row census: NOT MEASURED -- " + str(rr.get("why")))
        return False
    gs = GROUND_TRUTH_SCAN
    print("  no-registry-row census: DENOMINATOR %d v1 class(es) in the NDI ground "
          "truth; %d with a registry row, %d with NO REGISTRY ROW, %d with no "
          "ledger row; %d added to the ledger from the ground truth alone%s"
          % (rr["ground_truth_classes"], rr["with_registry_row"],
             len(rr["without_registry_row"]), len(rr["without_ledger_row"]),
             len(gs.get("added") or []),
             (" (" + ", ".join(gs["added"]) + ")") if gs.get("added") else ""))
    print("      no registry row: " + (", ".join(rr["without_registry_row"]) or "none"))
    if rr["stale"]:
        print("      stale in KNOWN_NO_REGISTRY_ROW (now has a registry row; remove it): "
              + ", ".join(rr["stale"]))
    fail = False
    if rr["without_ledger_row"]:
        print("  FAIL: ground-truth class(es) with no ledger row: "
              + ", ".join(rr["without_ledger_row"]))
        fail = True
    if rr["new"]:
        print("  FAIL: ground-truth class(es) with no registry row, not in "
              "KNOWN_NO_REGISTRY_ROW: " + ", ".join(rr["new"]))
        fail = True
    return fail


if __name__ == "__main__":
    main()
