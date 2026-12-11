"""tools/check_file_patterns.py: the rig file pattern gate of [file patterns
are I-Regexp] (Jess Haley, 2026-12-11, did_v2_go_forward_class_audit.md)."""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import check_file_patterns as cfp  # noqa: E402


def test_every_vector_gets_its_verdict():
    v = json.loads((ROOT / "tools" / "file_pattern_vectors.json").read_text())
    assert v["valid"] and v["invalid"]
    for row in v["valid"]:
        assert cfp.check(row["pattern"]) == "", row
    for row in v["invalid"]:
        assert cfp.check(row["pattern"]) != "", row


def test_two_groups_fail_on_the_one_group_rule():
    assert "pairs of parentheses" in cfp.check("(a)(b)")
    assert "pairs of parentheses" in cfp.check("((a))")


def test_the_stem_is_the_group_and_a_pattern_without_one_has_none():
    assert cfp.stem_of("([^/]+)/.*\\.rhd", "t00001/a.rhd") == "t00001"
    assert cfp.stem_of("reference\\.txt", "reference.txt") == ""
    assert cfp.stem_of("([^/]+)/reference\\.txt", ".ndi/reference.txt") == ".ndi"


def test_a_stored_pattern_is_found_and_checked(tmp_path):
    doc = {"variable": {"node": "EMPTY:x", "name": "epoch file format"},
           "term": {"node": "EMPTY:y", "name": "Intan RHD format"},
           "conditions": [{"variable": {"name": "anything"}, "text": "(a)(b)"}]}
    found = []
    cfp.stored_patterns({"example": [doc]}, "f.json", found)
    assert found == [("f.json.example[0] conditions[0]", "(a)(b)")]
    assert cfp.check(found[0][1])


def test_the_gate_prints_its_denominators_first_and_passes():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_file_patterns.py")],
                       capture_output=True, text=True, cwd=ROOT, check=False)
    assert r.returncode == 0, r.stdout + r.stderr
    first = r.stdout.splitlines()[0]
    assert re.match(r"^schema JSON files read: [1-9][0-9]*$", first)


def test_command_line_patterns_are_judged_one_by_one():
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "check_file_patterns.py"),
                        "(.+)\\.nev", "#\\.mat\\>"], capture_output=True, text=True, cwd=ROOT, check=False)
    assert r.returncode == 1
    lines = r.stdout.splitlines()
    assert lines[0].startswith("OK ") and lines[1].startswith("FAIL")
