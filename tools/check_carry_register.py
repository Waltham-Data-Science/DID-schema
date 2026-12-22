#!/usr/bin/env python3
"""The carry register's gate (Jess Haley, 2026-10-26,
did_v2_go_forward_class_audit.md [carry register] and [one correct reading]).

schemas/registry/did_v2_carry_register.json lists every reason the generic migration
carries a v1 document whole as v1 (or, for a field-scoped row, holds one field
of a converted document in the migration report), so that a carry is never
read as "v2 is missing a field". This checks, and fails on any of:

  C1  the file's shape: `kinds` is exactly the four decided kinds
      (awaiting_home, needs_mapping, not_modelled, malformed); every row has
      a unique `id`, a `v1_class`, a non-empty `fields` list, `when`, a
      `kind` from `kinds`, a `kind_basis` (stated | decided | proposed) and a
      `decision` {document, tag}; and the keys its kind requires:
        awaiting_home  `home`, and exactly one citation of the tracked work:
                       `open_work` (an OPEN_WORK row number; null FAILS, so
                       no home is awaited untracked) or `issue` (a GitHub
                       issue, `owner/repo#n` or
                       `https://github.com/owner/repo/issues/n`; Jess Haley,
                       2026-11-19, did_v2_go_forward_class_audit.md [awaiting
                       carry rows cite an issue], since did_v2_OPEN_WORK.md is
                       frozen). Neither, or both, FAILS.
        needs_mapping  `homes` (a non-empty list), `decides`, `resolved_by`
        not_modelled   `do_not` {line, class, fields}
        malformed      nothing more
      and no other keys, except `scope`. A row with no `scope`, or with
      `scope: "document"`, carries the whole document. A row with
      `scope: "field"` is a field-scoped carry
      (did_v2_standing_wiring_plan.md [one-field carry in the migration
      report], Jess Haley, 2026-11-19): the document converts, and only the
      one field the row names is held in the run's migration report, in its
      carried-fields list {document_id, class, field, value, carry, reason}.
      A field-scoped row is kind `needs_mapping` (as the decision states) and
      its `fields` is exactly one name; any other `scope` value FAILS.
      A row may also carry `settled_by_map` {map, corpora} (Jess Haley,
      2026-12-15, did_v2_go_forward_class_audit.md [a class only a dataset
      map can settle is settled by the map]): its class only a dataset map
      can settle, its decision line names that map as the class's home, so
      generic migration counts the class as settled by the map in the named
      corpora (bar2_gap.py, coverage.py) and the run reports its documents
      by id as awaiting that map. Only on a whole-document `needs_mapping`
      row; `map` is text naming the map ("the Dab map"), `corpora` a
      non-empty list of corpus names. It may be a list of such entries when
      the row's documents are settled by a different map in each corpus
      (carry-022: the Dab map in Dab, the JH dataset map in JH), and an entry
      may name `basis`, the decision lines (document and tag) that name that
      map as the home in those corpora, each of which must resolve (C3).
      On a row for any class (`*`) an entry may also name `classes`, a
      non-empty list of v1 class names: it then settles only those classes'
      documents (carry-155's Dab stimulus_bath rows, [Dab bath units are
      Dabrowska's]).
      A row may instead carry `waits_for_dataset` {until, basis}: its decision
      keeps the class carried until a dataset holds what its home needs
      ([corpora first], Jess Haley, 2026-12-11: "one that waits for a
      dataset gets its v2 home later"); `until` is text, `basis` as above.
      Only on a whole-document `needs_mapping` row. Anything else FAILS.
  C2  a row's `v1_class` that is not a v1 source class of the coverage ledger
      (schemas/generated/did_v2_coverage_ledger.json), nor an NDIcalc-vis-matlab
      template class the ground truth read at the locked commit
      (schemas/generated/did_v2_ndi_ground_truth.json `ndicalc_vis_classes`;
      the ledger has no row for `hartley_reverse_correlation` or
      `reverse_correlation`, which [last rename-pass classes] carries with
      rows of their own); `*` is allowed for a reason that can hit any class
      ([renames carry is temporary])
  C3  a row's decision that does not resolve to an accepted decision line
      (tools/decision_citations.py resolve(): a `Decided by` line by a team
      member, or a TEAM-SIGN-OFF line, carrying the tag)
  C4  a `not_modelled` row whose `do_not` names a class the schema does not
      hold (the rule could not be checked), or a class that DECLARES one of
      the forbidden fields or edges, itself or through a superclass. The
      failure quotes the `do_not` line.
  C5  an `awaiting_home` row whose `open_work` number is not a row of the
      "## OPEN" section of docs/did_v2_OPEN_WORK.md (a completed row fails:
      the home is no longer tracked as awaited).
      (Jess Haley, 2026-10-26: "make the register check fail when missing
      the open work entry".) The row number stays the citation after the
      file was frozen ([open work lives in issues], 2026-11-03);
      `check_open_work_issues.py` checks that every OPEN row points at an
      open GitHub issue, so a home a carry awaits is tracked by one. A row
      that cites an `issue` instead ([awaiting carry rows cite an issue]) has
      no row number to check here; C1 checks the citation's form.

It prints its denominator first. A `proposed` kind is reported, never
failed: it is open, not wrong.

Usage: python3 tools/check_carry_register.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import decision_citations as dc  # noqa: E402

REGISTER = os.path.join(ROOT, "schemas", "registry", "did_v2_carry_register.json")
LEDGER = os.path.join(ROOT, "schemas", "generated", "did_v2_coverage_ledger.json")
GROUND_TRUTH = os.path.join(ROOT, "schemas", "generated", "did_v2_ndi_ground_truth.json")
OPEN_WORK = os.path.join(ROOT, "docs", "did_v2_OPEN_WORK.md")
VETA = os.path.join(ROOT, "schemas", "did_v2")
INDEX = os.path.join(ROOT, "schemas", "generated", "index.json")

KINDS = ["awaiting_home", "needs_mapping", "not_modelled", "malformed"]
BASES = ("stated", "decided", "proposed")
COMMON = {"id", "v1_class", "fields", "when", "kind", "kind_basis", "decision"}
SCOPES = ("document", "field")
OPTIONAL = {"scope", "settled_by_map", "waits_for_dataset"}
BY_KIND = {
    "awaiting_home": {"home"},
    "needs_mapping": {"homes", "decides", "resolved_by"},
    "not_modelled": {"do_not"},
    "malformed": set(),
}
# An awaiting_home row cites its tracked work by exactly one of these
# ([awaiting carry rows cite an issue], Jess Haley, 2026-11-19).
CITATIONS = {"awaiting_home": ("open_work", "issue")}
ISSUE_RE = re.compile(r"(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#[1-9][0-9]*"
                      r"|https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/issues/[1-9][0-9]*)")


def is_issue(v):
    """True when V cites one GitHub issue: `owner/repo#n` or its issue URL."""
    return isinstance(v, str) and ISSUE_RE.fullmatch(v) is not None


def _load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _text(v):
    return isinstance(v, str) and bool(v.strip())


def _check_settled_by_map(r, where, kind, scope):
    """C1 for `settled_by_map` ([a class only a dataset map can settle is
    settled by the map]): a whole-document needs_mapping row, {map, corpora}."""
    out = []
    tag = "([a class only a dataset map can settle is settled by the map])"
    if kind != "needs_mapping" or scope != "document":
        out.append(f"C1 {where}: `settled_by_map` is only for a whole-document "
                   f"needs_mapping row, not kind {kind}, scope {scope} {tag}")
    v = r["settled_by_map"]
    entries = v if isinstance(v, list) and v else [v]
    seen = set()
    for e in entries:
        if not (isinstance(e, dict) and {"map", "corpora"} <= set(e)
                and set(e) <= {"map", "corpora", "basis", "classes"}
                and _text(e["map"]) and isinstance(e["corpora"], list) and e["corpora"]
                and all(_text(c) for c in e["corpora"])
                and ("basis" not in e or _basis_ok(e["basis"]))
                and ("classes" not in e or _classes_ok(e["classes"], r))):
            out.append(f"C1 {where}: `settled_by_map` is not {{map, corpora}} (an optional basis "
                       f"and, on a row for any class, optional classes; "
                       f"or a list of them) with a map name and a non-empty list of "
                       f"corpus names {tag}")
            continue
        twice = seen & set(e["corpora"])
        if twice:
            out.append(f"C1 {where}: `settled_by_map` names corpus {sorted(twice)} "
                       f"twice {tag}")
        seen |= set(e["corpora"])
    return out


def _classes_ok(c, r):
    """A `settled_by_map` entry's `classes`: a non-empty list of v1 class
    names, on a row for any class (`*`) only; a row that names its class
    already settles only that class."""
    return (r.get("v1_class") == "*" and isinstance(c, list) and c
            and all(_text(x) for x in c))


def _basis_ok(b):
    """A `basis`: a non-empty list of {document, tag}."""
    return (isinstance(b, list) and b
            and all(isinstance(x, dict) and set(x) == {"document", "tag"}
                    and _text(x["document"]) and _text(x["tag"]) for x in b))


def _check_waits_for_dataset(r, where, kind, scope):
    """C1 for `waits_for_dataset` {until, basis} ([corpora first])."""
    out = []
    tag = "([corpora first])"
    if kind != "needs_mapping" or scope != "document":
        out.append(f"C1 {where}: `waits_for_dataset` is only for a whole-document "
                   f"needs_mapping row, not kind {kind}, scope {scope} {tag}")
    v = r["waits_for_dataset"]
    if not (isinstance(v, dict) and set(v) == {"until", "basis"}
            and _text(v["until"]) and _basis_ok(v["basis"])):
        out.append(f"C1 {where}: `waits_for_dataset` is not {{until, basis}} {tag}")
    if "settled_by_map" in r:
        out.append(f"C1 {where}: a row is settled by a map or waits for a dataset, "
                   f"not both {tag}")
    return out


def basis_refs(r):
    """Every {document, tag} a row's `settled_by_map` / `waits_for_dataset`
    names as its basis."""
    out = []
    sbm = r.get("settled_by_map")
    for e in (sbm if isinstance(sbm, list) else [sbm]):
        if isinstance(e, dict) and isinstance(e.get("basis"), list):
            out += [x for x in e["basis"] if isinstance(x, dict)]
    w = r.get("waits_for_dataset")
    if isinstance(w, dict) and isinstance(w.get("basis"), list):
        out += [x for x in w["basis"] if isinstance(x, dict)]
    return out


def check_shape(reg):
    """C1. Returns failures."""
    out = []
    if reg.get("kinds") != KINDS:
        out.append(f"C1 `kinds` is {reg.get('kinds')!r}, not {KINDS!r}")
    rows = reg.get("rows")
    if not isinstance(rows, list):
        return out + ["C1 `rows` is not a list"]
    seen = set()
    for i, r in enumerate(rows):
        where = f"row {i + 1} ({r.get('id') if isinstance(r, dict) else r!r})"
        if not isinstance(r, dict):
            out.append(f"C1 {where}: not an object")
            continue
        rid = r.get("id")
        if not _text(rid):
            out.append(f"C1 {where}: no id")
        elif rid in seen:
            out.append(f"C1 {where}: id {rid!r} is used twice")
        seen.add(rid)
        kind = r.get("kind")
        if kind not in BY_KIND:
            out.append(f"C1 {where}: kind {kind!r}, not one of {KINDS}")
            continue
        want = COMMON | BY_KIND[kind]
        cites = CITATIONS.get(kind, ())
        if not (want <= set(r) <= want | OPTIONAL | set(cites)):
            missing = sorted(want - set(r))
            extra = sorted(set(r) - want - OPTIONAL - set(cites))
            out.append(f"C1 {where}: keys for kind {kind}: missing {missing}, unexpected {extra}")
            continue
        if cites and sum(1 for c in cites if c in r) != 1:
            given = [c for c in cites if c in r]
            out.append(f"C1 {where}: an {kind} row cites exactly one of {list(cites)}, "
                       f"not {given} ([awaiting carry rows cite an issue])")
            continue
        for k in ("v1_class", "when"):
            if not _text(r[k]):
                out.append(f"C1 {where}: `{k}` is empty")
        if not (isinstance(r["fields"], list) and r["fields"]
                and all(_text(f) for f in r["fields"])):
            out.append(f"C1 {where}: `fields` is not a non-empty list of names")
        scope = r.get("scope", "document")
        if scope not in SCOPES:
            out.append(f"C1 {where}: scope {scope!r}, not one of {SCOPES}")
        elif scope == "field":
            if kind != "needs_mapping":
                out.append(f"C1 {where}: a field-scoped row is kind needs_mapping, "
                           f"not {kind} ([one-field carry in the migration report])")
            if not (isinstance(r["fields"], list) and len(r["fields"]) == 1):
                out.append(f"C1 {where}: a field-scoped row names exactly one field, "
                           f"not {r['fields']!r}")
        if "settled_by_map" in r:
            out += _check_settled_by_map(r, where, kind, scope)
        if "waits_for_dataset" in r:
            out += _check_waits_for_dataset(r, where, kind, scope)
        if r["kind_basis"] not in BASES:
            out.append(f"C1 {where}: kind_basis {r['kind_basis']!r}, not one of {BASES}")
        d = r["decision"]
        if not (isinstance(d, dict) and set(d) == {"document", "tag"}
                and _text(d["document"]) and _text(d["tag"])):
            out.append(f"C1 {where}: `decision` is not {{document, tag}}")
        if kind == "awaiting_home":
            if "open_work" in r:
                ow = r["open_work"]
                if not (isinstance(ow, int) and not isinstance(ow, bool) and ow > 0):
                    out.append(f"C1 {where}: `open_work` is {ow!r}, not an OPEN_WORK row number")
            elif not is_issue(r["issue"]):
                out.append(f"C1 {where}: `issue` is {r['issue']!r}, not a GitHub issue "
                           f"(owner/repo#n or https://github.com/owner/repo/issues/n)")
            if not _text(r["home"]):
                out.append(f"C1 {where}: `home` is empty")
        elif kind == "needs_mapping":
            if not (isinstance(r["homes"], list) and r["homes"]
                    and all(_text(h) for h in r["homes"])):
                out.append(f"C1 {where}: `homes` is not a non-empty list")
            for k in ("decides", "resolved_by"):
                if not _text(r[k]):
                    out.append(f"C1 {where}: `{k}` is empty")
        elif kind == "not_modelled":
            dn = r["do_not"]
            if not (isinstance(dn, dict) and set(dn) == {"line", "class", "fields"}
                    and _text(dn["line"]) and _text(dn["class"])
                    and isinstance(dn["fields"], list) and dn["fields"]
                    and all(_text(f) for f in dn["fields"])):
                out.append(f"C1 {where}: `do_not` is not {{line, class, fields}}")
    return out


ANY_CLASS = "*"


def check_v1_classes(rows, v1_classes):
    """C2. `*` is a reason that can hit any class ([renames carry is
    temporary], Jess Haley, 2026-10-26)."""
    return [f"C2 {r['id']}: v1_class {r['v1_class']!r} is not a v1 source class "
            f"of the coverage ledger" for r in rows
            if isinstance(r, dict) and r.get("v1_class") != ANY_CLASS
            and r.get("v1_class") not in v1_classes]


def check_decisions(rows, resolve=dc.resolve):
    """C3. Returns (failures, number resolved)."""
    out, ok = [], 0
    for r in rows:
        d = r.get("decision") if isinstance(r, dict) else None
        if not isinstance(d, dict):
            continue
        rec = resolve(d.get("document"), d.get("tag"))
        if rec.get("resolved"):
            ok += 1
        else:
            out.append(f"C3 {r.get('id')}: [{d.get('tag')}] in {d.get('document')} does "
                       f"not resolve: {rec.get('why')}")
        for b in basis_refs(r):
            rec = resolve(b.get("document"), b.get("tag"))
            if not rec.get("resolved"):
                out.append(f"C3 {r.get('id')}: basis [{b.get('tag')}] in "
                           f"{b.get('document')} does not resolve: {rec.get('why')}")
    return out, ok


def class_tree(index_path=INDEX):
    """{class_name: (declared names, [superclass names])} for every class."""
    tree = {}
    for e in _load(index_path)["schemas"]:
        d = _load(os.path.join(ROOT, e["path"]))
        names = {x["name"] for x in d.get("fields", []) + d.get("depends_on", [])}
        supers = [s["class_name"] for s in d.get("document_class", {}).get("superclasses", [])]
        tree[e["class_name"]] = (names, supers)
    return tree


def declares(tree, cls, name):
    """The class in `tree` that declares `name` for `cls`, itself or by inheritance."""
    todo, seen = [cls], set()
    while todo:
        c = todo.pop(0)
        if c in seen or c not in tree:
            continue
        seen.add(c)
        names, supers = tree[c]
        if name in names:
            return c
        todo += supers
    return None


def check_do_not(rows, tree):
    """C4. Returns (failures, number of (class, field) pairs checked)."""
    out, n = [], 0
    for r in rows:
        if not isinstance(r, dict) or r.get("kind") != "not_modelled":
            continue
        dn = r.get("do_not")
        if not isinstance(dn, dict):
            continue
        cls = dn.get("class")
        if cls not in tree:
            out.append(f"C4 {r['id']}: do_not names class {cls!r}, which the schema does "
                       f"not hold, so the rule cannot be checked. do_not: \"{dn.get('line')}\"")
            continue
        for f in dn.get("fields") or []:
            n += 1
            owner = declares(tree, cls, f)
            if owner:
                via = "" if owner == cls else f" (inherited from {owner})"
                out.append(f"C4 {r['id']}: {cls} declares {f!r}{via}, which the register "
                           f"forbids. do_not: \"{dn.get('line')}\"")
    return out, n


def open_rows(text):
    """The row numbers listed in the OPEN_WORK index's "## OPEN" section (its
    own table and the other-repository table), not the COMPLETED rows or the
    verbatim decisions below them."""
    head = text.split("\n## OPEN", 1)[-1].split("\n## ", 1)[0]
    out = set()
    for ln in head.splitlines():
        m = re.match(r"\|\s*(\d+)\s*\|", ln)
        if m:
            out.add(int(m.group(1)))
    return out


def check_open_work(rows, known):
    """C5. Returns (failures, rows checked)."""
    out, n = [], 0
    for r in rows:
        if not (isinstance(r, dict) and r.get("kind") == "awaiting_home"):
            continue
        if "open_work" not in r:
            continue  # cites an issue instead ([awaiting carry rows cite an issue])
        ow = r.get("open_work")
        if not isinstance(ow, int) or isinstance(ow, bool):
            continue  # C1 reports it
        n += 1
        if ow not in known:
            out.append(f"C5 {r['id']}: open_work #{ow} is not an OPEN row of "
                       f"docs/did_v2_OPEN_WORK.md")
    return out, n


def main():
    reg = _load(REGISTER)
    rows = reg.get("rows") if isinstance(reg.get("rows"), list) else []
    print(f"DENOMINATOR: {len(rows)} carry register row(s) read from "
          f"schemas/registry/did_v2_carry_register.json")
    failures = check_shape(reg)
    by_kind = {k: sum(1 for r in rows if isinstance(r, dict) and r.get("kind") == k)
               for k in KINDS}
    print("  by kind: " + ", ".join(f"{k} {n}" for k, n in by_kind.items()))
    n_field = sum(1 for r in rows if isinstance(r, dict) and r.get("scope") == "field")
    print(f"  by scope: whole document {len(rows) - n_field}, one field {n_field}")
    ledger = _load(LEDGER)
    v1 = {r.get("v1_class") for r in ledger.get("rows", [])}
    n_ledger = len(v1)
    calc = _load(GROUND_TRUTH).get("ndicalc_vis_classes") or {}
    calc_only = set(calc) - v1
    v1 |= calc_only
    print(f"C2: {len(rows)} v1_class value(s) compared with {n_ledger} ledger v1 class(es) "
          f"and {len(calc)} NDIcalc-vis template class(es) from the ground truth "
          f"({len(calc_only)} not in the ledger)")
    failures += check_v1_classes(rows, v1)
    dfail, ok = check_decisions(rows)
    print(f"C3: {len(rows)} decision citation(s), {ok} resolved")
    failures += dfail
    tree = class_tree()
    nfail, n = check_do_not(rows, tree)
    n_nm = by_kind["not_modelled"]
    print(f"C4: {n_nm} not_modelled row(s), {n} (class, field) pair(s) checked "
          f"against {len(tree)} class(es)")
    failures += nfail
    with open(OPEN_WORK, encoding="utf-8") as f:
        known = open_rows(f.read())
    ofail, n_ow = check_open_work(rows, known)
    n_issue = sum(1 for r in rows if isinstance(r, dict)
                  and r.get("kind") == "awaiting_home" and "issue" in r)
    print(f"C5: {n_ow} awaiting_home open_work number(s) checked against "
          f"{len(known)} OPEN row(s) of did_v2_OPEN_WORK.md; "
          f"{n_issue} awaiting_home row(s) cite a GitHub issue instead")
    failures += ofail
    n_prop = sum(1 for r in rows if isinstance(r, dict) and r.get("kind_basis") == "proposed")
    print(f"  kinds proposed by Claude, not stated by the decision: {n_prop} of {len(rows)}")
    for f in failures:
        print("  FAIL " + f)
    print(f"carry register rows read: {len(rows)}")
    if failures:
        print(f"FAIL: {len(failures)} problem(s)")
        return 1
    print("OK: every row well formed, every decision resolves, no not_modelled line contradicted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
