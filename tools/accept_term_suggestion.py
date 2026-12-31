#!/usr/bin/env python3
"""The accept step for a term suggestion: registry and binding rows.

Builds, for did-schema (#605), docs/plans/did_v2_go_forward_class_audit.md
[only Jess Haley accepts terms into the registry] (Jess Haley, 2026-12-21):
"an `accepted` label is honoured only from her"; [term suggestions go
through NDI Cloud] (2026-12-21): "On acceptance, workflows open the
empty-ontology PR, then the did-schema PR"; and [one suggestion issue per
submission] (2026-12-22): "the accept step reads its data block, so Jess
Haley may keep some rows and reject others, with a reason, in one place".

What it reads, from one issue labelled `term-suggestion`:

  data    ```json blocks with "format": "ndi-term-suggestion" in the issue
          body and in comments by the issue's author (the NDI Cloud relay,
          ndi-cloud-node term-suggestion.filing.ts, continues a long
          submission in comments; the issue form puts its block in the body).
          Rows are merged by their "row" number.
  review  the LAST ```json block with "format": "ndi-term-review" in a
          comment by the acceptor (optional). Rows are keyed by the issue's
          row numbers; a field there replaces the issue's field, and
          {"keep": false, "reason": "..."} rejects a row. A binding row
          is written only from the review's (or the form's) "list" and
          "entry": the relay sends a binding's variable, units, values and
          ontologies, not a whole binding-registry row.

What it does:

  - The label counts only while it is on the issue and the last event that
    added it was the acceptor's. Anyone else's is removed (in main()).
  - Each kept term row becomes a batch row for tools/propose_terms.py, which
    decides REGISTERED / USE REGISTRY / ADD / FAIL with the gate's own rules.
    A new EMPTY term (ontology EMPTY, no node) takes the id empty-ontology's
    V2 gives its label: until the empty-ontology PR has merged there is none,
    and the step HOLDS ([term suggestions go through NDI Cloud]: the
    did-schema PR follows the empty-ontology PR).
  - Any FAIL, or any kept binding without a row, HOLDS the whole issue:
    nothing is written, and the summary says why.
  - Otherwise the ADD rows are appended to `terms` in
    schemas/registry/did_v2_term_registry.json and the binding rows to their
    lists in schemas/registry/binding_registry_meta.json. The workflow then
    runs tools/gates.py and opens the pull request.

It reports its denominator first (rows read, review or not, registry size).
The GitHub calls are in main(); the rest is pure and tested by
tests/test_accept_term_suggestion.py.
"""
import argparse
import copy
import datetime
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_term_registry as ctr
import propose_terms

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TERMS = os.path.join(ROOT, "schemas", "registry", "did_v2_term_registry.json")
BINDINGS = os.path.join(ROOT, "schemas", "registry", "binding_registry_meta.json")

ACCEPTOR = "jesshaley"
ACCEPTOR_NAME = "Jess Haley"
ACCEPT_LABEL = "accepted"
SUGGESTION_LABEL = "term-suggestion"
DATA_FORMAT = "ndi-term-suggestion"
REVIEW_FORMAT = "ndi-term-review"
DECISION = ("did_v2_go_forward_class_audit.md [only Jess Haley accepts terms into "
            "the registry]")

JSON_BLOCK = re.compile(r"```json[ \t]*\r?\n(.*?)\r?\n[ \t]*```", re.DOTALL)


# ---------------------------------------------------------------- the gate

def acceptance(events, labels, acceptor=ACCEPTOR, label=ACCEPT_LABEL):
    """('accepted' | 'refused' | 'absent', who added the label last)."""
    if label not in labels:
        return "absent", None
    last = None
    for e in events:
        if e.get("event") == "labeled" and (e.get("label") or {}).get("name") == label:
            last = (e.get("actor") or {}).get("login")
    return ("accepted" if last == acceptor else "refused"), last


# ---------------------------------------------------------------- reading

def json_blocks(text):
    """Every ```json block in text that parses to an object."""
    out = []
    for m in JSON_BLOCK.finditer(text or ""):
        try:
            obj = json.loads(m.group(1))
        except ValueError:
            continue
        if isinstance(obj, dict):
            out.append(obj)
    return out


def read_submission(issue, comments, acceptor=ACCEPTOR):
    """(data, review, problems); see the module docstring."""
    author = (issue.get("user") or {}).get("login")
    texts = [issue.get("body") or ""]
    texts += [c.get("body") or "" for c in comments
              if (c.get("user") or {}).get("login") == author]
    data = {"meta": {}, "terms": {}, "bindings": {}}
    problems = []
    for text in texts:
        for b in json_blocks(text):
            if b.get("format") != DATA_FORMAT:
                continue
            for k in ("submission_id", "dataset_id", "submission_url", "source"):
                if b.get(k) and k not in data["meta"]:
                    data["meta"][k] = b[k]
            for kind in ("terms", "bindings"):
                for i, r in enumerate(b.get(kind) or [], 1):
                    if not isinstance(r, dict):
                        problems.append(f"{kind} entry {i} is not an object")
                        continue
                    data[kind][str(r.get("row") or i)] = r
    review = None
    for c in comments:
        if (c.get("user") or {}).get("login") != acceptor:
            continue
        for b in json_blocks(c.get("body")):
            if b.get("format") == REVIEW_FORMAT:
                review = {kind: {str(k): v for k, v in (b.get(kind) or {}).items()
                                 if isinstance(v, dict)}
                          for kind in ("terms", "bindings")}
    if not data["terms"] and not data["bindings"]:
        problems.append(f'no ```json block with "format": "{DATA_FORMAT}" and rows '
                        "in the issue body or the author's comments")
    return data, review, problems


def merged_rows(data, review, kind):
    """[(row, merged dict or None, keep, reason)] in row order; review fields win."""
    rv = (review or {}).get(kind, {})
    out = []
    for row in sorted(data[kind], key=lambda r: (len(r), r)):
        r = dict(data[kind][row])
        over = rv.get(row, {})
        keep = over.get("keep", True) is not False
        r.update({k: v for k, v in over.items() if k not in ("keep", "reason")})
        out.append((row, r, keep, over.get("reason", "")))
    for row in rv:
        if row not in data[kind]:
            out.append((row, None, False, "the review names a row the issue does not hold"))
    return out


def is_new_empty(r):
    return (r.get("ontology") or "").upper() == "EMPTY" and not (r.get("node") or "")


# ---------------------------------------------------------------- the plan

def plan(data, review, registry, bindings, curies, owl, issue_ref, today):
    """{"status": "ready" | "hold" | "nothing", "terms": [rows to add],
    "bindings": [(list, entry)], "verdicts": [...], "rejected": [...],
    "problems": [...]}.  owl: {local id: (label, definition)} or None."""
    meta = data["meta"]
    problems, rejected, batch, rowmap = [], [], [], {}
    by_label = {}
    for local, (label, _) in (owl or {}).items():
        if label:
            by_label.setdefault(label, local)
    default_decided = f"{ACCEPTOR_NAME}, {today}, accepted in {issue_ref} ({DECISION})"
    default_used = (f"NDI Cloud dataset {meta['dataset_id']} (suggestion {issue_ref})"
                    if meta.get("dataset_id") else "")
    for row, r, keep, reason in merged_rows(data, review, "terms"):
        if r is None:
            problems.append(f"term row {row}: {reason}")
            continue
        label = (r.get("label") or r.get("name") or "").strip()
        if not keep:
            rejected.append(("term", row, label, reason or "no reason given"))
            continue
        name = (r.get("name") or label).strip()
        node = (r.get("node") or "").strip()
        if is_new_empty(r):
            if owl is None:
                problems.append(f'term row {row} "{name}": a new EMPTY term, and no '
                                "empty-ontology checkout was read (set EMPTY_ONTOLOGY)")
                continue
            local = by_label.get(name)
            if not local:
                problems.append(f'term row {row} "{name}": not in empty-ontology V2 yet; '
                                "the did-schema rows wait for the empty-ontology pull "
                                "request to merge")
                continue
            node = f"EMPTY:{local}"
        b = {"name": name, "node": node, "definition": (r.get("definition") or "").strip(),
             "decided": (r.get("decided") or default_decided),
             "first_used_in": (r.get("first_used_in") or default_used),
             "field": f"row {row}"}
        rowmap[(name, node)] = row
        batch.append(b)
    verdicts, rows = [], []
    if batch:
        verdicts, rows = propose_terms.classify(batch, registry, curies, owl)
        for v, lab, msg in verdicts:
            if v == "FAIL":
                problems.append(f"{lab}: {msg}")
    lists = {k for k, v in bindings.items() if isinstance(v, list)}
    add_bindings = []
    for row, r, keep, reason in merged_rows(data, review, "bindings"):
        if r is None:
            problems.append(f"binding row {row}: {reason}")
            continue
        var = r.get("variable") or {}
        label = ((var.get("node") or var.get("term") or "") if isinstance(var, dict)
                 else str(var))
        if not keep:
            rejected.append(("binding", row, label, reason or "no reason given"))
            continue
        lst, entry = r.get("list"), r.get("entry")
        if not lst or not isinstance(entry, dict):
            problems.append(f'binding row {row} "{label}": no "list" and "entry" '
                            "(give the binding-registry row in the review)")
            continue
        if lst not in lists:
            problems.append(f'binding row {row}: "{lst}" is not a list of the binding '
                            f"registry ({', '.join(sorted(lists))})")
            continue
        if entry in bindings[lst]:
            verdicts.append(("REGISTERED", f"binding row {row}", f"already in {lst}"))
            continue
        add_bindings.append((lst, entry))
    status = "hold" if problems else ("ready" if rows or add_bindings else "nothing")
    return {"status": status, "terms": rows, "bindings": add_bindings, "verdicts": verdicts,
            "rejected": rejected, "problems": problems}


def apply(registry, bindings, p):
    """(registry, bindings) with the plan's rows appended; inputs untouched."""
    reg, bnd = copy.deepcopy(registry), copy.deepcopy(bindings)
    reg["terms"] += [{k: r[k] for k in propose_terms.KEYS} for r in p["terms"]]
    for lst, entry in p["bindings"]:
        bnd[lst].append(entry)
    return reg, bnd


def dump_registry(reg):
    return json.dumps(reg, indent=2, ensure_ascii=False) + "\n"


def dump_bindings(bnd):
    return json.dumps(bnd, indent=4, ensure_ascii=True) + "\n"


def summary(p, issue_ref):
    word = {"ready": "Ready: the pull request adds the rows below.",
            "hold": "Held: nothing was written. Fix the rows below (in an `ndi-term-review` "
                    "block, or the issue), then add `accepted` again or run the workflow.",
            "nothing": "Nothing to add: every kept row is already registered, or was rejected."}
    out = [f"**Accept step ({issue_ref}).** {word[p['status']]}"]
    if p["problems"]:
        out += ["", "Problems:"] + [f"- {x}" for x in p["problems"]]
    if p["verdicts"]:
        out += ["", "| verdict | row | note |", "|---|---|---|"]
        out += [f"| {v} | {lab} | {msg} |" for v, lab, msg in p["verdicts"]]
    if p["bindings"]:
        out += ["", "Binding rows:"] + [f"- `{lst}`: `{json.dumps(e, ensure_ascii=False)}`"
                                        for lst, e in p["bindings"]]
    if p["rejected"]:
        out += ["", "Rejected:"] + [f'- {k} row {r} "{lab}": {why}'
                                    for k, r, lab, why in p["rejected"]]
    return "\n".join(out)


# ---------------------------------------------------------------- GitHub

class GitHub:
    def __init__(self, repo, token, api="https://api.github.com"):
        self.repo, self.token, self.api = repo, token, api

    def call(self, method, path, body=None):
        url = path if path.startswith("http") else f"{self.api}/repos/{self.repo}{path}"
        req = urllib.request.Request(url, method=method, data=None if body is None
                                     else json.dumps(body).encode())
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        with urllib.request.urlopen(req) as r:
            text = r.read().decode()
            link = r.headers.get("Link") or ""
        return (json.loads(text) if text else None), link

    def get_all(self, path):
        out, url = [], f"{self.api}/repos/{self.repo}{path}"
        url += ("&" if "?" in url else "?") + "per_page=100"
        while url:
            page, link = self.call("GET", url)
            out += page
            m = re.search(r'<([^>]+)>;\s*rel="next"', link)
            url = m.group(1) if m else None
        return out


def write_out(key, value):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{key}<<__EOF__\n{value}\n__EOF__\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--issue", type=int, required=True)
    ap.add_argument("--summary-file", default="accept-summary.md")
    ap.add_argument("--dry-run", action="store_true", help="write nothing, post nothing")
    a = ap.parse_args(argv)
    repo = os.environ["GITHUB_REPOSITORY"]
    gh = GitHub(repo, os.environ["GITHUB_TOKEN"])
    ref = f"{repo}#{a.issue}"
    issue, _ = gh.call("GET", f"/issues/{a.issue}")
    labels = [x["name"] for x in issue.get("labels", [])]
    events = gh.get_all(f"/issues/{a.issue}/events")
    state, who = acceptance(events, labels)
    print(f"DENOMINATOR: issue {ref}: {len(labels)} label(s), {len(events)} event(s); "
          f"accepted label: {state} (last added by {who})")
    if state != "accepted":
        if state == "refused" and not a.dry_run:
            gh.call("DELETE", f"/issues/{a.issue}/labels/{ACCEPT_LABEL}")
            gh.call("POST", f"/issues/{a.issue}/comments", {"body": (
                f"The `{ACCEPT_LABEL}` label was removed: it is honoured only from "
                f"{ACCEPTOR_NAME} ({DECISION}).")})
        write_out("status", state)
        return 0
    if SUGGESTION_LABEL not in labels:
        print(f"not a term suggestion (no `{SUGGESTION_LABEL}` label): nothing done")
        write_out("status", "not-a-suggestion")
        return 0
    comments = gh.get_all(f"/issues/{a.issue}/comments")
    data, review, problems = read_submission(issue, comments)
    registry, bindings = ctr._load(TERMS), ctr._load(BINDINGS)
    curies = ctr._load(ctr.CURIES)
    owl, owl_path = ctr.empty_ontology_terms()
    print(f"DENOMINATOR: {len(data['terms'])} term row(s), {len(data['bindings'])} binding "
          f"row(s) read; review block: {'yes' if review else 'no'}; "
          f"{len(registry.get('terms', []))} registered term(s); empty-ontology: "
          f"{owl_path or 'NOT READ'}")
    p = plan(data, review, registry, bindings, curies, owl, ref,
             datetime.datetime.now(datetime.timezone.utc).date().isoformat())
    if problems:
        p["problems"] = problems + p["problems"]
        p["status"] = "hold"
    text = summary(p, ref)
    print(text)
    with open(a.summary_file, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    write_out("status", p["status"])
    if p["status"] == "ready" and not a.dry_run:
        reg, bnd = apply(registry, bindings, p)
        with open(TERMS, "w", encoding="utf-8") as f:
            f.write(dump_registry(reg))
        if p["bindings"]:
            with open(BINDINGS, "w", encoding="utf-8") as f:
                f.write(dump_bindings(bnd))
    if p["status"] == "hold" and not a.dry_run:
        gh.call("POST", f"/issues/{a.issue}/comments", {"body": text})
    return 0


if __name__ == "__main__":
    sys.exit(main())
