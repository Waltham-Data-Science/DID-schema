#!/usr/bin/env python3
"""Field-name census for the flat document layout. REPORT-ONLY.

WHY THIS EXISTS
---------------
Decided by Jess Haley, 2026-11-30 [flat document layout is the target]
(`did_v2_go_forward_class_audit.md`, tracked in did-schema #414): the v2
document layout becomes flat -- no class blocks, every field at the top level
in one namespace, each field name meaning one thing everywhere, checked by a
field-name registry and gate. [flat layout is part of generic migration]
(2026-12-01) makes that pass part of generic migration.

Today every field sits in its declaring class's block (`entity.name`,
`method.name`), so two classes may use one name for two things and nothing
notices. Flattened, `name` is one top-level key, and a second meaning or a
second type is a collision. This tool measures, on the tree as it stands, what
the flat namespace would hold and where it would collide. It is the first,
sibling-first step of #414: it changes no class, no document and no reader.

WHAT IT READS
-------------
Every class file under `schemas/did_v2/` (any family folder), and the authored
field-name registry `schemas/registry/did_v2_field_names.json`. Nothing else.
A file that does not parse is an instrument failure (exit 2), never a smaller
universe.

WHAT IT REPORTS (denominators first, unconditionally -- operating rule 5)
-------------------------------------------------------------------------
  * every top-level field name, the classes declaring it, and each
    declaration's type, nested shape, required-ness, constraints and ontology;
  * COLLISIONS, a name declared by two or more classes with
      TYPE        different types                         (a different thing)
      SHAPE       one type, different nested slots          (a different thing)
      CONSTRAINT  one type and shape, different required-ness, constraints or
                  ontology (one thing, constrained per class: the decided
                  constraint-merge rule applies when two meet in one document)
  * RESERVED: a field whose name is a key of the document envelope
    (`document_class`, `depends_on`, `files`), which stay top-level in the flat
    layout and so take the namespace's first three names;
  * the ROLE FIELD `value`: one type per value kind by decision, so it is not
    compared across kinds; the report lists a `value` declared by a class that
    is not a value kind, and value slots shared across kinds with different
    types (the decided search rule compares value leaves within one kind);
  * SAME-DOCUMENT OVERLAPS: a name a statement direction's chain and a value
    kind's chain both declare, outside their shared ancestors (one document
    would carry both declarations under one key);
  * EDGE NAMES and CLASS NAMES equal to a field name (edges stay in
    `depends_on` and classes in `document_class`, but one word for two things
    is the T13 naming review's question either way);
  * the REGISTRY against the tree: a tree name with no row, a row naming no
    tree name, a row whose type is not the tree's, and the rows still open.

It decides nothing. Which of two meanings keeps a name is the team's (operating
rule 4); a row's `status` says whether it is decided. Collisions never fail the
run: this is a report step in `tools/gates.py`, to be armed only when the team
decides the open rows and the count is what they decided.

Usage:  python3 tools/field_name_census.py
        python3 tools/field_name_census.py --classes      # every class's flattened list
        python3 tools/field_name_census.py --json OUT     # the census as JSON, to OUT
        python3 tools/field_name_census.py --root DIR     # another repository root
"""

import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import schema_paths as SP  # noqa: E402

REGISTRY_NAME = "did_v2_field_names.json"

# The document envelope: kept top-level in the flat layout, beside the fields
# ([flat document layout is the target]: "`id` and `creation_timestamp` are
# envelope facts beside the top-level `document_class`, `depends_on` and
# `files`"). A document's attached files are `files` (`files.file_list`, DID-matlab
# `+did2/+build/document.m`); a class file declares them under `file`.
ENVELOPE = ("document_class", "depends_on", "files")

# The role field ([flat document layout is the target]: "`value` stays the role
# field, typed by the document's value kind").
ROLE_FIELD = "value"
VALUE_ROOT = "value"

TYPE, SHAPE, CONSTRAINT = "TYPE", "SHAPE", "CONSTRAINT"


class CensusError(Exception):
    """The instrument could not read its inputs; never a clean result."""


# --------------------------------------------------------------------------
# reading
# --------------------------------------------------------------------------

def load_classes(root=None):
    """({class_name: {"path", "json"}}, files_read). A file that does not parse,
    or has no class name, raises CensusError: it would otherwise leave the
    universe without a word."""
    classes = {}
    files = SP.class_files(root)
    for p in files:
        try:
            with open(p) as fh:
                j = json.load(fh)
        except (OSError, ValueError) as exc:
            raise CensusError(f"{SP.rel(p, root)}: unreadable ({exc})") from exc
        cn = (j.get("document_class") or {}).get("class_name")
        if not cn:
            raise CensusError(f"{SP.rel(p, root)}: no document_class.class_name")
        if cn in classes:
            raise CensusError(f"class {cn} has two files: {classes[cn]['path']} and "
                              f"{SP.rel(p, root)}")
        classes[cn] = {"path": SP.rel(p, root), "json": j, "family": SP.family(p, root)}
    return classes, len(files)


def load_registry(root=None):
    """(registry dict or None, why-not). A missing registry is NOT READ, a third
    state; an unreadable one is an instrument failure."""
    p = SP.registry(REGISTRY_NAME, root)
    if not os.path.exists(p):
        return None, f"not present: {SP.rel(p, root)}"
    try:
        with open(p) as fh:
            reg = json.load(fh)
    except (OSError, ValueError) as exc:
        raise CensusError(f"{SP.rel(p, root)}: unreadable ({exc})") from exc
    if not isinstance(reg.get("names"), dict):
        raise CensusError(f"{SP.rel(p, root)}: no `names` object")
    return reg, None


# --------------------------------------------------------------------------
# the class graph
# --------------------------------------------------------------------------

def supers(classes, cn):
    dc = classes[cn]["json"].get("document_class") or {}
    return [s.get("class_name") for s in dc.get("superclasses") or [] if s.get("class_name")]


def chain(classes, cn):
    """CN and every ancestor, CN first, each once (cycle-safe)."""
    out, todo = [], [cn]
    while todo:
        c = todo.pop(0)
        if c in out or c not in classes:
            continue
        out.append(c)
        todo.extend(supers(classes, c))
    return out


def fields_of(classes, cn):
    return [f for f in classes[cn]["json"].get("fields") or [] if f.get("name")]


def edges_of(classes, cn):
    return [e.get("name") for e in classes[cn]["json"].get("depends_on") or [] if e.get("name")]


def is_abstract(classes, cn):
    return bool((classes[cn]["json"].get("document_class") or {}).get("abstract"))


def value_kinds(classes):
    """The value kinds a document names in `superclasses`: the concrete classes
    of the `value` family folder below its root. (A class elsewhere whose chain
    reaches `value` -- a named calculator, `clock_alignment` -- already carries
    its kind and is not one.)"""
    return sorted(c for c in classes
                  if classes[c].get("family") == VALUE_ROOT and c != VALUE_ROOT
                  and not is_abstract(classes, c))


def directions(classes):
    """Classes a document builds with a value kind of its choosing: a class
    declaring `value_kind`, and every class below one that does not already
    carry a kind in its own chain (the named calculators do)."""
    takers = {c for c in classes
              if (classes[c]["json"].get("document_class") or {}).get("value_kind")}
    return sorted(c for c in classes
                  if takers & set(chain(classes, c)) and VALUE_ROOT not in chain(classes, c))


# --------------------------------------------------------------------------
# signatures
# --------------------------------------------------------------------------

def shape(f):
    """The nested shape of a declaration: its type and, recursively, its slots."""
    kids = sorted((k["name"], shape(k)) for k in f.get("fields") or [] if k.get("name"))
    return (f.get("type"), tuple(kids))


def shape_text(sh):
    t, kids = sh
    if not kids:
        return str(t)
    return f"{t}{{{', '.join(n + ':' + shape_text(s) for n, s in kids)}}}"


def constraint_sig(f):
    ont = f.get("ontology") or {}
    return json.dumps({
        "mustBeNonEmpty": bool(f.get("mustBeNonEmpty")),
        "mustBeScalar": f.get("mustBeScalar"),
        "constraints": f.get("constraints") or {},
        "ontology": ont.get("node") if isinstance(ont, dict) else ont,
    }, sort_keys=True)


def constraint_diff(decls):
    """Which constraint aspects differ across declarations, by name."""
    out = []
    for key in ("mustBeNonEmpty", "mustBeScalar", "constraints", "ontology"):
        vals = {json.dumps(json.loads(d["constraint"])[key], sort_keys=True) for d in decls}
        if len(vals) > 1:
            out.append(key)
    return out


def slot_leaves(sh, prefix):
    """{path: type} for every slot below a shape, paths dotted from `prefix`."""
    out = {}
    for name, sub in sh[1]:
        p = f"{prefix}.{name}"
        out[p] = sub[0]
        out.update(slot_leaves(sub, p))
    return out


# --------------------------------------------------------------------------
# the census
# --------------------------------------------------------------------------

def census(classes, registry=None):
    decls = collections.defaultdict(list)     # name -> [declaration]
    for cn in sorted(classes):
        for f in fields_of(classes, cn):
            decls[f["name"]].append({
                "class": cn, "path": classes[cn]["path"],
                "type": f.get("type"), "shape": shape(f),
                "required": bool(f.get("mustBeNonEmpty")),
                "constraint": constraint_sig(f),
            })
    kinds = value_kinds(classes)
    kind_set = set(kinds)

    collisions = []
    for name in sorted(decls):
        ds = decls[name]
        if name == ROLE_FIELD or len({d["class"] for d in ds}) < 2:
            continue
        types = sorted({str(d["type"]) for d in ds})
        shapes = {d["shape"] for d in ds}
        if len(types) > 1:
            kind, detail = TYPE, "types " + " | ".join(types)
        elif len(shapes) > 1:
            kind, detail = SHAPE, " | ".join(sorted(shape_text(s) for s in shapes))
        elif len({d["constraint"] for d in ds}) > 1:
            kind, detail = CONSTRAINT, "differs in " + ", ".join(constraint_diff(ds))
        else:
            continue
        collisions.append({"name": name, "kind": kind, "detail": detail,
                           "classes": [d["class"] for d in ds]})

    reserved = [{"name": n, "classes": [d["class"] for d in decls[n]]}
                for n in ENVELOPE if n in decls]

    # the role field
    role = decls.get(ROLE_FIELD, [])
    role_outside = [d["class"] for d in role
                    if d["class"] not in kind_set and VALUE_ROOT not in chain(classes, d["class"])]
    slot_types = collections.defaultdict(lambda: collections.defaultdict(list))
    for k in kinds:
        for c in chain(classes, k):
            for f in fields_of(classes, c):
                if f["name"] == ROLE_FIELD:
                    for p, t in slot_leaves(shape(f), ROLE_FIELD).items():
                        slot_types[p][str(t)].append(k)
    shared_slots = {p: {t: sorted(ks) for t, ks in by.items()}
                    for p, by in sorted(slot_types.items())
                    if sum(len(ks) for ks in by.values()) > 1}
    slot_type_conflicts = {p: by for p, by in shared_slots.items() if len(by) > 1}

    # one document: a direction's chain with a kind's chain
    dirs = directions(classes)
    overlaps = []
    for d in dirs:
        dch = chain(classes, d)
        for k in kinds:
            kch = chain(classes, k)
            shared = set(dch) & set(kch)
            dn = {f["name"] for c in dch if c not in shared for f in fields_of(classes, c)}
            kn = {f["name"] for c in kch if c not in shared for f in fields_of(classes, c)}
            for n in sorted(dn & kn):
                overlaps.append({"direction": d, "kind": k, "name": n})

    edge_names = collections.defaultdict(set)
    for cn in classes:
        for e in edges_of(classes, cn):
            edge_names[e].add(cn)
    edge_field = sorted(set(edge_names) & set(decls))
    class_field = sorted(set(classes) & set(decls))

    flattened = {}
    for cn in sorted(classes):
        names = []
        for c in reversed(chain(classes, cn)):
            for f in fields_of(classes, c):
                if f["name"] not in names:
                    names.append(f["name"])
        flattened[cn] = names

    reg = registry_check(decls, registry) if registry is not None else None

    return {
        "classes": len(classes), "declarations": sum(len(v) for v in decls.values()),
        "names": len(decls),
        "multi_class_names": sorted(n for n, ds in decls.items()
                                    if len({d["class"] for d in ds}) > 1),
        "decls": decls, "collisions": collisions, "reserved": reserved,
        "kinds": kinds, "role_declarations": len(role),
        "role_types": len({str(d["type"]) for d in role}),
        "role_outside_kinds": role_outside,
        "shared_slots": shared_slots, "slot_type_conflicts": slot_type_conflicts,
        "directions": dirs, "overlaps": overlaps,
        "edge_names": len(edge_names), "edge_field_names": edge_field,
        "class_field_names": class_field,
        "flattened": flattened, "registry": reg,
    }


def registry_check(decls, registry):
    rows = registry.get("names") or {}
    missing = sorted(n for n in decls if n not in rows)
    stale = sorted(n for n in rows if n not in decls)
    mismatched = []
    for n, row in sorted(rows.items()):
        if n not in decls or n == ROLE_FIELD:
            continue
        tree = sorted({str(d["type"]) for d in decls[n]})
        if tree != [str(row.get("type"))]:
            mismatched.append({"name": n, "registry": row.get("type"), "tree": tree})
    statuses = collections.Counter(str(r.get("status")) for r in rows.values())
    open_rows = sorted(n for n, r in rows.items() if r.get("open"))
    return {"rows": len(rows), "missing": missing, "stale": stale,
            "mismatched": mismatched, "statuses": dict(statuses), "open": open_rows,
            "open_text": {n: rows[n]["open"] for n in open_rows}}


# --------------------------------------------------------------------------
# the report
# --------------------------------------------------------------------------

def report(c, files_read, reg_why, show_classes=False, out=print):
    out(f"DENOMINATOR: {files_read} class file(s) read from schemas/did_v2, "
        f"{c['classes']} classes, {c['declarations']} top-level field declarations, "
        f"{c['names']} distinct field names")
    out(f"  value kinds {len(c['kinds'])}; classes taking a kind {len(c['directions'])}; "
        f"edge names {c['edge_names']}")
    if c["registry"] is None:
        out(f"  field-name registry: NOT READ ({reg_why}); registry rows not measured")
    else:
        out(f"  field-name registry: {c['registry']['rows']} row(s) read "
            f"(schemas/registry/{REGISTRY_NAME})")
    out("")
    out(f"NAMES DECLARED BY MORE THAN ONE CLASS: {len(c['multi_class_names'])} of {c['names']} "
        f"(`{ROLE_FIELD}` among them, compared per kind)")
    for n in c["multi_class_names"]:
        ds = c["decls"][n]
        out(f"  {n:<20} {len(ds):>3} declaration(s), "
            f"{len({str(d['type']) for d in ds})} type(s): "
            + ", ".join(d["class"] for d in ds[:8]) + (" ..." if len(ds) > 8 else ""))
    out("")
    by = collections.Counter(x["kind"] for x in c["collisions"])
    compared = len(c["multi_class_names"]) - (1 if ROLE_FIELD in c["multi_class_names"] else 0)
    out(f"COLLISIONS: {len(c['collisions'])} of {compared} shared name(s) compared "
        f"(TYPE {by.get(TYPE, 0)}, SHAPE {by.get(SHAPE, 0)}, CONSTRAINT {by.get(CONSTRAINT, 0)})")
    for x in c["collisions"]:
        out(f"  {x['kind']:<10} {x['name']:<16} {x['detail']}  [{', '.join(x['classes'])}]")
    out("")
    out(f"RESERVED (a field named like an envelope key, of {len(ENVELOPE)}: "
        f"{', '.join(ENVELOPE)}): {len(c['reserved'])}")
    for x in c["reserved"]:
        out(f"  {x['name']:<16} declared by {', '.join(x['classes'])}")
    out("")
    out(f"ROLE FIELD `{ROLE_FIELD}`: {c['role_declarations']} declaration(s), "
        f"{c['role_types']} type(s), {len(c['kinds'])} value kind(s)")
    out(f"  declared outside a value kind: {len(c['role_outside_kinds'])}"
        + (f" ({', '.join(c['role_outside_kinds'])})" if c["role_outside_kinds"] else ""))
    out(f"  value slot paths shared by two or more kinds: {len(c['shared_slots'])}; "
        f"with more than one type: {len(c['slot_type_conflicts'])}")
    for p, by_t in c["slot_type_conflicts"].items():
        out(f"    {p:<34} " + " | ".join(f"{t} ({', '.join(ks)})" for t, ks in sorted(by_t.items())))
    out("")
    pairs = len(c["directions"]) * len(c["kinds"])
    out(f"SAME-DOCUMENT OVERLAPS: {len(c['overlaps'])} name(s) over {pairs} "
        f"(class taking a kind, kind) pair(s)")
    for x in c["overlaps"][:40]:
        out(f"  {x['direction']} + {x['kind']}: {x['name']}")
    out("")
    out(f"EDGE NAMES EQUAL TO A FIELD NAME: {len(c['edge_field_names'])} of {c['edge_names']}"
        + (f" ({', '.join(c['edge_field_names'])})" if c["edge_field_names"] else ""))
    out(f"FIELD NAMES EQUAL TO A CLASS NAME: {len(c['class_field_names'])} of {c['names']}"
        + (f" ({', '.join(c['class_field_names'])})" if c["class_field_names"] else "")
        + " -- a class is matched by `isa`, a field by path; listed for the T13 naming review")
    if c["registry"] is not None:
        r = c["registry"]
        out("")
        out(f"REGISTRY AGAINST THE TREE: {r['rows']} row(s), {c['names']} tree name(s)")
        out(f"  tree names with no row: {len(r['missing'])}"
            + (f" ({', '.join(r['missing'])})" if r["missing"] else ""))
        out(f"  rows naming no tree name: {len(r['stale'])}"
            + (f" ({', '.join(r['stale'])})" if r["stale"] else ""))
        out(f"  rows whose type is not the tree's: {len(r['mismatched'])}")
        for m in r["mismatched"]:
            out(f"    {m['name']}: registry {m['registry']}, tree {' | '.join(m['tree'])}")
        out("  row status: " + ", ".join(f"{k} {v}" for k, v in sorted(r["statuses"].items())))
        out(f"  rows with an open question: {len(r['open'])}")
        for n in r["open"]:
            out(f"    {n}: {r['open_text'][n]}")
    if show_classes:
        out("")
        out(f"FLATTENED FIELD LIST PER CLASS ({c['classes']} classes; a statement adds "
            f"its kind's `{ROLE_FIELD}`)")
        for cn, names in c["flattened"].items():
            out(f"  {cn}: {', '.join(names) if names else '(none)'}")
    out("")
    out("REPORT-ONLY: nothing above fails the run; the team decides each open row.")


def to_json(c):
    d = dict(c)
    d["decls"] = {n: [{k: (shape_text(v) if k == "shape" else
                           (json.loads(v) if k == "constraint" else v))
                       for k, v in x.items()} for x in ds]
                  for n, ds in c["decls"].items()}
    return d


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=None, help="another repository root")
    ap.add_argument("--classes", action="store_true",
                    help="also print every class's flattened field list")
    ap.add_argument("--json", metavar="OUT", help="write the census as JSON to OUT")
    a = ap.parse_args(argv)
    try:
        classes, files_read = load_classes(a.root)
        registry, why = load_registry(a.root)
    except CensusError as exc:
        print(f"CENSUS NOT TAKEN: {exc}")
        return 2
    if not classes:
        print(f"CENSUS NOT TAKEN: 0 class files read from {SP.classes_dir(a.root)}")
        return 2
    c = census(classes, registry)
    report(c, files_read, why, show_classes=a.classes)
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(to_json(c), fh, indent=2, sort_keys=True)
            fh.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
