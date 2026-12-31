"""tools/check_description_history.py: the description gate of [descriptions
hold the current meaning] (Jess Haley, 2026-12-27,
did_v2_go_forward_class_audit.md; did-schema#671)."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_description_history as cdh  # noqa: E402


def test_array_notation_is_not_a_tag_and_every_other_bracket_is():
    text = ("x[k], a[0,0], along [row, column], [0], `index[k]` ([a decided tag]; "
            "[a mistyped tag]; [covariates])")
    assert cdh.tags_in(text) == ["a decided tag", "a mistyped tag", "covariates"]


def test_one_date_and_one_tag_is_within_the_limit():
    assert not cdh.over_limit("The value ([one tag], 2026-12-27).")
    assert not cdh.over_limit("The value ([one tag]); again [one tag].")


def test_two_dates_or_two_tags_is_over_the_limit():
    assert cdh.over_limit("Named `a` until 2026-10-01, `b` until 2026-11-01.")
    assert cdh.over_limit("The value ([one tag]), amended by [another tag].")


def test_descriptions_are_found_at_every_depth_by_name():
    doc = {"fields": [{"name": "a", "documentation": "A.",
                       "fields": [{"name": "b", "documentation": "B."}]}],
           "depends_on": [{"name": "c_id", "documentation": "C."}]}
    assert cdh.descriptions(doc) == [("fields/a", "A."), ("fields/a/fields/b", "B."),
                                     ("depends_on/c_id", "C.")]


def test_an_unlisted_description_over_the_limit_fails_d1():
    rows = [("k:fields/x", "X ([t1], [t2])."), ("k:fields/y", "Y ([t1]).")]
    bad = cdh.check(rows, pending={})
    assert len(bad) == 1 and bad[0].startswith("D1 k:fields/x")
    assert cdh.check(rows, pending={"k:fields/x": "why"}) == []


def test_pending_may_only_shrink_d2():
    rows = [("k:fields/y", "Y ([t1]).")]
    bad = cdh.check(rows, pending={"k:fields/y": "why", "k:fields/gone": "why"})
    assert len(bad) == 2
    assert any("k:fields/y, which is within the limit now" in b for b in bad)
    assert any("k:fields/gone, which is no description" in b for b in bad)


def test_every_pending_entry_names_a_description_over_the_limit_today():
    _n, rows = cdh.scan()
    by = dict(rows)
    assert cdh.PENDING
    for key in cdh.PENDING:
        assert key in by and cdh.over_limit(by[key]), key


def test_the_gate_prints_its_denominators_first_and_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_description_history.py")],
                       capture_output=True, text=True, cwd=ROOT, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    first, second = r.stdout.splitlines()[:2]
    assert re.match(r"^class files read: [1-9][0-9]*$", first)
    assert re.match(r"^descriptions read: [1-9][0-9]*$", second)
