"""The kind-cell rows of the field-name registry against their decision's table.

Decided by Jess Haley, 2026-12-16 [kind-cell meanings by template]
(did_v2_go_forward_class_audit.md): the 45 kind-cell rows of
`schemas/registry/did_v2_field_names.json` get their meanings from two
templates, written out row by row in the table "Kind-cell meanings by template
(2026-12-16)" right below the line, and each row's `type` is confirmed as it
stands. These tests read the table and the registry independently: every row the
registry says the tag decided holds the table's meaning and type, and every
table row is either built that way or still holds the placeholder (the held
`count` row, did-schema#578).
"""
import json
import os
import re

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(REPO, "schemas", "registry", "did_v2_field_names.json")
AUDIT = os.path.join(REPO, "docs", "plans", "did_v2_go_forward_class_audit.md")
VALUE = os.path.join(REPO, "schemas", "did_v2", "value")
CALCULATION = os.path.join(REPO, "schemas", "did_v2", "calculation")
TAG = "kind-cell meanings by template"
TITLE = "Kind-cell meanings by template (2026-12-16)"
PLACEHOLDER = "The value cell of a document whose value kind is"
ROW = re.compile(r"^\| (\d+) \| `([a-z_]+)` \| `([a-z_]+)` \| ([AB]) \| (.+) \|$")


def _table():
    with open(AUDIT) as fh:
        lines = fh.read().splitlines()
    start = [i for i, s in enumerate(lines) if s.startswith(TITLE)]
    assert len(start) == 1, f"the table {TITLE!r} must appear once in the audit"
    rows = {}
    for s in lines[start[0] + 1:]:
        m = ROW.match(s)
        if m:
            rows[m.group(2)] = {"type": m.group(3), "template": m.group(4),
                                "meaning": m.group(5)}
        elif rows and not s.startswith("|"):
            break
    return rows


def _registry():
    with open(REGISTRY) as fh:
        return json.load(fh)["names"]


def test_table_has_the_45_rows_split_31_and_14():
    rows = _table()
    assert len(rows) == 45
    assert sum(r["template"] == "A" for r in rows.values()) == 31
    assert sum(r["template"] == "B" for r in rows.values()) == 14
    for k, r in rows.items():
        # template A: typed as its own kind; template B: typed `structure`
        assert r["type"] == (k if r["template"] == "A" else "structure"), k


def _declared_by_its_calculator(k):
    """True when the cell `k` is declared by the calculator `<k>_calculation`,
    which takes `value` directly: the kind retired into its calculator
    (Decided by Jess Haley, 2026-12-16 [contrast sensitivity is its
    calculator's shape], did_v2_go_forward_class_audit.md; did-schema#591)."""
    p = os.path.join(CALCULATION, f"{k}_calculation.json")
    if not os.path.isfile(p):
        return False
    with open(p) as fh:
        d = json.load(fh)
    supers = [x["class_name"] for x in d["document_class"]["superclasses"]]
    return "value" in supers and any(f["name"] == k for f in d["fields"])


def test_every_table_row_is_a_value_kind_class():
    rows = _table()
    assert len(rows) == 45   # denominator
    moved = []
    for k in rows:
        if os.path.isfile(os.path.join(VALUE, f"{k}.json")):
            continue
        assert _declared_by_its_calculator(k), k
        moved.append(k)
    # the one kind that retired into its calculator, cell name unchanged
    assert moved == ["contrast_sensitivity"], moved


def test_registry_rows_match_the_table():
    rows, reg = _table(), _registry()
    built, held = [], []
    for k, r in rows.items():
        row = reg[k]
        assert row["type"] == r["type"], k
        dec = row.get("decided") or {}
        if (dec.get("meaning") or {}).get("tag") == TAG:
            assert row["meaning"] == r["meaning"], k
            assert (dec.get("type") or {}).get("tag") == TAG, k
            assert any(f"[{TAG}]" in line for line in row["decision"]), k
            built.append(k)
        else:
            assert row["meaning"].startswith(PLACEHOLDER), k
            held.append(k)
    assert held == ["count"], held
    assert len(built) == 44


def test_no_other_row_cites_the_tag():
    rows, reg = _table(), _registry()
    for k, row in reg.items():
        if k in rows:
            continue
        for aspect in (row.get("decided") or {}).values():
            assert aspect.get("tag") != TAG, k
