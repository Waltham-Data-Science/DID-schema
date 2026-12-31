#!/usr/bin/env python3
"""The description gate: a description holds the current meaning plus one tag.

did_v2_go_forward_class_audit.md, Decided by Jess Haley, 2026-12-27
[descriptions hold the current meaning]: "each field description states the
current meaning plus one decision tag; rename and decision history leaves
descriptions, and stays in the plan documents and git" (did-schema#671: "A
check ... that reports descriptions holding more than one date or tag, with
its denominator").

A description is every `documentation` string in a class file under
schemas/did_v2/ (a field's, an edge's, a file's, at any depth). In each it
counts:

  * dates: every `YYYY-MM-DD`;
  * tags: the distinct `[...]` spans, except array notation: a subscript
    (`index[k]`, the bracket right after a word character), digits and commas
    (`[0,0]`), or bare words separated by commas (`[row, column]`). A
    one-word bracket (`[covariates]`) is a tag.
    Every other bracket is counted, whether or not a decision line holds it,
    so a mistyped tag is counted rather than missed.

What it fails on:

  D1  a description with more than one date, or more than one tag, that is
      not listed in PENDING;
  D2  a PENDING entry whose description is now within the limit, or that
      names no description: remove it. PENDING may only shrink.

It also REPORTS, and does not fail on, how many descriptions still carry a
date at all and how many hold a history phrase ("until <date>", "Renamed
from", "SUPERSEDED", "AMENDED", "WIDENED"): history the decision says leaves
descriptions, which this gate does not yet measure one by one.

Denominators are printed first: class files read, descriptions read.

Usage: python3 tools/check_description_history.py [--list]
       --list prints every description over the limit, with its counts.
"""
from __future__ import annotations

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import schema_paths

DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
# A bracket directly after a word character is a subscript (`index[k]`,
# `dimensions[k]`), not a tag; so is one holding only digits and commas, or a
# comma list of single words (`[row, column]`).
BRACKET = re.compile(r"(?<![\w`])\[([^\[\]]+)\]")
ARRAY_NOTATION = re.compile(r"^[\d,\s]*$|^\w+(?:,\s*\w+)+$")
HISTORY = re.compile(r"until \d{4}-\d{2}-\d{2}|Renamed from|SUPERSEDED|AMENDED|WIDENED")

# Descriptions over the limit today, each with why it is not rewritten yet.
# The list may only shrink (D2). Key: "<class_name>:<path>", the path walking
# `fields` / `depends_on` / `file` by each entry's `name`.
_STATS = ("tests/test_value_statistics.py asserts two tags in it ([a value "
          "carries its statistics] and [a confidence interval is two entries])")
_STATS_CLASSES = (
    "acceleration", "angle", "angular_velocity", "area", "capacitance",
    "charge", "concentration", "conductance", "count", "current", "energy",
    "force", "fraction", "frequency", "gain", "humidity", "intensity",
    "irradiance", "length", "mass", "ph", "power", "pressure", "resistance",
    "score", "substance_amount", "temperature", "time", "velocity", "voltage",
    "volume",)
PENDING = {
    "logical:fields/logical": (
        "holds a 'SUPERSEDED IN PART' section that says every "
        "`valid_interval`-specific sentence below it describes a withdrawn fold "
        "and that whether the reading rules carry over 'is not decided here': "
        "which sentences are current cannot be told from the text and its "
        "decisions"),
    "directed_relation:fields/time_reference": (
        "tests/test_veta_time_reference.py asserts two tags in it ([a relation "
        "carries its own time] and [the epoch of a relation is its time's frame])"),
}
PENDING.update({f"{c}:fields/{c}/fields/statistics": _STATS for c in _STATS_CLASSES})


def tags_in(text):
    """The distinct tags in a description, in order of first appearance."""
    seen = []
    for b in BRACKET.findall(text):
        if not ARRAY_NOTATION.match(b) and b not in seen:
            seen.append(b)
    return seen


def dates_in(text):
    return DATE.findall(text)


def over_limit(text):
    return len(dates_in(text)) > 1 or len(tags_in(text)) > 1


def descriptions(doc, prefix=""):
    """(path, text) for every `documentation` string in one class document."""
    out = []

    def walk(o, path):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "documentation" and isinstance(v, str):
                    out.append(("/".join(path), v))
                elif isinstance(v, list):
                    for x in v:
                        name = x.get("name") if isinstance(x, dict) else None
                        walk(x, path + [k] + ([str(name)] if name is not None else []))
                else:
                    walk(v, path + [k])

    walk(doc, [prefix] if prefix else [])
    return out


def scan(root=None):
    """(files read, [(key, text)]) over every class file."""
    files = schema_paths.class_files(root)
    rows = []
    for p in files:
        with open(p) as fh:
            doc = json.load(fh)
        cn = (doc.get("document_class") or {}).get("class_name") or os.path.basename(p)[:-5]
        for path, text in descriptions(doc):
            rows.append((f"{cn}:{path}", text))
    return len(files), rows


def check(rows, pending=None):
    """The D1 and D2 failures, as strings."""
    pending = PENDING if pending is None else pending
    bad = []
    keys = {}
    for key, text in rows:
        keys.setdefault(key, text)
        if over_limit(text) and key not in pending:
            bad.append(f"D1 {key}: {len(dates_in(text))} date(s), {len(tags_in(text))} "
                       f"tag(s); a description holds the current meaning plus one tag "
                       f"([descriptions hold the current meaning])")
    for key in sorted(pending):
        if key not in keys:
            bad.append(f"D2 PENDING names {key}, which is no description: remove it")
        elif not over_limit(keys[key]):
            bad.append(f"D2 PENDING names {key}, which is within the limit now: remove it")
    return bad


def main(argv):
    n_files, rows = scan()
    print(f"class files read: {n_files}")
    print(f"descriptions read: {len(rows)}")
    if not n_files or not rows:
        print("FAIL: nothing read; the gate measured nothing")
        return 1
    many_dates = [k for k, t in rows if len(dates_in(t)) > 1]
    many_tags = [k for k, t in rows if len(tags_in(t)) > 1]
    over = [(k, t) for k, t in rows if over_limit(t)]
    print(f"descriptions with more than one date: {len(many_dates)} of {len(rows)}")
    print(f"descriptions with more than one tag: {len(many_tags)} of {len(rows)}")
    print(f"descriptions over the limit: {len(over)} of {len(rows)} "
          f"({sum(1 for k, _ in over if k in PENDING)} listed in PENDING, "
          f"{len(PENDING)} PENDING entries)")
    print(f"report only, not gated: descriptions with a date: "
          f"{sum(1 for _, t in rows if dates_in(t))} of {len(rows)}; with a history "
          f"phrase: {sum(1 for _, t in rows if HISTORY.search(t))} of {len(rows)}")
    if "--list" in argv:
        for k, t in over:
            print(f"  {k}: {len(dates_in(t))} date(s), {len(tags_in(t))} tag(s)")
    bad = check(rows)
    for b in bad:
        print(b)
    print(f"failures: {len(bad)}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
