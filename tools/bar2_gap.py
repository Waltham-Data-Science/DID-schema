#!/usr/bin/env python3
"""bar2_gap.py -- is each corpus DONE, and if not, what is missing.

THE WORDS (2026-10-21, Jess Haley: "Bar-2 means done. Bar-1 is just a step to
get to Bar-2."). This tool used to print "BAR-1" and "BAR-2"; it now prints
INTEGRITY and DONE. The file keeps its name because DID-matlab's corpus
workflows call it by path.

  INTEGRITY  nothing quarantined, orphaned or fragmented. A CI gate, never
             reported as progress. (Formerly "Bar-1".)
  DONE       per corpus: integrity + every class that corpus contains at its
             decided shape + corpus-proven. Reported as done / not done, with
             the list of what is missing. (Formerly "Bar-2".)
  LOSSLESS   every v1 document is carried, at a V_eta shape or unchanged as v1
             (2026-10-24, did_v2_go_forward_class_audit.md [migration not
             generalizable], [v1 import stages]). Read from the report's
             `whole_batch_round_trip`: every compared source rebuilds clean,
             no v1 id is lost (an id lost by a recorded decision is an accepted
             loss, listed). A source a batch pass changed with no round-trip
             inverse was not checked, so it makes the corpus NOT MEASURED, as
             does a report with no round trip; NOT MEASURED is never PASS.
             A source a decision reports as not migrated (the round trip's
             `sources_not_migrated_by_decision`) is ACCOUNTED, not unmeasured,
             when the report lists it by id with its decision; if a listed
             source names no decision, or the listing does not match the
             count, LOSSLESS stays NOT MEASURED. The count is printed on its
             own line, 0 included, and "not measured" when the report lacks
             the field (Jess Haley, 2026-12-16, did_v2_go_forward_class_audit.md
             [not migrated by decision is accounted]; did-schema#554 item 3).
  FLAT LAYOUT every v2 document in the flat layout, with session membership
             stated (2026-12-01, Jess Haley, [flat layout is part of generic
             migration]: "generic migration is not complete until it is built").
             Read from the report's top-level `layout`; absent means nested.
  SETTLED HOMES point (2) of generic migration's done ([generic migration
             means every class is settled]): every v1 class the corpus carries
             as v1 has a settled v2 home. Counted as settled (Jess Haley,
             2026-12-22, did_v2_go_forward_class_audit.md [generic migration
             done is the census verdict, settled homes included]): a class
             settled by a dataset map (SETTLED_BY_MAP, awaiting it), one waiting
             for a dataset under [corpora first] (WAITS_FOR_DATASET), and
             documents carried only as malformed (MALFORMED) or only as missing
             the information that places them (UNPLACED), reported by id. Any
             other carried class (CARRIED) FAILS it and is named with its
             count. Each carry register row the corpus used is printed with
             how it is classed (CARRY ROWS), from the row's own `kind` and its
             `settled_by_map` / `waits_for_dataset` keys (row_accounting,
             settled_label); a row holding only classes the NDI second pass
             builds is said so. A final v1 count that does not add up
             (V1_UNACCOUNTED) leaves it NOT MEASURED: a carry the verdict did
             not see cannot be judged.
  GENERIC MIGRATION DONE  per corpus: integrity + lossless + flat layout +
             settled homes ([generic migration done is the census verdict,
             settled homes included]: point (2) is counted in the verdict, not
             printed beside it). The verdict states its denominator: the v1
             classes in the corpus, how many are carried as v1, and how many of
             those have no settled home, each named. The generic stage is
             plumbing and frozen; a v1 document carried unchanged under a
             settled kind is not a defect of it. The DECIDED SHAPE verdict
             below it is the stricter test a per-dataset v2 import answers.

WHY THIS EXISTS. On 2026-08-21 a green corpus run was reported as "Bar-2 held."
It was not: a green run shows INTEGRITY only (0 quarantine, 0 orphans -- the
documents migrate and validate). DONE needs every document at its DECIDED FINAL
V_eta shape, and NO instrument emitted a per-corpus verdict on that. The coverage ladder is
keyed to the 102-class UNIVERSE, not to a corpus; its rung 3 reads `not measured`
both when a class is genuinely undecided AND when the migrator already emits the
decided target (no gap to flag) -- two opposite facts under one label; and it
does not see HUSKS (a class can emit its decided target while its SOURCE
documents survive undeleted). This tool answers, for the classes a SPECIFIC
corpus contains: is each at its decided final shape?

INPUTS
  * one or more `<corpus>-summary.json` corpus reports (the per-corpus v1 class
    census is `source_census.by_class`; keys are v1 SOURCE class names). Same
    files census_digest.py / corpus_proven.py read.
  * schemas/generated/did_v2_coverage_ledger.json -- per-class `targets` (GENERATED: what
    the migrator emits), `decided_targets` (AUTHORED: a signed gap), `stage`
    (the ladder), `governance`, `disposition`, `target_source`.

VERDICT per (corpus, v1 class present in it)
  SUPERSEDED   ladder rung 3 == 'no' -- the migrator emits a shape the signed
               model SUPERSEDES (e.g. stimulus_presentation -> the old shape, not
               item_manipulation, was timed_sequence_manipulation). Definitely not done.
  HUSK/BRIDGE  the class is in HUSK_BRIDGE below -- the migrator emits SOMETHING,
               but the source documents survive undeleted (a husk) or a raw v1
               string is preserved (a bridge). Not at final shape. The ladder
               cannot see this; the evidence is a batch-pass counter, cited.
  AT_DECIDED   the migrator emits the FULL decided target set (rung 3 yes, or
               rung 3 not-measured because emitted==decided with no authored gap
               and `target_source` is emitted/passthrough), AND not a husk/bridge.
               This is "at decided shape" -- still needs stage 4 (corpus-proof)
               to be PROVEN, which only a clean corpus run supplies.
  UNDECIDED    no decided shape is recorded (no targets, or target_source unknown)
               -- DONE cannot even be assessed.
  CARRIED      the corpus carries some or all of the class's documents unchanged
               as v1 at the END of the run (final_v1_of: the report's
               `final_v1` census, or, in a report written before it, pass 1's
               `stored_as_v1_by_class` plus the carries recorded after pass 1),
               each by a carry register row. Not at decided shape, and the row says what it waits
               for: usually a per-dataset import's map (`needs_mapping`) or NDI's
               second pass. Read from the corpus, not from the ledger.
  BATCH_PASS   the per-document migrator hands the class on, and a DID batch pass
               converts it: the ledger records the pass (`build_state.
               batch_pass_consumers`) or the round trip compared the documents
               after a batch pass (`compared_after_batch_pass_by_class`). The pass's
               output is not checked against a decided target list here (none is
               recorded, or the pass's declaration does not name the class), so
               this is NOT MEASURED -- never AT_DECIDED, never SUPERSEDED.

  SETTLED_BY_MAP  the corpus carries the class's documents as v1 by carry
               register rows that all carry `settled_by_map` naming THIS corpus:
               a decision line names that dataset map as the class's home (Jess
               Haley, 2026-12-15, did_v2_go_forward_class_audit.md [a class only
               a dataset map can settle is settled by the map]; Dab's
               openminds_stimulus, carry-165; and, by [settled-by-map covers
               distance and labels], 2026-12-16, JH's distance_metadata,
               carry-147, and ontologyLabel, carry-096, which this verdict
               takes before the second-pass overlay; and, by [Dab bath units
               are Dabrowska's], 2026-11-03, Dab's stimulus_baths under
               carry-155, a row for any class whose entry names `classes`).
               For generic migration the class
               counts as settled by the map, and it is listed as awaiting that
               map. It is not at decided shape in this report (the map has not
               run), so a corpus holding one is not DONE here.
  WAITS_FOR_DATASET  the class's carries are under rows carrying
               `waits_for_dataset`: a decision keeps the class carried until a
               dataset holds what its home needs (pyraview, carry-198). For
               generic migration it is deferred under [corpora first] (Jess
               Haley, 2026-12-11: "one that waits for a dataset gets its v2
               home later") and its documents are reported by id; it is not at
               decided shape, so a corpus holding one is not DONE here.
  MALFORMED    every carried document of the class is under a `malformed` row
               (input no writer produces) and the rest are at decided shape:
               point (3) of [generic migration means every class is settled],
               a document that does not migrate because it is malformed, is
               reported by id with its reason. Not a failure kind; it is
               counted under SETTLED v2 HOMES.
  UNPLACED     every carried document of the class is under a row whose
               documents part (3) of [generic migration means every class is
               settled] accounts for because they lack the information that
               places them (REPORTED_UNPLACED_ROWS: carry-206, an entity no
               interaction in its session names; carry-157, a bath whose epoch
               has no clock record, Jess Haley, 2026-12-22 [a bath with no clock
               record is missing information]), and the rest are at decided
               shape (Jess Haley, 2026-12-22, did_v2_go_forward_class_audit.md
               [a carry kept for missing placement is reported]). The documents
               are reported by id with the reason: carry-206's ids are read
               from the report's `unnamed_entity_carry.carried_entity_ids`, and
               a report that lists none leaves them CARRIED; carry-157's are in
               the run's migration report, as every carried document's is. Not a failure kind; counted under
               SETTLED v2 HOMES. Waltham-Data-Science/did-schema#610 is to
               revisit how such entities are placed.

CARRIES BY CLASS AND ROW (2026-12-16). A carry note names no class, so the
rows that hold a class's carries used to be guessed from each row's own
`v1_class`, and a carry-064 dependent ([dependents of a carried document
carry]) read "no row names the class". DID-matlab's report now writes
`carried_as_v1.class_rows` {class, row, count}, counting a carry-064 note under
the rows of the document its edge names (B's 1,239 element_epochs under
carry-062, their units' row). When it is there, a carried class takes the
bucket of its rows (SETTLED_BY_MAP, then WAITS_FOR_DATASET, then MALFORMED,
then UNPLACED)
provided every carried document is under such a row and the rest are at
decided shape; otherwise it is CARRIED with its rows listed. A report without
it is read as before, except that rows that name the class and are malformed
or wait for a dataset are taken as its rows.

EVERY FINAL v1-STAMPED DOCUMENT (2026-12-21). The carried count is checked
against the final v1-stamped count the report gives
(`session_orphans.v1_not_checked`): carries recorded after pass 1 (Dab's
stimulus_bath, carry-155/157/180; the carry-206 unnamed entities) are
counted, a carry whose class the report does not give is listed under its
row, and a count that does not add up (V1_UNACCOUNTED) or is not given keeps
the corpus from DONE. A class a decision DISSOLVES (the ledger's
`no_target_reason` "dissolved" with its `no_target_signoff`, e.g. syncgraph
under [rig v1 ids by own file; syncgraph rebuilt]) is at its decided shape.
A corpus whose GENERIC MIGRATION is NOT DONE is not DONE at decided shape.
The check counts DOCUMENTS, each once: `final_v1.class_rows` lists a document
under every row it cites, so a class's count is the census's `class_counts`
or, in a census written before it, is derived without summing a document
twice (final_v1_documents_by_class; JH's 2078 distance_metadata, listed under
two rows, read 4156 in DID-matlab run 50732876422).

WHY CARRIED AND BATCH_PASS EXIST (2026-12-08). Until then the verdict was read
from the ledger's per-document migrator emission alone. A class the migrator
hands on and a batch pass converts read "the migrator emits nothing" (SUPERSEDED)
or UNDECIDED, and a class carried as v1 by a recorded carry row read the same --
two different facts, neither of them a wrong shape, reported as one.

A corpus is DONE (on the DID side) iff every class it contains is AT_DECIDED
*and* the corpus passes INTEGRITY (0 quarantine / orphan / fragment, which this
tool takes from the report and REQUIRES, since a document at the right shape
that does not validate is not done either). Corpus-proof (ladder stage 4) is
reported as pending: this tool does not measure it.

SHARDED CORPORA (did-schema#554). A large corpus runs as N shards (DID-matlab
`tools/shard_corpus.py`), each writing its own `<corpus>-summary.json` whose
`sample` block names `shard_index` and `shard_count`. Reports are grouped by
corpus name and the shard reports of one corpus are MERGED into one assessment:
counts are summed, class rows are the union (per-class counts summed), the
layout is flat only if every shard says so, and the round trip is the sum of
the shards' (a shard with none makes the corpus's LOSSLESS NOT MEASURED). Two
files for the same corpus and the same shard (or two unsharded files for the
same corpus, e.g. one report found under both `corpus-reports/` and
`tests/corpus-reports/`) are copies: the first is kept and the rest are named
as skipped. A sharded corpus missing any of its N shards is NOT MEASURED as a
whole, never DONE. The denominator says how many report files were found, how
many shard reports were merged and how many copies were skipped.

THE TOOL DECIDES NOTHING AND WRITES NO SIGNATURE. It reads the signed record and
reports. It prints its denominator first (Operating Rule 5).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LEDGER = HERE.parent / "schemas" / "generated" / "did_v2_coverage_ledger.json"
CARRY_REGISTER = HERE.parent / "schemas" / "registry" / "did_v2_carry_register.json"


# ---- the husk/bridge overlay -------------------------------------------------
# The ladder's rung 3 says a migrator EMITS its decided target; it cannot see
# that the SOURCE documents also survive, or that a raw v1 string was kept as a
# bridge. Each entry is a v1 SOURCE class whose documents are NOT at final shape
# despite an emission, with the batch-pass counter that proves it. Remove an
# entry only when its counter goes to zero on a real run (verify-before-delete).
HUSK_BRIDGE = {
    # stimulus_response_scalar_parameters_basic WAS here (folded into
    # method_parameters, source never deleted). RETIRED from the overlay
    # 2026-08-21: the verify-before-delete was armed per document
    # (resolveResponseParameters), and corpus run 50 (32510814852, 20211116)
    # proved it -- the ledger reads the class at STAGE 4 (corpus-proven at
    # method_parameters) and it is in the PROVEN list. It is no longer a husk;
    # the ledger's batch-pass rung-3 credit now carries it to AT_DECIDED.
    # epochfiles_ingested WAS here (the epochprobemap string preserved on
    # ingestion_manifest while stimulator/imaging rows did not decompose).
    # RETIRED from the overlay 2026-08-21: resolveEpochProbemap increment 3
    # (TEAM-SIGNED) now decomposes STIMULATOR rows into a `term_manipulation`
    # each (T3 direction, mirror of the recording observation), so the emitted
    # set gains term_manipulation and the ledger's batch-pass rung-3 credit
    # carries the class to AT_DECIDED. Soph run 52 measured 1225 stimulator + 0
    # image-deferred rows, so on Soph every probemap row now has a typed home
    # and nothing is bridged. RESIDUAL, NOT a Soph gap: an epochprobemap IMAGING
    # row still rides the string (localModality returns 'image_deferred' -> no
    # emission -- the image `value` cell cannot be filled from a probemap row);
    # that bites only a dataset whose ingested epochs carry imaging probes, and
    # none of the six corpora do (Soph 0, the census). It rides with the image
    # model (#24) if such a dataset appears.
}


# ---- the NDI second-pass overlay ---------------------------------------------
# THE BLIND SPOT THIS CLOSES. The coverage ledger is built from the DID-side
# call graph (`+migrators_j` + the `+did2/+convert` batch passes). NDI runs a
# SECOND set of assemblers in `ndi.migrate.local` AFTER the DID conversion --
# the ones a single document cannot resolve because they need the whole migrated
# body set (subject attribution, ensemble membership, the stimulus
# decomposition). The ledger cannot see them, so a class the DID side passes
# through (rung 3 = `no`) but NDI decomposes reads as SUPERSEDED here when it is
# actually built. `stimulus_presentation` is the case that exposed this on
# 2026-08-21: `migration_targets.json.second_pass` still records the SUPERSEDED
# `visual_grating_manipulation` (pre-2026-08-17), so even the authored record is
# stale. Each entry is a v1 class an NDI second pass brings to decided shape,
# with the assembler and the green e2e test as evidence.
#
# CAVEAT, STATED IN THE VERDICT: a DID-only corpus report (what census_digest /
# corpus_proven read) is taken BEFORE these passes run, so the class is still
# PRESENT in it. This overlay says the decided shape EXISTS and is e2e-green; it
# does NOT claim this particular report exercised it. A fully authoritative
# per-corpus DONE verdict needs the census of the FULL ndi.migrate.local output.
SECOND_PASS = {
    "stimulus_presentation": {
        "emits": "one method document per distinct stimulus (deduped) + "
                 "manipulation + item whose value has one presentation dimension "
                 "and the covariates `onset time` (EMPTY:0000368), `offset time` "
                 "(EMPTY:0000369, when v1 recorded ends) and `control condition` "
                 "(XCO:0000099, logical; when v1 named a control); no "
                 "item.value.offset / control_item (data_body plan AMENDMENT 6)",
        "assembler": "ndi.migrate.internal.stimulusPresentationToItem "
                     "(local.m, the stimulus step)",
        "e2e": "TestStimulusPresentationItem, TestControlCovariate. Read at NDI-matlab "
               "V2 3af8504a (2026-12-08): stimulusPresentationToItem.m writes the "
               "covariates and names neither item.value.offset nor control_item.",
        "caveat": "a presentation with no responding animal is left as "
                  "passthrough by the pass (measured as single_grating_candidates); "
                  "B's presentations have no clock and are carried (carry-109, "
                  "NDI-matlab #785), so no corpus presentation is measured through "
                  "this pass yet.",
    },
    "control_stimulus_ids": {
        "emits": "a control-pairing `calculation` with the same id: software "
                 "ndi_app_tuning_response, method the pairing rule, value the "
                 "per-trial pairing, input_id the presentation manipulation and its "
                 "entity_id (Jess Haley, 2026-10-26 [control pairing is a "
                 "calculation], which amends [control as covariate]; 2026-10-27 "
                 "[control pairing points at the presentation]); a standalone "
                 "item's control stays carried (carry-090)",
        "assembler": "the stimulus step of ndi.migrate.local "
                     "(stimulusPresentationToItem.m controlCalculations)",
        "e2e": "TestControlCovariate; the calculation is built (NDI-matlab 9b99061 "
               "#1072, 1bf464ced).",
        "caveat": "",
    },
    "daqmetadatareader_epochdata_ingested": {
        "emits": "an opaque_body (same id) of its epoch's presentation manipulation, "
                 "joined by session and epoch id (Jess Haley, 2026-10-26 [ingested "
                 "stimulus file is a body of the presentation]); with no single "
                 "match it stays v1",
        "assembler": "ndi.migrate.internal.ingestedStimulusBodies (local.m)",
        "e2e": "TestIngestedStimulusBodies. DID's pass 1 carries it for this pass "
               "(carry-046).",
        "caveat": "B's presentations are carried (carry-109), so on B its "
                  "presentation is not there to join to.",
    },
    "openminds": {
        "emits": "strain entities (an `entity` of type strain, ids preserved) "
                 "with their Species / GeneticStrainType fragments consumed into "
                 "term assertions about the strain, and `backgroundStrain` as a "
                 "`derived_from` relation (V_eta_entity_composition_plan.md sec. "
                 "4; [openMINDS strain leftovers settled]); DID's pass 1 hands "
                 "the unattached Strain documents on as v1 for this pass",
        "assembler": "ndi.migrate.internal.strainAssembly (local.m)",
        "e2e": "TestStrainAssembly, TestMigrateLocalEtaJHStrains: NDI-matlab run "
               "49746852535 (JH, NDI-matlab V2 fe0454f2e, did-schema main "
               "f131ff28, DID-matlab V2 930add40) read openminds_seen 8, "
               "strains_assembled 3, fragments_consumed 5, fragments_retained 0, "
               "strains_unplaced 0 (the condition Waltham-Data-Science/did-schema"
               "#535's box ticks on, [settled-by-map covers distance and labels]).",
        "caveat": "",
    },
    "ensemble": {
        "emits": "member_of edges + a derived (times,ids) cache",
        "assembler": "ndi.migrate.internal.ensembleMembership",
        "e2e": "TestEnsembleMembership (run 92 green).",
        "caveat": "",
    },
    "ontology_label": {
        "emits": "the subject it is about (attribution via the migrated-id graph)",
        "assembler": "ndi.migrate.internal.ontologyLabelSubjects",
        "e2e": "TestOntologyLabelSubjects (run 92 green).",
        "caveat": "",
    },
    "ontology_table_row": {
        "emits": "typed statements fanned out per row (#53)",
        "assembler": "ndi.migrate.internal.ontologyRowSubjects",
        "e2e": "TestOntologyRowSubjects (run 92 green).",
        "caveat": "the subject fan-out is #53 work; confirm the row's decided "
                  "target set separately.",
    },
}


def load_ledger(path=LEDGER):
    d = json.loads(Path(path).read_text())
    return {r["v1_class"]: r for r in d["rows"]}


def norm(name: str) -> str:
    return "".join(ch for ch in str(name).lower() if ch.isalnum())


def rung3_state(row) -> str:
    st = row.get("stage") or {}
    for rung in st.get("ladder", []):
        if rung.get("stage") == 3:
            return rung.get("state", "?")
    return "?"


def load_carry_register(path=CARRY_REGISTER):
    """{row id: row} from the carry register; {} when it cannot be read (the
    CARRIED detail then names no row, and says so)."""
    try:
        d = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return {}
    rows = d.get("rows", d) if isinstance(d, dict) else d
    if isinstance(rows, dict):
        rows = [dict(id=k, **v) for k, v in rows.items()]
    return {r.get("id"): r for r in rows if isinstance(r, dict) and r.get("id")}


def by_norm(counts):
    """Sum a {class: n} map by normalised name (a report may spell one class
    two ways, e.g. `imageStack` and `image_stack`)."""
    out = {}
    for k, v in (counts or {}).items():
        out[norm(k)] = out.get(norm(k), 0) + (v or 0)
    return out


def carry_rows_for(v1_class, present_rows, register):
    """The carry rows this report used that name the class, then the rows for
    any class (`*`), as 'carry-NNN kind [decision tag]'."""
    nc = norm(v1_class)
    own, anyc = [], []
    for rid in present_rows or []:
        r = register.get(rid)
        if not r:
            continue
        tag = (r.get("decision") or {}).get("tag", "")
        text = f"{rid} {r.get('kind', '?')}" + (f" [{tag}]" if tag else "")
        if norm(r.get("v1_class", "")) == nc:
            own.append(text)
        elif r.get("v1_class") == "*":
            anyc.append(text)
    return own, anyc


def map_settlement(v1_class, corpus, present_rows, register):
    """(map, rows text) when the carry rows this report used that name the
    class all carry `settled_by_map` naming CORPUS ([a class only a dataset map
    can settle is settled by the map], Jess Haley, 2026-12-15); else None. A
    class with no row of its own, or any row of its own without the key, or a
    corpus the key does not name, is not settled by a map."""
    if not corpus:
        return None
    nc = norm(v1_class)
    own = [register[rid] for rid in present_rows or []
           if rid in register and norm(register[rid].get("v1_class", "")) == nc]
    if not own:
        return None
    maps = []
    for r in own:
        m = map_for(r, corpus, v1_class)
        if not m:
            return None
        if m not in maps:
            maps.append(m)
    rows = "; ".join(f"{r['id']} {r.get('kind', '?')} [{(r.get('decision') or {}).get('tag', '')}]"
                     for r in own)
    return (" and ".join(maps), rows)


def map_for(row, corpus, v1_class=None):
    """The dataset map a register row's `settled_by_map` names for CORPUS, or
    None. The key is {map, corpora}, or a list of them when the row's
    documents are settled by a different map in each corpus (carry-022's
    treatments: the Dab map in Dab, the JH dataset map in JH). An entry may
    name `classes`: it then settles only the documents of those v1 classes
    the row carries in those corpora (a row for any class, `*`, whose decision
    names a map for one class: carry-155's Dab baths, [Dab bath units are
    Dabrowska's]); with V1_CLASS not given, such an entry settles nothing."""
    sbm = (row or {}).get("settled_by_map")
    for e in (sbm if isinstance(sbm, list) else [sbm]):
        if (isinstance(e, dict) and e.get("map")
                and corpus in (e.get("corpora") or [])):
            if "classes" in e and (
                    v1_class is None
                    or norm(v1_class) not in {norm(c) for c in e["classes"] or []}):
                continue
            return e["map"]
    return None


def row_accounting(rid, register, corpus, v1_class=None):
    """How generic migration's done accounts for the documents a carry row
    holds in CORPUS: (bucket, text).

      MALFORMED          kind `malformed` (input no writer produces): point (3)
                         of [generic migration means every class is settled], a
                         document that does not migrate and is reported by id
      SETTLED_BY_MAP     `settled_by_map` names CORPUS ([a class only a dataset
                         map can settle is settled by the map])
      WAITS_FOR_DATASET  `waits_for_dataset`: a decision line keeps the class
                         carried until a dataset holds what its home needs
                         ([corpora first]: "one that waits for a dataset gets
                         its v2 home later")
      UNPLACED           a row in REPORTED_UNPLACED_ROWS (carry-206,
                         carry-157): point (3)
                         of [generic migration means every class is settled],
                         a document missing the information that places it,
                         reported by id with the reason ([a carry kept for
                         missing placement is reported])
      None               none of these: not accounted
    """
    r = register.get(rid)
    if not r:
        return (None, f"{rid or '(no row)'} (not in the register)")
    tag = (r.get("decision") or {}).get("tag", "")
    text = f"{rid} {r.get('kind', '?')}" + (f" [{tag}]" if tag else "")
    if r.get("kind") == "malformed":
        return ("MALFORMED", text)
    if rid in REPORTED_UNPLACED_ROWS:
        return (UNPLACED, f"{text}, reported by id: {REPORTED_UNPLACED_ROWS[rid]}")
    m = map_for(r, corpus, v1_class)
    if m:
        return (SETTLED_BY_MAP, f"{text}, awaiting {m}")
    if r.get("waits_for_dataset"):
        until = r["waits_for_dataset"].get("until", "")
        return (WAITS_FOR_DATASET, f"{text}, waiting for a dataset: {until}")
    return (None, text)


def accounted_split(v1_class, row, docs, carried, batch, rows_n, present_rows,
                    register, corpus):
    """(verdict, detail) for a class whose carries the report counts by row
    (`carried_as_v1.class_rows`, DID-matlab reportNote: a carry-064 note counts
    under the rows of the document its edge names). Every carried document
    must be under a row the done definition accounts for (row_accounting);
    then the class takes the bucket of its rows (SETTLED_BY_MAP before
    WAITS_FOR_DATASET before MALFORMED), provided the documents not carried
    are at decided shape. A document stored as v1 with no note, or under a row
    not accounted for, makes the class CARRIED, its rows listed."""
    parts, kinds, unaccounted = [], set(), 0
    known = all(n is not None for n in rows_n.values())
    for rid, n in sorted(rows_n.items(), key=lambda kv: (-(kv[1] or 0), kv[0])):
        b, text = row_accounting(rid, register, corpus, v1_class)
        parts.append(f"{text} x{n}" if n is not None else text)
        if b:
            kinds.add(b)
        else:
            unaccounted += n if n is not None else carried
    unnoted = carried - sum(rows_n.values()) if known else 0
    if unnoted > 0:
        parts.append(f"{unnoted} stored as v1 with no carry note")
        unaccounted += unnoted
    held = "; ".join(parts)
    rest = docs - carried
    if unaccounted:
        d = (f"{carried} of {docs} carried unchanged as v1 by the carry register, "
             f"by row ({held}); {unaccounted} under no row the done definition "
             f"accounts for")
        if batch:
            d += (f"; {batch} converted by a DID batch pass and rebuilt clean in "
                  f"the round trip (shape NOT checked here)")
        if rest - batch > 0 or (rest > 0 and batch):
            v2, d2 = verdict_for(v1_class, row, rest, 0, batch, present_rows,
                                 register, corpus)
            d += f"; the other {rest}: {v2} -- {d2}"
        return ("CARRIED", d)
    bucket = next(k for k in (SETTLED_BY_MAP, WAITS_FOR_DATASET, "MALFORMED",
                              UNPLACED)
                  if k in kinds)
    d = f"{carried} of {docs} carried as v1, each under a row the done definition accounts for ({held})"
    if rest > 0:
        v2, d2 = verdict_for(v1_class, row, rest, 0, batch, present_rows,
                             register, corpus)
        if v2 != AT:
            return (v2, f"{d2}; and {d}")
        d += f"; the other {rest}: {v2} -- {d2}"
    return (bucket, d)


def corpus_split(v1_class, docs, carried, batch, present_rows, register):
    """(verdict, detail) from what the CORPUS did with the class, or None when the
    corpus carried none of it and no batch pass is measured on it."""
    if not carried and not batch:
        return None
    own, anyc = carry_rows_for(v1_class, present_rows, register)
    # A row for any class (`*`) is named only when no row names the class: it
    # is then the only candidate, and listing it beside a class's own row would
    # suggest it applies there too.
    rows = ("; ".join(own) if own else
            ("no row names the class; a row for any class: " + "; ".join(anyc)
             if anyc else "no row names the class"))
    if carried:
        return ("CARRIED",
                (f"{carried} of {docs} carried unchanged as v1 by the carry register "
                 f"({rows})"))
    return ("BATCH_PASS",
            (f"{batch} of {docs} converted by a DID batch pass and rebuilt clean in "
             f"the round trip; their shape is NOT checked against a decided target "
             f"list here"))


def verdict_for(v1_class, row, docs=None, carried=0, batch=0,
                present_rows=None, register=None, corpus=None, class_rows=None):
    """Return (verdict, detail) for one v1 class using the ledger row and, when
    given, what the corpus did with it (`docs` in the census, `carried` stored as
    v1, `batch` compared after a batch pass).

    Matching is by NORMALISED name (lowercase, no underscores) because a corpus
    report's `source_census.by_class` keys are normalised (`stimuluspresentation`)
    while the ledger and the overlays use the v1 name with underscores. Matching
    the raw strings sent every real class to UNDECIDED -- caught on run 50."""
    nc = norm(v1_class)
    hb = next((v for k, v in HUSK_BRIDGE.items() if norm(k) == nc), None)
    if hb:
        return (hb["kind"], hb["why"])
    sp = next((v for k, v in SECOND_PASS.items() if norm(k) == nc), None)
    if docs and carried and class_rows:
        # the report says which rows hold this class's carries (DID-matlab
        # reportNote .class_rows); a second-pass class keeps its overlay unless
        # every document is carried under accounted rows
        v, d = accounted_split(v1_class, row, docs, carried, batch, class_rows,
                               present_rows, register or {}, corpus)
        if not sp or (carried >= docs and v != "CARRIED"):
            return (v, d)
    elif docs and carried and class_rows is None and not sp:
        # A report written before class_rows: the rows the report used that
        # name the class are taken as its rows, counts not known. Used only
        # when every such row is accounted for and one is malformed or waits
        # for a dataset (a row for any class, `*`, is never taken as the
        # class's: which class it held is not known).
        nc_rows = [rid for rid in present_rows or []
                   if norm((register or {}).get(rid, {}).get("v1_class", "")) == nc]
        acc = [row_accounting(rid, register or {}, corpus, v1_class)[0]
               for rid in nc_rows]
        # rows that are all settled by a map keep the path below (unchanged
        # since [a class only a dataset map can settle is settled by the map])
        if nc_rows and all(acc) and any(a != SETTLED_BY_MAP for a in acc):
            v, d = accounted_split(v1_class, row, docs, carried, batch,
                                   {rid: None for rid in nc_rows}, present_rows,
                                   register or {}, corpus)
            return (v, d + " (rows read from the rows the report used that name "
                           "the class: the report has no class_rows)")
    if sp and docs and carried >= docs and not batch:
        # Every document carried by rows that a dataset map settles in this
        # corpus: the map, not the second pass, is the class's home here (Jess
        # Haley, 2026-12-16 [settled-by-map covers distance and labels]: JH's
        # ontologyLabel, carry-096). A DID-only report names no such row for a
        # second-pass class, so this changes nothing there.
        settled = map_settlement(v1_class, corpus, present_rows, register or {})
        if settled:
            m, rows = settled
            return (SETTLED_BY_MAP,
                    (f"{carried} of {docs} carried as v1, awaiting {m}: "
                     f"settled by the map, its v2 home ({rows})"))
    if sp:
        detail = (f"decomposed by {sp['assembler']} -> {sp['emits']}; "
                  f"NOT visible in a DID-only corpus report -- {sp['e2e']}")
        if sp["caveat"]:
            detail += f"  CAVEAT: {sp['caveat']}"
        if carried:
            detail += f"  (carried as v1 in DID's pass 1: {carried} of {docs})"
        return ("SECOND_PASS", detail)
    if docs:
        split = corpus_split(v1_class, docs, carried, batch, present_rows,
                             register or {})
        if split:
            rest = docs - carried - batch
            v, d = split
            if v == "BATCH_PASS" and row is not None:
                # The ledger credits the batch pass with the decided targets
                # (rung 3 yes from the pass's declaration): the documents the
                # round trip compared after it are at decided shape.
                v2, d2 = verdict_for(v1_class, row)
                if v2 == AT:
                    return (AT, (f"{batch} of {docs} converted by a DID batch pass "
                                 f"and rebuilt clean in the round trip; {d2}"))
            if v == "CARRIED" and not batch and rest <= 0:
                settled = map_settlement(v1_class, corpus, present_rows,
                                         register or {})
                if settled:
                    m, rows = settled
                    return (SETTLED_BY_MAP,
                            (f"{carried} of {docs} carried as v1, awaiting {m}: "
                             f"settled by the map, its v2 home ({rows})"))
            if v == "CARRIED" and batch:
                d += (f"; {batch} converted by a DID batch pass and rebuilt clean "
                      f"in the round trip (shape NOT checked here)")
            if v == "CARRIED" and rest > 0:
                # The documents not carried are judged as before, and said.
                v2, d2 = verdict_for(v1_class, row)
                d += f"; the other {rest}: {v2} -- {d2}"
            return (v, d)
    if row is None:
        return ("UNDECIDED", "class is not in the coverage ledger at all")
    r3 = rung3_state(row)
    disp = row.get("disposition", "?")
    targets = row.get("targets") or []
    decided = row.get("decided_targets") or []
    tsrc = row.get("target_source", "unknown")
    if r3 == "no":
        return ("SUPERSEDED",
                (f"ladder rung 3 = no: the migrator emits {targets or 'nothing'}, "
                 f"not the decided {decided}"))
    # rung 3 yes  -> emits the decided target set.
    if r3 == "yes":
        return ("AT_DECIDED", f"emits decided target(s) {decided or targets}")
    # rung 3 not-measured / n/a: no AUTHORED gap. Two cases.
    if targets and tsrc in ("emitted", "passthrough", "decided", "self"):
        return ("AT_DECIDED",
                (f"no authored gap; migrator emits {targets} "
                 f"(target_source={tsrc}, rung3={r3})"))
    if disp == "persist" and not decided:
        return ("AT_DECIDED", f"persist 1:1 (target_source={tsrc})")
    # A class a decision DISSOLVES has no target, and that is its decided
    # shape: the ledger records it (`no_target_reason` "dissolved", with the
    # `no_target_signoff` tools/coverage.py re-verifies against its document
    # from NO_TARGET_BY_DECISION), e.g. syncgraph under [rig v1 ids by own
    # file; syncgraph rebuilt] (2). Its documents are accounted by the round
    # trip (not migrated by a decision, or rebuilt), not by an emission.
    if (not targets and not decided
            and row.get("no_target_reason") == NO_TARGET_DISSOLVED
            and row.get("no_target_signoff")):
        so = row["no_target_signoff"]
        return ("AT_DECIDED",
                (f"no target by decision ({row.get('no_target_reason_label') or 'dissolved'}; "
                 f"{so.get('document', '?')} \"{so.get('signoff_fragment', '')}\")"))
    bp = (row.get("build_state") or {}).get("batch_pass_emits") or {}
    if bp and not decided:
        return ("BATCH_PASS",
                ("the migrator hands it on; the batch pass(es) "
                 + "; ".join(f"{p} -> {t}" for p, t in sorted(bp.items()))
                 + " convert it. No decided target list is recorded, so the "
                   "shape is NOT checked here"))
    return ("UNDECIDED",
            (f"no decided shape recorded (targets={targets or '-'}, "
             f"target_source={tsrc}, disposition={disp}, rung3={r3})"))


AT = "AT_DECIDED"
# tools/coverage.py NO_TARGET_DISSOLVED: the ledger's `no_target_reason` for a
# class a decision dissolves (no v2 target, and that is the signed answer)
NO_TARGET_DISSOLVED = "dissolved"
SETTLED_BY_MAP = "SETTLED_BY_MAP"
# WAITS_FOR_DATASET: carried by a row whose decision keeps the class carried
# until a dataset holds what its home needs (`waits_for_dataset`); accounted
# for generic migration by [corpora first], not at decided shape here.
WAITS_FOR_DATASET = "WAITS_FOR_DATASET"
# MALFORMED: every carried document under a `malformed` row and the rest at
# decided shape. Point (3) of [generic migration means every class is
# settled]: a document that does not migrate because it is malformed is
# reported by id with its reason; it is not a class without a home. Not a
# failure kind: it is printed, with its count, under SETTLED v2 HOMES.
# UNPLACED: every carried document under a row in REPORTED_UNPLACED_ROWS and
# the rest at decided shape. Jess Haley, 2026-12-22,
# did_v2_go_forward_class_audit.md [a carry kept for missing placement is
# reported]: a document carried whole as v1 under carry-206 ([an unnamed probe
# stays carried as v1]: an entity no interaction in its session names, so it
# cannot be placed) "counts under part 3 of [generic migration means every
# class is settled]: a v1 document missing the information that places it,
# readable as v1 and reported by id with the reason, not a class left without
# a home". Not a failure kind, provided the report lists the carried ids
# (`unnamed_entity_carry.carried_entity_ids`); a report that lists none leaves
# them CARRIED (run()). did-schema#610 is to revisit how such entities are
# placed. Any other row under no bucket above still keeps a corpus from DONE.
UNPLACED = "UNPLACED"
REPORTED_UNPLACED_ROWS = {
    "carry-206": ("an entity no interaction in its session names, so it cannot "
                  "be placed; readable as v1 ([a carry kept for missing "
                  "placement is reported])"),
    # Jess Haley, 2026-12-22 [a bath with no clock record is missing
    # information]: a bath whose epoch has no clock record for its stimulator
    # and no ingested epoch table time cannot be anchored to a clock
    # ([one-reading quick answers] Q2, [no invented values]); it is missing
    # the information that places it, and is reported by id with the reason.
    "carry-157": ("a bath whose epoch has no clock record for its stimulator "
                  "and no ingested epoch table time, so it cannot be anchored "
                  "to a clock; readable as v1 ([a bath with no clock record is "
                  "missing information])"),
}
# The UNPLACED rows whose ids the corpus report itself lists: carry-206's
# `unnamed_entity_carry.carried_entity_ids` (unplaced_ids). A report that
# lists none leaves that row's documents CARRIED. A row not named here
# (carry-157) is reported by id as every carried document is, in the run's
# migration report (DID-matlab did2.convert.migrationReport `not_migrated`:
# id, class, why, carry), as a malformed row's documents are.
UNPLACED_IDS_IN_REPORT = {"carry-206"}
# SETTLED_BY_MAP is settled for generic migration, but not at decided shape in
# a report taken before the map runs: the corpus is not DONE here while one
# remains, and it is listed apart from CARRIED.
# V1_UNACCOUNTED: the final v1-stamped documents the report gives are not
# all attributed to a class and a carry row, or the count is not given
# (final_v1_of): carries the verdict did not see, so never DONE.
V1_UNACCOUNTED = "V1_UNACCOUNTED"
FAIL_KINDS = ("CARRIED", SETTLED_BY_MAP, WAITS_FOR_DATASET, "BATCH_PASS",
              "SUPERSEDED", "HUSK", "BRIDGE", "UNDECIDED", V1_UNACCOUNTED)


ID_PATH = "(the v1 id)"


def _entries(v):
    """A report list as a list: MATLAB's jsonencode writes a one-element
    struct array as an object and an empty one as []."""
    if isinstance(v, dict):
        return [v]
    return [e for e in (v or []) if isinstance(e, dict)]


def _ids(v):
    """A report id list as a list of strings: MATLAB's jsonencode writes a
    one-element cell array as a bare string."""
    if isinstance(v, str):
        return [v] if v else []
    return [i for i in (v or []) if isinstance(i, str) and i]


def unplaced_ids(rep):
    """The ids of the documents carried under REPORTED_UNPLACED_ROWS that the
    report lists ([a carry kept for missing placement is reported]): the
    unnamed-entity carry's `carried_entity_ids` when its `carry_row` is such a
    row. [] when the report lists none."""
    une = rep.get("unnamed_entity_carry") or {}
    if not isinstance(une, dict) or une.get("carry_row") not in REPORTED_UNPLACED_ROWS:
        return []
    return _ids(une.get("carried_entity_ids"))


def not_migrated_for(rep):
    """NOT MIGRATED BY A DECISION (Jess Haley, 2026-12-16,
    did_v2_go_forward_class_audit.md [not migrated by decision is accounted]).

    DID-matlab `+did2/+convert/+roundtrip/wholeBatch.m` counts a source a
    decision did not migrate (RESULT.not_migrated) in the round trip's
    `sources_not_migrated_by_decision` and `not_migrated_by_decision_by_class`,
    and lists it by id with its decision in `accepted_losses`, one entry
    {name, decision, source_id, class_name, path: "(the v1 id)"} per source
    (`noteAccepted`, before it skips the source's comparison). RESULT.not_migrated
    itself is not written to the corpus report, so that listing is what this
    reads.

    Returns (state, count, detail):
      ACCOUNTED     every counted source is listed by id with its decision:
                    per class, the distinct ids listed with a decision equal
                    the class's count, and no listed id of a counted class
                    names no decision (count 0 is ACCOUNTED: nothing to list)
      NOT ACCOUNTED a listed source names no decision, or the listing does not
                    match the count
      NOT MEASURED  the report has no round trip or no
                    `sources_not_migrated_by_decision` (never 0)"""
    rt = rep.get("whole_batch_round_trip") or {}
    if not isinstance(rt, dict) or "sources_not_migrated_by_decision" not in rt:
        return ("NOT MEASURED", None,
                "the round trip reports no sources_not_migrated_by_decision")
    n = rt.get("sources_not_migrated_by_decision") or 0
    by_class = rt.get("not_migrated_by_decision_by_class") or {}
    if not isinstance(by_class, dict):
        by_class = {}
    if not n:
        return ("ACCOUNTED", 0, "none")
    with_dec, without_dec = {}, {}
    for e in _entries(rt.get("accepted_losses")):
        cls, sid = e.get("class_name"), e.get("source_id")
        if e.get("path") != ID_PATH or cls not in by_class or not sid:
            continue
        dec = e.get("decision")
        bucket = with_dec if isinstance(dec, str) and dec.strip() else without_dec
        bucket.setdefault(cls, set()).add(sid)
    problems = []
    if sum((v or 0) for v in by_class.values()) != n:
        problems.append(f"not_migrated_by_decision_by_class {by_class} does not "
                        f"sum to {n}")
    for cls, k in sorted(by_class.items()):
        listed = len(with_dec.get(cls, ()))
        bare = sorted(without_dec.get(cls, set()))
        if bare:
            problems.append(f"{cls}: {len(bare)} listed with no decision "
                            f"({', '.join(bare[:5])}{', ...' if len(bare) > 5 else ''})")
        if listed != (k or 0):
            problems.append(f"{cls}: {k} counted, {listed} listed by id with a decision")
    if problems:
        return ("NOT ACCOUNTED", n, "; ".join(problems))
    return ("ACCOUNTED", n, f"each listed by id with its decision {by_class}")


def not_migrated_line(rep):
    """The done report's own line for NOT MIGRATED BY A DECISION, always
    printed (Operating Rule 5: 0 is printed, an absent field is "not
    measured")."""
    st, n, detail = not_migrated_for(rep)
    if st == "NOT MEASURED":
        return f"not measured ({detail})"
    if st == "ACCOUNTED":
        return f"{n} not migrated by decision (accounted): {detail}"
    return f"{n} not migrated by decision (NOT accounted: {detail})"


def lossless_for(rep):
    """LOSSLESS from a corpus report's `whole_batch_round_trip` (DID-matlab
    +did2/+convert/+roundtrip/wholeBatch.m). Returns (state, detail) with state
    PASS, FAIL or NOT MEASURED. PASS needs the round trip to have inspected at
    least one source: a report that compared nothing measured nothing."""
    rt = rep.get("whole_batch_round_trip") or {}
    inspected = rt.get("sources_inspected")
    if not rt or not inspected:
        return ("NOT MEASURED", ("the report carries no whole-batch round trip "
                                 "(or it inspected 0 sources)"))

    def g(k):
        return rt.get(k) or 0

    compared, ok_n = g("sources_compared"), g("sources_ok")
    lost, changed, noinv = g("ids_lost"), g("sources_changed_by_batch_pass"), g("sources_no_inverse")
    fails = g("failures_total")
    parts = [f"{inspected} v1 source(s) inspected",
             (f"{compared} compared, {ok_n} rebuild clean "
              f"({g('sources_stored_as_v1')} of them carried unchanged as v1)"),
             f"{lost} id(s) lost",
             f"{g('ids_accepted_lost')} id(s) lost by a recorded decision (accepted)",
             (f"{changed} changed by a batch pass with no round-trip inverse"
              + (f" {rt.get('changed_by_class')}" if changed else "")),
             f"{noinv} with no inverse", f"{fails} failure(s)"]
    # DEFERRED TO THE SECOND PASS (DID-matlab wholeBatch, [archive segment
    # lengths measured after the second pass]): values NDI-matlab's second pass
    # writes. Not lost at the DID stage, so not a FAIL, but always listed, so a
    # PASS never hides them.
    dp = rt.get("deferred_to_second_pass")
    if isinstance(dp, dict):
        fields = dp.get("fields") or []
        if isinstance(fields, dict):
            fields = [fields]
        by = ", ".join(f"{f.get('class_name')} {f.get('path')} x{f.get('sources')}"
                       for f in fields)
        parts.append(f"{dp.get('values') or 0} value(s) deferred to the second pass "
                     f"on {dp.get('sources') or 0} source(s) "
                     f"({dp.get('sources_ok') or 0} clean at the DID stage)"
                     + (f" [{by}]" if by else ""))
    else:
        parts.append("deferred to the second pass: not reported")
    # NOT MIGRATED BY A DECISION ([not migrated by decision is accounted]):
    # accounted only when each is listed by id with its decision
    nm_state, nm_n, _ = not_migrated_for(rep)
    accounted = nm_n if nm_state == "ACCOUNTED" else 0
    if nm_state == "NOT MEASURED":
        parts.append("not migrated by a decision: not measured")
    else:
        parts.append(f"{nm_n} not migrated by a decision ("
                     + ("accounted" if nm_state == "ACCOUNTED" else "NOT accounted")
                     + ")")
    unaccounted = inspected - compared - changed - accounted
    if unaccounted:
        parts.append(f"{unaccounted} neither compared nor changed"
                     + (" nor accounted as not migrated by a decision"
                        if nm_state != "NOT MEASURED" else ""))
    # A lost id or a source that does not rebuild clean is a loss: FAIL. A
    # source a batch pass changed with no round-trip inverse, or one with no
    # inverse at all, was not checked: NOT MEASURED, never PASS and never FAIL.
    if lost or fails or ok_n != compared:
        return ("FAIL", "; ".join(parts))
    if changed or noinv or unaccounted or (nm_state == "NOT ACCOUNTED"):
        return ("NOT MEASURED", "; ".join(parts))
    return ("PASS", "; ".join(parts))


def flat_layout_for(rep):
    """FLAT LAYOUT, required for GENERIC MIGRATION DONE (Jess Haley, 2026-12-01
    [flat layout is part of generic migration], did_v2_go_forward_class_audit.md:
    "generic migration is not complete until it is built"; tracked in
    Waltham-Data-Science/did-schema#414). A corpus report states it with a
    top-level `layout` of "flat", the schema's switch-window key ([layout key is
    flat or absent]). Absent means nested: today's v2 documents have class
    blocks, so a report that does not say "flat" is NOT flat. Returns
    (passed, detail)."""
    lay = rep.get("layout")
    if lay == "flat":
        return (True, 'the report states layout "flat"')
    return (False, (f"the report states layout {lay!r}" if lay is not None else
                    "the report states no layout, so its v2 documents are nested "
                    "(class blocks); [flat layout is part of generic migration] "
                    "is not built (did-schema#414)"))


def read_report(path):
    return parse_report(json.loads(Path(path).read_text()), path)


def parse_report(rep, path):
    name = _report_name(rep, path)
    sc = rep.get("source_census") or {}
    by_class = sc.get("by_class") or {}
    # per-class doc count (source census). value may be an int or a dict.
    census = {}
    for k, v in by_class.items():
        if isinstance(v, dict):
            census[k] = v.get("total_docs", v.get("count", 0))
        else:
            census[k] = v
    # INTEGRITY (formerly "Bar-1") -- required for DONE.
    clean = {
        "quarantine": rep.get("quarantine_count", (rep.get("summary") or {}).get("quarantine_count", 0)),
        "orphans": ((rep.get("reference_integrity") or {}).get("orphan_count", 0)),
        "fragments": (rep.get("fragment_count", (rep.get("summary") or {}).get("fragment_count", 0))),
        "total": (sc.get("total") or rep.get("total") or sum(census.values())),
    }
    return name, census, clean, rep


def find_reports(roots):
    """Every `*-summary.json` under the roots, in order, each path once. No
    de-duplication by basename: every shard of a sharded corpus writes the
    same basename (did-schema#554); copies are found by `group_reports`."""
    out, seen = [], set()
    for root in roots:
        p = Path(root)
        if p.is_file() and p.name.endswith("-summary.json"):
            found = [p]
        elif p.is_dir():
            found = sorted(p.rglob("*-summary.json"))
        else:
            found = []
        for f in found:
            key = f.resolve()
            if key in seen:
                continue
            seen.add(key)
            out.append(f)
    return out


def shard_of(rep):
    """(shard_index, shard_count) from a report's `sample` block, or None for
    an unsharded report."""
    s = rep.get("sample") or {}
    i, n = s.get("shard_index"), s.get("shard_count")
    if i is None or n is None:
        return None
    return (int(i), int(n))


def _report_name(rep, path):
    return rep.get("corpus") or rep.get("name") or Path(path).stem.replace("-summary", "")


def _sum_merge(a, b):
    """Merge two report blocks: numbers add, dicts merge key by key, lists
    concatenate, booleans AND; any other value keeps the first."""
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) and bool(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a + b
    if isinstance(a, dict) and isinstance(b, dict):
        out = dict(a)
        for k, v in b.items():
            out[k] = _sum_merge(out[k], v) if k in out else v
        return out
    if isinstance(a, list) and isinstance(b, list):
        return a + b
    return a


def _merge_round_trips(rts):
    """The round trip of a sharded corpus: the sum of its shards'. None when a
    shard has none (that shard was not measured, so neither is the corpus)."""
    if not rts or any(not rt for rt in rts):
        return None
    merged = {}
    for rt in rts:
        rt = dict(rt)
        if "accepted_losses" in rt:   # one entry is written as an object
            rt["accepted_losses"] = _entries(rt["accepted_losses"])
        merged = _sum_merge(merged, {k: v for k, v in rt.items()
                                     if k != "deferred_to_second_pass"})
    # a count a shard does not report is not measured for the corpus, never
    # the sum of the shards that do (Operating Rule 5)
    if not all("sources_not_migrated_by_decision" in rt for rt in rts):
        merged.pop("sources_not_migrated_by_decision", None)
    dps = [rt.get("deferred_to_second_pass") for rt in rts]
    if all(isinstance(dp, dict) for dp in dps):
        dp_out, fields = {}, {}
        for dp in dps:
            dp_out = _sum_merge(dp_out, {k: v for k, v in dp.items() if k != "fields"})
            fl = dp.get("fields") or []
            if isinstance(fl, dict):
                fl = [fl]
            for f in fl:
                key = (f.get("class_name"), f.get("path"))
                if key in fields:
                    fields[key]["sources"] = ((fields[key].get("sources") or 0)
                                              + (f.get("sources") or 0))
                else:
                    fields[key] = dict(f)
        dp_out["fields"] = list(fields.values())
        merged["deferred_to_second_pass"] = dp_out
    return merged


def merge_reports(reps, paths=None):
    """One report for a corpus run as shards: the fields this tool reads,
    summed or unioned across the shard reports (did-schema#554)."""
    paths = paths or [None] * len(reps)
    census, total = {}, 0
    quar = orph = frag = 0
    for rep, path in zip(reps, paths):
        _, c, clean, _ = parse_report(rep, path or "x-summary.json")
        for k, v in c.items():
            census[k] = census.get(k, 0) + (v or 0)
        total += clean["total"] or 0
        quar += clean["quarantine"] or 0
        orph += clean["orphans"] or 0
        frag += clean["fragments"] or 0
    layouts = [rep.get("layout") for rep in reps]
    layout = "flat" if all(lay == "flat" for lay in layouts) else next(
        (lay for lay in layouts if lay != "flat"), None)
    carried, rows, crows, any_crows = {}, [], {}, False
    for rep in reps:
        cav = rep.get("carried_as_v1") or {}
        carried = _sum_merge(carried, cav.get("by_class") or {})
        for r in cav.get("register_rows") or []:
            if r not in rows:
                rows.append(r)
        if "class_rows" in cav:
            any_crows = True
            for e in _entries(cav.get("class_rows")):
                k = (e.get("class") or "", e.get("row") or "")
                crows[k] = crows.get(k, 0) + (e.get("count") or 0)
    out = {
        "corpus": _report_name(reps[0], paths[0] or "x-summary.json"),
        "quarantine_count": quar,
        "reference_integrity": {"orphan_count": orph},
        "fragment_count": frag,
        "source_census": {"total": total, "by_class": census},
        "carried_as_v1": {"by_class": carried, "register_rows": rows},
    }
    # a shard without the field does not report its rows: the corpus's rows
    # are then not known (Operating Rule 5), and none are given
    if any_crows and all("class_rows" in (rep.get("carried_as_v1") or {}) for rep in reps):
        out["carried_as_v1"]["class_rows"] = [
            {"class": c, "row": r, "count": n} for (c, r), n in sorted(crows.items())]
    if layout is not None:
        out["layout"] = layout
    # the final v1-stamped count and its census (final_v1_of): summed only
    # when every shard gives it; a shard without it leaves the corpus's not
    # measured (Operating Rule 5)
    v1s = [(rep.get("session_orphans") or {}).get("v1_not_checked") for rep in reps]
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in v1s):
        out["session_orphans"] = {"v1_not_checked": sum(v1s)}
    fvs = [rep.get("final_v1") for rep in reps]
    if all(isinstance(f, dict) and f.get("measured") is True for f in fvs):
        fcr = {}
        for f in fvs:
            for e in _entries(f.get("class_rows")):
                k = (e.get("class") or "", e.get("row") or "")
                fcr[k] = fcr.get(k, 0) + (e.get("count") or 0)
        out["final_v1"] = {
            "measured": True,
            "v1_stamped": sum(f.get("v1_stamped") or 0 for f in fvs),
            "class_rows": [{"class": c, "row": r, "count": n}
                           for (c, r), n in sorted(fcr.items())]}
        # documents per class (each once): summed only when every shard gives
        # them; a shard is a disjoint set of documents, so the sum is distinct
        if all("class_counts" in f for f in fvs):
            fcc = {}
            for f in fvs:
                for e in _entries(f.get("class_counts")):
                    c = e.get("class") or ""
                    fcc[c] = fcc.get(c, 0) + (e.get("count") or 0)
            out["final_v1"]["class_counts"] = [
                {"class": c, "count": n} for c, n in sorted(fcc.items())]
    unes = [rep.get("unnamed_entity_carry") for rep in reps]
    if any(isinstance(u, dict) for u in unes):
        out["unnamed_entity_carry"] = {
            "v1_sources_carried": sum((u or {}).get("v1_sources_carried") or 0 for u in unes),
            "carried_entity_ids": [i for u in unes if isinstance(u, dict)
                                   for i in _ids((u or {}).get("carried_entity_ids"))],
            "carry_row": next((u.get("carry_row") for u in unes
                               if isinstance(u, dict) and u.get("carry_row")), "")}
    rt = _merge_round_trips([rep.get("whole_batch_round_trip") for rep in reps])
    if rt is not None:
        out["whole_batch_round_trip"] = rt
    return out


def group_reports(paths):
    """Group report files by corpus. Returns (corpora, skipped): corpora is a
    list of dicts {name, rep, paths, shards, shard_count, missing, note};
    skipped lists (path, reason) for copies not assessed."""
    groups = {}
    for p in paths:
        rep = json.loads(Path(p).read_text())
        groups.setdefault(_report_name(rep, p), []).append((p, rep))
    corpora, skipped = [], []
    for name, members in groups.items():
        kept, keys = [], {}
        for p, rep in members:
            key = shard_of(rep)
            if key in keys:
                skipped.append((p, f"copy of {keys[key]} (corpus {name}, "
                                   + (f"shard {key[0]} of {key[1]})" if key else "unsharded)")))
                continue
            keys[key] = p
            kept.append((p, rep))
        whole = [(p, r) for p, r in kept if shard_of(r) is None]
        shards = [(p, r) for p, r in kept if shard_of(r) is not None]
        for p, rep in whole:
            corpora.append({"name": name, "rep": rep, "paths": [p], "shards": [],
                            "shard_count": None, "missing": [], "note": ""})
        if shards:
            shards.sort(key=lambda pr: shard_of(pr[1]))
            counts = sorted({shard_of(r)[1] for _, r in shards})
            n = counts[-1]
            have = [shard_of(r)[0] for _, r in shards]
            missing = [i for i in range(n) if i not in have]
            note = ""
            if len(counts) > 1:
                note = f"shard reports disagree on the shard count ({counts})"
            if whole:
                note = (note + "; " if note else "") + (
                    "an unsharded report for this corpus is assessed separately")
            corpora.append({"name": name,
                            "rep": merge_reports([r for _, r in shards],
                                                 [p for p, _ in shards]),
                            "paths": [p for p, _ in shards], "shards": have,
                            "shard_count": n, "missing": missing, "note": note,
                            "no_round_trip": [shard_of(r)[0] for _, r in shards
                                              if not r.get("whole_batch_round_trip")],
                            "inconsistent": len(counts) > 1})
    return corpora, skipped


def class_rows_of(cav):
    """{normalised class: {row: notes}} from a report's
    `carried_as_v1.class_rows` (DID-matlab reportNote, a list of {class, row,
    count}; one entry is written as an object), or None when the report has
    none (a report written before it: the rows are then guessed from the
    rows' own v1_class, as before)."""
    if "class_rows" not in (cav or {}):
        return None
    out = {}
    for e in _entries(cav.get("class_rows")):
        c = out.setdefault(norm(e.get("class") or ""), {})
        c[e.get("row") or ""] = c.get(e.get("row") or "", 0) + (e.get("count") or 0)
    return out


def _awaited(detail):
    """The map a SETTLED_BY_MAP detail says its documents await ("awaiting
    the Dab map"), without the row's count or the text after it."""
    m = re.search(r"awaiting (.+?)(?: x\d+)?(?:[:;)]|$)", detail)
    return m.group(1) if m else "?"


def final_v1_documents_by_class(fv, rep):
    """({normalised class: documents}, {class: (lo, hi)}) from a measured
    `final_v1` census: how many final v1-stamped DOCUMENTS each class holds,
    each document once.

    WHY (corpus round 2026-12-21, DID-matlab run 50732876422). `class_rows`
    lists a document under every carry row it cites, so it is not a document
    count: JH's 2078 distance_metadata were listed under carry-147 and
    carry-063, the sum read 4156, and the corpus read V1_UNACCOUNTED (67994
    stamped, 70072 attributed) although its documents reconcile.

    Read, in order:
      * `class_counts` {class, count} (DID-matlab finalCarryCensus: each
        carried document once under its class), when the census gives it;
      * otherwise (a census written before class_counts), per v1 class as the
        report spells it: a class under one row has that row's count. A class
        under several rows holds at least its largest row's count and at most
        the smaller of the rows' sum and the class's source documents (a
        carried document is one of its class's sources). Every document of
        `v1_stamped` has one class and is listed under it at least once, so
        the classes' documents sum to `v1_stamped`: when one class is left
        open, or the open classes' bounds all meet that sum at one end, the
        counts follow. A class still open is returned in the second map with
        its bounds and counted at the upper bound; final_v1_of names it a
        problem (NOT MEASURED, never a guess)."""
    if "class_counts" in fv:
        out = {}
        for e in _entries(fv.get("class_counts")):
            k = norm(e.get("class") or "")
            out[k] = out.get(k, 0) + (e.get("count") or 0)
        return out, {}
    per = {}
    for e in _entries(fv.get("class_rows")):
        per.setdefault(e.get("class") or "", []).append(e.get("count") or 0)
    sources = {}
    for k, v in ((rep.get("source_census") or {}).get("by_class") or {}).items():
        n = v.get("total_docs", v.get("count")) if isinstance(v, dict) else v
        if isinstance(n, (int, float)) and not isinstance(n, bool):
            sources[norm(k)] = sources.get(norm(k), 0) + n
    exact, open_ = {}, {}
    for c, counts in per.items():
        lo, hi = max(counts), sum(counts)
        if len(counts) > 1 and norm(c) in sources:
            hi = max(lo, min(hi, sources[norm(c)]))
        if lo == hi:
            exact[c] = lo
        else:
            open_[c] = (lo, hi)
    stamped = fv.get("v1_stamped")
    if open_ and isinstance(stamped, (int, float)) and not isinstance(stamped, bool):
        left = stamped - sum(exact.values())
        los = sum(lo for lo, _ in open_.values())
        his = sum(hi for _, hi in open_.values())
        if len(open_) == 1:
            (c, (lo, hi)), = open_.items()
            if lo <= left <= hi:
                exact[c] = left
                open_ = {}
        elif left == los:
            exact.update({c: lo for c, (lo, _) in open_.items()})
            open_ = {}
        elif left == his:
            exact.update({c: hi for c, (_, hi) in open_.items()})
            open_ = {}
    out = {}
    for c, n in exact.items():
        out[norm(c)] = out.get(norm(c), 0) + n
    for c, (_, hi) in open_.items():
        out[norm(c)] = out.get(norm(c), 0) + hi
    return out, open_


UNCLASSED = "(class not in the report)"
FINAL_V1_LABEL = "(final v1-stamped documents)"


def final_v1_of(rep):
    """What the corpus carries as v1 in the END, by class and carry row, and
    whether that accounts for every final v1-stamped document.

    WHY (corpus round 2026-12-21, DID-matlab run 50704017720). The carried
    count used to be the round trip's `stored_as_v1_by_class`, which holds
    pass 1's carries only. A document a batch pass or a post-pass carries
    later was not seen: Dab's 1605 stimulus_baths (resolveDeferredBaths and
    the bath fold, carry-155/157/180) and the unnamed entities
    carryUnnamedEntities carries (carry-206: 1 in 20211116, 2 in PRED). A
    corpus could then read DONE with carries the report never listed.

    Read, in order:
      * `final_v1` (DID-matlab did2.convert.finalCarryCensus, written by the
        corpus report): every final document stamped v1, by class and carry
        row, from the run's migration report over the documents written.
        Used when `measured` is true.
      * otherwise (a report written before it): pass 1's stored-as-v1 counts;
        plus, for a class whose `carried_as_v1` notes outnumber them, the
        notes beyond pass 1's and beyond the documents a decision did not
        migrate (`not_migrated_by_decision_by_class`; a note left on such a
        document is not a carry: B's 2484 syncrule_mapping); plus
        `unnamed_entity_carry.v1_sources_carried` under its `carry_row`,
        whose class the report does not give.
    Either way the sum is checked against the final v1-stamped count the
    report gives (`session_orphans.v1_not_checked`, and `final_v1.v1_stamped`
    when present). A count that is absent is NOT MEASURED, never 0; a sum
    that does not match is a problem the done verdict names.

    Returns a dict: source, final_total (None = not measured), carried
    {normalised class: n}, class_rows ({normalised class: {row: n}} or None),
    unclassed {row: n}, attributed (int), problems [text]."""
    rt = rep.get("whole_batch_round_trip") or {}
    cav = rep.get("carried_as_v1") or {}
    so = rep.get("session_orphans") or {}
    fv = rep.get("final_v1")
    final_total = so.get("v1_not_checked")
    if not isinstance(final_total, (int, float)) or isinstance(final_total, bool):
        final_total = None
    problems = []
    unclassed = {}
    if isinstance(fv, dict) and fv.get("measured") is True:
        source = "final_v1 (every final document stamped v1, by class and carry row)"
        crows = class_rows_of(fv) or {}
        carried, unsure = final_v1_documents_by_class(fv, rep)
        for c, (lo, hi) in sorted(unsure.items()):
            problems.append(
                f"{c}: its documents cite more than one carry row and the report "
                f"counts them per row (final_v1 has no class_counts): between "
                f"{lo} and {hi} distinct document(s), NOT MEASURED")
        stamped = fv.get("v1_stamped")
        if isinstance(stamped, (int, float)) and not isinstance(stamped, bool):
            if final_total is None:
                final_total = stamped
            elif stamped != final_total:
                problems.append(f"final_v1 counts {stamped} v1-stamped document(s), "
                                f"session_orphans {final_total}")
        class_rows = crows
    else:
        source = ("pass 1's stored-as-v1, the carry notes beyond it, and the "
                  "unnamed-entity carry (the report has no final_v1)")
        stored = rt.get("stored_as_v1_by_class")
        if stored is None:
            stored = cav.get("by_class") or {}
        carried = by_norm(stored)
        notes = by_norm(cav.get("by_class") or {})
        not_mig = by_norm(rt.get("not_migrated_by_decision_by_class") or {})
        for c, n in notes.items():
            extra = n - carried.get(c, 0) - not_mig.get(c, 0)
            if extra > 0:
                carried[c] = carried.get(c, 0) + extra
        class_rows = class_rows_of(cav)
        une = rep.get("unnamed_entity_carry") or {}
        k = une.get("v1_sources_carried")
        if isinstance(k, (int, float)) and k > 0:
            unclassed[une.get("carry_row") or ""] = int(k)
    attributed = sum(carried.values()) + sum(unclassed.values())
    if final_total is None:
        problems.append("the report gives no final v1-stamped count "
                        "(session_orphans.v1_not_checked): NOT MEASURED")
    elif attributed != final_total:
        problems.append(f"{final_total} final document(s) stamped v1, "
                        f"{attributed} attributed to a class or a carry row")
    return {"source": source, "final_total": final_total, "carried": carried,
            "class_rows": class_rows, "unclassed": unclassed,
            "attributed": attributed, "problems": problems}


def corpus_counts(rep):
    """(carried by class, batch-pass by class, carry rows used, class rows),
    normalised. Carried is what the corpus carries as v1 in the end
    (final_v1_of). Class rows is class_rows_of() (None when not reported)."""
    rt = rep.get("whole_batch_round_trip") or {}
    cav = rep.get("carried_as_v1") or {}
    fin = final_v1_of(rep)
    batch = rt.get("compared_after_batch_pass_by_class") or {}
    rows = list(cav.get("register_rows") or [])
    for r in (fin["class_rows"] or {}).values():
        for rid in r:
            if rid and rid not in rows:
                rows.append(rid)
    for rid in fin["unclassed"]:
        if rid and rid not in rows:
            rows.append(rid)
    return (fin["carried"], by_norm(batch), rows, fin["class_rows"])


def row_document_counts(fin):
    """{row: final documents carried as v1 under it} from final_v1_of, or None
    when the report does not count carries by row (no class_rows)."""
    if fin.get("class_rows") is None and not fin.get("unclassed"):
        return None
    out = {}
    for rows in (fin.get("class_rows") or {}).values():
        for rid, n in rows.items():
            out[rid] = out.get(rid, 0) + (n or 0)
    for rid, n in (fin.get("unclassed") or {}).items():
        out[rid] = out.get(rid, 0) + (n or 0)
    return out


def _row_docs_text(rid, row_docs):
    if row_docs is None:
        return "(documents under it not counted by the report)"
    n = row_docs.get(rid, 0)
    return f"x{n}" if n else "(no document carried under it at the end)"


def row_classing(rid, row_docs, fin, verdict_by_class, register, corpus,
                 ids_reported=True):
    """One CARRY ROWS entry: the row, the final documents under it, the
    classes they are of (with each class's verdict), and how the row is
    classed for settled homes. A row whose documents are all of classes the
    NDI second pass builds (SECOND_PASS: carried in DID's pass 1, given their
    v2 home by NDI's second pass) is not a carry point 2 judges, whatever its
    kind, so it is said so instead of being classed by kind."""
    held = [verdict_by_class.get(c, (c, "?"))
            for c, rows in sorted((fin.get("class_rows") or {}).items())
            if (rows or {}).get(rid)]
    text = f"{rid} {_row_docs_text(rid, row_docs)}"
    if held:
        text += " (" + ", ".join(f"{n} {v}" for n, v in held) + ")"
    if held and all(v == "SECOND_PASS" for _, v in held):
        return (text + " -> held only by class(es) the NDI second pass builds: "
                "not a carry of point 2")
    return text + " -> " + settled_label(rid, register, corpus, ids_reported,
                                         classes=[n for n, _ in held])


def settled_label(rid, register, corpus, ids_reported=True, classes=None):
    """How a carry register row is classed for settled homes (point 2 of
    generic migration's done), read from the register: the row's own `kind`
    and its `settled_by_map` / `waits_for_dataset` keys (row_accounting).
    Jess Haley, 2026-12-22, did_v2_go_forward_class_audit.md [generic
    migration done is the census verdict, settled homes included]: settled by
    a dataset map, waiting for a dataset ([corpora first]), and carried only
    as malformed or only as missing the information that places it, reported
    by id, count as settled; any other row does not."""
    r = register.get(rid)
    if not r:
        return "not in the register: not settled"
    kind = r.get("kind", "?")
    # a `settled_by_map` entry scoped to `classes` settles the row only for
    # those classes: classed per class the row holds, and said when it differs
    per = {c: row_accounting(rid, register, corpus, c)[0] for c in classes or []}
    if len(set(per.values())) > 1:
        return f"{kind}: " + "; ".join(
            f"for {c}, " + settled_label(rid, register, corpus, ids_reported, [c])
            .split(": ", 1)[1] for c in per)
    b = (next(iter(per.values())) if per
         else row_accounting(rid, register, corpus)[0])
    if b == "MALFORMED":
        return f"{kind}: settled (malformed, reported by id; point 3)"
    if b == UNPLACED:
        return (f"{kind}: settled (missing the information that places it, "
                f"reported by id with the reason; point 3)"
                + ("" if ids_reported else
                   " -- but the report lists no carried ids, so its documents "
                   "are not settled"))
    if b == SETTLED_BY_MAP:
        c = next(iter(per), None)
        return (f"{kind}: settled by a dataset map ({map_for(r, corpus, c)})"
                + (f" for {', '.join(per)}" if _scoped(r, corpus) else ""))
    if b == WAITS_FOR_DATASET:
        return f"{kind}: settled, waiting for a dataset ([corpora first])"
    if kind == "needs_mapping":
        why = (f"its settled_by_map names no map for {corpus}"
               + (" and this class" if _scoped(r, corpus) else "")
               if r.get("settled_by_map") else
               "needs_mapping with no settled_by_map or waits_for_dataset")
    else:
        why = f"kind {kind} is none of the settled kinds"
    return f"{kind}: NOT settled ({why})"


def _scoped(row, corpus):
    """True when a `settled_by_map` entry for CORPUS names `classes`."""
    sbm = (row or {}).get("settled_by_map")
    return any(isinstance(e, dict) and corpus in (e.get("corpora") or [])
               and "classes" in e
               for e in (sbm if isinstance(sbm, list) else [sbm]))


def _needs_listed_ids(entry, fin):
    """Whether an UNPLACED entry's documents are reported by id only through
    the corpus report's own list (UNPLACED_IDS_IN_REPORT): it is under such a
    row, or the report does not say which rows it is under."""
    name, _, detail = entry
    if name == UNCLASSED:
        return any(rid in detail for rid in UNPLACED_IDS_IN_REPORT)
    if fin.get("class_rows") is None:
        return True
    rows = (fin["class_rows"] or {}).get(norm(name)) or {}
    return any(rid in rows for rid in UNPLACED_IDS_IN_REPORT)


def unsettled_text(name, docs, carried_n, fin=None, register=None, corpus=None):
    """A carried entry with no settled home, named with its count: when the
    report counts the class's carries by row, the documents under the rows
    that are none of the settled kinds, with those rows; else every carried
    document of the class."""
    if name == UNCLASSED:
        return f"{docs} doc(s) {UNCLASSED}"
    k = carried_n.get(norm(name))
    rows = ((fin or {}).get("class_rows") or {}).get(norm(name))
    # only when the rows count each document once (a document citing two
    # rows is counted under each, and the split is then not known) and part
    # of the carried documents are settled
    if (k and rows and all(n is not None for n in rows.values())
            and sum(rows.values()) <= k):
        bad = {rid: n for rid, n in rows.items()
               if row_accounting(rid, register or {}, corpus, name)[0] is None}
        unnoted = k - sum(rows.values())
        u = sum(bad.values()) + max(unnoted, 0)
        if 0 < u < k:
            under = [f"{rid} x{n}" for rid, n in sorted(bad.items())]
            if unnoted > 0:
                under.append(f"{unnoted} with no carry note")
            return (f"{name} {u} of {docs} doc(s) with no settled home ("
                    + ", ".join(under) + f"; {k} carried in all)")
    return f"{name} {k} of {docs} doc(s) carried" if k else f"{name} {docs} doc(s)"


def run(roots, ledger_path=LEDGER, only=None, verbose=False,
        register_path=CARRY_REGISTER):
    ledger = load_ledger(ledger_path)
    register = load_carry_register(register_path)
    ledger_norm = {norm(k): v for k, v in ledger.items()}
    files = find_reports(roots)
    corpora, skipped = group_reports(files) if files else ([], [])
    sharded = [c for c in corpora if c["shard_count"]]
    n_merged = sum(len(c["paths"]) for c in sharded)
    print(f"DENOMINATOR: {len(roots)} root(s) named, {len(files)} corpus "
          f"report file(s) found; {n_merged} shard report(s) merged into "
          f"{len(sharded)} sharded corpus(es); {len(skipped)} copy(ies) skipped; "
          f"{len(corpora)} corpus assessment(s); {len(ledger)} ledger rows")
    for p, why in skipped:
        print(f"  skipped {p}: {why}")
    if not corpora:
        print("*** NO CORPUS REPORTS FOUND -- DONE is a per-corpus measure and "
              "needs the reports a real run uploads. Nothing to assess.")
        return 2
    any_gap = False
    for co in corpora:
        rep = co["rep"]
        corpus, census, clean, rep = parse_report(rep, co["paths"][0])
        if only and corpus not in only:
            continue
        partial = bool(co["shard_count"]) and (bool(co["missing"]) or co.get("inconsistent"))
        present = sorted(c for c, n in census.items() if (n or 0) > 0)
        print(f"\n================ corpus {corpus} "
              f"({len(present)} v1 class(es), {clean['total']} doc(s)) ================")
        if co["shard_count"]:
            print(f"  SHARDS: {len(co['shards'])} of {co['shard_count']} shard report(s) "
                  f"merged (shard(s) {', '.join(map(str, co['shards']))}); counts summed, "
                  f"class rows unioned"
                  + (f"; MISSING shard(s) {co['missing']}: the corpus is NOT MEASURED "
                     f"as a whole" if co["missing"] else "")
                  + (f"; shard(s) {co['no_round_trip']} carry no round trip"
                     if co.get("no_round_trip") else "")
                  + (f"; {co['note']}" if co["note"] else ""))
        elif co["note"]:
            print(f"  NOTE: {co['note']}")
        integrity = (clean["quarantine"] == 0 and clean["orphans"] == 0 and clean["fragments"] == 0)
        print(f"  INTEGRITY (nothing quarantined, orphaned or fragmented): "
              f"quarantine {clean['quarantine']}, "
              f"orphans {clean['orphans']}, fragments {clean['fragments']} "
              f"-> {'PASS' if integrity else 'FAIL'}")
        print(f"  NOT MIGRATED BY A DECISION (listed by id with its decision): "
              f"{not_migrated_line(rep)}")
        loss_state, loss_detail = lossless_for(rep)
        print(f"  LOSSLESS (every v1 document carried, converted or unchanged as v1): "
              f"{loss_detail} -> {loss_state}")
        flat, flat_detail = flat_layout_for(rep)
        print(f"  FLAT LAYOUT (every v2 document flat, membership stated): "
              f"{flat_detail} -> {'PASS' if flat else 'FAIL'}")
        buckets = {AT: [], "SECOND_PASS": [], "MALFORMED": [], UNPLACED: [],
                   **{k: [] for k in FAIL_KINDS}}
        carried_n, batch_n, rows_used, class_rows = corpus_counts(rep)
        fin = final_v1_of(rep)
        ft = fin["final_total"]
        print(f"  CARRIED AS v1 AT THE END (every final document stamped v1, by "
              f"class and carry row): "
              f"{'not measured' if ft is None else ft} final v1-stamped document(s); "
              f"{fin['attributed']} attributed ("
              + (", ".join(f"{n} under {rid or '(no row)'} with {UNCLASSED}"
                           for rid, n in sorted(fin["unclassed"].items())) + "; "
                 if fin["unclassed"] else "")
              + f"read from {fin['source']})"
              + (" -- " + "; ".join(fin["problems"]) if fin["problems"] else ""))
        for rid, n in sorted(fin["unclassed"].items()):
            b, text = row_accounting(rid, register, corpus)
            kind = "CARRIED" if b is None else b
            buckets.setdefault(kind, []).append(
                (UNCLASSED, n, (f"{n} final document(s) carried as v1 under {text}; "
                                "the report does not give their class")))
        for prob in fin["problems"]:
            buckets[V1_UNACCOUNTED].append((FINAL_V1_LABEL, ft or 0, prob))
        verdict_by_class = {}
        for c in present:
            row = ledger_norm.get(norm(c))
            v, detail = verdict_for(c, row, census[c], carried_n.get(norm(c), 0),
                                    batch_n.get(norm(c), 0), rows_used, register,
                                    corpus=corpus,
                                    class_rows=(class_rows or {}).get(norm(c)))
            name = row["v1_class"] if row else c   # readable name when matched
            buckets.setdefault(v, []).append((name, census[c], detail))
            verdict_by_class[norm(c)] = (name, v)
        # UNPLACED ([a carry kept for missing placement is reported]) counts
        # under part 3 only when the documents are reported by id: a report
        # that lists no carried ids leaves them CARRIED, blocking DONE.
        upl_ids = unplaced_ids(rep)
        if buckets[UNPLACED] and not upl_ids:
            demote = [e for e in buckets[UNPLACED]
                      if _needs_listed_ids(e, fin)]
            buckets["CARRIED"].extend(
                (c, n, d + "; the report lists no carried ids "
                           "(unnamed_entity_carry.carried_entity_ids), so they "
                           "are not reported by id")
                for c, n, d in demote)
            buckets[UNPLACED] = [e for e in buckets[UNPLACED] if e not in demote]
        # CARRY ROWS: how each carry register row this corpus used is classed
        # for settled homes (row_accounting, from the row's own `kind` and its
        # `settled_by_map` / `waits_for_dataset` keys).
        # A row's count is the final documents carried under it (a document
        # citing two rows is under each); a row the run used that holds none
        # at the end blocks nothing and is said so.
        crow_ids = sorted(set(r for r in rows_used if r))
        row_docs = row_document_counts(fin)
        print(f"  CARRY ROWS (each carry register row this corpus used, classed "
              f"for settled homes from the register's kind): "
              f"{len(crow_ids)} row(s)"
              + (": " + "; ".join(
                    row_classing(rid, row_docs, fin, verdict_by_class, register,
                                 corpus,
                                 bool(upl_ids) or rid not in UNPLACED_IDS_IN_REPORT)
                    for rid in crow_ids) if crow_ids else ""))
        # SETTLED v2 HOMES: point (2) of generic migration's done ([generic
        # migration means every class is settled], amended by [corpora first]
        # and [a class only a dataset map can settle is settled by the map]),
        # folded into the GENERIC MIGRATION verdict (Jess Haley, 2026-12-22,
        # did_v2_go_forward_class_audit.md [generic migration done is the
        # census verdict, settled homes included]; did-schema#535): settled by
        # a dataset map, waiting for a dataset, carried only as malformed, or
        # only as missing the information that places them (reported by id)
        # count as settled; any other carried class fails it and is named.
        sbm = buckets[SETTLED_BY_MAP]
        car = [e for e in buckets["CARRIED"] if e[0] != UNCLASSED]
        car_any = buckets["CARRIED"]
        wfd, mal = buckets[WAITS_FOR_DATASET], buckets["MALFORMED"]
        upl = [e for e in buckets[UNPLACED] if e[0] != UNCLASSED]
        upl_any = buckets[UNPLACED]
        n_carried_classes = len(sbm) + len(car) + len(wfd) + len(mal) + len(upl)
        unsettled = [unsettled_text(c, n, carried_n, fin, register, corpus)
                     for c, n, _ in car_any]
        # a class the NDI second pass builds is carried in DID's pass 1 only:
        # its home is that pass, so it is not one of the carried classes
        # point (2) judges, but it is counted so the denominator is whole
        sp_carried = [c for c, _, _ in buckets["SECOND_PASS"]
                      if carried_n.get(norm(c), 0)]
        sp_text = (f"; {len(sp_carried)} more carried in DID's pass 1 for the "
                   f"NDI second pass, which builds their home ("
                   + ", ".join(sp_carried) + ")" if sp_carried else "")
        if car_any:
            settled_state = "FAIL"
        elif buckets[V1_UNACCOUNTED]:
            settled_state = "NOT MEASURED"
        else:
            settled_state = "PASS"
        print(f"  SETTLED v2 HOMES (generic migration point 2): "
              f"{n_carried_classes} v1 class(es) carried "
              f"as v1 in this corpus; "
              f"{len(sbm)} settled by a dataset map, awaiting it"
              + (" (" + "; ".join(f"{c} {n} doc(s): awaiting {_awaited(d)}"
                                  for c, n, d in sbm) + ")" if sbm else "")
              + f"; {len(wfd)} waiting for a dataset ([corpora first])"
              + (" (" + ", ".join(c for c, _, _ in wfd) + ")" if wfd else "")
              + f"; {len(mal)} carried only as malformed, reported by id (point 3)"
              + (" (" + ", ".join(c for c, _, _ in mal) + ")" if mal else "")
              + f"; {len(upl)} carried only as missing the information that "
                f"places them, reported by id with the reason (point 3, [a carry "
                f"kept for missing placement is reported])"
              + (" (" + ", ".join(c for c, _, _ in upl_any)
                 + (f"; {len(upl_ids)} carried entity id(s): " + ", ".join(upl_ids)
                    if upl_ids else "")
                 + "; reason: " + "; ".join(
                     f"{rid}: {why}" for rid, why in REPORTED_UNPLACED_ROWS.items()
                     if row_docs is None or row_docs.get(rid)) + ")"
                 if upl_any else "")
              + f"; {len(car)} carried with no settled home (under a row that is "
                "none of the settled kinds; CARRIED below)"
              + (" (" + "; ".join(unsettled) + ")" if unsettled else "")
              + (f"; {len(buckets[V1_UNACCOUNTED])} problem(s) in the final v1 "
                 "count (V1_UNACCOUNTED below), so not every carry is seen"
                 if buckets[V1_UNACCOUNTED] else "")
              + sp_text
              + f" -> {settled_state}")
        if (not integrity or loss_state == "FAIL" or not flat
                or settled_state == "FAIL"):
            generic = "NOT DONE"
        elif partial:
            generic = "NOT MEASURED (not every shard was found)"
        elif loss_state == "PASS" and settled_state == "PASS":
            generic = "DONE"
        else:
            generic = "NOT MEASURED"
        print(f"  ==> corpus {corpus} GENERIC MIGRATION (integrity + lossless + flat "
              f"layout + settled homes): {generic} ({len(present)} v1 class(es) in "
              f"this corpus, {n_carried_classes} carried as v1, "
              f"{len(car)} of them with no settled home"
              + (": " + "; ".join(unsettled) if unsettled else "")
              + sp_text + ")")
        n_at = len(buckets[AT])
        n_sp = len(buckets["SECOND_PASS"])
        # entries that are not a class (final v1-stamped documents the report
        # gives no class for, or does not attribute): they keep the corpus
        # from DONE, and are counted apart so the class counts still add up
        not_a_class = (UNCLASSED, FINAL_V1_LABEL)
        n_fail = sum(1 for k in FAIL_KINDS for c, _, _ in buckets[k] if c not in not_a_class)
        n_extra = sum(1 for k in FAIL_KINDS for c, _, _ in buckets[k] if c in not_a_class)
        print(f"  DECIDED SHAPE: {n_at}/{len(present)} AT DECIDED SHAPE (DID side); "
              f"{n_sp} reach it in the NDI SECOND PASS (not in this report); "
              f"{n_fail} NOT -- "
              + ", ".join(f"{k} {n}" for k in FAIL_KINDS
                          for n in [sum(1 for c, _, _ in buckets[k] if c not in not_a_class)] if n)
              + (f"; and {n_extra} entr(ies) of final v1-stamped documents with no "
                 f"class in the report (listed below)" if n_extra else ""))
        n_fail += n_extra
        # SECOND_PASS is not a failure (the decided shape is built + e2e-green),
        # but this DID-only report cannot confirm it -- so a corpus with any
        # SECOND_PASS class is done only PENDING the NDI e2e for those.
        # A corpus whose generic migration is NOT DONE (its round trip loses
        # or changes a document, or it is not flat) is not done at decided
        # shape either: generic migration is a step on the way to done. Until
        # 2026-12-21 the UNDECIDED syncgraph line hid that this verdict did
        # not look (B, run 50704017720: 1174 sources not clean).
        done = integrity and n_fail == 0 and not partial and generic != "NOT DONE"
        if integrity and n_fail == 0 and generic == "NOT DONE":
            verdict = "NOT DONE (every class at decided shape, but GENERIC MIGRATION is NOT DONE)"
        elif integrity and n_fail == 0 and partial:
            verdict = "NOT MEASURED (not every shard was found)"
        elif done and n_sp:
            verdict = "DONE on the DID side; PENDING the NDI e2e for the second-pass class(es)"
        elif done:
            verdict = "DONE on the DID side (pending stage-4 corpus-proof)"
        else:
            verdict = "NOT DONE"
        print(f"  ==> corpus {corpus} (integrity + every class at decided shape): {verdict}")
        for k in (*FAIL_KINDS, "MALFORMED", UNPLACED, "SECOND_PASS"):
            for c, n, detail in buckets[k]:
                print(f"      {k:11s} {c:44s} {n:>8} doc(s)  {detail}")
        if verbose:
            for c, n, detail in buckets[AT]:
                print(f"      {AT:11s} {c:44s} {n:>8} doc(s)  {detail}")
        any_gap = any_gap or not done
    return 1 if any_gap else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Per-corpus DONE report: integrity, "
                                 "decided shape, and what is missing.")
    ap.add_argument("roots", nargs="*", help="corpus report dirs/files (*-summary.json)")
    ap.add_argument("--ledger", default=str(LEDGER))
    ap.add_argument("--only", action="append", help="restrict to these corpus name(s)")
    ap.add_argument("--verbose", action="store_true", help="also list AT_DECIDED classes")
    ap.add_argument("--gate", action="store_true",
                    help="exit non-zero if any assessed corpus is not done")
    a = ap.parse_args(argv)
    if not a.roots:
        ap.error("pass at least one corpus-report dir or *-summary.json file")
    rc = run(a.roots, a.ledger, set(a.only) if a.only else None, a.verbose)
    return rc if a.gate else 0


if __name__ == "__main__":
    sys.exit(main())
