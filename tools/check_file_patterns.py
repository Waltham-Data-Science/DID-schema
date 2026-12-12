#!/usr/bin/env python3
"""The rig file pattern gate: every stored rig file pattern is an I-Regexp
(RFC 9485) with at most one pair of parentheses.

did_v2_go_forward_class_audit.md, Decided by Jess Haley, 2026-12-11
[file patterns are I-Regexp]: "a rig's file name pattern is an I-Regexp
(RFC 9485), matched against the whole base name of a file (never its folder
path). A pattern has at most one pair of parentheses; the text they match is
the stem ... Build pending: did-schema (the variable's definition and a gate
that validates patterns against the RFC 9485 grammar plus the one-group
rule)". [epochs are equal stems] amends the subject to the file's path
relative to the session folder, '/'-separated; the pattern syntax is
unchanged.

What it checks, and fails on:

  P1  every rig file pattern stored under schemas/ (the `text` of a
      `conditions` entry of a statement whose `variable` is "epoch file
      format", [epoch file format variable]) parses under the RFC 9485
      section 3 grammar and has at most one pair of parentheses;
  P2  the vectors in tools/file_pattern_vectors.json: each `valid` pattern
      passes and each `invalid` one fails (so the checker itself is checked),
      and every valid one compiles in Python `re` and full-matches its
      `matches` examples there with the stem the vector gives.

Two refusals beyond the grammar are Proposed (not decided) and named in the
failure text: an unescaped '^' outside a bracket expression, or any '$'
outside one (ordinary characters in I-Regexp, anchors in MATLAB and Python,
the readers the decision names), and '\\p{..}' / '\\P{..}' (MATLAB's regexp
has no Unicode property classes). DID-matlab's
did2.convert.rigfiles.isPattern applies the same rules.

Denominators are printed first: schema JSON files read, patterns found,
vectors read.

Usage: python3 tools/check_file_patterns.py [PATTERN ...]
       With patterns on the command line, checks only those and prints one
       verdict per pattern.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEMAS = ROOT / "schemas"
VECTORS = Path(__file__).resolve().parent / "file_pattern_vectors.json"
VARIABLE_NAME = "epoch file format"

_SINGLE_ESC = set("()*+-.?[\\]^nrt{|}")
_META = set("()*+.?[\\]{|}")


class _Bad(Exception):
    pass


class _Parser:
    def __init__(self, p: str):
        self.p = p
        self.i = 0
        self.groups = 0

    def peek(self):
        return self.p[self.i] if self.i < len(self.p) else None

    def alt(self):
        self.branch()
        while self.peek() == "|":
            self.i += 1
            self.branch()

    def branch(self):
        while self.peek() is not None and self.peek() not in "|)":
            self.atom()
            self.quantifier()

    def atom(self):
        c = self.peek()
        if c == "(":
            self.groups += 1
            self.i += 1
            self.alt()
            if self.peek() != ")":
                raise _Bad("an unclosed '('")
            self.i += 1
        elif c == ".":
            self.i += 1
        elif c == "\\":
            self.escape()
        elif c == "[":
            self.class_expr()
        elif c in "*+?{}]":
            raise _Bad(f"'{c}' at position {self.i + 1} has nothing to repeat or is unescaped")
        elif c in "^$":
            raise _Bad(f"'{c}' at position {self.i + 1}: an ordinary character in I-Regexp but an "
                       "anchor in MATLAB and Python (write '\\^' or '[$]')")
        else:
            self.i += 1  # NormalChar

    def escape(self):
        if self.i + 1 >= len(self.p):
            raise _Bad("a trailing backslash")
        n = self.p[self.i + 1]
        if n in _SINGLE_ESC:
            self.i += 2
            return n
        if n in "pP":
            raise _Bad(f"'\\{n}{{..}}' at position {self.i + 1}: MATLAB regexp has no Unicode property classes")
        raise _Bad(f"'\\{n}' at position {self.i + 1} is not an I-Regexp escape")

    def quantifier(self):
        c = self.peek()
        if c is not None and c in "*+?":
            self.i += 1
        elif c == "{":
            m = re.match(r"\{([0-9]+)(,([0-9]*))?\}", self.p[self.i:])
            if not m:
                raise _Bad(f"a malformed range quantifier at position {self.i + 1}")
            if m.group(3) and int(m.group(3)) < int(m.group(1)):
                raise _Bad(f"the range quantifier {m.group(0)} has its maximum below its minimum")
            self.i += len(m.group(0))

    def class_expr(self):
        start = self.i
        self.i += 1
        if self.peek() == "^":
            self.i += 1
        first = True
        while True:
            c = self.peek()
            if c is None:
                raise _Bad(f"an unterminated bracket expression at position {start + 1}")
            if c == "]" and not first:
                self.i += 1
                return
            if c == "-":
                if first or (self.i + 1 < len(self.p) and self.p[self.i + 1] == "]"):
                    self.i += 1
                    first = False
                    continue
                raise _Bad(f"an unescaped '-' at position {self.i + 1}")
            lo = self.cc_char()
            if self.peek() == "-" and self.i + 1 < len(self.p) and self.p[self.i + 1] != "]":
                self.i += 1
                hi = self.cc_char()
                if ord(hi) < ord(lo):
                    raise _Bad(f"the range {lo}-{hi} is reversed")
            first = False

    def cc_char(self):
        c = self.peek()
        if c == "\\":
            return self.escape()
        if c in "[]":
            raise _Bad(f"an unescaped '{c}' inside a bracket expression at position {self.i + 1}")
        self.i += 1
        return c


def check(pattern: str) -> str:
    """'' when PATTERN is a valid rig file pattern, else the first reason."""
    ps = _Parser(pattern)
    try:
        ps.alt()
        if ps.i < len(pattern):
            raise _Bad(f"unexpected '{pattern[ps.i]}' at position {ps.i + 1}")
        if ps.groups > 1:
            raise _Bad(f"{ps.groups} pairs of parentheses (at most one, the stem)")
    except _Bad as e:
        return str(e)
    return ""


def stem_of(pattern: str, subject: str):
    """The Python reader of [file patterns are I-Regexp]: re.fullmatch."""
    m = re.fullmatch(pattern, subject)
    if m is None:
        return None
    return m.group(1) if m.re.groups else ""


def _name(term) -> str:
    if isinstance(term, dict):
        return str(term.get("name", ""))
    return ""


def stored_patterns(obj, where, out):
    """Collect (where, text) for every conditions text of an
    'epoch file format' statement found in OBJ."""
    if isinstance(obj, dict):
        if _name(obj.get("variable")) == VARIABLE_NAME and isinstance(obj.get("conditions"), list):
            for k, c in enumerate(obj["conditions"]):
                if isinstance(c, dict) and isinstance(c.get("text"), str):
                    out.append((f"{where} conditions[{k}]", c["text"]))
        for k, v in obj.items():
            stored_patterns(v, f"{where}.{k}", out)
    elif isinstance(obj, list):
        for k, v in enumerate(obj):
            stored_patterns(v, f"{where}[{k}]", out)


def main(argv) -> int:
    if argv:
        bad = 0
        for p in argv:
            why = check(p)
            print(f"{'OK  ' if not why else 'FAIL'} {p}" + (f"  -- {why}" if why else ""))
            bad += bool(why)
        return 1 if bad else 0

    files = sorted(SCHEMAS.rglob("*.json"))
    found = []
    for f in files:
        try:
            data = json.loads(f.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        stored_patterns(data, str(f.relative_to(ROOT)), found)
    vectors = json.loads(VECTORS.read_text())
    print(f"schema JSON files read: {len(files)}")
    print(f"rig file patterns found under schemas/: {len(found)}")
    print(f"vectors read: {len(vectors['valid'])} valid, {len(vectors['invalid'])} invalid")

    failures = []
    for where, p in found:
        why = check(p)
        if why:
            failures.append(f"P1 {where}: {p!r}: {why}")
    for v in vectors["valid"]:
        p = v["pattern"]
        why = check(p)
        if why:
            failures.append(f"P2 vector {p!r} should be valid: {why}")
            continue
        try:
            re.compile(p)
        except re.error as e:
            failures.append(f"P2 vector {p!r} does not compile in Python re: {e}")
            continue
        for subject, stem in v.get("matches", {}).items():
            got = stem_of(p, subject)
            if got != stem:
                failures.append(f"P2 vector {p!r} on {subject!r}: stem {got!r}, expected {stem!r}")
        for subject in v.get("rejects", []):
            if stem_of(p, subject) is not None:
                failures.append(f"P2 vector {p!r} should not match {subject!r}")
    for v in vectors["invalid"]:
        if not check(v["pattern"]):
            failures.append(f"P2 vector {v['pattern']!r} should be invalid ({v.get('why', '')})")

    for f in failures:
        print(f"FAIL {f}")
    print(f"rig file pattern failures: {len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
