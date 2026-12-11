"""The confirm sheet must sort EVERY open class, and decide none of them.

The sheet exists because 65 classes sit at ladder stage 1 -- migrator runs, rung
2 unread -- and that reads like 65 classes of unbuilt work when it is really 65
unanswered questions. A sheet that quietly dropped a class would recreate the
exact defect it addresses: a class nobody reviews, looking like a class that
needs no review.

So the invariants are about COVERAGE and RESTRAINT, not about the prose:

  * every stage-N class lands in exactly one bucket, and an unsortable class is
    counted, named and exits non-zero -- never omitted;
  * the classification reads RECORDED evidence only (the generated `targets`,
    the authored `how`), so it cannot drift into an opinion;
  * a self-named emission is a PASSTHROUGH and is asked about separately,
    because "the tombstone is the end state" and "we deferred this" are
    different answers that look identical in the data;
  * the tool refuses to write into `schemas/` (Operating Rule 1) -- a proposal
    may not enter the record on its own;
  * the denominator is the first line of output (Operating Rule 5).
"""
import io
import json
import os
import re
import sys
import tempfile
import typing
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))

import confirm_sheet as cs  # noqa: E402


def ledger(rows):
    return {"rows": rows}


def row(cls, reached=1, governance="no signature found", corpus="not measured"):
    ladder = [{"state": "yes"}, {"state": "not measured"},
              {"state": "not measured"}, {"state": corpus}]
    return {"v1_class": cls,
            "stage": {"reached": reached, "ladder": ladder},
            "governance": {"state": governance}}


class Classification(unittest.TestCase):
    def test_a_new_target_set_is_CONFIRM(self):
        self.assertEqual(cs.classify("contrast_tuning",
                                     {"targets": ["tuning_curve_calculation"]}),
                         cs.B_CONFIRM)

    def test_emitting_only_its_own_name_is_a_PASSTHROUGH(self):
        self.assertEqual(cs.classify("epochfiles_ingested",
                                     {"targets": ["epochfiles_ingested"]}),
                         cs.B_PASSTHROUGH)

    def test_case_does_not_decide_a_passthrough(self):
        """NDI is camelCase and V_eta is snake_case; the comparison is normalised."""
        self.assertEqual(cs.classify("imageStack", {"targets": ["imagestack"]}),
                         cs.B_PASSTHROUGH)

    def test_a_passthrough_PLUS_a_real_target_is_not_a_passthrough(self):
        self.assertEqual(
            cs.classify("image_stack",
                        {"targets": ["image_stack", "image_observation"]}),
            cs.B_CONFIRM)

    def test_no_recorded_emission_is_its_own_bucket(self):
        self.assertEqual(cs.classify("filter", {"targets": [], "how": "x"}),
                         cs.B_NO_EMISSION)

    def test_absent_from_the_map_is_its_own_bucket(self):
        self.assertEqual(cs.classify("ontologyImage", None), cs.B_UNMAPPED)


class ADecidedWholeCarryIsNotAQuestion(unittest.TestCase):
    """did-schema#522: classes carried whole by a decided carry row were put to
    the team as questions. Only an ALWAYS, WHOLE-document, DECISION-citing row
    moves a class; anything less leaves it where the emission evidence puts it."""

    def reg(self, **over):
        r = {"id": "carry-9", "v1_class": "foo", "fields": ["the whole document"],
             "when": "always: no target", "decision": {"document": "d.md", "tag": "t"}}
        r.update(over)
        return {"rows": [r]}

    def test_a_decided_always_whole_carry_is_CARRIED(self):
        cw = cs.decided_whole_carries(self.reg())
        self.assertEqual(cw, {"foo": ["carry-9"]})
        self.assertEqual(cs.classify("foo", {"targets": ["x"]}, cw), cs.B_CARRIED)
        self.assertEqual(cs.classify("foo", None, cw), cs.B_CARRIED)

    def test_a_conditional_carry_does_not_move_the_class(self):
        cw = cs.decided_whole_carries(self.reg(when="when the unit is unknown"))
        self.assertEqual(cw, {})
        self.assertEqual(cs.classify("foo", {"targets": ["x"]}, cw), cs.B_CONFIRM)

    def test_a_field_scoped_carry_does_not_move_the_class(self):
        self.assertEqual(cs.decided_whole_carries(self.reg(fields=["foo.bar"])), {})

    def test_a_carry_citing_no_decision_does_not_move_the_class(self):
        self.assertEqual(cs.decided_whole_carries(self.reg(decision={})), {})

    def test_the_carried_bucket_is_answered_by_nobody_and_has_no_options(self):
        led = ledger([row("foo")])
        rows, unsorted_ = cs.build(led, {"foo": {"targets": ["x"]}},
                                   carried_whole=cs.decided_whole_carries(self.reg()))
        self.assertEqual(unsorted_, [])
        self.assertEqual(rows[0]["bucket"], cs.B_CARRIED)
        self.assertEqual(rows[0]["answer_from"], "nobody (decided)")
        self.assertEqual(rows[0]["options"], [])
        self.assertEqual(rows[0]["carry_rows"], ["carry-9"])

    def test_the_live_register_carries_some_stage_one_class(self):
        # against the committed register and ledger: a non-vacuous check that
        # the reading finds the rows it was written for
        cw = cs.decided_whole_carries(cs.load(cs.CARRY_REGISTER))
        self.assertGreater(len(cw), 0)
        rows, _ = cs.build(cs.load(cs.LEDGER),
                           cs.load(cs.TARGETS)["classes"], carried_whole=cw)
        self.assertTrue(any(r["bucket"] == cs.B_CARRIED for r in rows))


class TheMapIsKeyedDifferentlyFromTheLedger(unittest.TestCase):
    """The third instance of one trap in a day, so it gets a test of its own.

    The ledger keys rows by the did_v1 class name (`demoNDI`, `ontologyImage`);
    `did_v2_migration_targets.json` is keyed the way the migrator FILES are named
    (`demo_ndi`, `ontology_image`). Looking up by the ledger spelling alone
    reported 8 classes as ABSENT FROM THE TARGET MAP when 7 were present all
    along -- and the direction is what makes it worth a test: it MANUFACTURES
    work, handing a reviewer seven classes to investigate that are already
    recorded.
    """

    def test_a_camelCase_class_finds_its_snake_case_row(self):
        m = {"demo_ndi": {"targets": ["demo"]}}
        self.assertEqual(cs.lookup(m, "demoNDI"), {"targets": ["demo"]})

    def test_an_exact_key_still_wins(self):
        m = {"demoNDI": {"targets": ["exact"]}, "demo_ndi": {"targets": ["snake"]}}
        self.assertEqual(cs.lookup(m, "demoNDI")["targets"], ["exact"])

    def test_a_genuinely_absent_class_is_still_absent(self):
        """The fix must not make everything findable."""
        self.assertIsNone(cs.lookup({"demo_ndi": {}}, "nothing_like_this"))

    def test_against_the_live_map_no_stage_row_is_unmapped(self):
        """Every stage row has a target-map row.

        `generic_file` was the last one (it folds in a batch post-pass); its row
        was added 2026-10-23 with its confirmed set ([generic_file emitted set]).
        Pinned at ZERO so that a regression in `lookup` fails here rather than
        showing up as phantom review items on the sheet.
        """
        led, tmap = cs.load(cs.LEDGER), cs.load(cs.TARGETS)["classes"]
        rows, _ = cs.build(led, tmap)
        unmapped = [r["v1_class"] for r in rows if r["bucket"] == cs.B_UNMAPPED]
        self.assertEqual(unmapped, [])


class EveryClassIsSorted(unittest.TestCase):
    def test_the_buckets_partition_the_stage(self):
        led = ledger([row("a"), row("b"), row("c"), row("d"),
                      row("elsewhere", reached=3)])
        tmap = {"a": {"targets": ["x"]}, "b": {"targets": ["b"]},
                "c": {"targets": []}}
        rows, unsorted = cs.build(led, tmap)
        self.assertEqual(unsorted, [])
        self.assertEqual(len(rows), 4, "a stage-1 class went missing")
        self.assertEqual({r["v1_class"] for r in rows}, {"a", "b", "c", "d"})
        self.assertEqual({r["bucket"] for r in rows},
                         {cs.B_CONFIRM, cs.B_PASSTHROUGH, cs.B_NO_EMISSION,
                          cs.B_UNMAPPED})

    def test_a_class_at_another_stage_is_not_swept_in(self):
        led = ledger([row("only_me", reached=2)])
        rows, unsorted = cs.build(led, {"only_me": {"targets": ["x"]}})
        self.assertEqual((rows, unsorted), ([], []))

    def test_the_denominator_is_the_first_line(self):
        buf = io.StringIO()
        cs.render([], [], 102, 1, out=buf)
        first = buf.getvalue().splitlines()
        self.assertIn("DENOMINATOR", first[1])
        self.assertIn("102 ledger row(s) read", first[1])

    def test_an_unsortable_class_is_NAMED_and_counted(self):
        buf = io.StringIO()
        cs.render([], ["mystery_class"], 102, 1, out=buf)
        text = buf.getvalue()
        self.assertIn("1 UNSORTED", text)
        self.assertIn("mystery_class", text)
        self.assertIn("FELL OUT OF EVERY BUCKET", text)


class ItRefusesToEnterTheRecord(unittest.TestCase):
    def test_writing_into_schemas_is_refused(self):
        target = os.path.join(REPO_ROOT, "schemas", "not_a_real_sheet.md")
        with self.assertRaises(SystemExit) as cm:
            cs.main(["--markdown", target])
        self.assertIn("Operating Rule 1", str(cm.exception))
        self.assertFalse(os.path.exists(target))

    def test_writing_elsewhere_is_allowed(self):
        tmp = tempfile.mkdtemp(prefix="confirm-sheet-")
        out = os.path.join(tmp, "sheet.json")
        cs.main(["--json", out])
        with open(out) as fh:
            blob = json.load(fh)
        self.assertTrue(blob["rows"], "the sheet came back empty")
        self.assertEqual(blob["unsorted"], [])

    def test_it_writes_no_signoff_line(self):
        """Operating Rule 4: Claude may propose, never decide."""
        tmp = tempfile.mkdtemp(prefix="confirm-sheet-")
        out = os.path.join(tmp, "sheet.md")
        cs.main(["--markdown", out])
        with open(out) as fh:
            body = fh.read()
        self.assertNotIn("TEAM-SIGN-OFF", body)
        # The lighter Rule 4 form (2026-10-21) is a decision line too.
        self.assertIsNone(re.search(
            r"Decided by (?:Jess Haley|Steve Van Hooser), \d{4}", body))
        with open(os.path.join(REPO_ROOT, "tools", "confirm_sheet.py")) as fh:
            src = fh.read()
        self.assertNotIn('"TEAM-SIGN-OFF:"', src)


class AgainstTheLiveLedger(unittest.TestCase):
    """The real data, so the sort cannot rot while the fixtures stay green."""

    def setUp(self):
        self.led = cs.load(cs.LEDGER)
        self.tmap = cs.load(cs.TARGETS)["classes"]

    def test_every_open_class_is_sorted(self):
        rows, unsorted = cs.build(self.led, self.tmap)
        self.assertEqual(unsorted, [],
                         "these classes would be reviewed by nobody")
        stage1 = [r for r in self.led["rows"] if r["stage"]["reached"] == 1]
        self.assertEqual(len(rows), len(stage1))

    def test_the_sheet_is_not_empty_and_not_everything(self):
        """A sort that put all 102 in one bucket would 'pass' every test above."""
        # built as tools/confirm_sheet.py main() builds the sheet, with the
        # decided whole-document carries, so the carried bucket is sorted too
        rows, _ = cs.build(self.led, self.tmap, carried_whole=cs.decided_whole_carries(
            cs.load(cs.CARRY_REGISTER)))
        counts = {b: sum(1 for r in rows if r["bucket"] == b) for b in cs.BUCKETS}
        # `B_CONFIRM > 0` was asserted here while a class's emitted set waited
        # for the team. The last one, `spikewaves`, is answered by decision
        # lines already made ([spike waveforms are two calculations], [spike
        # waveforms built now], Jess Haley, 2026-11-10), recorded as its
        # `decided_targets` on 2026-12-11, so an empty confirm bucket is now the
        # expected state. The sort is still checked for inertness below.
        # `B_PASSTHROUGH > 0` was asserted here while a class passed through
        # under its own did_v2 tombstone. The last one at stage 1, `openminds`,
        # lost that self-target when [handed-on are v1 as written] (Jess Haley,
        # 2026-11-03) deleted its retire class file: pass 1 hands it on as v1
        # (DID-matlab #374), so an empty passthrough bucket is now the expected
        # state, not an inert sort. The sort is still checked for inertness
        # below and against the fixtures above.
        self.assertGreater(sum(1 for n in counts.values() if n), 1,
                           "fewer than two buckets used -- the sort is inert")
        self.assertLess(max(counts.values()), len(rows),
                        "every class landed in one bucket -- the sort is inert")


if __name__ == "__main__":
    unittest.main()


class EveryRowAsksAQuestion(unittest.TestCase):
    """THE DEFECT THIS CLASS PINS, in the team's own words: 'It reads as
    decisions have been made.'

    The first sheet printed `emits:` / `intent:` / `caveat:` per row -- three
    declarative statements -- and stated the ask ONCE, in a bucket header above
    fifty of them. That is a report on settled state wearing the word 'confirm'
    at the top, and it was read exactly as written. A reviewer cannot answer a
    question they have to reconstruct.
    """

    def rows(self):
        led = ledger([row("contrast_tuning"), row("projectvar"),
                      row("nothing_emitted"), row("not_in_map")])
        targets = {"contrast_tuning": {"targets": ["tuning_curve_calculation"]},
                   "projectvar": {"targets": ["projectvar"]},
                   "nothing_emitted": {"targets": []}}
        rows, unsorted_ = cs.build(led, targets)
        self.assertEqual(unsorted_, [])
        return {r["v1_class"]: r for r in rows}

    def test_every_row_carries_a_question_ending_in_a_question_mark(self):
        for cls, r in self.rows().items():
            self.assertTrue(r["question"], cls)
            # The two buckets that are not the team's still get a sentence, but
            # it is a statement of what must happen first -- deliberately NOT a
            # question, because presenting it as one invites an answer nobody
            # can give yet.
            if r["answer_from"] == "team":
                self.assertTrue(r["question"].rstrip().endswith("?"),
                                f"{cls}: {r['question']!r}")

    def test_the_question_names_the_class_so_it_stands_alone(self):
        for cls, r in self.rows().items():
            self.assertIn(cls, r["question"])

    def test_a_confirm_question_names_the_emitted_set_inline(self):
        """The emitted set must be IN the question, not three lines above it.

        This is what made the old sheet unanswerable in isolation: the 'that'
        in 'is that right?' lived in a differently formatted block.
        """
        q = self.rows()["contrast_tuning"]["question"]
        self.assertIn("tuning_curve_calculation", q)

    def test_the_team_buckets_offer_NAMED_answers(self):
        r = self.rows()
        self.assertEqual([o["key"] for o in r["contrast_tuning"]["options"]],
                         ["yes", "no", "unsure"])
        self.assertEqual([o["key"] for o in r["projectvar"]["options"]],
                         ["end_state", "deferral", "unsure"])
        for o in r["contrast_tuning"]["options"]:
            self.assertTrue(o["label"].strip())

    def test_unsure_is_an_OPTION_and_never_the_absence_of_one(self):
        """`not measured` is never a `no`, one layer up.

        'Nobody answered' and 'we discussed it and could not settle it' are
        different facts about the migration, and collapsing them is the
        silentLoss defect in a review sheet.
        """
        for b in (cs.B_CONFIRM, cs.B_PASSTHROUGH):
            keys = [k for k, _ in cs.BUCKET_OPTIONS[b]]
            self.assertIn("unsure", keys)
            self.assertEqual(len(set(keys)), len(keys))

    def test_the_buckets_nobody_can_answer_yet_offer_NO_options(self):
        r = self.rows()
        self.assertEqual(r["nothing_emitted"]["options"], [])
        self.assertEqual(r["not_in_map"]["options"], [])
        self.assertEqual(r["nothing_emitted"]["answer_from"], "migrator reader")
        self.assertEqual(r["not_in_map"]["answer_from"], "migrator reader")

    def test_every_bucket_declares_who_owes_the_answer(self):
        """A missing entry here would make a row silently answerable-by-nobody."""
        for b in cs.BUCKETS:
            self.assertIn(b, cs.ANSWER_FROM)
            if b == cs.B_CARRIED:
                # the one bucket with no owed answer, and it says so in words:
                # a decided carry row already answered it (did-schema#522)
                self.assertEqual(cs.ANSWER_FROM[b], "nobody (decided)")
                continue
            self.assertIn(cs.ANSWER_FROM[b], ("team", "migrator reader"))

    def test_the_rendered_sheet_puts_the_question_ABOVE_the_evidence(self):
        led = ledger([row("contrast_tuning")])
        out = io.StringIO()
        cs.render(*cs.build(led, {"contrast_tuning":
                                  {"targets": ["tuning_curve_calculation"],
                                   "how": "the intent"}}),
                  total_rows=1, stage=1, out=out)
        text = out.getvalue()
        self.assertLess(text.index("Q: "), text.index("emits      :"),
                        "the evidence must read as subordinate to the question")
        self.assertIn("[ ] Yes", text)


class AgainstTheLiveLedgerQuestions(unittest.TestCase):
    def test_the_real_sheet_asks_the_team_a_bounded_number_of_questions(self):
        """Guards the headline the page states: N questions, and 4 that are mine.

        Not pinned to an exact N -- that moves as classes climb the ladder --
        but every team row must carry options and every non-team row must not,
        which is the property the page's count is computed from.
        """
        if not (os.path.exists(cs.LEDGER) and os.path.exists(cs.TARGETS)):
            self.skipTest("generated artifacts absent")
        rows, unsorted_ = cs.build(cs.load(cs.LEDGER),
                                   cs.load(cs.TARGETS)["classes"])
        self.assertEqual(unsorted_, [])
        # `team` was asserted non-empty while `spikewaves` waited for the team;
        # its emitted set is decided (see test_the_sheet_is_not_empty_and_not_
        # everything), so no team question may be the live state. The property
        # the page's count is computed from is still checked on every row.
        self.assertTrue(rows)
        for r in rows:
            self.assertEqual(bool(r["options"]), r["answer_from"] == "team",
                             r["v1_class"])
            self.assertTrue(r["question"])


class ABatchPostPassIsAnEmission(unittest.TestCase):
    """`did_v2_OPEN_WORK.md` row #107, shape (2), repeating one layer up.

    `targets` is GENERATED from the call graph and cannot see a batch post-pass;
    `second_pass` is the AUTHORED record of what that pass emits. Reading only
    the first filed `stimulus_bath` under 'nobody can ask you this yet' while
    its question was ready to ask -- hiding a real team question inside the
    sheet built to surface them.
    """

    def test_second_pass_only_is_CONFIRM_not_NO_EMISSION(self):
        self.assertEqual(
            cs.classify("stimulus_bath",
                        {"targets": [], "second_pass": ["dose_manipulation"]}),
            cs.B_CONFIRM)

    def test_no_targets_and_no_second_pass_is_still_NO_EMISSION(self):
        self.assertEqual(cs.classify("x", {"targets": [], "second_pass": []}),
                         cs.B_NO_EMISSION)
        self.assertEqual(cs.classify("x", {"targets": []}), cs.B_NO_EMISSION)

    def test_the_question_says_pass_1_emits_NOTHING(self):
        """A batch pass fires only when its referents are in the batch, so it
        must not be described in the same words as a single-document fold."""
        q = cs.question_for(cs.B_CONFIRM, "stimulus_bath", [],
                            ["dose_manipulation", "session_relative_reference"])
        self.assertIn("nothing in pass 1", q)
        self.assertIn("dose_manipulation", q)
        self.assertTrue(q.rstrip().endswith("?"))

    def test_the_live_sheet_asks_about_stimulus_bath(self):
        if not (os.path.exists(cs.LEDGER) and os.path.exists(cs.TARGETS)):
            self.skipTest("generated artifacts absent")
        rows, _ = cs.build(cs.load(cs.LEDGER), cs.load(cs.TARGETS)["classes"])
        hit = [r for r in rows if r["v1_class"] == "stimulus_bath"]
        if not hit:
            self.skipTest("stimulus_bath is no longer at this stage")
        self.assertEqual(hit[0]["answer_from"], "team")
        self.assertTrue(hit[0]["options"])


class DestinationsAndUnreadTargetsCase(unittest.TestCase):
    """The sheet must not ask for an end state while listing intermediates.

    Reported by the team 2026-08-13: "I'm struggling to confirm those rows when
    you are showing me intermediate classes." Three of the classes on the sheet
    (`daqreader`, `session_relative_reference`, `epoch_bounded_reference`) are
    pass-1 transport handles that a later pass folds away, and every one is
    marked `in_progress` in the built set -- so the fact was already in an
    artifact and simply not read.
    """

    DISP: typing.ClassVar[dict] = {
        "subject": "persist", "voltage_observation": "persist",
        "session_relative_reference": "in_progress",
        "daqreader": "in_progress"}

    def test_an_in_progress_class_is_an_intermediate_not_a_destination(self):
        final, inter, unknown = cs.destinations(
            ["subject", "session_relative_reference"], self.DISP)
        self.assertEqual(final, ["subject"])
        self.assertEqual([c for c, _, _ in inter], ["session_relative_reference"])
        self.assertEqual(unknown, [])

    def test_the_folding_pass_is_named(self):
        _, inter, _ = cs.destinations(["session_relative_reference"], self.DISP)
        # The pass that folded it, did2.convert.resolveSessionAnchors, was
        # deleted by DID-matlab #512; pass 1 writes the session anchor whole.
        self.assertIn("jSessionAnchor", inter[0][2])
        self.assertNotIn("resolveSessionAnchors", inter[0][2])
        _, inter, _ = cs.destinations(["daqreader"], self.DISP)
        self.assertIn("daqreader.m", inter[0][2])

    def test_an_unknown_class_is_NEITHER_not_assumed_final(self):
        # Assuming final is the reassuring direction, on the sheet the team
        # uses to decide. It must be reported as unknown instead.
        final, inter, unknown = cs.destinations(["no_such_class"], self.DISP)
        self.assertEqual(final, [])
        self.assertEqual(inter, [])
        self.assertEqual(unknown, ["no_such_class"])

    def test_a_composed_statement_is_read_through_its_parts(self):
        # #123: `assertion + text` is direction plus value kind (T2, T3), never
        # an index key, and was reported UNKNOWN on every row that emits one.
        disp = {"assertion": "persist", "text": "persist",
                "observation": "persist", "daqreader": "in_progress"}
        final, inter, unknown = cs.destinations(
            ["assertion + text", "observation + nope", "observation + daqreader"],
            disp)
        self.assertEqual(final, ["assertion + text"])
        # a part that is not in the index keeps the target unknown, not final
        self.assertEqual(unknown, ["observation + nope"])
        self.assertEqual([(c, d) for c, d, _ in inter],
                         [("observation + daqreader", "in_progress")])

    def test_the_QUESTION_names_destinations_not_every_minted_class(self):
        # The question is the line a reviewer actually reads. It used to recite
        # `targets` verbatim, so `daqreader_ndr` was put to the team as
        # "produces daqreader, acquisition_reader, software" -- and `daqreader`
        # is folded away in the same pass.
        q = cs.question_for(cs.B_CONFIRM, "daqreader_ndr",
                            ["daqreader", "acquisition_reader", "software"],
                            final=["acquisition_reader", "software"])
        self.assertIn("ends as acquisition_reader, software", q)
        self.assertNotIn("daqreader,", q)

    def test_a_partial_row_says_so_IN_THE_QUESTION(self):
        q = cs.question_for(cs.B_CONFIRM, "element", ["subject"],
                            final=["subject"], partial=True)
        self.assertIn("LOWER BOUND", q)

    def test_an_authored_entry_is_added_to_the_question_and_LABELLED(self):
        # element's raw-recording observation cannot be derived (the class name
        # is a struct field carried across two files), so it is authored. It
        # must appear -- omitting it understates the migration -- and it must be
        # labelled, so a hand claim is never read as a machine fact.
        q = cs.question_for(cs.B_CONFIRM, "element",
                            ["subject"], final=["subject"], partial=True,
                            unread=["voltage_observation"])
        self.assertIn("voltage_observation", q)
        self.assertIn("AUTHORED", q)
        self.assertNotIn("confirms less than it appears to", q)


class UnreadTargetsSurviveRegenerationCase(unittest.TestCase):
    """`unread_targets` is AUTHORED and the derivation must never remove it.

    INVERTED 2026-10-21 for `element`, not updated. These tests pinned
    element's authored entry (the raw-recording observations minted through a
    local helper `mk` the walker could not read) and the PARTIAL completeness
    block naming that site. The DID-matlab #88 port (#218, 229c12e) removed
    `mk`: element.m builds through did2.build and the derivation reads it in
    full. So the entry was removed BY HAND, with that evidence in the row's
    flags -- and the tool still never removes one (the first test below).
    """

    def _rows(self):
        # The merged map: the authored registry/did_v2_migration_decisions.json
        # with the generated targets ([schema folders by family] split it).
        sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
        import schema_paths
        doc = schema_paths.load_migration_targets(REPO_ROOT)
        return doc.get("classes") or doc

    def test_the_refresh_tool_never_writes_unread_targets(self):
        # The guarantee the class name states, checked on the tool itself:
        # refresh_migration_targets.py writes `targets` and
        # `target_completeness` and nothing else.
        path = os.path.join(REPO_ROOT, "tools", "refresh_migration_targets.py")
        with open(path) as fh:
            src = fh.read()
        writes = set(re.findall(r'classes\[cls\]\["(\w+)"\]\s*=', src))
        self.assertTrue(writes, "found no row write at all -- re-read the tool")
        self.assertEqual(writes, {"targets", "target_completeness"}, writes)

    def test_element_entry_is_gone_because_its_site_is_gone(self):
        rows = self._rows()
        self.assertNotIn("unread_targets", rows["element"],
                         "element carries an authored unread entry again -- "
                         "cite the site it is read from")
        self.assertIn("defines no `mk` any more", rows["element"]["flags"],
                      "the removal must carry its evidence in the row")

    def test_element_is_now_fully_derived(self):
        tc = self._rows()["element"].get("target_completeness") or {}
        self.assertEqual(tc.get("state"), "full")
        self.assertEqual(tc.get("unresolved_sites"), [])
