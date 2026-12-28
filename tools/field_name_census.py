#!/usr/bin/env python3
"""Field-name census for the flat document layout; with --enforce, the one-meaning gate.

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
field-name and edge-name registries `schemas/registry/did_v2_field_names.json`
and `schemas/registry/did_v2_edge_names.json`. Nothing else.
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
    tree name, a row whose type is not the tree's, and the rows still open;
  * the registry's RECORDED TARGETS (did-schema #414, step 2): each row's
    decided `target_name` (a rename the class files do not hold yet: renames
    land siblings first, CLAUDE.md section 3) and `text_kind` (the decided
    closed marker of a text field with a known syntax, [timestamps,
    entity_type and text_kind]); a target two rows share; a target that is
    already another row's name; a `text_kind` outside the decided closed set;
    a target or text kind with no decided aspect behind it; and each decided
    aspect's tag, resolved against its document (`decision_citations.resolve`);
  * the EDGE REGISTRY (Decided by Jess Haley, 2026-12-02 [edge names get a
    registry], did_v2_go_forward_class_audit.md): every `depends_on` name, the
    classes declaring it and its targets, checked against the authored
    edge-name registry `schemas/registry/did_v2_edge_names.json` as fields are
    against theirs -- a tree edge with no row, a row naming no tree edge, a row
    whose classes or targets (`must_refer_to_document_class`) are not the
    tree's, an edge name equal to a field name, and each decided aspect's tag.

It decides nothing. Which of two meanings keeps a name is the team's (operating
rule 4); a row's `status` names each aspect a decision settled, with its tag,
and every other aspect as Proposed (not decided) (`row_status`).

WITH --enforce (the gate)
-------------------------
Decided by Jess Haley, 2026-12-01 [one meaning per name, per-class
constraints] ("a field name has one meaning and one type across classes; each
class sets its own required-ness and constraints"), 2026-12-02 [one type per
value slot path] ("the field-name census enforces it") and 2026-12-01
[duplicate-field check folds into the census] ("check_duplicate_field_declarations
is retired into field_name_census once the census enforces one meaning per
name"). The run fails on any of
  E1  a TYPE or SHAPE collision (a CONSTRAINT collision is allowed: per-class
      constraints);
  E2  a value slot path with more than one type across kinds, except the two
      the line leaves to a separate decision (`count` and `ph`:
      SLOT_TYPES_DECIDED_SEPARATELY) and V3's `coefficients`, decided with an
      open question on how an entry names its power
      (SLOT_TYPES_PENDING_BUILD);
  E3  a name declared twice in one class chain (two storage places for one
      fact; what check_duplicate_field_declarations failed on);
  E4  a field named like an envelope key;
  E5  a class file's `text_kind` that is not the registry row's, or outside
      the decided closed set;
  E6  an ENTRY SHAPE out of step with its declarations (Jess Haley,
      2026-12-27 [one consistency batch] D3: "the four entry shapes named in
      T6 and the field-name registry"): the registry's `entry_shapes` names
      each shape, its slots and the declarations it covers (`declared_at`,
      glob patterns over the dotted path `class.field.slot`, or `<kind cell>`);
      the run fails on a covered declaration holding a slot its shape does not
      list, a declaration two shapes cover, and a pattern that covers nothing.
      A kind cell's slots outside the shape's are its canonical slots,
      reported, not failed.

NESTED SLOTS (report only; [one consistency batch] D3, "extend
`field_name_census` to nested slots"): every slot below a top-level field, by
its own name, with the types it is declared with and where. A nested name with
more than one type is listed, not failed: which of two types a name keeps is
the team's (operating rule 4). Entry-like declarations (a nested block with a
`variable` slot) that no entry shape covers are listed too.
A name's one MEANING is its one registry row; whether that meaning's wording
is right is the team's review ([field meanings reviewed in batches]), not a
check.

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
EDGE_REGISTRY_NAME = "did_v2_edge_names.json"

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
# A value kind's cell is the field named for the kind (Decided by Jess Haley,
# 2026-12-02 [a quantity cell is named for its kind], which supersedes the role
# field `value`); slot paths below a cell are compared across kinds from this
# prefix ([one type per value slot path]).
KIND_CELL = "<kind cell>"

TYPE, SHAPE, CONSTRAINT = "TYPE", "SHAPE", "CONSTRAINT"

# [one type per value slot path] (Jess Haley, 2026-12-02): "`count` and `ph`
# are decided separately". Until they are, these two paths are reported, not
# failed.
SLOT_TYPES_DECIDED_SEPARATELY = ("<kind cell>.count", "<kind cell>.ph")
# [one type per value slot path] V3 ("`polynomial.value.coefficients` takes
# model_fit's named-entry list, each entry naming its power") is built: the
# entry gains an optional integer `power`, left empty by model fits (Jess Haley,
# 2026-12-11 [a coefficient entry names its power]: "the census's pending list
# empties"). A slot path decided but not yet built is listed here, reported
# and not failed, until it is built.
SLOT_TYPES_PENDING_BUILD = ()

# The decided closed set of `text_kind` markers (Decided by Jess Haley,
# 2026-12-01 [timestamps, entity_type and text_kind],
# did_v2_go_forward_class_audit.md), as `text_kind`'s enum in
# schemas/registry/did_schema_meta.json allows it: without `code_class`, which
# marked only `probe_map_class` (gone with its retiring class, [field meanings
# batch 4a]) and which T22 leaves nothing to mark ([tenets T21 and T22]).
TEXT_KINDS = ("file_path", "file_pattern", "curie", "hash")

# The document every registry row's `decided` tags are read from.
DECISION_DOCUMENT = "did_v2_go_forward_class_audit.md"

# The aspects of a row a decision can settle (the registry's `decided` keys).
ASPECTS = ("name", "meaning", "text_kind", "constraints", "type")

# The aspects of an edge-name row a decision can settle.
EDGE_ASPECTS = ("name", "meaning", "targets")

PROPOSED = "Proposed (not decided)"

# The aspects every field row has, whether or not a decision settled them;
# a row with a `text_kind` has that aspect too. `constraints` is per class
# ([one meaning per name, per-class constraints]) and is listed only where a
# decision settled it.
ROW_ASPECTS = ("name", "meaning", "type")


def row_status(row):
    """The `status` a field row's `decided` implies: each decided aspect with
    the tag of the line that decided it, then every aspect no line decided,
    as Proposed (not decided). A row no decision names is PROPOSED."""
    dec = row.get("decided") or {}
    if not dec:
        return PROPOSED
    have = ROW_ASPECTS + (("text_kind",) if row.get("text_kind") else ())
    done = [f"{a} ([{dec[a].get('tag')}])" for a in ASPECTS if a in dec]
    done += [f"{a} ([{dec[a].get('tag')}])" for a in sorted(dec) if a not in ASPECTS]
    rest = [a for a in ASPECTS if a in have and a not in dec]
    return "Decided: " + ", ".join(done) + (
        f"; {PROPOSED}: " + ", ".join(rest) if rest else "")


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


def load_registry(root=None, name=REGISTRY_NAME):
    """(registry dict or None, why-not). A missing registry is NOT READ, a third
    state; an unreadable one is an instrument failure."""
    p = SP.registry(name, root)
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


def edge_targets(e):
    """The target classes an edge declaration names, sorted
    (`must_refer_to_document_class` is one name or a comma-separated list)."""
    t = e.get("must_refer_to_document_class") or ""
    if isinstance(t, list):
        return sorted(str(x).strip() for x in t if str(x).strip())
    return sorted(x.strip() for x in str(t).split(",") if x.strip())


def edge_decls(classes):
    """{edge name: {declaring class: [target class]}} over the whole tree."""
    out = collections.defaultdict(dict)
    for cn in sorted(classes):
        for e in classes[cn]["json"].get("depends_on") or []:
            if e.get("name"):
                out[e["name"]][cn] = edge_targets(e)
    return dict(out)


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
    """The nested shape of a declaration: its type and, recursively, its slots.
    A choice of value leaves (`"type": ["time", "datetime"]`, [a field may be
    typed as one of two value leaves]) is held as a tuple, so the shape hashes."""
    kids = sorted((k["name"], shape(k)) for k in f.get("fields") or [] if k.get("name"))
    t = f.get("type")
    return (tuple(t) if isinstance(t, list) else t, tuple(kids))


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
# nested slots and entry shapes ([one consistency batch] D3)
# --------------------------------------------------------------------------

def nested_decls(classes):
    """[(class, dotted path, declaration)] for every slot BELOW a top-level
    field of every class's own fields, at any depth (path `class.field.slot`)."""
    out = []

    def walk(cn, fs, prefix):
        for f in fs or []:
            if not f.get("name"):
                continue
            p = f"{prefix}.{f['name']}"
            out.append((cn, p, f))
            walk(cn, f.get("fields"), p)

    for cn in sorted(classes):
        for top in fields_of(classes, cn):
            walk(cn, top.get("fields"), f"{cn}.{top['name']}")
    return out


def nested_census(classes):
    """{slot name: {type: [path]}} over every nested slot, and the names with
    more than one type."""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    rows = nested_decls(classes)
    for _cn, p, f in rows:
        t = f.get("type")
        by[f["name"]][str(tuple(t) if isinstance(t, list) else t)].append(p)
    names = {n: {t: sorted(ps) for t, ps in ts.items()} for n, ts in sorted(by.items())}
    multi = {n: ts for n, ts in names.items() if len(ts) > 1}
    return {"declarations": len(rows), "names": names, "multi_type": multi}


def entry_shape_check(classes, registry):
    """E6 and the entry-shape report: each shape of the registry's
    `entry_shapes` against the declarations (top-level or nested) its
    `declared_at` covers. None when
    the registry has no `entry_shapes` (not measured)."""
    import fnmatch
    spec = (registry or {}).get("entry_shapes") if isinstance(registry, dict) else None
    if not isinstance(spec, dict) or not isinstance(spec.get("shapes"), dict):
        return None
    shapes = spec["shapes"]
    nested = {p: f for _cn, p, f in nested_decls(classes)}
    for cn in classes:       # a top-level field may be an entry (`statement.conditions`)
        for f in fields_of(classes, cn):
            nested.setdefault(f"{cn}.{f['name']}", f)
    kinds = set(value_kinds(classes))
    cells = {}
    for k in kinds:
        for f in fields_of(classes, k):
            if f["name"] == k:
                cells[f"{k}.{k}"] = f
    covered = collections.defaultdict(list)    # path -> [shape]
    out = {"shapes": {}, "extra_slots": [], "double_cover": [], "empty_patterns": [],
           "canonical_slots": {}, "uncovered_entries": []}
    for name, sh in sorted(shapes.items()):
        slots = list(sh.get("slots") or [])
        hits = []
        for pat in sh.get("declared_at") or []:
            if pat == KIND_CELL:
                got = sorted(cells)
            else:
                got = sorted(p for p in nested if fnmatch.fnmatchcase(p, pat))
            if not got:
                out["empty_patterns"].append({"shape": name, "pattern": pat})
            hits.extend(g for g in got if g not in hits)
        for p in hits:
            covered[p].append(name)
            f = cells.get(p) or nested.get(p)
            have = [k["name"] for k in f.get("fields") or [] if k.get("name")]
            extra = [x for x in have if x not in slots]
            if p in cells:
                out["canonical_slots"][p] = extra
            elif extra:
                out["extra_slots"].append({"shape": name, "path": p, "slots": extra})
        out["shapes"][name] = {"slots": len(slots), "declarations": len(hits)}
    out["double_cover"] = [{"path": p, "shapes": s} for p, s in sorted(covered.items())
                           if len(s) > 1]
    out["uncovered_entries"] = sorted(
        p for p, f in nested.items()
        if p not in covered and any(k.get("name") == "variable" for k in f.get("fields") or []))
    out["covered"] = len(covered)
    return out


# --------------------------------------------------------------------------
# the census
# --------------------------------------------------------------------------

def census(classes, registry=None, edge_registry=None):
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
    kind_cells, kinds_without_cell = [], []
    for k in kinds:
        own = [f for f in fields_of(classes, k) if f["name"] == k]
        if own:
            kind_cells.append(k)
            for p, t in slot_leaves(shape(own[0]), KIND_CELL).items():
                slot_types[p][str(t)].append(k)
            continue
        found = False
        for c in chain(classes, k):
            for f in fields_of(classes, c):
                if f["name"] == ROLE_FIELD:
                    found = True
                    for p, t in slot_leaves(shape(f), ROLE_FIELD).items():
                        slot_types[p][str(t)].append(k)
        if not found:
            kinds_without_cell.append(k)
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

    # E3: a name two classes of one chain declare (check_duplicate_field_declarations)
    chain_duplicates = []
    for cn in sorted(classes):
        seen = {}
        for c in reversed(chain(classes, cn)):
            for f in fields_of(classes, c):
                seen.setdefault(f["name"], []).append(c)
        for n, cs in sorted(seen.items()):
            if len(cs) > 1:
                chain_duplicates.append({"class": cn, "name": n, "declared_by": cs})
    # E5: a class file's text_kind against the registry row's. A name only
    # retiring/ classes declare, with no row, has no row to compare with: its
    # row left the registry with its class ([field meanings batch 3] (2),
    # [field meanings batch 4a] (1)); its text_kind is still held to the
    # closed set.
    text_kind_mismatch = []
    rows = (registry or {}).get("names", {}) if isinstance(registry, dict) else {}
    for name, ds in sorted(decls.items()):
        rowless_retiring = name not in rows and bool(ds) and all(
            (classes.get(d["class"]) or {}).get("family") == "retiring" for d in ds)
        for cn in sorted({d["class"] for d in ds}):
            for f in fields_of(classes, cn):
                if f["name"] != name or "text_kind" not in f:
                    continue
                want = (rows.get(name) or {}).get("text_kind")
                if f["text_kind"] not in TEXT_KINDS or (
                        rows and not rowless_retiring and f["text_kind"] != want):
                    text_kind_mismatch.append({"class": cn, "name": name,
                                               "text_kind": f["text_kind"], "registry": want})

    reg = registry_check(decls, registry, classes) if registry is not None else None
    edecls = edge_decls(classes)
    ereg = (edge_registry_check(edecls, set(decls), edge_registry)
            if edge_registry is not None else None)

    return {
        "classes": len(classes), "declarations": sum(len(v) for v in decls.values()),
        "names": len(decls),
        "multi_class_names": sorted(n for n, ds in decls.items()
                                    if len({d["class"] for d in ds}) > 1),
        "decls": decls, "collisions": collisions, "reserved": reserved,
        "kinds": kinds, "role_declarations": len(role),
        "role_types": len({str(d["type"]) for d in role}),
        "role_outside_kinds": role_outside,
        "kind_cells": kind_cells, "kinds_without_cell": kinds_without_cell,
        "shared_slots": shared_slots, "slot_type_conflicts": slot_type_conflicts,
        "directions": dirs, "overlaps": overlaps,
        "edge_names": len(edge_names), "edge_field_names": edge_field,
        "edge_declarations": sum(len(v) for v in edecls.values()),
        "edge_decls": edecls, "edge_registry": ereg,
        "class_field_names": class_field,
        "flattened": flattened, "registry": reg,
        "chain_duplicates": chain_duplicates, "text_kind_mismatch": text_kind_mismatch,
        "nested": nested_census(classes),
        "entry_shapes": entry_shape_check(classes, registry) if registry is not None else None,
    }


def violations(c):
    """The --enforce findings (E1-E6 in the module docstring), as text lines."""
    v = []
    for x in c["collisions"]:
        if x["kind"] in (TYPE, SHAPE):
            v.append(f"E1 {x['kind']} collision: `{x['name']}` ({x['detail']}; "
                     f"{', '.join(x['classes'])})")
    for p, by in c["slot_type_conflicts"].items():
        if p in SLOT_TYPES_DECIDED_SEPARATELY or p in SLOT_TYPES_PENDING_BUILD:
            continue
        v.append(f"E2 value slot `{p}` has more than one type: "
                 + " | ".join(f"{t} ({', '.join(ks)})" for t, ks in sorted(by.items())))
    for x in c["chain_duplicates"]:
        v.append(f"E3 `{x['name']}` is declared twice in the chain of {x['class']}: "
                 f"{', '.join(x['declared_by'])}")
    for x in c["reserved"]:
        v.append(f"E4 `{x['name']}` is an envelope key, declared by {', '.join(x['classes'])}")
    for x in c["text_kind_mismatch"]:
        v.append(f"E5 {x['class']}.{x['name']} text_kind `{x['text_kind']}`, "
                 f"registry row says `{x['registry']}`")
    es = c.get("entry_shapes")
    if es is not None:
        for x in es["extra_slots"]:
            v.append(f"E6 {x['path']} is a `{x['shape']}` and holds slot(s) the shape does "
                     f"not list: {', '.join(x['slots'])}")
        for x in es["double_cover"]:
            v.append(f"E6 {x['path']} is covered by two entry shapes: {', '.join(x['shapes'])}")
        for x in es["empty_patterns"]:
            v.append(f"E6 entry shape `{x['shape']}` pattern `{x['pattern']}` covers no declaration")
    return v


def registry_check(decls, registry, classes=None):
    """The registry's rows against the tree's names. A name only classes in
    retiring/ declare needs no row: a retire class's field names leave the
    registry with it (Jess Haley, 2026-12-11 [field meanings batch 3] (2): "the
    `mock` and `clock` rows leave the field-name registry when `demo` and
    `clock_alignment_configuration` retire"); such a name is listed
    (`retiring_only`, and `retiring_only_without_row` for the ones with no
    row), never missing."""
    rows = registry.get("names") or {}
    retiring_only = []
    if classes:
        retiring_only = sorted(
            n for n, ds in decls.items()
            if ds and all((classes.get(d["class"]) or {}).get("family") == "retiring"
                          for d in ds))
    missing = sorted(n for n in decls if n not in rows and n not in retiring_only)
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
    out = {"rows": len(rows), "missing": missing, "stale": stale,
           "retiring_only": retiring_only,
           "retiring_only_without_row": [n for n in retiring_only if n not in rows],
           "mismatched": mismatched, "statuses": dict(statuses), "open": open_rows,
           "open_text": {n: rows[n]["open"] for n in open_rows}}
    out.update(target_check(rows))
    return out


def _resolver(resolve):
    """(resolve function or None, why-not)."""
    if resolve is not None:
        return resolve, None
    try:
        import decision_citations as DC
        return DC.resolve, None
    except Exception as exc:  # noqa: BLE001 -- reported, never a clean result
        return None, f"decision_citations not importable ({exc})"


def edge_registry_check(edecls, field_names, registry, resolve=None):
    """The edge-name registry against the tree's `depends_on` names. Report-only:
    nothing here renames or retargets an edge."""
    rows = registry.get("names") or {}
    missing = sorted(n for n in edecls if n not in rows)
    stale = sorted(n for n in rows if n not in edecls)
    mismatched = []
    for n, row in sorted(rows.items()):
        if n not in edecls:
            continue
        tree = edecls[n]
        reg_classes = sorted(row.get("classes") or [])
        reg_targets = {c: sorted(t) for c, t in (row.get("must_refer_to") or {}).items()}
        if reg_classes != sorted(tree):
            mismatched.append({"name": n, "what": "classes",
                               "registry": reg_classes, "tree": sorted(tree)})
        for c in sorted(set(tree) | set(reg_targets)):
            if reg_targets.get(c) != tree.get(c):
                mismatched.append({"name": n, "what": f"targets on {c}",
                                   "registry": reg_targets.get(c), "tree": tree.get(c)})
    statuses = collections.Counter(str(r.get("status")) for r in rows.values())
    no_meaning = sorted(n for n, r in rows.items() if not str(r.get("meaning") or "").strip())
    decided = {n: r.get("decided") or {} for n, r in sorted(rows.items()) if r.get("decided")}
    unknown_aspects = sorted((n, a) for n, asp in decided.items() for a in asp
                             if a not in EDGE_ASPECTS)
    uncited = sorted((n, a) for n, asp in decided.items() for a, x in asp.items()
                     if f"[{x.get('tag')}]" not in " ".join(rows[n].get("decision") or []))
    status_mismatch = sorted(n for n, r in rows.items()
                             if bool(r.get("decided")) == (r.get("status") == PROPOSED))
    tags = sorted({(asp.get("tag") or "") for d in decided.values() for asp in d.values()})
    resolve, why = _resolver(resolve)
    resolved, unresolved = None, []
    if resolve is not None:
        resolved = 0
        for t in tags:
            if t and resolve(DECISION_DOCUMENT, t).get("resolved"):
                resolved += 1
            else:
                unresolved.append(t)
    return {"rows": len(rows), "missing": missing, "stale": stale,
            "mismatched": mismatched, "statuses": dict(statuses),
            "field_names": sorted(set(edecls) & set(field_names)),
            "no_meaning": no_meaning, "decided_rows": sorted(decided),
            "unknown_aspects": unknown_aspects, "uncited": uncited,
            "status_mismatch": status_mismatch, "decided_tags": len(tags),
            "tags_resolved": resolved, "tags_unresolved": unresolved, "tags_why": why}


def target_check(rows, resolve=None):
    """The recorded targets and decided aspects of the registry rows. Report-only:
    nothing here renames a field; the class files keep today's names."""
    targets = {n: r["target_name"] for n, r in sorted(rows.items()) if r.get("target_name")}
    text_kinds = {n: r["text_kind"] for n, r in sorted(rows.items()) if r.get("text_kind")}
    by_target = collections.defaultdict(list)
    for n, t in targets.items():
        by_target[t].append(n)
    shared_targets = {t: ns for t, ns in sorted(by_target.items()) if len(ns) > 1}
    target_is_row = sorted((n, t) for n, t in targets.items() if t in rows and t != n)
    unknown_text_kinds = sorted(n for n, k in text_kinds.items() if k not in TEXT_KINDS)
    decided = {n: r.get("decided") or {} for n, r in sorted(rows.items()) if r.get("decided")}
    undecided_target = sorted(n for n in targets if "name" not in decided.get(n, {}))
    undecided_text_kind = sorted(n for n in text_kinds if "text_kind" not in decided.get(n, {}))
    unknown_aspects = sorted((n, a) for n, asp in decided.items() for a in asp if a not in ASPECTS)
    # every decided aspect's tag must be cited in the row's `decision` and
    # resolve to an accepted decision line in DECISION_DOCUMENT
    tags = sorted({(asp.get("tag") or "") for d in decided.values() for asp in d.values()})
    uncited = sorted((n, a) for n, asp in decided.items() for a, x in asp.items()
                     if f"[{x.get('tag')}]" not in " ".join(rows[n].get("decision") or []))
    # the status names exactly the decided aspects and their tags, and lists
    # every other aspect as Proposed (not decided) (operating rule 4)
    status_mismatch = sorted(n for n, r in rows.items() if r.get("status") != row_status(r))
    if resolve is None:
        try:
            import decision_citations as DC
            resolve = DC.resolve
        except Exception as exc:  # noqa: BLE001 -- reported, never a clean result
            resolve, why = None, f"decision_citations not importable ({exc})"
    resolved = None
    unresolved = []
    if resolve is not None:
        resolved = 0
        for t in tags:
            if t and resolve(DECISION_DOCUMENT, t).get("resolved"):
                resolved += 1
            else:
                unresolved.append(t)
        why = None
    return {"targets": targets, "text_kinds": text_kinds,
            "shared_targets": shared_targets, "target_is_row": target_is_row,
            "unknown_text_kinds": unknown_text_kinds,
            "decided_rows": sorted(decided), "undecided_target": undecided_target,
            "undecided_text_kind": undecided_text_kind, "unknown_aspects": unknown_aspects,
            "uncited": uncited, "status_mismatch": status_mismatch,
            "decided_tags": len(tags), "tags_resolved": resolved,
            "tags_unresolved": unresolved, "tags_why": why}


# --------------------------------------------------------------------------
# the report
# --------------------------------------------------------------------------

def report(c, files_read, reg_why, show_classes=False, out=print, edge_reg_why=None):
    out(f"DENOMINATOR: {files_read} class file(s) read from schemas/did_v2, "
        f"{c['classes']} classes, {c['declarations']} top-level field declarations, "
        f"{c['names']} distinct field names")
    out(f"  value kinds {len(c['kinds'])}; classes taking a kind {len(c['directions'])}; "
        f"edge names {c['edge_names']} ({c['edge_declarations']} `depends_on` declarations)")
    if c["registry"] is None:
        out(f"  field-name registry: NOT READ ({reg_why}); registry rows not measured")
    else:
        out(f"  field-name registry: {c['registry']['rows']} row(s) read "
            f"(schemas/registry/{REGISTRY_NAME})")
    if c.get("edge_registry") is None:
        out(f"  edge-name registry: NOT READ ({edge_reg_why or 'not passed'}); "
            f"edge rows not measured")
    else:
        out(f"  edge-name registry: {c['edge_registry']['rows']} row(s) read "
            f"(schemas/registry/{EDGE_REGISTRY_NAME})")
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
    out(f"KIND CELLS (a field named for its kind): {len(c['kind_cells'])} of "
        f"{len(c['kinds'])} value kind(s); with neither a kind cell nor `{ROLE_FIELD}`: "
        f"{len(c['kinds_without_cell'])}"
        + (f" ({', '.join(c['kinds_without_cell'])})" if c["kinds_without_cell"] else ""))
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
        out(f"  names only retiring classes declare: {len(r.get('retiring_only', []))}, "
            f"of them with no row: {len(r.get('retiring_only_without_row', []))}"
            + (f" ({', '.join(r['retiring_only_without_row'])})"
               if r.get("retiring_only_without_row") else ""))
        out(f"  rows naming no tree name: {len(r['stale'])}"
            + (f" ({', '.join(r['stale'])})" if r["stale"] else ""))
        out(f"  rows whose type is not the tree's: {len(r['mismatched'])}")
        for m in r["mismatched"]:
            out(f"    {m['name']}: registry {m['registry']}, tree {' | '.join(m['tree'])}")
        out("  row status: " + ", ".join(f"{k} {v}" for k, v in sorted(r["statuses"].items())))
        out(f"  rows with an open question: {len(r['open'])}")
        for n in r["open"]:
            out(f"    {n}: {r['open_text'][n]}")
        out("")
        out(f"REGISTRY TARGETS (recorded, not built: the class files keep today's names) "
            f"over {r['rows']} row(s)")
        out(f"  rows a decision names: {len(r['decided_rows'])}; decided tags "
            f"{r['decided_tags']}, resolved in {DECISION_DOCUMENT}: "
            + (f"{r['tags_resolved']} of {r['decided_tags']}" if r["tags_resolved"] is not None
               else f"NOT CHECKED ({r['tags_why']})")
            + (f" (unresolved: {', '.join(r['tags_unresolved'])})" if r["tags_unresolved"] else ""))
        out(f"  target names: {len(r['targets'])}")
        for n, t in r["targets"].items():
            out(f"    {n:<20} -> {t}")
        out(f"  text kinds: {len(r['text_kinds'])} (closed set: {', '.join(TEXT_KINDS)})")
        for n, k in r["text_kinds"].items():
            out(f"    {n:<20} {k}" + (f"  (target {r['targets'][n]})" if n in r["targets"] else ""))
        out(f"  a target two or more rows share: {len(r['shared_targets'])}"
            + ("".join(f"\n    {t}: {', '.join(ns)}" for t, ns in r["shared_targets"].items())))
        out(f"  a target that is another row's name: {len(r['target_is_row'])}"
            + ("".join(f"\n    {n} -> {t}" for n, t in r["target_is_row"])))
        out(f"  text kinds outside the closed set: {len(r['unknown_text_kinds'])}"
            + (f" ({', '.join(r['unknown_text_kinds'])})" if r["unknown_text_kinds"] else ""))
        out(f"  targets with no decided name: {len(r['undecided_target'])}"
            + (f" ({', '.join(r['undecided_target'])})" if r["undecided_target"] else "")
            + f"; text kinds with no decided text_kind: {len(r['undecided_text_kind'])}"
            + (f" ({', '.join(r['undecided_text_kind'])})" if r["undecided_text_kind"] else ""))
        out(f"  decided aspects not cited in `decision`: {len(r['uncited'])}; "
            f"unknown aspects: {len(r['unknown_aspects'])}; "
            f"status disagreeing with `decided`: {len(r['status_mismatch'])}"
            + (f" ({', '.join(r['status_mismatch'])})" if r["status_mismatch"] else ""))
    out("")
    if c.get("edge_registry") is None:
        out(f"EDGE REGISTRY: NOT READ ({edge_reg_why or 'not passed'}); "
            f"{c['edge_names']} tree edge name(s), none compared")
    else:
        e = c["edge_registry"]
        out(f"EDGE REGISTRY: {e['rows']} row(s) against {c['edge_names']} tree edge name(s) "
            f"({c['edge_declarations']} declarations, {c['classes']} classes)")
        out(f"  tree edge names with no row: {len(e['missing'])}"
            + (f" ({', '.join(e['missing'])})" if e["missing"] else ""))
        out(f"  rows naming no tree edge: {len(e['stale'])}"
            + (f" ({', '.join(e['stale'])})" if e["stale"] else ""))
        out(f"  target mismatches (classes or must_refer_to not the tree's): "
            f"{len(e['mismatched'])}")
        for m in e["mismatched"]:
            out(f"    {m['name']} {m['what']}: registry {m['registry']}, tree {m['tree']}")
        out(f"  edge names equal to a field name: {len(e['field_names'])} of {c['edge_names']}"
            + (f" ({', '.join(e['field_names'])})" if e["field_names"] else ""))
        out(f"  rows with no meaning: {len(e['no_meaning'])}"
            + (f" ({', '.join(e['no_meaning'])})" if e["no_meaning"] else ""))
        out("  row status: " + ", ".join(f"{k} {v}" for k, v in sorted(e["statuses"].items())))
        out(f"  rows a decision names: {len(e['decided_rows'])}"
            + (f" ({', '.join(e['decided_rows'])})" if e["decided_rows"] else "")
            + f"; decided tags {e['decided_tags']}, resolved in {DECISION_DOCUMENT}: "
            + (f"{e['tags_resolved']} of {e['decided_tags']}" if e["tags_resolved"] is not None
               else f"NOT CHECKED ({e['tags_why']})")
            + (f" (unresolved: {', '.join(e['tags_unresolved'])})" if e["tags_unresolved"] else ""))
        out(f"  decided aspects not cited in `decision`: {len(e['uncited'])}; "
            f"unknown aspects: {len(e['unknown_aspects'])}; "
            f"status disagreeing with `decided`: {len(e['status_mismatch'])}"
            + (f" ({', '.join(e['status_mismatch'])})" if e["status_mismatch"] else ""))
    n = c.get("nested")
    if n is not None:
        out("")
        out(f"NESTED SLOTS: {n['declarations']} declaration(s) below a top-level field, "
            f"{len(n['names'])} distinct slot name(s); with more than one type: "
            f"{len(n['multi_type'])} (reported, not failed)")
        for name, ts in n["multi_type"].items():
            out(f"  {name:<20} " + " | ".join(
                f"{t} x{len(ps)} (e.g. {ps[0]})" for t, ps in sorted(ts.items())))
    es = c.get("entry_shapes")
    out("")
    if es is None:
        out("ENTRY SHAPES: NOT MEASURED (the field-name registry was not read, or holds "
            "no `entry_shapes`)")
    else:
        out(f"ENTRY SHAPES: {len(es['shapes'])} shape(s) named, {es['covered']} declaration(s) "
            f"covered")
        for name, x in es["shapes"].items():
            out(f"  {name:<20} {x['slots']} slot(s), {x['declarations']} declaration(s)")
        out(f"  covered declarations holding a slot their shape does not list: "
            f"{len(es['extra_slots'])}; covered twice: {len(es['double_cover'])}; "
            f"patterns covering nothing: {len(es['empty_patterns'])}")
        out(f"  entry-like declarations (a `variable` slot) no shape covers: "
            f"{len(es['uncovered_entries'])}"
            + (f" ({', '.join(es['uncovered_entries'])})" if es["uncovered_entries"] else ""))
    if show_classes:
        out("")
        out(f"FLATTENED FIELD LIST PER CLASS ({c['classes']} classes; a statement adds "
            f"its kind's `{ROLE_FIELD}`)")
        for cn, names in c["flattened"].items():
            out(f"  {cn}: {', '.join(names) if names else '(none)'}")
    out("")
    out("REPORT: nothing above fails the run; the team decides each open row. The gate is the --enforce line below.")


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
    ap.add_argument("--enforce", action="store_true",
                    help="fail on E1-E6 (see the module docstring)")
    a = ap.parse_args(argv)
    try:
        classes, files_read = load_classes(a.root)
        registry, why = load_registry(a.root)
        edge_registry, edge_why = load_registry(a.root, EDGE_REGISTRY_NAME)
    except CensusError as exc:
        print(f"CENSUS NOT TAKEN: {exc}")
        return 2
    if not classes:
        print(f"CENSUS NOT TAKEN: 0 class files read from {SP.classes_dir(a.root)}")
        return 2
    c = census(classes, registry, edge_registry)
    report(c, files_read, why, show_classes=a.classes, edge_reg_why=edge_why)
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(to_json(c), fh, indent=2, sort_keys=True)
            fh.write("\n")
    v = violations(c)
    print(f"ONE MEANING PER NAME: {len(v)} violation(s) (E1-E6) over {c['names']} name(s), "
          f"{len(c['shared_slots'])} shared value slot path(s), {c['classes']} class chain(s); "
          f"slot paths decided separately, reported not failed: "
          f"{', '.join(p for p in SLOT_TYPES_DECIDED_SEPARATELY if p in c['slot_type_conflicts']) or 'none'}; "
          f"decided, build pending (open question): "
          f"{', '.join(p for p in SLOT_TYPES_PENDING_BUILD if p in c['slot_type_conflicts']) or 'none'}")
    for line in v:
        print("  " + line)
    if a.enforce and v:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
