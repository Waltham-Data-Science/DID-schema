"""The kind-cell rows of the field-name registry against their decision's table.

Decided by Jess Haley, 2026-12-16 [kind-cell meanings by template]
(did_v2_go_forward_class_audit.md): the 45 kind-cell rows of
`schemas/registry/did_v2_field_names.json` get their meanings from two
templates, written out row by row in the table "Kind-cell meanings by template
(2026-12-16)" right below the line, and each row's `type` is confirmed as it
stands. These tests read the table and the registry independently: every row the
registry says the tag decided holds the table's meaning and type, and every
table row is built that way, except `count`, whose meaning was held
(did-schema#578) and then decided by its own line:

Decided by Jess Haley, 2026-12-16 [count cell meaning]
(did_v2_go_forward_class_audit.md): the `count` kind cell means "The
document's `count` value: a whole number of things, in `count`, with whether it
is approximate and its tolerance."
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
COUNT_TAG = "count cell meaning"
COUNT_MEANING = ("The document's `count` value: a whole number of things, in "
                 "`count`, with whether it is approximate and its tolerance.")
# A slot renamed by a later decision: the table's text stays as decided, and the
# registry row follows the later decision. Decided by Jess Haley, 2026-12-28
# [abbreviations spelled out] (did_v2_go_forward_class_audit.md): `mmhg` becomes
# `millimeters_of_mercury`.
LATER_RENAMES = {"pressure": [("`mmhg`", "`millimeters_of_mercury`")]}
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
            want = r["meaning"]
            for old, new in LATER_RENAMES.get(k, []):
                assert old in want, (k, old)
                want = want.replace(old, new)
            assert row["meaning"] == want, k
            assert (dec.get("type") or {}).get("tag") == TAG, k
            assert any(f"[{TAG}]" in line for line in row["decision"]), k
            built.append(k)
        else:
            assert not row["meaning"].startswith(PLACEHOLDER), k
            held.append(k)
    assert held == ["count"], held
    assert len(built) == 44


def test_count_row_has_its_own_decided_meaning():
    """[count cell meaning] gives the held row its meaning; its type is the
    one [kind-cell meanings by template] confirmed for all 45 rows."""
    with open(AUDIT) as fh:
        audit = fh.read()
    assert f"Decided by Jess Haley, 2026-12-16 [{COUNT_TAG}]" in audit
    assert f'means "{COUNT_MEANING}"' in audit
    row = _registry()["count"]
    assert row["meaning"] == COUNT_MEANING
    assert row["type"] == _table()["count"]["type"] == "count"
    assert row["decided"]["meaning"]["tag"] == COUNT_TAG
    assert row["decided"]["type"]["tag"] == TAG
    assert any(f"[{COUNT_TAG}]" in line for line in row["decision"])
    assert any(f"[{TAG}]" in line for line in row["decision"])


def test_no_other_row_cites_the_tag():
    rows, reg = _table(), _registry()
    for k, row in reg.items():
        if k in rows:
            continue
        for aspect in (row.get("decided") or {}).values():
            assert aspect.get("tag") != TAG, k
