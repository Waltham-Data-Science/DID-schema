"""coverage.py: a class a decision line settles by naming a dataset map as its
home (Jess Haley, 2026-12-15, did_v2_go_forward_class_audit.md [a class only a
dataset map can settle is settled by the map]) is recorded as settled by that
map, not as a no-target gap."""
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools"))
import coverage  # noqa: E402
import schema_paths  # noqa: E402

TAG = "a class only a dataset map can settle is settled by the map"
DEC = {"document": "did_v2_go_forward_class_audit.md", "tag": TAG}


def _reg(tmp_path, rows):
    p = tmp_path / "register.json"
    p.write_text(json.dumps({"rows": rows}))
    return str(p)


def _row(rid, cls, **kw):
    r = {"id": rid, "v1_class": cls, "kind": "needs_mapping", "decision": dict(DEC)}
    r.update(kw)
    return r


SBM = {"map": "the Dab map", "corpora": ["Dab"]}


def test_a_class_whose_rows_all_name_a_map_is_settled_by_it(tmp_path):
    got = coverage._settled_by_map(_reg(tmp_path, [_row("carry-1", "label", settled_by_map=SBM)]))
    assert got == {"label": ("the Dab map", ["Dab"], DEC["document"], TAG, ["carry-1"])}


def test_a_class_with_any_whole_document_row_without_a_map_is_not(tmp_path):
    rows = [_row("carry-1", "label", settled_by_map=SBM), _row("carry-2", "label")]
    assert coverage._settled_by_map(_reg(tmp_path, rows)) == {}


def test_a_field_row_does_not_count_and_the_any_class_row_never_settles(tmp_path):
    rows = [_row("carry-1", "label", settled_by_map=SBM),
            _row("carry-2", "label", scope="field"),
            _row("carry-3", "*", settled_by_map=SBM)]
    assert set(coverage._settled_by_map(_reg(tmp_path, rows))) == {"label"}


def test_an_unreadable_register_settles_nothing(tmp_path):
    assert coverage._settled_by_map(str(tmp_path / "missing.json")) == {}


def test_openminds_stimulus_is_settled_by_the_dab_map_with_a_checked_citation():
    entry = coverage.NO_TARGET_BY_DECISION["openminds_stimulus"]
    assert entry[0] == coverage.NO_TARGET_SETTLED_BY_MAP
    assert entry[1] == "did_v2_go_forward_class_audit.md" and entry[2] == f"[{TAG}]"
    assert "awaiting the Dab map" in entry[3]
    # the transcription quotes a real decision line (re-checked on every build)
    hits = [n for n, ln in coverage._signoff_lines(entry[1]) if entry[2] in ln]
    assert hits, "no decision line carries the tag"


def test_the_ledger_records_it_and_counts_it_apart_from_the_gaps():
    with open(schema_paths.COVERAGE_LEDGER_JSON) as fh:
        led = json.load(fh)
    rows = {r["v1_class"]: r for r in led["rows"]}
    assert len(rows) > 0   # denominator
    r = rows["openminds_stimulus"]
    assert r["no_target_reason"] == "settled_by_map"
    assert not r["target_gap"]
    nt = led["summary"]["no_target"]
    assert "openminds_stimulus" in nt["settled_by_map"]
    assert "openminds_stimulus" not in nt["target_gaps"]
    assert nt["by_reason"]["settled_by_map"] == len(nt["settled_by_map"])


# ---- [settled-by-map covers distance and labels] (Jess Haley, 2026-12-16,
# did_v2_go_forward_class_audit.md): `distance_metadata` (carry-147) and
# `ontologyLabel` (carry-096) are settled by the JH dataset map. ------------

TAG_JH = "settled-by-map covers distance and labels"
JH = {"map": "the JH dataset map", "corpora": ["JH"]}


def test_a_malformed_row_does_not_stand_in_the_way(tmp_path):
    # a malformed document is reported by id with its reason (point (3) of
    # [generic migration means every class is settled]); it is not a class
    # waiting for a home
    rows = [_row("carry-1", "label", settled_by_map=JH),
            _row("carry-2", "label", kind="malformed")]
    got = coverage._settled_by_map(_reg(tmp_path, rows))
    assert got["label"][0] == "the JH dataset map" and got["label"][4] == ["carry-1"]


def test_a_class_with_only_malformed_rows_is_not_settled(tmp_path):
    rows = [_row("carry-2", "label", kind="malformed")]
    assert coverage._settled_by_map(_reg(tmp_path, rows)) == {}


def test_distance_and_labels_are_settled_by_the_jh_map_in_the_register():
    for cls, rid in (("distance_metadata", "carry-147"), ("ontologyLabel", "carry-096")):
        got = coverage.SETTLED_BY_MAP[cls]
        assert got[0] == "the JH dataset map" and got[1] == ["JH"], cls
        assert got[4] == [rid], cls
        entry = coverage.NO_TARGET_BY_DECISION[cls]
        assert entry[0] == coverage.NO_TARGET_SETTLED_BY_MAP, cls
        assert "awaiting the JH dataset map" in entry[3], cls
        hits = [n for n, ln in coverage._signoff_lines(entry[1]) if entry[2] in ln]
        assert hits, cls
    # the settling line itself is recorded, and each row's resolved_by cites it
    assert [n for n, ln in coverage._signoff_lines("did_v2_go_forward_class_audit.md")
            if f"[{TAG_JH}]" in ln]
    with open(schema_paths.CARRY_REGISTER) as fh:
        rows = {r["id"]: r for r in json.load(fh)["rows"]}
    for rid in ("carry-147", "carry-096"):
        assert f"[{TAG_JH}]" in rows[rid]["resolved_by"], rid


def test_the_ledger_records_distance_and_labels_as_settled_by_map():
    with open(schema_paths.COVERAGE_LEDGER_JSON) as fh:
        led = json.load(fh)
    rows = {r["v1_class"]: r for r in led["rows"]}
    assert len(rows) > 0   # denominator
    nt = led["summary"]["no_target"]
    for cls in ("distance_metadata", "ontologyLabel"):
        assert rows[cls]["no_target_reason"] == "settled_by_map", cls
        assert not rows[cls]["target_gap"], cls
        assert cls in nt["settled_by_map"] and cls not in nt["target_gaps"], cls
