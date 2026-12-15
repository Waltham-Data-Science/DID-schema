#!/usr/bin/env python3
"""Do the DID corpus gate and NDI production run the SAME batch post-passes?

WHY THIS EXISTS

The v2 (did_v2) migration is two halves. `did2.convert.v1_to_v2` converts one
document at a time; a chain of BATCH POST-PASSES then runs over the whole
migrated corpus to do what a single-document migrator cannot -- mint epochs,
resolve session anchors, fold citation graphs, assemble subject tiers.

Nothing composes that chain in `DID-matlab/src`. Every pass has ZERO call
sites there, which is not a defect -- they are library functions, and the
CALLER composes them. There are two callers:

    DID-matlab tests/+did2/+unittest/+helpers/runCorpusDiscovery.m
        the six-corpus gate, ~633,000 documents, the expensive measurement
        this project trusts

    NDI-matlab src/ndi/+ndi/+migrate/
        what actually migrates a user's data

**Those two lists are allowed to differ, and they DO -- but nothing compared
them.** NDI's own source says so, in `+ndi/+migrate/+internal/epochAnchorFold.m`:

    it was invisible to the DID corpus gate because that gate runs the coarse
    did2.convert.resolveDeferredBaths instead, which NDI deliberately
    substitutes this assembler for ... two pipelines emitting different
    classes for one concept, and nothing comparing them.

and `+ndi/+migrate/local.m` records what that cost:

    Ten divergent rows is enough noise to hide an eleventh, which is precisely
    how resolveDatasetEntities came to sit unwired.

That is the failure mode. A DECLARED divergence is fine -- NDI supersedes
`resolveDeferredBaths` with `stimulusBathToBath` on purpose, and says so in
four places. An UNDECLARED one is a pass that runs in the gate and not in
production (so the corpus proves a pipeline nobody ships) or in production and
not in the gate (so it ships unmeasured). Both are invisible today, and one of
them has already happened.

WHAT THIS DOES NOT DO. It does not decide which side is right, it does not
require the lists to match, and it never edits either repo. It requires only
that every difference be DECLARED, with a reason, in `DECLARED_DIVERGENCES`
below. An undeclared difference is the failure.

RULE 5 THROUGHOUT. Both denominators print first and unconditionally: files
scanned and passes found, per side. A run that scanned nothing must not be
readable as a run that found no divergence -- that is the `silentLoss` defect,
which printed "0 empty edges" for two days while reading no documents.
"""
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The harness that composes the chain for the six-corpus gate.
HARNESS = os.path.join("tests", "+did2", "+unittest", "+helpers",
                       "runCorpusDiscovery.m")
# NDI's production migration package.
NDI_MIGRATE = os.path.join("src", "ndi", "+ndi", "+migrate")

# Not passes: the per-document converter and the cross-cutting rename step run
# inside v1_to_v2, not as batch post-passes, so they are not part of this
# comparison. `readers` is a subpackage, not a pass. `migrationTime` is a
# timestamp helper, not a pass: it returns the run's creation time and pins it
# (DID-matlab +did2/+convert/migrationTime.m, [no invented values]); NDI's
# ndi.migrate.local pins it once around the pipeline, and the passes call it.
# `roundtrip` is the subpackage that rebuilds v1 documents to CHECK a batch
# (did2.convert.roundtrip.wholeBatch, [every v1 id survives]); it writes no
# document, so it is a check, not a post-pass. NDI's production pipeline does
# not run it (no `roundtrip` call under +ndi/+migrate at NDI-matlab V2 3e0a2ca8).
# `epochIndex` is named on the NDI side only through its static key helper
# (did2.convert.epochIndex.pairKey, in +internal/expectedEpochPairs.m), which
# builds a lookup key and is not a pass.
# `mintId` and `mintKey` are the deterministic-id helpers of [migration
# reliability practices] (b) (DID-matlab +did2/+convert/mintId.m, mintKey.m):
# mintId returns the id of a document the migration mints, mintKey the key a
# v1 source's minted ids derive from; v1_to_v2 opens the context for each
# source. NDI's second pass calls them by name (e.g. +internal/strainAssembly.m,
# +internal/sessionCohort.m at NDI-matlab V2 d135bdc7); they transform no
# document, so they are helpers, not passes.
# `timeModel` only reports whether the loaded schema declares the time model:
# it returns cache.hasTimeModel(), a logical, and writes no document
# (DID-matlab +did2/+convert/timeModel.m:1,17 at V2 6eb597a5); NDI asks it in
# +internal/stimulusBathToBath.m:275 (NDI-matlab V2 ef5ad67f).
# `sessionTime` builds and returns the session's one shared time for its
# caller (did2.build.timeReference, +did2/+convert/sessionTime.m:1,43 at
# 6eb597a5; with 'FoldedId' it also lists the folded id in the run's report)
# and adds nothing to a batch; NDI's bath assembly takes it as an anchor in
# +internal/stimulusBathToBath.m:282 (ef5ad67f).
NOT_A_PASS = {"v1_to_v2", "universalRenames", "readers", "migrators",
              "migrators_e", "migrators_i", "migrators_j", "v",
              "migrationTime", "roundtrip", "epochIndex", "mintId", "mintKey",
              "timeModel", "sessionTime"}

# ---------------------------------------------------------------------------
# THE DECLARED DIVERGENCES. Each entry is a pass that one side runs and the
# other deliberately does not, plus WHY -- and the why must be checkable
# against the source, not an assertion made here.
#
# Adding a row to this table is a claim that a human decided the divergence.
# It is deliberately inconvenient: a reason is required, and the reason is
# printed in the report every run, so a stale one is visible rather than
# buried.
# ---------------------------------------------------------------------------
DECLARED_DIVERGENCES = {
    "regionPartIds": (
        "NDI ONLY AS A NAMED CALL, NOT A BATCH PASS. did2.convert.regionPartIds "
        "computes a region part's document ids ([region part ids computed]); "
        "NDI-matlab V2 0b287a75 calls it in "
        "+ndi/+migrate/+internal/pathSPromotion.m (NDI-matlab #1285), and both "
        "sides now run did2.convert.resolveRegionParts as a pass, which calls "
        "it too. CONSEQUENCE: the function is corpus-exercised inside "
        "resolveRegionParts; NDI's pathSPromotion call site is exercised by "
        "NDI's unit tests and e2e, not by the six-corpus gate."),
    "resolveDeferredBaths": (
        "HARNESS ONLY. NDI deliberately substitutes "
        "ndi.migrate.internal.stimulusBathToBath, which its own source calls "
        "\"the LIVE-session counterpart of the coarse "
        "did2.convert.resolveDeferredBaths.makeBathVeta\" "
        "(+ndi/+migrate/local.m, +ndi/+migrate/+internal/epochAnchorFold.m). "
        "CONSEQUENCE, recorded because it is not benign: the six-corpus gate "
        "measures the coarse pass, so NDI's bath assembly -- the one that "
        "ships -- is exercised by NDI's unit tests alone and by no corpus."),
    "mintSessionDuring": (
        "NDI ONLY AS A NAMED STEP. NDI's second pass calls it directly in "
        "+ndi/+migrate/local.m to anchor the stimulus manipulations it mints "
        "(the marker set in +ndi/+migrate/+internal/stimulusPresentationToItem.m). "
        "The harness does run the same function, but only inside "
        "did2.convert.foldGenericFiles (and for lightsheet_zarr_pyramid's "
        "marker). CONSEQUENCE: the function is corpus-measured, but NDI's "
        "stimulus call site is exercised by NDI's unit tests and e2e, not by "
        "the six-corpus gate, which runs no NDI second pass."),
    "migrationRecord": (
        "NDI ONLY AS A NAMED CALL, NOT A BATCH PASS. did2.convert.migrationRecord "
        "writes the run's one `migration` document and its report "
        "([migration record writer]); NDI calls it in +ndi/+migrate/local.m and "
        "DID-matlab in did2.convert.fromV1Database. CONSEQUENCE: the corpus "
        "harness (runCorpusDiscovery) writes no record, so the record is "
        "exercised by DID-matlab's and NDI's unit tests and NDI's e2e, not by "
        "the six-corpus gate."),
    "carryElementSubject": (
        "NDI ONLY AS A NAMED CALL, NOT A BATCH PASS. "
        "did2.convert.carryElementSubject records a migrated element's v1 "
        "subject in the run's migration report as a one-field carry "
        "(carry-172, [one-field carry in the migration report]); NDI's second "
        "pass calls it in +ndi/+migrate/local.m for each element "
        "ndi.migrate.internal.observesRetirement decides is carried, from "
        "its v1 subject (VH-Lab/NDI-matlab#1279; no `observes` relation in "
        "v2, VH-Lab/NDI-matlab#1316). It transforms no document. "
        "CONSEQUENCE: the corpus harness runs no NDI second pass, so the "
        "carry is exercised by DID-matlab's and NDI's unit tests and NDI's "
        "corpus tests (B, 20211116, Dab), not by the six-corpus gate."),
    "probemapSubjects": (
        "HARNESS ONLY AS A NAMED CALL, NOT A BATCH PASS. "
        "did2.convert.probemapSubjects indexes the batch's epochprobemap "
        "subjectstrings per v1 element, so migrators_j.element can carry a "
        "probe whose rows name another subject or type (carry-170); "
        "did2.convert.v1_to_v2 resets and loads it before the first migrator "
        "runs, on both sides (NDI reaches it through v1_to_v2 in "
        "+ndi/+migrate/local.m). The harness (runCorpusDiscovery) also reads "
        "its 'census' after v1_to_v2 to print the probe-map counts. It "
        "transforms no document. CONSEQUENCE: none for coverage; the index "
        "is corpus-exercised inside v1_to_v2 on both sides."),
    "bathTermCorrections": (
        "NDI ONLY AS A NAMED CALL, NOT A BATCH PASS. "
        "did2.convert.bathTermCorrections holds the two tables a v1 bath "
        "mixture's chemical and unit terms pass through. NDI calls it in "
        "+ndi/+migrate/+internal/stimulusBathToBath.m and "
        "bathUnmappedChemicals.m (carry-180), and names it in "
        "+ndi/+migrate/local.m; the harness reaches the same tables inside "
        "did2.convert.resolveDeferredBaths (and the per-document "
        "migrators_j mixture helpers). It transforms no document on its own. "
        "CONSEQUENCE: the tables are corpus-exercised through "
        "resolveDeferredBaths; NDI's stimulusBathToBath call sites are "
        "exercised by NDI's unit tests and e2e, not by the six-corpus gate "
        "(as `resolveDeferredBaths` above)."),
    "consumeImageLabels": (
        "HARNESS ONLY. did2.convert.consumeImageLabels removes the v1 "
        "`ontologyLabel` of an image that migrated with the label as its "
        "variable ([an image's label is its variable]; [labelled masks "
        "migrate; maps wait for the dataset map]); runCorpusDiscovery runs it "
        "after foldGenericFiles. NDI applies the same rule in its own second "
        "pass, ndi.migrate.internal.ontologyLabelSubjects (called in "
        "+ndi/+migrate/local.m; its report counts `image_labels_consumed`), "
        "with its copy of the table, ndi.migrate.internal.imageLabelTerm, as "
        "the pass's own header says. CONSEQUENCE: the six-corpus gate "
        "measures DID-matlab's pass; NDI's copy is exercised by NDI's unit "
        "tests (TestOntologyLabelSubjects) and e2e, not by the six-corpus "
        "gate."
        " Accepted: Jess Haley, 2026-12-15 [four pipeline divergences accepted] (did_v2_go_forward_class_audit.md)."),
    "carryUnnamedEntities": (
        "NDI ONLY. did2.convert.carryUnnamedEntities carries whole as v1 an "
        "entity no interaction in its session names, with the assertions "
        "about it (carry-206, [an entity no interaction names is carried for "
        "mapping]); by [unnamed-entity carry runs after the second pass] it "
        "runs at the end of +ndi/+migrate/local.m, after NDI's second pass "
        "(which also creates interactions), and only where session "
        "membership is stated. The harness runs no NDI second pass, so it "
        "cannot run it at the decided point. CONSEQUENCE: exercised by "
        "DID-matlab's unit tests (testCarryUnnamedEntities) and NDI's e2e, "
        "not by the six-corpus gate."
        " Accepted: Jess Haley, 2026-12-15 [four pipeline divergences accepted] (did_v2_go_forward_class_audit.md)."),
    "sessionLedger": (
        "NDI ONLY AS A NAMED CALL, NOT A BATCH PASS. did2.convert.sessionLedger "
        "holds, outside the documents, the session of each v2 body emitted "
        "with none stored ([session membership is stated, not stored]). "
        "did2.convert.v1_to_v2 and did2.build.document record into it and the "
        "batch passes (epochMint, foldGenericFiles, resolveValidIntervals, "
        "resolveRegionParts, resolveDatasetEntities, ...) read it inside "
        "themselves, on both sides; NDI names it only to clear it at the "
        "start of the outermost run (+ndi/+migrate/local.m) and to read it in "
        "ndi.migrate.internal.sessionOf. It transforms no document. "
        "CONSEQUENCE: none for coverage; the ledger is corpus-exercised "
        "inside the batch passes."
        " Accepted: Jess Haley, 2026-12-15 [four pipeline divergences accepted] (did_v2_go_forward_class_audit.md)."),
    "softwareComponent": (
        "NDI ONLY AS A NAMED CALL, NOT A BATCH PASS. "
        "did2.convert.softwareComponent maps a v1 `app` name and version to "
        "the software entity's name, version and URL; NDI calls it in "
        "+ndi/+migrate/+internal/appSoftware.m (a stimulus presentation's "
        "app, in its second pass), and the harness reaches the same function "
        "inside the per-document migrators (+migrators_j/private/"
        "jSoftwareFromApp.m). It transforms no document on its own. "
        "CONSEQUENCE: the table is corpus-exercised through the migrators; "
        "NDI's appSoftware call site is exercised by NDI's unit tests and "
        "e2e, not by the six-corpus gate."
        " Accepted: Jess Haley, 2026-12-15 [four pipeline divergences accepted] (did_v2_go_forward_class_audit.md)."),
}


def read(path):
    try:
        with open(path, errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def strip_matlab_comments(text):
    """Drop %-comments and %{ %} blocks.

    DELIBERATELY CRUDE, AND THE DIRECTION OF ERROR IS THE POINT. It does not
    understand a `%` inside a string literal, so it can over-strip. Over-
    stripping can only HIDE a call, which makes this report claim FEWER passes
    than exist -- it can never invent one. A false "undeclared divergence" is
    therefore possible only in the direction of a pass appearing absent, which
    a human reading the named list will spot; a false "everything agrees"
    would be the dangerous direction and this cannot produce it from a call it
    mis-parsed, only from a call it never saw.
    """
    out, in_block = [], False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("%{"):
            in_block = True
            continue
        if s.startswith("%}"):
            in_block = False
            continue
        if in_block or s.startswith("%"):
            continue
        out.append(re.sub(r"%.*$", "", line))
    return "\n".join(out)


CALL = re.compile(r"did2\.convert\.([A-Za-z_][A-Za-z_0-9]*)")


def passes_in(text):
    return {m for m in CALL.findall(text) if m not in NOT_A_PASS}


def scan_harness(did_root):
    """The pass set the six-corpus gate composes. One named file, on purpose.

    Scanning all of `tests/` would sweep up per-pass unit tests, and a pass
    with its own test file but no place in the chain would read as composed.
    The chain is what this compares, so the chain's file is what is read.
    """
    path = os.path.join(did_root, HARNESS)
    text = read(path)
    if text is None:
        return None, {"files": 0, "missing": path}
    return passes_in(strip_matlab_comments(text)), {"files": 1, "path": path}


def scan_ndi(ndi_root):
    """The pass set NDI production composes, over its migration package."""
    root = os.path.join(ndi_root, NDI_MIGRATE)
    if not os.path.isdir(root):
        return None, {"files": 0, "missing": root}
    found, n = set(), 0
    for dirpath, _dirs, files in os.walk(root):
        for name in sorted(files):
            if not name.endswith(".m"):
                continue
            text = read(os.path.join(dirpath, name))
            if text is None:
                continue
            n += 1
            found |= passes_in(strip_matlab_comments(text))
    return found, {"files": n, "path": root}


def find_repo(name, env):
    """Locate a sibling checkout the way coverage.py and status_board.py do.

    AN EXPLICITLY SET ENVIRONMENT VARIABLE IS AUTHORITATIVE, PRESENT OR NOT --
    the same rule `tools/gates.py` states and for the same reason: it is what
    lets a sibling-less CI be reproduced on a machine that HAS the siblings.
    The first draft of this function fell through a set-but-missing variable to
    `/home/user`, so `NDI_MATLAB=/nowhere` silently found the real checkout and
    the not-runnable path could not be exercised at all. Its test caught that,
    which is the only reason it is written this way now.
    """
    if env in os.environ:
        p = os.environ[env]
        return p if p and os.path.isdir(p) else None
    for cand in (os.path.join("/home/user", name),
                 os.path.join(os.path.dirname(REPO), name)):
        if cand and os.path.isdir(cand):
            return cand
    return None


def main(argv):
    enforce = "--enforce" in argv
    did = find_repo("DID-matlab", "DID_MATLAB")
    ndi = find_repo("NDI-matlab", "NDI_MATLAB")

    print("BATCH POST-PASS PARITY -- the corpus gate's chain vs NDI production's")

    # RULE 5. Both denominators, before any result, and a missing sibling is
    # reported as NOT RUNNABLE rather than as agreement.
    if not did or not ndi:
        print("  DENOMINATOR: 0 file(s) scanned -- sibling checkout(s) absent")
        print(f'    DID-matlab: {did or "NOT FOUND"}')
        print(f'    NDI-matlab: {ndi or "NOT FOUND"}')
        print("  NOT RUNNABLE HERE. This says NOTHING about whether the two")
        print("  pipelines agree; it says the question was not asked.")
        return 0

    hset, hinfo = scan_harness(did)
    nset, ninfo = scan_ndi(ndi)
    if hset is None or nset is None:
        print(f'  DENOMINATOR: harness file(s) {hinfo["files"]}, NDI file(s) {ninfo["files"]}')
        for info in (hinfo, ninfo):
            if info.get("missing"):
                print("  MISSING: {}".format(info["missing"]))
        print("  NOT RUNNABLE HERE -- a source this reads is absent.")
        return 1 if enforce else 0

    both = hset & nset
    harness_only = hset - nset
    ndi_only = nset - hset

    print(f'  DENOMINATOR: {hinfo["files"]} harness file scanned ({os.path.basename(hinfo["path"])}), {ninfo["files"]} NDI file(s) scanned ({NDI_MIGRATE})')
    print(f'  DENOMINATOR: {len(hset)} pass(es) named by the harness, {len(nset)} by NDI, {len(both)} in both')
    print(f'  divergent: {len(harness_only)} harness-only, {len(ndi_only)} NDI-only')

    if not hset or not nset:
        print("  *** ONE SIDE NAMED NO PASSES AT ALL. Every pass on the other")
        print("      side reads as divergent, and the parity result below is")
        print("      meaningless -- this is a broken scan, not a finding.")
        return 1 if enforce else 0

    for label, group in (("HARNESS ONLY", harness_only), ("NDI ONLY", ndi_only)):
        if group:
            print(f'  {label} ({len(group)}):')
            for name in sorted(group):
                why = DECLARED_DIVERGENCES.get(name)
                print("    %-28s %s" % (name, "DECLARED" if why else
                                        "*** UNDECLARED ***"))
                if why:
                    for line in _wrap(why, 66):
                        print(f"      {line}")

    undeclared = sorted((harness_only | ndi_only) - set(DECLARED_DIVERGENCES))
    # A declaration for a pass that no longer diverges is stale in the
    # reassuring direction: it reads as a considered decision about a state
    # that has since changed, which is how a stale exemption survives.
    stale = sorted(set(DECLARED_DIVERGENCES) - (harness_only | ndi_only))
    if stale:
        print(f'  STALE DECLARATION(S) ({len(stale)}) -- these no longer diverge, so the recorded reason describes nothing:')
        for name in stale:
            print(f"    {name}")

    print(f'  RESULT: {len(undeclared)} undeclared divergence(s), {len(stale)} stale declaration(s)')
    if undeclared:
        print("  A pass on only one side is either shipped-but-unmeasured or")
        print("  measured-but-unshipped. Decide which, then declare it in")
        print("  DECLARED_DIVERGENCES with the reason -- do not delete the row.")
    if enforce and (undeclared or stale):
        return 1
    return 0


def _wrap(text, width):
    words, line, out = text.split(), "", []
    for w in words:
        if len(line) + len(w) + 1 > width:
            out.append(line)
            line = w
        else:
            line = (line + " " + w).strip()
    if line:
        out.append(line)
    return out


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
