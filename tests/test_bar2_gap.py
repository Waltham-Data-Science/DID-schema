"""Self-tests for bar2_gap.py -- run on the fast gate, no corpus artifacts needed.

They pin the CLASSIFICATION LOGIC against a synthetic ledger + synthetic report,
so they are stable regardless of the real ledger's current state. The one thing
they deliberately do NOT mock is the husk/bridge overlay -- that is the tool's
own knowledge and must be exercised as written.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
TOOL = TOOLS / "bar2_gap.py"
sys.path.insert(0, str(TOOLS))
import bar2_gap as B  # noqa: E402


def _row(rung3, targets=None, decided=None, target_source="emitted",
         disposition="in_progress"):
    ladder = [{"stage": 3, "state": rung3}]
    return {
        "v1_class": "x", "disposition": disposition,
        "targets": targets or [], "decided_targets": decided or [],
        "target_source": target_source,
        "stage": {"ladder": ladder},
    }


def test_rung3_no_is_superseded():
    v, _ = B.verdict_for("some_class",
                         _row("no", targets=["old"], decided=["new"]))
    assert v == "SUPERSEDED"


def test_rung3_yes_is_at_decided():
    v, _ = B.verdict_for("some_class", _row("yes", decided=["new"]))
    assert v == "AT_DECIDED"


def test_emitted_no_gap_is_at_decided():
    # rung 3 not-measured because emitted == decided (no authored gap)
    v, _ = B.verdict_for("tuningcurve_calc",
                         _row("not measured", targets=["tuning_curve_calculation"],
                              target_source="emitted"))
    assert v == "AT_DECIDED"


def test_no_target_is_undecided():
    v, _ = B.verdict_for("mystery",
                         _row("not measured", targets=[], target_source="unknown"))
    assert v == "UNDECIDED"


def test_persist_self_is_at_decided():
    v, _ = B.verdict_for("session",
                         _row("not measured", targets=["session"],
                              target_source="passthrough", disposition="persist"))
    assert v == "AT_DECIDED"


def test_bridge_overlay_mechanism(monkeypatch):
    # the BRIDGE overlay wins even over a rung-3 'yes' row (raw v1 preserved).
    # HUSK_BRIDGE is empty as of 2026-08-21 (epochfiles_ingested left it when the
    # stimulator rows started decomposing), so exercise the mechanism through a
    # synthetic entry rather than a real class.
    monkeypatch.setitem(B.HUSK_BRIDGE, "some_bridge_class",
                        {"kind": "BRIDGE", "why": "x", "counter": "y",
                         "clears_when": "z"})
    v, _ = B.verdict_for("some_bridge_class", _row("yes"))
    assert v == "BRIDGE"


def test_epochfiles_ingested_is_no_longer_a_bridge():
    # increment 3 decomposes stimulator rows -> a rung-3 'yes' now reads through.
    v, _ = B.verdict_for("epochfiles_ingested",
                         _row("yes", decided=["ingestion_manifest"]))
    assert v == "AT_DECIDED"


def test_overlay_matches_by_normalised_name():
    # a corpus report's by_class keys are normalised (no underscores); the
    # overlay keys use underscores. They must still match. (run 50 bug.)
    v, _ = B.verdict_for("stimuluspresentation",
                         _row("no", decided=["item_manipulation"]))
    assert v == "SECOND_PASS"


def test_second_pass_overlay_beats_a_stale_ledger():
    # the ledger says rung3=no (SUPERSEDED-looking) because it cannot see NDI's
    # second pass; the overlay knows stimulus_presentation is decomposed there.
    v, detail = B.verdict_for("stimulus_presentation",
                              _row("no", targets=["stimulus_presentation"],
                                   decided=["item_manipulation"]))
    assert v == "SECOND_PASS"
    assert "manipulation + item" in detail
    assert "method" in detail


def test_second_pass_does_not_make_a_corpus_not_done(tmp_path):
    led = _ledger(tmp_path, [
        _row("no", targets=["stimulus_presentation"],
             decided=["item_manipulation"]) | {"v1_class": "stimulus_presentation"},
        _row("yes", decided=["subject"]) | {"v1_class": "subject"},
    ])
    _write(tmp_path, "SPonly", {"stimulus_presentation": 11, "subject": 3})
    # only a SECOND_PASS class + an AT_DECIDED class, integrity clean -> no hard gap
    rc = B.run([str(tmp_path)], ledger_path=led)
    assert rc == 0


def _write(tmp, name, census, quar=0, orph=0, frag=0):
    rep = {
        "corpus": name, "quarantine_count": quar,
        "reference_integrity": {"orphan_count": orph}, "fragment_count": frag,
        "source_census": {"total": sum(census.values()),
                          "by_class": {k: {"total_docs": v} for k, v in census.items()}},
        # the final v1-stamped count a DID-matlab corpus report gives
        # (did2.database.sessionOrphans); these synthetic corpora carry none
        "session_orphans": {"v1_not_checked": 0},
        # every current DID-matlab report states its layout; a clean
        # synthetic corpus is flat, so its generic migration is not NOT DONE
        "layout": "flat",
    }
    p = Path(tmp) / f"{name}-summary.json"
    p.write_text(json.dumps(rep))
    return p


def _ledger(tmp, rows):
    p = Path(tmp) / "ledger.json"
    p.write_text(json.dumps({"rows": rows}))
    return p


def test_end_to_end_not_done(tmp_path):
    led = _ledger(tmp_path, [
        _row("no", targets=["stimulus_presentation"],
             decided=["item_manipulation"]) | {"v1_class": "stimulus_presentation"},
        _row("yes", decided=["subject"]) | {"v1_class": "subject"},
    ])
    _write(tmp_path, "K", {"stimulus_presentation": 11, "subject": 3,
                           "stimulus_response_scalar_parameters_basic": 273})
    rc = B.run([str(tmp_path)], ledger_path=led)
    assert rc == 1  # a gap exists


def test_end_to_end_clean_corpus_is_done(tmp_path):
    led = _ledger(tmp_path, [
        _row("yes", decided=["subject"]) | {"v1_class": "subject"},
        _row("yes", decided=["session"]) | {"v1_class": "session"},
    ])
    _write(tmp_path, "Clean", {"subject": 3, "session": 1})
    rc = B.run([str(tmp_path)], ledger_path=led)
    assert rc == 0  # every present class AT_DECIDED and integrity clean


def test_no_reports_returns_2(tmp_path):
    led = _ledger(tmp_path, [])
    rc = B.run([str(tmp_path)], ledger_path=led)
    assert rc == 2


def test_tool_runs_as_script(tmp_path):
    led = _ledger(tmp_path, [_row("yes", decided=["subject"]) | {"v1_class": "subject"}])
    _write(tmp_path, "S", {"subject": 3})
    out = subprocess.run([sys.executable, str(TOOL), str(tmp_path), "--ledger", str(led)],
                         capture_output=True, text=True, check=False)
    assert out.returncode == 0
    assert "DENOMINATOR" in out.stdout
    assert "corpus S" in out.stdout
    # The retired words (2026-10-21, Jess Haley: "Bar-2 means done"): the
    # report says INTEGRITY and DONE, never BAR-1 / BAR-2.
    assert "INTEGRITY" in out.stdout
    assert "DONE on the DID side" in out.stdout
    assert "BAR-" not in out.stdout.upper().replace("BAR2_GAP", "")


# ---- LOSSLESS (integrity + lossless is "done" for the generic stage) --------
def _rt(**kw):
    base = {"sources_inspected": 10, "sources_compared": 10, "sources_ok": 10,
            "sources_stored_as_v1": 3, "ids_lost": 0, "ids_accepted_lost": 1,
            "sources_changed_by_batch_pass": 0, "sources_no_inverse": 0,
            "failures_total": 0}
    base.update(kw)
    return {"whole_batch_round_trip": base}


def test_lossless_clean_round_trip_passes():
    assert B.lossless_for(_rt())[0] == "PASS"


def test_lossless_lost_id_fails():
    assert B.lossless_for(_rt(ids_lost=1))[0] == "FAIL"


def test_lossless_unclean_source_fails():
    assert B.lossless_for(_rt(sources_ok=9, failures_total=1))[0] == "FAIL"


def test_lossless_unchecked_batch_pass_is_not_measured():
    # B on DID-matlab 299fa0f2: 1242 sources changed by a batch pass with no
    # round-trip inverse. Not checked is not lost and not clean.
    st, detail = B.lossless_for(_rt(sources_inspected=12, sources_changed_by_batch_pass=2))
    assert st == "NOT MEASURED"
    assert "2 changed by a batch pass" in detail


def test_lossless_deferred_fields_pass_but_are_listed():
    # [archive segment lengths measured after the second pass]: a value the
    # second pass writes is not a loss, and a PASS still names it.
    rep = _rt()
    rep["whole_batch_round_trip"]["deferred_to_second_pass"] = {
        "sources_compared": 10, "sources": 2, "sources_ok": 2, "values": 4,
        "fields": [{"class_name": "daqreader_mfdaq_epochdata_ingested",
                    "path": "parameters.sample_analog_segment", "sources": 2}]}
    st, detail = B.lossless_for(rep)
    assert st == "PASS"
    assert "4 value(s) deferred to the second pass on 2 source(s)" in detail
    assert "parameters.sample_analog_segment x2" in detail


def test_lossless_report_without_deferred_block_says_not_reported():
    assert "deferred to the second pass: not reported" in B.lossless_for(_rt())[1]


def test_lossless_without_round_trip_is_not_measured():
    assert B.lossless_for({})[0] == "NOT MEASURED"
    assert B.lossless_for(_rt(sources_inspected=0))[0] == "NOT MEASURED"


def test_generic_verdict_printed(tmp_path, capsys):
    rep = {"corpus": "Z", "quarantine_count": 0, "fragment_count": 0,
           "reference_integrity": {"orphan_count": 0},
           "source_census": {"by_class": {}}}
    rep.update(_rt())
    (tmp_path / "Z-summary.json").write_text(json.dumps(rep))
    B.run([str(tmp_path)], ledger_path=TOOLS.parent / "schemas" / "generated" / "did_v2_coverage_ledger.json")
    out = capsys.readouterr().out
    assert "LOSSLESS" in out and "-> PASS" in out
    # [flat layout is part of generic migration] (Jess Haley, 2026-12-01): a clean,
    # lossless corpus whose v2 documents are nested is NOT generically migrated.
    assert "FLAT LAYOUT" in out
    assert "GENERIC MIGRATION (integrity + lossless + flat layout + settled homes): NOT DONE" in out


def test_generic_done_needs_the_flat_layout(tmp_path, capsys):
    rep = {"corpus": "F", "quarantine_count": 0, "fragment_count": 0,
           "reference_integrity": {"orphan_count": 0},
           "source_census": {"by_class": {}}, "layout": "flat",
           "session_orphans": {"v1_not_checked": 0}}
    rep.update(_rt())
    (tmp_path / "F-summary.json").write_text(json.dumps(rep))
    B.run([str(tmp_path)], ledger_path=TOOLS.parent / "schemas" / "generated" / "did_v2_coverage_ledger.json")
    out = capsys.readouterr().out
    assert "GENERIC MIGRATION (integrity + lossless + flat layout + settled homes): DONE" in out


def test_a_report_with_no_layout_is_not_flat():
    ok, detail = B.flat_layout_for({})
    assert not ok and "nested" in detail
    assert B.flat_layout_for({"layout": "nested"})[0] is False


# ---- CARRIED and BATCH_PASS: what the corpus did with the class (2026-12-08) --

_REGISTER = {
    "carry-900": {"id": "carry-900", "v1_class": "widget", "kind": "needs_mapping",
                  "decision": {"tag": "widgets need a map"}},
    "carry-901": {"id": "carry-901", "v1_class": "*", "kind": "needs_mapping",
                  "decision": {"tag": "dependents of a carried document carry"}},
}


def test_a_class_carried_whole_is_carried_not_at_decided():
    # The ledger alone says AT_DECIDED; the corpus carried every document as v1.
    v, d = B.verdict_for("widget", _row("yes", decided=["entity"]), docs=5,
                         carried=5, present_rows=["carry-900", "carry-901"],
                         register=_REGISTER)
    assert v == "CARRIED"
    assert "5 of 5" in d and "carry-900 needs_mapping [widgets need a map]" in d
    # its own row is named, so the any-class row is not
    assert "carry-901" not in d


def test_any_class_row_is_named_only_when_no_row_names_the_class():
    v, d = B.verdict_for("gadget", _row("yes", decided=["entity"]), docs=3,
                         carried=3, present_rows=["carry-900", "carry-901"],
                         register=_REGISTER)
    assert v == "CARRIED"
    assert "no row names the class" in d and "carry-901" in d


def test_a_partly_carried_class_says_what_the_rest_is():
    v, d = B.verdict_for("widget", _row("no", targets=["a"], decided=["b"]),
                         docs=10, carried=4, present_rows=["carry-900"],
                         register=_REGISTER)
    assert v == "CARRIED"
    assert "4 of 10" in d and "the other 6: SUPERSEDED" in d


def test_round_trip_batch_pass_is_not_superseded():
    # The migrator emits nothing (rung 3 no) but the round trip compared every
    # document after a batch pass: not SUPERSEDED, and not AT_DECIDED either.
    v, d = B.verdict_for("archive", _row("no", decided=["time_reference"]),
                         docs=7, batch=7, register=_REGISTER)
    assert v == "BATCH_PASS"
    assert "NOT checked" in d


def test_ledger_batch_pass_with_no_decided_list_is_not_undecided():
    row = _row("not measured", target_source="decided",
               disposition="consumed by migrator (no tombstone)")
    row["build_state"] = {"batch_pass_emits": {"somePass": ["opaque_body"]}}
    v, d = B.verdict_for("epochish", row)
    assert v == "BATCH_PASS" and "somePass" in d


def test_carried_and_batch_pass_keep_a_corpus_not_done(tmp_path):
    led = _ledger(tmp_path, [
        _row("yes", decided=["subject"]) | {"v1_class": "subject"},
        _row("yes", decided=["entity"]) | {"v1_class": "widget"},
    ])
    rep = _write(tmp_path, "Carry", {"subject": 3, "widget": 2})
    d = json.loads(rep.read_text())
    d["whole_batch_round_trip"] = {"stored_as_v1_by_class": {"widget": 2}}
    d["carried_as_v1"] = {"register_rows": ["carry-900"]}
    rep.write_text(json.dumps(d))
    reg = Path(tmp_path) / "register.json"
    reg.write_text(json.dumps({"rows": list(_REGISTER.values())}))
    rc = B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    assert rc == 1


def test_round_trip_batch_pass_credited_by_the_ledger_is_at_decided():
    v, d = B.verdict_for("archive", _row("yes", decided=["time_reference"]),
                         docs=7, batch=7, register=_REGISTER)
    assert v == "AT_DECIDED" and "7 of 7 converted by a DID batch pass" in d


# ---- SHARDED CORPORA (did-schema#554) ----------------------------------------
# Every shard of a sharded corpus writes the same `<corpus>-summary.json`; the
# tool used to de-dup by basename and so assessed one shard of twelve.
def _write_shard(tmp, i, n, census, layout="flat", rt=None, name="Sh"):
    d = Path(tmp) / f"report-shard{i}-of-{n}" / "corpus-reports"
    d.mkdir(parents=True, exist_ok=True)
    rep = {
        "corpus": name, "quarantine_count": 0, "fragment_count": 0,
        "reference_integrity": {"orphan_count": 0},
        "source_census": {"total": sum(census.values()),
                          "by_class": {k: {"total_docs": v} for k, v in census.items()}},
        "sample": {"corpus": name, "shard_index": i, "shard_count": n},
        "session_orphans": {"v1_not_checked": 0},
    }
    if layout is not None:
        rep["layout"] = layout
    if rt is not None:
        rep["whole_batch_round_trip"] = rt
    p = d / f"{name}-summary.json"
    p.write_text(json.dumps(rep))
    return p


def _shard_ledger(tmp):
    return _ledger(tmp, [
        _row("yes", decided=["subject"]) | {"v1_class": "subject"},
        _row("no", targets=["widget_old"],
             decided=["widget_new"]) | {"v1_class": "widget"},
    ])


def test_every_shard_of_a_sharded_corpus_is_assessed(tmp_path, capsys):
    # The gap is only in shard 2: assessing shard 0 alone reads DONE.
    led = _shard_ledger(tmp_path)
    for i in range(3):
        census = {"subject": 2}
        if i == 2:
            census["widget"] = 5
        _write_shard(tmp_path, i, 3, census)
    rc = B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert rc == 1, out
    assert ("3 corpus report file(s) found; 3 shard report(s) merged into "
            "1 sharded corpus(es); 0 copy(ies) skipped; 1 corpus assessment(s)") in out
    assert "corpus Sh (2 v1 class(es), 11 doc(s))" in out
    assert "SHARDS: 3 of 3 shard report(s) merged" in out
    assert "SUPERSEDED  widget" in out
    assert out.count("================ corpus Sh") == 1


def test_a_sharded_corpus_missing_a_shard_is_not_measured(tmp_path, capsys):
    led = _shard_ledger(tmp_path)
    _write_shard(tmp_path, 0, 3, {"subject": 2})
    _write_shard(tmp_path, 2, 3, {"subject": 2})
    rc = B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert rc == 1
    assert "MISSING shard(s) [1]" in out
    assert "every class at decided shape): NOT MEASURED (not every shard was found)" in out
    assert "DONE on the DID side" not in out


def test_a_copy_of_a_report_is_skipped_and_named(tmp_path, capsys):
    # DID-matlab's corpus workflows pass both corpus-reports/ and
    # tests/corpus-reports/: one report found twice is one corpus.
    led = _shard_ledger(tmp_path)
    a = tmp_path / "a"
    b = tmp_path / "b"
    a.mkdir()
    b.mkdir()
    _write(a, "C", {"subject": 3})
    _write(b, "C", {"subject": 3})
    rc = B.run([str(a), str(b)], ledger_path=led)
    out = capsys.readouterr().out
    assert rc == 0
    assert "2 corpus report file(s) found" in out
    assert "1 copy(ies) skipped; 1 corpus assessment(s)" in out
    assert "copy of" in out and "(corpus C, unsharded)" in out
    assert out.count("================ corpus C") == 1


def test_shard_round_trips_are_summed():
    rt0 = _rt()["whole_batch_round_trip"]
    rt1 = _rt(ids_accepted_lost=2)["whole_batch_round_trip"]
    rt0["deferred_to_second_pass"] = {
        "sources": 1, "sources_ok": 1, "values": 2,
        "fields": [{"class_name": "element", "path": "p", "sources": 1}]}
    rt1["deferred_to_second_pass"] = {
        "sources": 2, "sources_ok": 2, "values": 3,
        "fields": [{"class_name": "element", "path": "p", "sources": 2}]}
    rep = B.merge_reports([{"corpus": "X", "whole_batch_round_trip": rt0},
                           {"corpus": "X", "whole_batch_round_trip": rt1}])
    st, detail = B.lossless_for(rep)
    assert st == "PASS"
    assert "20 v1 source(s) inspected" in detail
    assert "3 id(s) lost by a recorded decision" in detail
    assert "5 value(s) deferred to the second pass on 3 source(s)" in detail
    assert "element p x3" in detail


def test_a_shard_without_a_round_trip_makes_the_corpus_not_measured():
    rep = B.merge_reports([{"corpus": "X", **_rt()}, {"corpus": "X"}])
    assert B.lossless_for(rep)[0] == "NOT MEASURED"


def test_one_nested_shard_makes_the_corpus_not_flat():
    flat = {"corpus": "X", "layout": "flat"}
    assert B.flat_layout_for(B.merge_reports([flat, flat]))[0] is True
    assert B.flat_layout_for(B.merge_reports([flat, {"corpus": "X"}]))[0] is False
    assert B.flat_layout_for(B.merge_reports([flat, {"corpus": "X", "layout": "nested"}]))[0] is False


def test_shard_counts_and_carried_rows_are_summed_and_unioned():
    def rep(q, census, carried, rows):
        return {"corpus": "X", "quarantine_count": q,
                "reference_integrity": {"orphan_count": 1}, "fragment_count": 0,
                "source_census": {"by_class": census},
                "carried_as_v1": {"by_class": carried, "register_rows": rows}}
    m = B.merge_reports([rep(1, {"a": 2}, {"a": 1}, ["carry-1"]),
                         rep(0, {"a": 3, "b": 4}, {"a": 2, "b": 1}, ["carry-1", "carry-2"])])
    _, census, clean, _ = B.parse_report(m, "X-summary.json")
    assert census == {"a": 5, "b": 4}
    assert clean == {"quarantine": 1, "orphans": 2, "fragments": 0, "total": 9}
    assert m["carried_as_v1"] == {"by_class": {"a": 3, "b": 1},
                                  "register_rows": ["carry-1", "carry-2"]}


# ---- SETTLED_BY_MAP (Jess Haley, 2026-12-15, did_v2_go_forward_class_audit.md
# [a class only a dataset map can settle is settled by the map]) -------------

_MAP_REGISTER = dict(_REGISTER, **{
    "carry-950": {"id": "carry-950", "v1_class": "approach_label", "kind": "needs_mapping",
                  "decision": {"tag": "a class only a dataset map can settle is settled by the map"},
                  "settled_by_map": {"map": "the Dab map", "corpora": ["Dab"]}},
    "carry-951": {"id": "carry-951", "v1_class": "approach_label", "kind": "needs_mapping",
                  "decision": {"tag": "approach labels need a map"}},
})


def test_a_class_a_decision_settles_by_a_map_is_settled_by_map_in_that_corpus():
    v, d = B.verdict_for("approach_label", None, docs=635, carried=635,
                         present_rows=["carry-950"], register=_MAP_REGISTER,
                         corpus="Dab")
    assert v == B.SETTLED_BY_MAP
    assert "635 of 635 carried as v1, awaiting the Dab map" in d
    assert "carry-950 needs_mapping" in d


def test_settled_by_map_holds_only_in_the_corpora_it_names():
    for corpus in ("B", None):
        v, _ = B.verdict_for("approach_label", None, docs=3, carried=3,
                             present_rows=["carry-950"], register=_MAP_REGISTER,
                             corpus=corpus)
        assert v == "CARRIED", corpus


def test_a_class_also_carried_by_a_row_without_the_map_is_carried():
    v, _ = B.verdict_for("approach_label", None, docs=4, carried=4,
                         present_rows=["carry-950", "carry-951"],
                         register=_MAP_REGISTER, corpus="Dab")
    assert v == "CARRIED"


def test_a_partly_carried_class_is_not_settled_by_the_map():
    v, d = B.verdict_for("approach_label", _row("no", targets=["a"], decided=["b"]),
                         docs=10, carried=4, present_rows=["carry-950"],
                         register=_MAP_REGISTER, corpus="Dab")
    assert v == "CARRIED" and "the other 6: SUPERSEDED" in d


def test_settled_by_map_is_listed_as_awaiting_and_the_corpus_is_not_done(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["subject"]) | {"v1_class": "subject"}])
    rep = _write(tmp_path, "Dab", {"subject": 3, "approach_label": 2})
    d = json.loads(rep.read_text())
    d["whole_batch_round_trip"] = {"stored_as_v1_by_class": {"approach_label": 2}}
    d["carried_as_v1"] = {"register_rows": ["carry-950"]}
    rep.write_text(json.dumps(d))
    reg = Path(tmp_path) / "register.json"
    reg.write_text(json.dumps({"rows": list(_MAP_REGISTER.values())}))
    rc = B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert rc == 1, "the map has not run: not at decided shape in this report"
    assert ("1 v1 class(es) carried as v1 in this corpus; 1 settled by a dataset map, "
            "awaiting it (approach_label 2 doc(s): awaiting the Dab map); 0 waiting for "
            "a dataset ([corpora first]); 0 carried only as malformed, reported by id "
            "(point 3); 0 carried only as missing the information that places "
            "them") in out
    assert "0 carried with no settled home" in out
    assert "CARRIED 0" not in out and "SETTLED_BY_MAP 1" in out


# ---- [settled-by-map covers distance and labels] (Jess Haley, 2026-12-16):
# the committed register settles JH's distance_metadata and ontologyLabel by
# the JH dataset map, in JH only. --------------------------------------------

def test_jh_distance_and_labels_are_settled_by_the_jh_map_in_jh_only():
    reg = B.load_carry_register()
    assert len(reg) > 0   # denominator
    for cls, rid, n in (("distance_metadata", "carry-147", 2078),
                        ("ontologyLabel", "carry-096", 7007)):
        v, d = B.verdict_for(cls, None, docs=n, carried=n, present_rows=[rid],
                             register=reg, corpus="JH")
        assert v == B.SETTLED_BY_MAP, cls
        assert f"{n} of {n} carried as v1, awaiting the JH dataset map" in d, cls
        v, _ = B.verdict_for(cls, None, docs=n, carried=n, present_rows=[rid],
                             register=reg, corpus="Dab")
        # not settled outside JH: what it was before (CARRIED, or the
        # second-pass overlay for ontologyLabel)
        assert v != B.SETTLED_BY_MAP, cls
    # a JH label document carried as malformed is not settled by the map
    v, _ = B.verdict_for("ontologyLabel", None, docs=2, carried=2,
                         present_rows=["carry-096", "carry-097"], register=reg,
                         corpus="JH")
    assert v != B.SETTLED_BY_MAP
    # a second-pass class with documents the report did not carry keeps the
    # overlay
    v, _ = B.verdict_for("ontologyLabel", None, docs=3, carried=2,
                         present_rows=["carry-096"], register=reg, corpus="JH")
    assert v == "SECOND_PASS"


# ---- [not migrated by decision is accounted] (Jess Haley, 2026-12-16,
# did-schema#554 item 3): a source a decision reports as not migrated counts as
# accounted when the round trip lists it by id with its decision; its count is
# printed on its own line, 0 included, and "not measured" when absent. -------

_SG_DECISION = "[rig v1 ids by own file; syncgraph rebuilt] (Jess Haley, 2026-12-11)"


def _nm_rt(ids, decision=_SG_DECISION, cls="syncgraph", compared=10):
    """A round trip shaped like DID-matlab wholeBatch's: the not-migrated
    sources are counted and listed in accepted_losses with path "(the v1 id)"."""
    rep = _rt(sources_inspected=compared + len(ids), sources_compared=compared,
              sources_ok=compared, sources_not_migrated_by_decision=len(ids),
              not_migrated_by_decision_by_class={cls: len(ids)} if ids else {})
    rep["whole_batch_round_trip"]["accepted_losses"] = [
        {"name": "sync graph rebuilt as device relations", "decision": decision,
         "source_id": i, "class_name": cls, "path": "(the v1 id)"} for i in ids]
    return rep


def _nm_report(tmp, name, rep):
    rep = dict(rep, corpus=name, quarantine_count=0, fragment_count=0,
               reference_integrity={"orphan_count": 0},
               source_census={"by_class": {}}, layout="flat",
               # the final v1-stamped count (none carried): without it settled
               # homes, and so generic migration, is NOT MEASURED
               session_orphans={"v1_not_checked": 0})
    (Path(tmp) / f"{name}-summary.json").write_text(json.dumps(rep))


def test_not_migrated_listed_with_decisions_is_accounted(tmp_path, capsys):
    # B on round 2026-12-13: 13 syncgraphs, 13 neither compared nor changed,
    # read NOT MEASURED before this decision
    rep = _nm_rt([f"sg{i}" for i in range(13)])
    assert B.not_migrated_for(rep)[:2] == ("ACCOUNTED", 13)
    st, detail = B.lossless_for(rep)
    assert st == "PASS", detail
    assert "neither compared nor changed" not in detail
    _nm_report(tmp_path, "NM", rep)
    B.run([str(tmp_path)], ledger_path=TOOLS.parent / "schemas" / "generated" / "did_v2_coverage_ledger.json")
    out = capsys.readouterr().out
    line = [ln for ln in out.splitlines() if "NOT MIGRATED BY A DECISION" in ln]
    assert len(line) == 1 and "13 not migrated by decision (accounted)" in line[0]
    assert "GENERIC MIGRATION (integrity + lossless + flat layout + settled homes): DONE" in out


def test_not_migrated_one_without_decision_is_not_measured(tmp_path, capsys):
    rep = _nm_rt(["sg0", "sg1", "sg2"])
    rep["whole_batch_round_trip"]["accepted_losses"][1]["decision"] = ""
    st, n, detail = B.not_migrated_for(rep)
    assert (st, n) == ("NOT ACCOUNTED", 3) and "sg1" in detail
    assert B.lossless_for(rep)[0] == "NOT MEASURED"
    _nm_report(tmp_path, "NM", rep)
    B.run([str(tmp_path)], ledger_path=TOOLS.parent / "schemas" / "generated" / "did_v2_coverage_ledger.json")
    out = capsys.readouterr().out
    assert "3 not migrated by decision (NOT accounted" in out
    assert "GENERIC MIGRATION (integrity + lossless + flat layout + settled homes): NOT MEASURED" in out


def test_not_migrated_listing_short_of_the_count_is_not_measured():
    # counted but not every one listed by id: not accounted
    rep = _nm_rt(["sg0", "sg1"])
    rep["whole_batch_round_trip"]["accepted_losses"].pop()
    assert B.not_migrated_for(rep)[0] == "NOT ACCOUNTED"
    assert B.lossless_for(rep)[0] == "NOT MEASURED"
    # a non-id accepted loss of the class does not list a source
    rep = _nm_rt(["sg0"])
    rep["whole_batch_round_trip"]["accepted_losses"][0]["path"] = "base.name"
    assert B.not_migrated_for(rep)[0] == "NOT ACCOUNTED"


def test_not_migrated_field_absent_is_not_measured_not_zero(tmp_path, capsys):
    rep = _rt(sources_inspected=12)   # 2 neither compared nor changed, no count
    assert B.not_migrated_for(rep)[0] == "NOT MEASURED"
    assert B.not_migrated_for(rep)[1] is None
    st, detail = B.lossless_for(rep)
    assert st == "NOT MEASURED"
    assert "not migrated by a decision: not measured" in detail
    _nm_report(tmp_path, "NM", rep)
    B.run([str(tmp_path)], ledger_path=TOOLS.parent / "schemas" / "generated" / "did_v2_coverage_ledger.json")
    out = capsys.readouterr().out
    line = [ln for ln in out.splitlines() if "NOT MIGRATED BY A DECISION" in ln]
    assert len(line) == 1 and "not measured" in line[0]
    assert "0 not migrated" not in line[0]


def test_not_migrated_zero_is_printed():
    rep = _nm_rt([])
    assert B.not_migrated_for(rep)[:2] == ("ACCOUNTED", 0)
    assert B.not_migrated_line(rep).startswith("0 not migrated by decision (accounted)")
    assert B.lossless_for(rep)[0] == "PASS"


def test_not_migrated_single_entry_written_as_an_object():
    # MATLAB jsonencode writes a one-element struct array as an object
    rep = _nm_rt(["sg0"])
    rt = rep["whole_batch_round_trip"]
    rt["accepted_losses"] = rt["accepted_losses"][0]
    assert B.not_migrated_for(rep)[:2] == ("ACCOUNTED", 1)


def test_not_migrated_merges_across_shards_and_a_shard_without_it_is_not_measured(tmp_path):
    rts = [_nm_rt(["a0"])["whole_batch_round_trip"],
           _nm_rt(["b0", "b1"])["whole_batch_round_trip"]]
    rts[0]["accepted_losses"] = rts[0]["accepted_losses"][0]   # one, as an object
    for i, rt in enumerate(rts):
        _write_shard(tmp_path, i, 2, {"subject": 1}, rt=rt)
    corpora, _ = B.group_reports(B.find_reports([str(tmp_path)]))
    assert B.not_migrated_for(corpora[0]["rep"])[:2] == ("ACCOUNTED", 3)
    del rts[1]["sources_not_migrated_by_decision"]
    _write_shard(tmp_path, 1, 2, {"subject": 1}, rt=rts[1])
    corpora, _ = B.group_reports(B.find_reports([str(tmp_path)]))
    assert B.not_migrated_for(corpora[0]["rep"])[0] == "NOT MEASURED"


# ---- carries counted by class and row (DID-matlab reportNote .class_rows;
# the 2026-12-16 corpus carries round). A carry-064 note counts under the row
# of the document its edge names, so a class's carries are judged by the
# decision that holds them. -------------------------------------------------

_ROWS_REGISTER = {
    "carry-962": {"id": "carry-962", "v1_class": "element", "kind": "needs_mapping",
                  "decision": {"tag": "unlabelled units need a map"}},
    "carry-970": {"id": "carry-970", "v1_class": "element", "kind": "malformed",
                  "decision": {"tag": "carry-170 is malformed"}},
    "carry-922": {"id": "carry-922", "v1_class": "treatment", "kind": "needs_mapping",
                  "decision": {"tag": "dataset audit batch 1 and 2"},
                  "settled_by_map": [{"map": "the Dab map", "corpora": ["Dab"]},
                                     {"map": "the JH dataset map", "corpora": ["JH"]}]},
    "carry-998": {"id": "carry-998", "v1_class": "pyraview", "kind": "needs_mapping",
                  "decision": {"tag": "pyraview carried until a dataset has its recording"},
                  "waits_for_dataset": {"until": "a dataset holds its recording",
                                        "basis": []}},
}


def _v(cls, docs, carried, rows, corpus="B", row=None, batch=0):
    return B.verdict_for(cls, row, docs=docs, carried=carried, batch=batch,
                         present_rows=list(_ROWS_REGISTER), register=_ROWS_REGISTER,
                         corpus=corpus, class_rows=rows)


def test_a_dependent_is_judged_by_the_row_of_what_it_depends_on():
    # B's element_epochs: carried as dependents of unlabelled units; the
    # report counts them under carry-962, which no done rule accounts for
    v, d = _v("element_epoch", 1239, 1239, {"carry-962": 1239})
    assert v == "CARRIED"
    assert "carry-962 needs_mapping [unlabelled units need a map] x1239" in d
    assert "1239 under no row the done definition accounts for" in d


def test_malformed_only_carries_with_the_rest_at_decided_shape_are_malformed():
    v, d = _v("epochfiles_ingested", 1604, 25, {"carry-970": 25}, corpus="Dab",
              row=_row("yes", decided=["ingestion_manifest"]))
    assert v == "MALFORMED" and "MALFORMED" not in B.FAIL_KINDS
    assert "carry-970 malformed [carry-170 is malformed] x25" in d
    assert "the other 1579: AT_DECIDED" in d


def test_accounted_carries_do_not_hide_a_rest_that_is_not_at_decided_shape():
    v, d = _v("epochfiles_ingested", 10, 2, {"carry-970": 2}, corpus="Dab",
              row=_row("no", targets=["a"], decided=["b"]))
    assert v == "SUPERSEDED" and "carry-970 malformed" in d


def test_a_row_settled_by_one_map_per_corpus():
    v, d = _v("treatment", 49, 49, {"carry-922": 49}, corpus="Dab")
    assert v == B.SETTLED_BY_MAP and "awaiting the Dab map" in d
    v, d = _v("treatment", 56, 56, {"carry-922": 56}, corpus="JH")
    assert v == B.SETTLED_BY_MAP and "awaiting the JH dataset map" in d
    v, _ = _v("treatment", 2, 2, {"carry-922": 2}, corpus="20211116")
    assert v == "CARRIED"


def test_a_row_that_waits_for_a_dataset():
    v, d = _v("pyraview", 1, 1, {"carry-998": 1}, corpus="PRED")
    assert v == B.WAITS_FOR_DATASET and v in B.FAIL_KINDS
    assert "waiting for a dataset: a dataset holds its recording" in d


def test_settled_and_malformed_together_settle_by_the_map():
    v, d = _v("treatment", 5, 5, {"carry-922": 4, "carry-970": 1}, corpus="Dab")
    assert v == B.SETTLED_BY_MAP and "carry-970 malformed" in d


def test_a_carry_with_no_note_is_not_accounted():
    v, d = _v("treatment", 5, 5, {"carry-922": 4}, corpus="Dab")
    assert v == "CARRIED" and "1 stored as v1 with no carry note" in d


def test_a_note_citing_no_row_is_not_accounted():
    v, d = _v("treatment", 5, 5, {"carry-922": 4, "": 1}, corpus="Dab")
    assert v == "CARRIED" and "(no row) (not in the register) x1" in d


def test_class_rows_are_read_and_merged_across_shards():
    cav = {"class_rows": [{"class": "element_epoch", "row": "carry-962", "count": 3},
                          {"class": "element_epoch", "row": "carry-962", "count": 2}]}
    assert B.class_rows_of(cav) == {"elementepoch": {"carry-962": 5}}
    # one entry is written as an object
    assert B.class_rows_of({"class_rows": {"class": "a", "row": "r", "count": 1}}) == {"a": {"r": 1}}
    assert B.class_rows_of({}) is None
    def rep(cr):
        d = {"corpus": "X", "source_census": {"by_class": {}}, "carried_as_v1": {"by_class": {}}}
        if cr is not None:
            d["carried_as_v1"]["class_rows"] = cr
        return d
    m = B.merge_reports([rep([{"class": "a", "row": "r", "count": 1}]),
                         rep({"class": "a", "row": "r", "count": 2})])
    assert m["carried_as_v1"]["class_rows"] == [{"class": "a", "row": "r", "count": 3}]
    # a shard that does not report its rows: the corpus's rows are not known
    m = B.merge_reports([rep([{"class": "a", "row": "r", "count": 1}]), rep(None)])
    assert "class_rows" not in m["carried_as_v1"]


def test_the_committed_register_accounts_for_the_corpus_carries():
    reg = B.load_carry_register()
    assert len(reg) > 0   # denominator
    for rid, corpus, bucket in (("carry-022", "Dab", B.SETTLED_BY_MAP),
                                ("carry-022", "JH", B.SETTLED_BY_MAP),
                                ("carry-022", "Soph", None),
                                ("carry-022", "20211116", None),
                                ("carry-063", "JH", B.SETTLED_BY_MAP),
                                ("carry-053", "JH", B.SETTLED_BY_MAP),
                                ("carry-052", "JH", B.SETTLED_BY_MAP),
                                ("carry-034", "JH", B.SETTLED_BY_MAP),
                                ("carry-026", "JH", B.SETTLED_BY_MAP),
                                ("carry-026", "Dab", B.SETTLED_BY_MAP),
                                ("carry-182", "Dab", B.SETTLED_BY_MAP),
                                ("carry-191", "Dab", B.SETTLED_BY_MAP),
                                ("carry-198", "PRED", B.WAITS_FOR_DATASET),
                                ("carry-170", "Dab", "MALFORMED"),
                                ("carry-062", "B", None),
                                ("carry-062", "Soph", None),
                                ("carry-069", "Soph", None)):
        assert B.row_accounting(rid, reg, corpus)[0] == bucket, (rid, corpus)


def test_jh_openminds_is_assembled_by_the_second_pass():
    # JH's 8 openminds are handed on as v1 by DID's pass 1 for NDI's
    # strainAssembly (NDI-matlab run 49746852535: fragments_retained 0)
    v, d = B.verdict_for("openminds", None, docs=8, carried=8,
                         present_rows=[], register=B.load_carry_register(), corpus="JH")
    assert v == "SECOND_PASS" and "strainAssembly" in d


def test_the_awaited_map_is_read_without_the_row_count():
    assert B._awaited("1 of 9 carried as v1, each under a row the done definition "
                      "accounts for (carry-191 needs_mapping [t], awaiting the Dab map x1); "
                      "the other 8: AT_DECIDED") == "the Dab map"
    assert B._awaited("635 of 635 carried as v1, awaiting the Dab map: settled by the "
                      "map") == "the Dab map"


# ---- every final v1-stamped document, by class and carry row (2026-12-21) ----
# Corpus round 2026-12-21 (DID-matlab run 50704017720): the carried count was
# pass 1's `stored_as_v1_by_class` alone, so Dab's 1605 stimulus_baths (carried
# by the bath pass and the bath fold) and the carry-206 unnamed entities (1 in
# 20211116, 2 in PRED) were not seen.

def _carry_report(name="Q", census=None, stored=None, notes=None, class_rows=None,
                  final=None, unnamed=None, not_migrated=None, final_v1=None):
    census = census or {"stimulus_bath": 4, "subject": 2}
    rep = {
        "corpus": name, "quarantine_count": 0, "fragment_count": 0,
        "reference_integrity": {"orphan_count": 0}, "layout": "flat",
        "source_census": {"total": sum(census.values()),
                          "by_class": {k: {"total_docs": v} for k, v in census.items()}},
        "whole_batch_round_trip": {"stored_as_v1_by_class": stored or {},
                                   "not_migrated_by_decision_by_class": not_migrated or {}},
        "carried_as_v1": {"by_class": notes or {},
                          "register_rows": sorted({e["row"] for e in class_rows or []}),
                          "class_rows": class_rows or []},
    }
    if final is not None:
        rep["session_orphans"] = {"v1_not_checked": final}
    if unnamed is not None:
        rep["unnamed_entity_carry"] = {"v1_sources_carried": unnamed, "carry_row": "carry-206"}
    if final_v1 is not None:
        rep["final_v1"] = final_v1
    return rep


def test_a_class_carried_after_pass_1_is_counted():
    # Dab: 0 baths stored in pass 1, 4 carried later, each with a note
    rep = _carry_report(stored={}, notes={"stimulus_bath": 4},
                        class_rows=[{"class": "stimulus_bath", "row": "carry-157", "count": 4}],
                        final=4)
    fin = B.final_v1_of(rep)
    assert fin["carried"] == {"stimulusbath": 4}
    assert fin["problems"] == []
    carried, _, rows, crows = B.corpus_counts(rep)
    assert carried["stimulusbath"] == 4 and "carry-157" in rows
    assert crows["stimulusbath"] == {"carry-157": 4}


def test_notes_on_documents_a_decision_did_not_migrate_are_not_carries():
    # B: 2484 carry-036 notes stay on syncrule_mappings the clock pass drops
    rep = _carry_report(census={"syncrule_mapping": 5}, stored={},
                        notes={"syncrule_mapping": 5},
                        class_rows=[{"class": "syncrule_mapping", "row": "carry-036", "count": 5}],
                        not_migrated={"syncrule_mapping": 5}, final=0)
    fin = B.final_v1_of(rep)
    assert fin["carried"].get("syncrulemapping", 0) == 0 and fin["problems"] == []


def test_unnamed_entity_carries_are_counted_and_keep_a_corpus_not_done(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["entity"]) | {"v1_class": "subject"}])
    rep = _carry_report(census={"subject": 2}, final=1, unnamed=1)
    (tmp_path / "Q-summary.json").write_text(json.dumps(rep))
    rc = B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert rc == 1
    assert "1 final v1-stamped document(s); 1 attributed (1 under carry-206" in out
    assert "CARRIED     (class not in the report)" in out
    assert "(integrity + every class at decided shape): NOT DONE" in out


def test_a_final_v1_count_the_census_does_not_reach_is_not_done(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["entity"]) | {"v1_class": "subject"}])
    rep = _carry_report(census={"subject": 2}, final=3)
    (tmp_path / "Q-summary.json").write_text(json.dumps(rep))
    rc = B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert rc == 1
    assert "3 final document(s) stamped v1, 0 attributed to a class or a carry row" in out
    assert "V1_UNACCOUNTED" in out


def test_no_final_v1_count_is_not_measured_and_not_done():
    rep = _carry_report(census={"subject": 2})
    fin = B.final_v1_of(rep)
    assert fin["final_total"] is None
    assert any("NOT MEASURED" in p for p in fin["problems"])


def test_the_final_v1_census_is_read_first():
    fv = {"measured": True, "v1_stamped": 5,
          "class_rows": [{"class": "stimulus_bath", "row": "carry-155", "count": 3},
                         {"class": "probe", "row": "carry-206", "count": 2}]}
    # pass 1's stored count is not read when the final census is there
    rep = _carry_report(stored={"stimulus_bath": 9}, final=5, unnamed=2, final_v1=fv)
    fin = B.final_v1_of(rep)
    assert fin["carried"] == {"stimulusbath": 3, "probe": 2}
    assert fin["unclassed"] == {} and fin["problems"] == []
    rep["session_orphans"]["v1_not_checked"] = 6
    assert any("final_v1 counts 5" in p for p in B.final_v1_of(rep)["problems"])
    # a census that was not measured is not read
    rep2 = _carry_report(stored={"stimulus_bath": 4}, final=4,
                         final_v1={"measured": False, "v1_stamped": 0, "class_rows": []})
    assert B.final_v1_of(rep2)["carried"] == {"stimulusbath": 4}


def test_shards_sum_the_final_v1_census():
    def fv(n):
        return {"measured": True, "v1_stamped": n,
                "class_rows": {"class": "stimulus_bath", "row": "carry-155", "count": n}}
    a = _carry_report(final=2, final_v1=fv(2), unnamed=1)
    b = _carry_report(final=3, final_v1=fv(3))
    m = B.merge_reports([a, b])
    assert m["session_orphans"] == {"v1_not_checked": 5}
    assert m["final_v1"]["v1_stamped"] == 5
    assert m["final_v1"]["class_rows"] == [{"class": "stimulus_bath", "row": "carry-155", "count": 5}]
    assert m["unnamed_entity_carry"]["v1_sources_carried"] == 1
    # a shard without the count leaves the corpus's not measured
    del b["session_orphans"]
    del b["final_v1"]
    m2 = B.merge_reports([a, b])
    assert "session_orphans" not in m2 and "final_v1" not in m2


# A document citing two carry rows is listed under each in class_rows; it is
# one document (DID-matlab run 50732876422: JH's 2078 distance_metadata, listed
# under carry-147 and carry-063, read "4156 of 2078 carried" and the corpus
# V1_UNACCOUNTED, 67994 stamped vs 70072 attributed).

def _two_row_census(with_counts):
    fv = {"measured": True, "v1_stamped": 3, "with_a_row": 3, "with_no_row": 0,
          "class_rows": [{"class": "stimulus_bath", "row": "carry-155", "count": 2},
                         {"class": "stimulus_bath", "row": "carry-180", "count": 2},
                         {"class": "subject", "row": "carry-022", "count": 1}]}
    if with_counts:
        fv["class_counts"] = [{"class": "stimulus_bath", "count": 2},
                              {"class": "subject", "count": 1}]
    return fv


def test_a_document_with_two_carry_rows_is_counted_once():
    # two baths, each with a carry-155 and a carry-180 note
    rep = _carry_report(census={"stimulus_bath": 4, "subject": 2}, final=3,
                        final_v1=_two_row_census(True))
    fin = B.final_v1_of(rep)
    assert fin["carried"] == {"stimulusbath": 2, "subject": 1}
    assert fin["attributed"] == 3 and fin["problems"] == []
    # the per-row listing is kept for the verdict's row accounting
    assert fin["class_rows"]["stimulusbath"] == {"carry-155": 2, "carry-180": 2}


def test_a_census_before_class_counts_reconciles_on_documents():
    # no class_counts: the two baths (2 to 4 by their rows) are the documents
    # v1_stamped leaves once the subject's 1 is counted
    rep = _carry_report(census={"stimulus_bath": 4, "subject": 2}, final=3,
                        final_v1=_two_row_census(False))
    fin = B.final_v1_of(rep)
    assert fin["carried"] == {"stimulusbath": 2, "subject": 1}
    assert fin["problems"] == []
    # bounded by the class's sources: 2 distance_metadata under two rows of 2
    fv = {"measured": True, "v1_stamped": 2,
          "class_rows": [{"class": "distance_metadata", "row": "carry-063", "count": 2},
                         {"class": "distance_metadata", "row": "carry-147", "count": 2}]}
    rep2 = _carry_report(census={"distance_metadata": 2}, final=2, final_v1=fv)
    assert B.final_v1_of(rep2)["carried"] == {"distancemetadata": 2}
    assert B.final_v1_of(rep2)["problems"] == []


def test_a_census_before_class_counts_that_cannot_be_split_is_not_measured():
    # two classes each under two rows, and v1_stamped meets neither end
    fv = {"measured": True, "v1_stamped": 5,
          "class_rows": [{"class": "a_class", "row": "carry-001", "count": 2},
                         {"class": "a_class", "row": "carry-002", "count": 2},
                         {"class": "b_class", "row": "carry-001", "count": 2},
                         {"class": "b_class", "row": "carry-002", "count": 2}]}
    rep = _carry_report(census={"a_class": 4, "b_class": 4}, final=5, final_v1=fv)
    fin = B.final_v1_of(rep)
    assert any("between 2 and 4 distinct document(s), NOT MEASURED" in p
               for p in fin["problems"])


def test_the_done_report_counts_a_two_row_document_once(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["entity"]) | {"v1_class": "subject"},
                             _row("yes", decided=["entity"]) | {"v1_class": "stimulus_bath"}])
    rep = _carry_report(census={"stimulus_bath": 2, "subject": 2}, final=3,
                        final_v1=_two_row_census(True))
    (tmp_path / "Q-summary.json").write_text(json.dumps(rep))
    B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert "3 final v1-stamped document(s); 3 attributed" in out
    assert "V1_UNACCOUNTED" not in out
    assert "2 of 2 carried unchanged as v1" in out and "4 of 2" not in out


def test_shards_sum_the_final_v1_class_counts():
    def fv(n):
        return {"measured": True, "v1_stamped": n,
                "class_rows": [{"class": "stimulus_bath", "row": "carry-155", "count": n},
                               {"class": "stimulus_bath", "row": "carry-180", "count": n}],
                "class_counts": {"class": "stimulus_bath", "count": n}}
    a = _carry_report(final=2, final_v1=fv(2))
    b = _carry_report(final=3, final_v1=fv(3))
    m = B.merge_reports([a, b])
    assert m["final_v1"]["class_counts"] == [{"class": "stimulus_bath", "count": 5}]
    assert B.final_v1_of(m)["carried"] == {"stimulusbath": 5}
    # a shard without class_counts leaves them out of the merge
    del b["final_v1"]["class_counts"]
    assert "class_counts" not in B.merge_reports([a, b])["final_v1"]


def test_a_dissolved_class_is_at_its_decided_shape():
    # [rig v1 ids by own file; syncgraph rebuilt] (2): no target, by decision,
    # recorded on the ledger row (tools/coverage.py NO_TARGET_BY_DECISION)
    row = _row("n/a", target_source="decided") | {
        "v1_class": "syncgraph", "no_target_reason": "dissolved",
        "no_target_reason_label": "DISSOLVES -- no target class, and that is the signed answer",
        "no_target_signoff": {"document": "did_v2_go_forward_class_audit.md",
                              "signoff_fragment": "a v1 `syncgraph` keeps no id"}}
    v, d = B.verdict_for("syncgraph", row)
    assert v == "AT_DECIDED" and "keeps no id" in d
    # with no sign-off the reason alone decides nothing
    v, _ = B.verdict_for("syncgraph", row | {"no_target_signoff": None})
    assert v == "UNDECIDED"
    # an unrecorded no-target is still a gap
    v, _ = B.verdict_for("x", row | {"no_target_reason": "unrecorded"})
    assert v == "UNDECIDED"


def test_the_committed_ledger_reads_syncgraph_as_decided():
    ledger = B.load_ledger()
    v, d = B.verdict_for("syncgraph", ledger["syncgraph"])
    assert v == "AT_DECIDED", d


def test_a_corpus_whose_generic_migration_is_not_done_is_not_done(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["subject"]) | {"v1_class": "subject"}])
    p = _write(tmp_path, "G", {"subject": 3})
    rep = json.loads(p.read_text())
    rep.update(_rt(sources_ok=1))   # one source does not rebuild clean
    p.write_text(json.dumps(rep))
    rc = B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert "GENERIC MIGRATION (integrity + lossless + flat layout + settled homes): NOT DONE" in out
    assert "but GENERIC MIGRATION is NOT DONE" in out
    assert rc == 1


# ---- a carry kept for missing placement is reported (2026-12-22) ----
# Jess Haley, 2026-12-22, did_v2_go_forward_class_audit.md [a carry kept for
# missing placement is reported]: carry-206 documents (an entity no interaction
# in its session names) count under part 3 of [generic migration means every
# class is settled], reported by id with the reason, not as missing. DID-matlab
# run 50732876422 read 20211116 (1) and PRED (2) NOT DONE for these alone.

_REG_206 = {
    "carry-206": {"id": "carry-206", "v1_class": "*", "kind": "needs_mapping",
                  "decision": {"tag": "an entity no interaction names is carried for mapping"}},
    "carry-961": {"id": "carry-961", "v1_class": "element", "kind": "needs_mapping",
                  "decision": {"tag": "some other carry"}},
}


def _unplaced_report(tmp_path, ids, row="carry-206", n=2):
    led = _ledger(tmp_path, [_row("yes", decided=["entity"]) | {"v1_class": "element"}])
    fv = {"measured": True, "v1_stamped": n,
          "class_rows": [{"class": "element", "row": row, "count": n}]}
    rep = _carry_report(census={"element": n}, final=n, final_v1=fv)
    rep["unnamed_entity_carry"] = {"v1_sources_carried": n, "carry_row": "carry-206"}
    if ids is not None:
        rep["unnamed_entity_carry"]["carried_entity_ids"] = ids
    (tmp_path / "Q-summary.json").write_text(json.dumps(rep))
    reg = Path(tmp_path) / "register.json"
    reg.write_text(json.dumps({"rows": list(_REG_206.values())}))
    return led, reg


def test_carry_206_is_reported_by_id_and_does_not_block_done(tmp_path, capsys):
    led, reg = _unplaced_report(tmp_path, ["id_a", "id_b"])
    rc = B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert rc == 0
    assert B.UNPLACED not in B.FAIL_KINDS
    assert "(integrity + every class at decided shape): DONE on the DID side" in out
    assert "1 carried only as missing the information that places them" in out
    assert "2 carried entity id(s): id_a, id_b" in out
    assert "UNPLACED    element" in out
    assert "[a carry kept for missing placement is reported]" in out
    assert "CARRIED     element" not in out


def test_carry_206_with_no_ids_in_the_report_still_blocks(tmp_path, capsys):
    led, reg = _unplaced_report(tmp_path, None)
    rc = B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert rc == 1
    assert "CARRIED     element" in out and "lists no carried ids" in out
    assert "(integrity + every class at decided shape): NOT DONE" in out


def test_any_other_unaccounted_carry_row_still_blocks(tmp_path, capsys):
    led, reg = _unplaced_report(tmp_path, ["id_a"], row="carry-961")
    rc = B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert rc == 1
    assert "under no row the done definition accounts for" in out
    assert "(integrity + every class at decided shape): NOT DONE" in out


def test_row_accounting_takes_carry_206_as_unplaced_only():
    b, text = B.row_accounting("carry-206", _REG_206, "PRED")
    assert b == B.UNPLACED and "reported by id" in text
    assert B.row_accounting("carry-961", _REG_206, "PRED")[0] is None


def test_shards_union_the_carried_entity_ids():
    a = _carry_report(unnamed=1)
    a["unnamed_entity_carry"]["carried_entity_ids"] = "id_a"   # one-element cell
    b = _carry_report(unnamed=1)
    b["unnamed_entity_carry"]["carried_entity_ids"] = ["id_b"]
    m = B.merge_reports([a, b])
    assert m["unnamed_entity_carry"]["carried_entity_ids"] == ["id_a", "id_b"]
    assert B.unplaced_ids(m) == ["id_a", "id_b"]


# ---- settled homes are counted in the GENERIC MIGRATION verdict ----
# Jess Haley, 2026-12-22, did_v2_go_forward_class_audit.md [generic migration
# done is the census verdict, settled homes included] (did-schema#535): point
# (2) of generic migration's done is counted in the verdict, not printed beside
# it. Settled by a dataset map, waiting for a dataset ([corpora first]), and
# carried only as malformed or only as missing the information that places
# them (reported by id) count as settled; any other carried class makes the
# verdict NOT DONE and is named. DID-matlab run 50941397965 read every corpus
# "GENERIC MIGRATION (integrity + lossless + flat layout): DONE" with Dab's
# 1252 stimulus_bath carries (carry-155/157/180) printed beside it.

_SETTLED_REG = {
    "carry-971": {"id": "carry-971", "v1_class": "approach_label", "kind": "needs_mapping",
                  "decision": {"tag": "settled by the map"},
                  "settled_by_map": {"map": "the S map", "corpora": ["S"]}},
    "carry-972": {"id": "carry-972", "v1_class": "pyraview", "kind": "needs_mapping",
                  "decision": {"tag": "waits"},
                  "waits_for_dataset": {"until": "a dataset holds its recording"}},
    "carry-973": {"id": "carry-973", "v1_class": "*", "kind": "malformed",
                  "decision": {"tag": "malformed"}},
    "carry-974": {"id": "carry-974", "v1_class": "stimulus_bath", "kind": "needs_mapping",
                  "decision": {"tag": "needs a reading"}},
    "carry-975": {"id": "carry-975", "v1_class": "thing", "kind": "awaiting_home",
                  "decision": {"tag": "awaiting a home"}},
    "carry-976": {"id": "carry-976", "v1_class": "thing", "kind": "not_modelled",
                  "decision": {"tag": "not modelled"}},
}


def _settled_report(tmp_path, census, class_rows, final=None):
    """A clean, lossless, flat corpus report whose final v1 carries are
    `class_rows` [(class, row, n)], with the committed-shape final_v1 census."""
    names = sorted({c for c, _, _ in class_rows} | set(census))
    led = _ledger(tmp_path, [_row("yes", decided=["entity"]) | {"v1_class": c}
                             for c in names])
    n = sum(k for _, _, k in class_rows)
    rep = _carry_report(name="S", census=census, final=n if final is None else final,
                        final_v1={"measured": True, "v1_stamped": n,
                                  "class_rows": [{"class": c, "row": r, "count": k}
                                                 for c, r, k in class_rows]})
    rep["whole_batch_round_trip"].update(_rt()["whole_batch_round_trip"])
    (tmp_path / "S-summary.json").write_text(json.dumps(rep))
    reg = Path(tmp_path) / "register.json"
    reg.write_text(json.dumps({"rows": list(_SETTLED_REG.values())}))
    return led, reg


_GM = "GENERIC MIGRATION (integrity + lossless + flat layout + settled homes): "


def test_settled_kinds_only_make_generic_migration_done(tmp_path, capsys):
    led, reg = _settled_report(
        tmp_path, {"approach_label": 2, "pyraview": 1, "element": 5, "subject": 3},
        [("approach_label", "carry-971", 2), ("pyraview", "carry-972", 1),
         ("element", "carry-973", 1)])
    rc = B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    # the verdict states its denominator, and settled carries do not block it
    assert (_GM + "DONE (4 v1 class(es) in this corpus, 3 carried as v1, 0 of "
            "them with no settled home)") in out
    assert "-> PASS" in out.split("SETTLED v2 HOMES")[1].splitlines()[0]
    # decided shape is the stricter test: a map that has not run, or a dataset
    # that does not exist yet, is not at decided shape
    assert "(integrity + every class at decided shape): NOT DONE" in out
    assert rc == 1


def test_a_carry_with_no_settled_home_makes_generic_migration_not_done(tmp_path, capsys):
    led, reg = _settled_report(
        tmp_path, {"approach_label": 2, "stimulus_bath": 4, "subject": 3},
        [("approach_label", "carry-971", 2), ("stimulus_bath", "carry-974", 3)])
    B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    # named, with its count, in the verdict line itself
    assert (_GM + "NOT DONE (3 v1 class(es) in this corpus, 2 carried as v1, 1 of "
            "them with no settled home: stimulus_bath 3 of 4 doc(s) carried)") in out
    homes = [ln for ln in out.splitlines() if "SETTLED v2 HOMES" in ln]
    assert len(homes) == 1 and homes[0].endswith("-> FAIL")
    assert "1 carried with no settled home" in homes[0]
    assert "not folded" not in out   # the old "reported beside" wording is gone
    # how each register row was classed
    rows = [ln for ln in out.splitlines() if "CARRY ROWS" in ln]
    assert len(rows) == 1 and "2 row(s)" in rows[0]
    assert ("carry-971 x2 (approach_label SETTLED_BY_MAP) -> needs_mapping: "
            "settled by a dataset map (the S map)") in rows[0]
    assert ("carry-974 x3 (stimulus_bath CARRIED) -> needs_mapping: NOT settled "
            "(needs_mapping with no settled_by_map or waits_for_dataset)") in rows[0]


def test_awaiting_home_and_not_modelled_kinds_are_not_settled(tmp_path, capsys):
    led, reg = _settled_report(tmp_path, {"thing": 2},
                               [("thing", "carry-975", 1), ("thing", "carry-976", 1)])
    B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert _GM + "NOT DONE" in out and "thing 2 of 2 doc(s) carried" in out
    assert "awaiting_home: NOT settled (kind awaiting_home is none of the settled kinds)" in out
    assert "not_modelled: NOT settled (kind not_modelled is none of the settled kinds)" in out


def test_a_final_v1_count_that_does_not_add_up_leaves_settled_homes_not_measured(tmp_path, capsys):
    led, reg = _settled_report(tmp_path, {"approach_label": 2},
                               [("approach_label", "carry-971", 2)], final=5)
    B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert _GM + "NOT MEASURED" in out
    assert "SETTLED v2 HOMES" in out and "-> NOT MEASURED" in out


def test_settled_label_reads_the_register_kind():
    reg = _SETTLED_REG
    assert B.settled_label("carry-971", reg, "S").startswith("needs_mapping: settled by a dataset map")
    assert "NOT settled (its settled_by_map names no map for T)" in B.settled_label("carry-971", reg, "T")
    assert "waiting for a dataset" in B.settled_label("carry-972", reg, "S")
    assert B.settled_label("carry-973", reg, "S").startswith("malformed: settled")
    assert "NOT settled" in B.settled_label("carry-974", reg, "S")
    assert B.settled_label("carry-999", reg, "S") == "not in the register: not settled"
    assert "point 3" in B.settled_label("carry-206", _REG_206, "S")
    assert "are not settled" in B.settled_label("carry-206", _REG_206, "S",
                                                ids_reported=False)


def test_a_row_held_only_by_second_pass_classes_is_said_so():
    fin = {"class_rows": {"stimuluspresentation": {"carry-045": 11}}}
    text = B.row_classing("carry-045", {"carry-045": 11}, fin,
                          {"stimuluspresentation": ("stimulus_presentation", "SECOND_PASS")},
                          B.load_carry_register(), "B")
    assert text == ("carry-045 x11 (stimulus_presentation SECOND_PASS) -> held only by "
                    "class(es) the NDI second pass builds: not a carry of point 2")


def test_the_committed_register_classes_the_corpus_rows():
    # the rows DID-matlab run 50941397965 carried under, as the committed
    # register classes them for settled homes
    reg = B.load_carry_register()
    assert len(reg) > 0   # denominator
    # Dab's stimulus_bath: carry-180 (an unregistered term) is not settled;
    # carry-155's baths are settled by the Dab map, for stimulus_bath in Dab
    # only (Jess Haley, 2026-11-03 [Dab bath units are Dabrowska's]); carry-157
    # is missing the information that places it (Jess Haley, 2026-12-22 [a
    # bath with no clock record is missing information])
    assert "NOT settled" in B.settled_label("carry-180", reg, "Dab", classes=["stimulus_bath"])
    assert ("settled by a dataset map (the Dab map) for stimulus_bath"
            in B.settled_label("carry-155", reg, "Dab", classes=["stimulus_bath"]))
    assert "NOT settled" in B.settled_label("carry-155", reg, "JH", classes=["stimulus_bath"])
    assert "NOT settled" in B.settled_label("carry-155", reg, "Dab", classes=["treatment"])
    assert "NOT settled" in B.settled_label("carry-155", reg, "Dab")   # class not known
    assert B.row_accounting("carry-157", reg, "Dab")[0] == B.UNPLACED
    assert "carry-157" not in B.UNPLACED_IDS_IN_REPORT
    assert B.settled_label("carry-170", reg, "Dab").startswith("malformed: settled")
    assert "the Dab map" in B.settled_label("carry-165", reg, "Dab")
    assert "the JH dataset map" in B.settled_label("carry-147", reg, "JH")
    assert "waiting for a dataset" in B.settled_label("carry-198", reg, "PRED")


def test_second_pass_carries_are_counted_apart_and_do_not_block(tmp_path, capsys):
    # 20211116 and B on run 50941397965: stimulus_presentation carried in DID's
    # pass 1 (carry-045, kind not_modelled) for NDI's second pass to build
    led, reg = _settled_report(tmp_path, {"stimulus_presentation": 2, "subject": 3},
                               [("stimulus_presentation", "carry-976", 2)])
    B.run([str(tmp_path)], ledger_path=led, register_path=reg)
    out = capsys.readouterr().out
    assert (_GM + "DONE (2 v1 class(es) in this corpus, 0 carried as v1, 0 of them "
            "with no settled home; 1 more carried in DID's pass 1 for the NDI "
            "second pass, which builds their home (stimulus_presentation))") in out
    assert "carry-976 x2 (stimulus_presentation SECOND_PASS) -> held only by" in out


# ---- carry-155 settled for Dab's baths; carry-157 missing information ----
# Jess Haley, 2026-11-03 [Dab bath units are Dabrowska's]: Dab's bath rows in
# "osm" or "saturation" (carry-155) are settled by the Dabrowska dataset map.
# carry-155 is a row for any class (a unit spelling the unit table does not
# read), so its `settled_by_map` entry names `classes`. Jess Haley, 2026-12-22
# [a bath with no clock record is missing information]: carry-157 counts under
# point (3), reported by id. DID-matlab run 50941397965 read Dab's 1252 baths
# carried under carry-155 (1172), carry-157 (1) and carry-180 (79).

def test_a_settled_by_map_entry_with_classes_settles_only_those_classes():
    row = {"id": "carry-9", "v1_class": "*", "kind": "needs_mapping",
           "settled_by_map": [{"map": "the Dab map", "corpora": ["Dab"],
                               "classes": ["stimulus_bath"]}]}
    assert B.map_for(row, "Dab", "stimulus_bath") == "the Dab map"
    assert B.map_for(row, "Dab", "stimulusbath") == "the Dab map"   # normalised
    assert B.map_for(row, "Dab", "treatment") is None
    assert B.map_for(row, "Dab") is None
    assert B.map_for(row, "JH", "stimulus_bath") is None


def test_dab_baths_fail_only_on_the_unregistered_term_row(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["manipulation"]) | {"v1_class": "stimulus_bath"}])
    rows = [("stimulus_bath", "carry-155", 6), ("stimulus_bath", "carry-157", 1),
            ("stimulus_bath", "carry-180", 2)]
    rep = _carry_report(name="Dab", census={"stimulus_bath": 12}, final=9,
                        final_v1={"measured": True, "v1_stamped": 9,
                                  "class_rows": [{"class": c, "row": r, "count": k}
                                                 for c, r, k in rows]})
    rep["whole_batch_round_trip"].update(_rt()["whole_batch_round_trip"])
    (tmp_path / "Dab-summary.json").write_text(json.dumps(rep))
    B.run([str(tmp_path)], ledger_path=led)   # the committed register
    out = capsys.readouterr().out
    assert (_GM + "NOT DONE (1 v1 class(es) in this corpus, 1 carried as v1, 1 of "
            "them with no settled home: stimulus_bath 2 of 12 doc(s) with no "
            "settled home (carry-180 x2; 9 carried in all))") in out
    rows_line = next(ln for ln in out.splitlines() if "CARRY ROWS" in ln)
    assert "carry-155 x6 (stimulus_bath CARRIED) -> needs_mapping: settled by a dataset map (the Dab map) for stimulus_bath" in rows_line
    assert "carry-157 x1 (stimulus_bath CARRIED) -> needs_mapping: settled (missing the information" in rows_line
    assert "carry-180 x2 (stimulus_bath CARRIED) -> needs_mapping: NOT settled" in rows_line


def test_carry_157_alone_is_unplaced_without_a_listed_id(tmp_path, capsys):
    led = _ledger(tmp_path, [_row("yes", decided=["manipulation"]) | {"v1_class": "stimulus_bath"}])
    rep = _carry_report(name="Dab", census={"stimulus_bath": 3}, final=1,
                        final_v1={"measured": True, "v1_stamped": 1,
                                  "class_rows": [{"class": "stimulus_bath",
                                                  "row": "carry-157", "count": 1}]})
    rep["whole_batch_round_trip"].update(_rt()["whole_batch_round_trip"])
    (tmp_path / "Dab-summary.json").write_text(json.dumps(rep))
    B.run([str(tmp_path)], ledger_path=led)
    out = capsys.readouterr().out
    assert _GM + "DONE (1 v1 class(es) in this corpus, 1 carried as v1, 0 of them" in out
    assert "UNPLACED    stimulus_bath" in out
    assert "carry-157: a bath whose epoch has no clock record" in out
    assert "carry-206:" not in out   # only the reason of a row this corpus holds
