#!/usr/bin/env python3
"""Validate schemas/did_v2, which is the SOURCE (OPEN_WORK #128, 2026-10-21).

Until 2026-10-21 `tools/build_v_eta.py` rebuilt `schemas/did_v2/` from V_zeta by
replaying ~43 dated sections. The built JSON is now edited directly, and this
tool checks every rule the builder used to guarantee by construction.

A change to a class: edit its JSON under schemas/did_v2/ (its family folder;
tools/schema_paths.py has the layout), add or edit its row in
schemas/registry/did_v2_class_dispositions.json if the class is new, then run
`python3 tools/gates.py`.

TWO KINDS OF THING
------------------
RULES (R1-R23) are checks only. A failure names the file and what is wrong;
the fix is an edit to the JSON.

DERIVED pieces (D1-D6) are copies of a fact held elsewhere, so they are
written, not hand-edited:
  D1  generated/index.json: family, class_version,
      superclasses and path of every class, read from its file, and its
      `disposition` / `disposition_note`, copied from the authored
      registry/did_v2_class_dispositions.json (split out of the index,
      [schema folders by family]).
  D2  generated/term_registry_meta.json: registry/did_v2_term_registry.json,
      with a header, for did2.build.
  D3  directed_relation.relation / undirected_relation.relation /
      clock_alignment.relation binding values: the registry's relation_bindings
      rows of that carrier, in order (clock_alignment's: Jess Haley 2026-10-22
      [clock alignment relation bound]).
  D4  `ndi_mustBeNonEmpty` on depends_on entries: NDI's required-ness from
      generated/did_v2_ndi_ground_truth.json (tools/ndi_required_stamp.py).
  D5  generated/class_disposition_meta.json: every class whose `disposition`
      is `retire` (it lives in did_v2/retiring/), with the classes it is
      replaced by (registry/did_v2_migration_decisions.json
      `decided_targets`, authored) and its `disposition_note`. DID-matlab's did2.build
      refuses to build a listed class (strict mode RetiredClasses, DID-matlab
      #230; Decided by Jess Haley, 2026-10-24 [V2 builder refuses retired],
      did_v2_go_forward_class_audit.md).
  D6  generated/quantity_list_meta.json: every value class, its canonical slots,
      its `source_unit` closed list where one is declared, and every nested
      field that names it as its type (Decided by Jess Haley, 2026-10-27
      [quantity reference type], did_v2_go_forward_class_audit.md; did-schema
      #66, "a derived quantity list ... for tools and the web viewer").
Default mode writes them; --check writes nothing and fails if any differs.
The registry's `strength` column is derived too, by
tools/regen_binding_strengths.py (its own gates step).

The data the rules need that is not in the tree (retired class names, the
rename map, the v1 edge families) is in tools/veta_record.py.

It prints its denominator first (Operating Rule 5).

Usage:  python3 tools/validate_v_eta.py           # write D1-D6, check all
        python3 tools/validate_v_eta.py --check   # write nothing
"""
import argparse
import copy
import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import schema_paths as SP  # noqa: E402

VETA = SP.classes_dir(ROOT)


def _load_module(name, fname):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, fname))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


REC = _load_module("_veta_record", "veta_record.py")
META_FILES = SP.META_FILES

# Files written by something other than json.dump(indent=4): ndi_reserved_keys
# is NDI's file copied verbatim, the term registry copy keeps non-ASCII text.
VERBATIM = {"ndi_reserved_keys.json"}
NON_ASCII = {"term_registry_meta.json", "class_disposition_meta.json",
             "quantity_list_meta.json"}
# [one folder, final classes only] (Jess Haley, 2026-10-29): "no class is
# in_progress"; `in_progress` is refused.
DISPOSITIONS = {"persist", "retire"}
PASSES = {"assertions", "distributive", "context", "nothing"}
# [session placement is its own column] (Jess Haley, 2026-12-11): a yes/no
# column on every relation row, apart from `passes`
PLACES_CHILD = "places_child_in_parent_sessions"
ENTRY_LISTS = ("conditions", "parameters")
# the time_reference families governed by the uniqueness rule (#52, CHANGE 5)
# unique by clock AND referent ([device clocks on one epoch], Jess Haley 2026-10-26)
_CLOCK_AND_REFERENT = ["value.clock", "referent_id"]
# Jess Haley 2026-12-02: [an interaction has one time] makes
# interaction.time_reference_id single and drops its referent_unique_by, and
# [times are linked from the time, not the epoch] drops entity.time_reference_id;
# [a directed relation has one time] (Jess Haley, 2026-12-02) drops the last
# one, directed_relation's: no family carries the rule now.
REFERENT_UNIQUE = {}


def load(p):
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def dumps(obj, ascii_=True):
    return json.dumps(obj, indent=4, ensure_ascii=ascii_) + "\n"


def walk_fields(fields, path=""):
    for f in fields or []:
        p = path + f["name"]
        yield p, f
        yield from walk_fields(f.get("fields"), p + ".")


class Tree:
    """Every class file under schemas/did_v2/ (any depth) and every meta
    registry (registry/ and generated/), read once. `veta` is the class
    folder; the repository root is two levels up."""

    def __init__(self, veta):
        self.veta = veta
        self.root = os.path.dirname(os.path.dirname(os.path.abspath(veta)))
        self.classes = {}      # name -> (family, path, doc)
        self.meta = {}         # basename -> (folder, path, doc)
        self.dupes = []
        self.unreadable = []
        self.misplaced_meta = []
        for p in SP.class_files(self.root):
            base = os.path.basename(p)
            fam = SP.family(p, self.root)
            try:
                d = load(p)
            except (OSError, ValueError) as e:
                self.unreadable.append(f"{p}: {e}")
                continue
            if base in META_FILES or "document_class" not in d:
                self.misplaced_meta.append(p)
                continue
            cn = (d.get("document_class") or {}).get("class_name")
            if cn in self.classes:
                self.dupes.append(cn)
            self.classes[cn] = (fam, p, d)
        for base in sorted(META_FILES):
            p = SP.data_file(base, self.root)
            if not os.path.exists(p):
                continue
            try:
                self.meta[base] = (os.path.basename(os.path.dirname(p)), p, load(p))
            except (OSError, ValueError) as e:
                self.unreadable.append(f"{p}: {e}")

    def path(self, name):
        """registry/ or generated/ path of a data file, in this tree's root."""
        return SP.data_file(name, self.root)

    def doc(self, name):
        return self.classes[name][2]

    def chain(self, name, _seen=None):
        """Every ancestor, nearest first, each once."""
        out = []
        for s in self.doc(name)["document_class"]["superclasses"]:
            s = s["class_name"]
            if s in self.classes and s not in out:
                out.append(s)
                out += [x for x in self.chain(s) if x not in out]
        return out


# ---------------------------------------------------------------------------
# RULES. Each returns (n_checked, [failure, ...]).
# ---------------------------------------------------------------------------

def r1_format(t):
    """Every class file and meta registry is json.dump(indent=4) + newline, so
    a hand edit diffs like a build did."""
    bad, n = [], 0
    files = [p for _, p, _ in t.classes.values()] + [p for _, p, _ in t.meta.values()]
    files += [t.path("index.json"), t.path("did_v2_class_dispositions.json")]
    for p in sorted(files):
        base = os.path.basename(p)
        if base in VERBATIM or not os.path.exists(p):
            continue
        n += 1
        with open(p, encoding="utf-8") as f:
            s = f.read()
        ascii_ = base not in NON_ASCII and base != "did_v2_class_dispositions.json"
        if dumps(json.loads(s), ascii_) != s:
            bad.append(f"{SP.rel(p, t.root)} is not indent-4 json.dump output + newline")
    return n, bad


def r2_identity(t):
    """class_name is the file name; one class per name across the tree;
    schemas/did_v2/ holds class files only, in the decided family folders
    ([schema folders by family]), each family's root class in its own folder
    ([family roots and relation folder]); no basename repeats under schemas/ (the
    siblings read every non-class file by its basename)."""
    bad = [f"unreadable: {u}" for u in t.unreadable]
    bad += [f"{n} is declared twice" for n in t.dupes]
    bad += [f"{SP.rel(p, t.root)} is not a class file; schemas/did_v2/ holds class files only"
            for p in t.misplaced_meta]
    for n, (fam, p, d) in t.classes.items():
        if n is None:
            bad.append(f"{p} has no document_class.class_name")
        elif os.path.basename(p) != n + ".json":
            bad.append(f"{p} declares class_name {n!r}")
    for dirpath, dirnames, filenames in os.walk(t.veta):
        rel = os.path.relpath(dirpath, t.veta).replace(os.sep, "/")
        if rel != "." and rel not in SP.FOLDERS:
            bad.append(f"unexpected directory schemas/did_v2/{rel}/ (the folders are "
                       f"{', '.join(SP.FOLDERS)})")
        for f in filenames:
            if not f.endswith(".json"):
                bad.append(f"schemas/did_v2/{'' if rel == '.' else rel + '/'}{f} is not a class file")
    # [family roots and relation folder]: a family's root class lives in its
    # family folder, and only there.
    for fam in SP.ROOTED_FAMILIES:
        if fam not in t.classes:
            bad.append(f"family {fam}: its root class {fam} has no file; it lives in "
                       f"schemas/did_v2/{fam}/{fam}.json ([family roots and relation folder])")
        elif t.classes[fam][0] != fam:
            bad.append(f"family root {fam} is in {SP.rel(t.classes[fam][1], t.root)}; it "
                       f"lives in schemas/did_v2/{fam}/ ([family roots and relation folder])")
    for name, paths in SP.duplicate_basenames(t.root).items():
        bad.append(f"{name} is held by {len(paths)} files under schemas/: "
                   + ", ".join(SP.rel(p, t.root) for p in paths))
    return len(t.classes), bad


def r3_fields(t, meta):
    """Every field, at any depth, has the meta-schema's required keys and a type
    from its enum; a char-like scalar has a text blank and default."""
    fd = meta["$defs"]["field_definition"]
    required = fd.get("required", [])
    # the type is one name from the enum, or a list of value classes (a
    # choice of value leaves, judged by r19_leaf_choices)
    types = set(fd["properties"]["type"]["anyOf"][0]["enum"])
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        for path, f in walk_fields(d.get("fields")):
            n += 1
            miss = [k for k in required if k not in f]
            if miss:
                bad.append(f"{cn}.{path} lacks {miss}")
            if isinstance(f.get("type"), list):
                pass   # a choice of value leaves: r19_leaf_choices
            elif f.get("type") not in types:
                bad.append(f"{cn}.{path} has type {f.get('type')!r}, not in the meta enum")
            if (f.get("type") in REC._CHARLIKE_BLANK_TYPES and f.get("mustBeScalar", True)
                    and not (isinstance(f.get("blank_value"), str)
                             and isinstance(f.get("default_value"), str))):
                bad.append(f"{cn}.{path} is {f['type']} but its blank/default is not text")
    return n, bad


def r4_references(t):
    """Every superclass and every must_refer_to_document_class (a comma list)
    names a class in the tree."""
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        for s in d["document_class"].get("superclasses", []):
            n += 1
            if s["class_name"] not in t.classes:
                bad.append(f"{cn} names superclass {s['class_name']!r}, not in the tree")
        for e in d.get("depends_on", []):
            for target in filter(None, (e.get("must_refer_to_document_class") or "").split(",")):
                n += 1
                if target.strip() not in t.classes:
                    bad.append(f"{cn}.{e['name']} must refer to {target!r}, not in the tree")
    return n, bad


def r5_retired(t):
    """A class or edge name the builder retired does not come back."""
    bad = [f"{n} is a retired class name (tools/veta_record.py RETIRED_CLASSES)"
           for n in sorted(set(t.classes) & REC.RETIRED_CLASSES)]
    n = 0
    for cn, (_, _, d) in t.classes.items():
        for e in d.get("depends_on", []):
            n += 1
            if e["name"] in REC.RETIRED_EDGES:
                bad.append(f"{cn} declares retired edge {e['name']!r}")
    return len(t.classes) + n, bad


VERSION_LINKS = {"pinned", "current"}

# [one consistency batch] D6 (Jess Haley, 2026-12-27, did_v2_go_forward_class_audit.md:
# "cardinality keys derived one from the other"). The derivation is the
# builder's choice (Waltham-Data-Science/did-schema#670), kept consistent with
# #63 (tests/test_veta.py test_numbered_edge_families_declare_cardinality): a
# repeated edge's requirement is its count, so a `multiple` edge states
# `min_count` and `mustBeNonEmpty` false, and a single edge's `mustBeNonEmpty`
# is its own. DID-matlab's did2.build enforces `min_count` (document.m, the
# min_count check).


def r6_edges(t):
    """T15: a repeated edge has one name, not `name_#` (three v1 tombstone
    families excepted); min_count/max_count only beside `multiple`; a
    `version_link` is `pinned` or `current` ([documents are versioned] (iv)),
    and the edge-name registry's `version_link` lists exactly the pinned ones.
    [one consistency batch] D6: every edge states `multiple`; a `multiple`
    edge, and only one, states `min_count` and `ordered`; and a `multiple`
    edge (or a `name_#` family) states `mustBeNonEmpty` false, its
    `min_count` carrying the requirement (#63)."""
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        for e in d.get("depends_on", []):
            n += 1
            if e["name"].endswith("_#") and e["name"] not in REC.T15_V1_FAMILIES:
                bad.append(f"{cn}.{e['name']} is numbered (T15)")
            if ("min_count" in e or "max_count" in e) and not e.get("multiple") \
                    and not e["name"].endswith("_#"):
                bad.append(f"{cn}.{e['name']} carries min/max_count without `multiple`")
            if not isinstance(e.get("multiple"), bool):
                bad.append(f"{cn}.{e['name']} does not state `multiple` (true or false; D6)")
            elif e["multiple"] and not ("min_count" in e and "ordered" in e):
                bad.append(f"{cn}.{e['name']} is `multiple` and does not state both "
                           f"`min_count` and `ordered` (D6)")
            elif not e["multiple"] and "ordered" in e:
                bad.append(f"{cn}.{e['name']} states `ordered` without `multiple` (D6)")
            if (e.get("multiple") is True or e["name"].endswith("_#")) \
                    and e.get("mustBeNonEmpty") is not False:
                bad.append(f"{cn}.{e['name']} is `multiple` and states mustBeNonEmpty "
                           f"{e.get('mustBeNonEmpty')!r}: a repeated edge's requirement is "
                           f"its min_count, and mustBeNonEmpty is false (D6, #63)")
            # [documents are versioned] (iv): an edge follows its target's
            # current version unless it pins one (a provenance edge)
            if e.get("version_link", "current") not in VERSION_LINKS:
                bad.append(f"{cn}.{e['name']} version_link {e.get('version_link')!r} is not "
                           f"one of {sorted(VERSION_LINKS)}")
    # the edge-name registry's `version_link` mirrors the class files
    reg_path = SP.registry("did_v2_edge_names.json", t.root)
    reg = (None, reg_path, load(reg_path)) if os.path.exists(reg_path) else None
    if reg is None:
        bad.append("did_v2_edge_names.json is missing: its version_link is not checked")
    else:
        pinned = {}
        for cn, (_, _, d) in t.classes.items():
            for e in d.get("depends_on", []):
                if e.get("version_link") == "pinned":
                    pinned.setdefault(e["name"], {})[cn] = "pinned"
        listed = {n: r["version_link"] for n, r in reg[2].get("names", {}).items()
                  if r.get("version_link")}
        if listed != pinned:
            bad.append(f"did_v2_edge_names.json version_link {listed} is not the class files' "
                       f"pinned edges {pinned}")
    return n, bad


def r7_inheritance(t):
    """An inherited edge is not redeclared (audit 2 D12: tighten it with
    `require_inherited`), and `require_inherited` names something inherited
    and not already required."""
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        mine = {e["name"] for e in d.get("depends_on", [])}
        anc = t.chain(cn)
        for s in anc:
            for e in t.doc(s).get("depends_on", []):
                n += 1
                if e["name"] in mine and (cn, e["name"]) not in REC.A2_V1_REDECLARED:
                    bad.append(f"{cn} redeclares {e['name']!r} inherited from {s}")
        if "require_inherited" in d:
            inh = {}
            for s in anc:
                for x in t.doc(s).get("depends_on", []) + t.doc(s).get("fields", []):
                    inh.setdefault(x["name"], x.get("mustBeNonEmpty", False))
            for name in d["require_inherited"]:
                n += 1
                if name not in inh:
                    bad.append(f"{cn}.require_inherited names {name!r}, not inherited")
                elif inh[name]:
                    bad.append(f"{cn}.require_inherited {name!r} is already required")
    return n, bad


def r8_referent_unique(t):
    """The time_reference uniqueness rule (#52) is declared on exactly its
    three families."""
    found = {}
    for cn, (_, _, d) in t.classes.items():
        for e in d.get("depends_on", []):
            if "referent_unique_by" in e:
                found[(cn, e["name"])] = e["referent_unique_by"]
    bad = []
    if found != REFERENT_UNIQUE:
        bad.append(f"referent_unique_by is declared on {sorted(found.items())}, "
                   f"expected {sorted(REFERENT_UNIQUE.items())}")
    return len(found), bad


def r9_bindings(t, meta):
    """A binding sits on an ontology_term, uses only the meta-schema's keys,
    states a strength, and lists its values as {node, name} terms."""
    allowed = set(meta["$defs"]["field_definition"]["properties"]["constraints"]
                  ["properties"]["binding"]["properties"])
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        for path, f in walk_fields(d.get("fields")):
            b = (f.get("constraints") or {}).get("binding")
            if b is None:
                continue
            n += 1
            where = f"{cn}.{path}"
            if f["type"] != "ontology_term":
                bad.append(f"{where} is bound but typed {f['type']!r}")
            extra = set(b) - allowed
            if extra:
                bad.append(f"{where} binding has keys the meta-schema lacks: {sorted(extra)}")
            if b.get("strength") not in ("preferred", "required"):
                bad.append(f"{where} binding strength is {b.get('strength')!r}")
            for v in b.get("values", []):
                if not (isinstance(v, dict) and {"node", "name"} <= set(v)):
                    bad.append(f"{where} binding value {v!r} is not a {{node, name}} term")
    return n, bad


def r10_registry(t, reg):
    """Every relation row says what it `passes` (12.16: no default), and
    whether it places its child in its parent's sessions
    (`places_child_in_parent_sessions`, true or false, no default: Jess Haley,
    2026-12-11 [session placement is its own column]); the contributor roles
    are the CRediT set, each with a node."""
    bad, n = [], 0
    for r in reg.get("relation_bindings", []):
        n += 1
        if r.get("passes") not in PASSES:
            bad.append(f"relation `{r['relation']['name']}` passes {r.get('passes')!r}, "
                       f"not one of {sorted(PASSES)}")
        if not isinstance(r.get(PLACES_CHILD), bool):
            bad.append(f"relation `{r['relation']['name']}` {PLACES_CHILD} is "
                       f"{r.get(PLACES_CHILD)!r}, not true or false")
    roles = next((f for f in t.doc("directed_relation")["fields"] if f["name"] == "roles"), None)
    if roles is None:
        bad.append("directed_relation declares no `roles`")
    else:
        vals = roles["constraints"]["binding"].get("values", [])
        n += len(vals)
        if sorted(v["name"] for v in vals) != sorted(REC.CREDIT_ROLES):
            bad.append("directed_relation.roles values are not the CRediT roles")
        bad += [f"contributor role {v['name']!r} has no node" for v in vals if not v.get("node")]
    return n, bad


def _prefix_index(prefixes):
    ix, clash = {}, []
    for k, e in prefixes.items():
        names = [k] + list(e.get("synonyms", []))
        if "written_as" not in e:
            names.append(e.get("spelling") or k)
        for nm in names:
            old = ix.setdefault(nm.lower(), k)
            if old != k:
                clash.append(f"prefix name {nm!r} names both {old!r} and {k!r}")
    return ix, clash


def r11_curies(t, reg, curie):
    """Prefix spelling (signed 2026-10-19): no two prefix entries share a name,
    and every term node in the classes and the binding registry has a
    registered prefix, written in its entry's spelling."""
    prefixes = curie.get("prefixes", {})
    ix, bad = _prefix_index(prefixes)
    spelled = {e.get("spelling") or k for k, e in prefixes.items() if "written_as" not in e}
    nodes = []

    def scan(x, where):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "node" and isinstance(v, str) and v:
                    nodes.append((where, v))
                else:
                    scan(v, where)
        elif isinstance(x, list):
            for v in x:
                scan(v, where)
    for cn, (_, _, d) in t.classes.items():
        scan(d, cn)
    scan(reg, "binding_registry_meta")
    for where, v in nodes:
        if ":" not in v:
            bad.append(f"{where}: node {v!r} is not a CURIE")
            continue
        p = v.split(":", 1)[0]
        if p.lower() not in ix:
            bad.append(f"{where}: node {v!r} has an unregistered prefix")
        elif p not in spelled:
            bad.append(f"{where}: node {v!r} is not written in its prefix's spelling")
    return len(nodes), bad


def r12_vocabulary_slots(t):
    """`source_unit` is a bound term with a blank-term default (12.19); every
    `variable` of a statement, covariate, condition or method parameter, and
    every dimension's `term`, is a bound term (T8 parity, 2026-10-04; keys ->
    dimensions + covariates, data_body plan AMENDMENT 6, 2026-10-22)."""
    blank = {"node": "", "name": ""}
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        for path, f in walk_fields(d.get("fields")):
            parts = path.split(".")
            b = (f.get("constraints") or {}).get("binding") or {}
            if f["name"] == "source_unit":
                n += 1
                if f["type"] != "ontology_term" or b.get("node_form") != "curie" \
                        or f.get("blank_value") != blank or f.get("default_value") != blank:
                    bad.append(f"{cn}.{path} is not a bound blank-default term")
            if (f["name"] == "variable" and (
                    (cn == "statement" and path == "variable")
                    or (len(parts) > 1 and parts[-2] in ("covariates",) + ENTRY_LISTS))) \
                    or (f["name"] == "term" and len(parts) > 1 and parts[-2] == "dimensions"):
                n += 1
                if f["type"] != "ontology_term" or b.get("node_form") != "curie":
                    bad.append(f"{cn}.{path} is not a bound term")
    return n, bad


def _shape(x):
    if isinstance(x, dict):
        return {k: _shape(v) for k, v in x.items()
                if k not in ("documentation", "mustBeNonEmpty")}
    if isinstance(x, list):
        return [_shape(v) for v in x]
    return x


def r13_one_shape(t):
    """ONE method shape (2026-10-21) and ONE entry (data_body AMENDMENT 3): every
    inline `method` block {term, parameters} and the `method` document's own
    term + parameters are the same shape; every `conditions` and `parameters`
    entry list has the same fields. Documentation and required-ness may differ."""
    blocks, entries = {}, {}
    for cn, (_, _, d) in t.classes.items():
        if cn == "method":
            blocks[cn] = [f for f in d["fields"] if f["name"] in ("term", "parameters")]
        for path, f in walk_fields(d.get("fields")):
            subs = [x["name"] for x in f.get("fields") or []]
            if f["name"] == "method" and f["type"] == "structure" and subs == ["term", "parameters"]:
                blocks[f"{cn}.{path}"] = f["fields"]
            if f["name"] in ENTRY_LISTS and "variable" in subs:
                entries[f"{cn}.{path}"] = f["fields"]
    bad = []
    for label, group in (("method block", blocks), ("entry list", entries)):
        shapes = {}
        for where, x in group.items():
            shapes.setdefault(json.dumps(_shape(x), sort_keys=True), []).append(where)
        if len(shapes) > 1:
            bad.append(f"{len(shapes)} {label} shapes: "
                       + " | ".join(", ".join(v) for v in shapes.values()))
    if "method" not in blocks or len(blocks) < 2:
        bad.append(f"expected the method document and inline method blocks, found {sorted(blocks)}")
    return len(blocks) + len(entries), bad


KIND_CELL = "<kind cell>"   # how a rule's `fields` names the value kind's cell


def kind_cell(cn, d):
    """The value cell class CN declares itself: the field named for the kind
    (Jess Haley, 2026-12-02 [a quantity cell is named for its kind]), or None."""
    return next((f for f in d.get("fields", []) if f["name"] == cn), None)


def r14_values(t):
    """Every direct subclass of `value` declares exactly one value cell, the
    field named for its kind, and no role field `value` ([a quantity cell is
    named for its kind], Jess Haley, 2026-12-02, which supersedes the `value`
    role field of [flat document layout is the target]); no cell carries the
    data-body flag, which `value` declares ([external is declared on value,
    not in the kind cell], 2026-12-03). A value kind is a class of the `value`
    family folder: a class elsewhere that takes `value` directly is not one
    (`receptive_field_calculation`, whose result is always in data bodies, once
    the `receptive_field` kind retired into it: Jess Haley, 2026-12-11
    [receptive field value retires]), as field_name_census.value_kinds reads it."""
    bad, n = [], 0
    for cn, (fam, _, d) in t.classes.items():
        if fam != "value":
            continue
        if any(s["class_name"] == "value" for s in d["document_class"]["superclasses"]):
            n += 1
            k = sum(1 for f in d["fields"] if f["name"] == cn)
            if k != 1:
                bad.append(f"{cn} declares {k} cell(s) named `{cn}`, expected exactly one")
            if any(f["name"] == "value" for f in d["fields"]):
                bad.append(f"{cn} declares the role field `value`; its cell is `{cn}`")
            c = kind_cell(cn, d)
            if c and any(x["name"] in ("external", "data_body") for x in c.get("fields") or []):
                bad.append(f"{cn}.{cn} carries the data-body flag; `value` declares `external`")
    if not any(f["name"] == "external" for f in t.doc("value").get("fields", [])):
        bad.append("`value` declares no `external`")
    return n, bad


def r15_value_sets(reg, root=ROOT):
    """A binding row's closed `values` list (Jess Haley, 2026-10-21): a list of
    {node, name} terms, each the one the term registry holds under that node
    and name; an empty list is legal (nothing admitted yet). A row marked
    `term_valued: false` (its value is data, not a term) names no admissible
    set at all."""
    src = load(SP.registry("did_v2_term_registry.json", root))
    by_node = {(t.get("node") or "").lower(): t for t in src.get("terms", []) if t.get("node")}
    bad, n = [], 0
    for r in reg.get("subject_statement_bindings", []):
        var = (r.get("variable") or {}).get("name", "?")
        if r.get("term_valued") is False:
            sets = [k for k in ("values", "ontology", "root_node", "node_form") if k in r]
            if sets:
                bad.append(f"binding `{var}` is term_valued false but names an admissible set: {sets}")
            continue
        if "values" not in r:
            continue
        if not isinstance(r["values"], list):
            bad.append(f"binding `{var}` values is not a list")
            continue
        seen = set()
        for v in r["values"]:
            n += 1
            if not (isinstance(v, dict) and {"node", "name"} <= set(v)):
                bad.append(f"binding `{var}` value {v!r} is not a {{node, name}} term")
                continue
            t = by_node.get(v["node"].lower())
            if t is None:
                bad.append(f"binding `{var}` value {v['node']} is not in the term registry")
            elif t["name"] != v["name"]:
                bad.append(f"binding `{var}` value {v['node']} is named {v['name']!r}, "
                           f"registered as {t['name']!r}")
            if v["node"].lower() in seen:
                bad.append(f"binding `{var}` lists {v['node']} twice")
            seen.add(v["node"].lower())
    return n, bad


def r23_kind_defining(reg):
    """[kind-defining statements] (Jess Haley, 2026-12-27,
    did_v2_go_forward_class_audit.md): the subject_statement_bindings flag
    `subject_defining` became `kind_defining`, and each flagged row names, in
    `kind_of`, the entity type whose kind it states, by its
    entity_type_bindings handle (organism: Species; device: Equipment Type;
    cell: cell type; culture: culture type; material: material type). A kind
    is one term assertion (T1), so a kind_defining row is a term assertion.
    Refused: a row still spelling `subject_defining`; a row with no boolean
    `kind_defining`; a flagged row with no `kind_of`, or one naming a handle
    entity_type_bindings does not hold, or whose class is not `assertion`; an
    unflagged row with a `kind_of`; and two rows naming one entity type."""
    handles = {r.get("handle") for r in reg.get("entity_type_bindings", [])}
    bad, n, owner = [], 0, {}
    for r in reg.get("subject_statement_bindings", []):
        n += 1
        var = (r.get("variable") or {}).get("name", "?")
        if "subject_defining" in r:
            bad.append(f"binding `{var}` spells `subject_defining`; the flag is `kind_defining`")
        flag = r.get("kind_defining")
        if not isinstance(flag, bool):
            bad.append(f"binding `{var}` has no boolean `kind_defining`")
            continue
        if not flag:
            if "kind_of" in r:
                bad.append(f"binding `{var}` names `kind_of` but is not kind_defining")
            continue
        k = r.get("kind_of")
        if k not in handles:
            bad.append(f"binding `{var}` is kind_defining but its `kind_of` {k!r} "
                       "is not an entity_type_bindings handle")
        elif k in owner:
            bad.append(f"entity type `{k}` has two kind_defining bindings: "
                       f"`{owner[k]}` and `{var}`")
        else:
            owner[k] = var
        if r.get("class") != "assertion" or r.get("value_kind") != "term":
            bad.append(f"binding `{var}` is kind_defining but is not a term assertion")
    return n, bad


VALUE_RULE = "value_inline_or_body"


def _is_blank(x):
    """Nothing filled: None, empty text, an empty list or structure, or a
    structure / list whose every leaf is blank ({node: '', name: ''} is a blank
    term). False and 0 are values, not blanks."""
    if x is None:
        return True
    if isinstance(x, str):
        return x == ""
    if isinstance(x, dict):
        return all(_is_blank(v) for v in x.values())
    if isinstance(x, list):
        return all(_is_blank(v) for v in x)
    return False


def _has_edge(doc, name):
    for e in doc.get("depends_on") or []:
        if e.get("name") == name and not _is_blank(e.get("document_id", e.get("value"))):
            return True
    return False


def _value_named_in_gaps(gaps, cell="value"):
    """True when a gap (a {field, reason} the run's migration report lists for
    the document, with a reason) names the value cell CELL or a field within
    it: `<cell>`, `<cell>.<field>...`, `<cell>(k)...` (and, on a nested
    document, `<block>.<cell>...`)."""
    path = re.compile(r"^(?:[A-Za-z]\w*\.)?" + re.escape(cell) + r"(?:$|[.(])")
    entries = gaps or []
    if isinstance(entries, dict):
        entries = [entries]
    for e in entries:
        if not isinstance(e, dict):
            continue
        field, reason = e.get("field"), e.get("reason")
        if (isinstance(field, str) and isinstance(reason, str) and reason.strip()
                and path.match(field.strip())):
            return True
    return False


def value_inline_or_body(doc, gaps=None, cell="value"):
    """THE DOCUMENT CHECK for rule `value_inline_or_body` (Jess Haley,
    2026-10-21, signed; data_body AMENDMENT 5 and its clarification): a value
    document is inline (its `value` filled) or in data bodies (`data_body`
    true), never neither -- or, for a statement, takes its value from a shared
    value document through a non-empty `value_id` edge. DOC is the document's
    properties as a dict; `value` and `data_body` are read at the top level,
    edges from `depends_on` ({name, document_id} or {name, value}). Returns a
    list of failures (empty when the document passes). The enforcing
    validator is DID-matlab's; this is the reference statement of the rule
    that the tests pin.

    A blank `value` that a gap names -- the value or a field within it,
    `<block>.value...` -- also passes: the source never stated it (Jess Haley,
    2026-10-31, did_v2_go_forward_class_audit.md [formulation amount needs
    info]). GAPS is the list of {field, reason} the run's migration report
    lists for this document ([gap accepted when the report lists it], Jess
    Haley, 2026-11-01: the document no longer carries them, `base.needs_info`
    being dropped by [migration record]); none given, none are listed."""
    if doc.get("external") is True or _has_edge(doc, "value_id"):
        return []
    if _is_blank(doc.get(cell)) and not _value_named_in_gaps(gaps, cell):
        return [(f"rule {VALUE_RULE}: the cell `{cell}` is empty, `external` is not true "
                 "and there is no `value_id` edge -- the value is nowhere")]
    return []


def r16_value_inline_or_body(t):
    """data_body AMENDMENT 5 (2026-10-21): `value` declares the rule
    `value_inline_or_body` over `value`, `data_body` and `value_id`, and NO class under
    `value` makes its inline `value` required -- the rule replaces the
    per-class `mustBeNonEmpty`, and a required inline value would refuse every
    body-backed document of that class."""
    bad = []
    rules = {r["name"]: r for r in t.doc("value").get("rules", [])}
    r = rules.get(VALUE_RULE)
    if r is None:
        bad.append(f"value declares no rule {VALUE_RULE!r}")
    elif sorted(r["fields"]) != sorted([KIND_CELL, "external", "value_id"]):
        bad.append(f"rule {VALUE_RULE} covers {r['fields']}, expected "
                   f"{KIND_CELL}, external, value_id")
    n = 1
    for cn, (_, _, d) in t.classes.items():
        if cn == "value" or "value" not in t.chain(cn):
            continue
        for f in d.get("fields", []):
            if f["name"] == cn:
                n += 1
                if f.get("mustBeNonEmpty"):
                    bad.append(f"{cn}.{cn} is mustBeNonEmpty; rule {VALUE_RULE} on the kind "
                               "cell replaces it (set it false)")
    return n, bad


# R17 (one fit entry) is retired: Decided by Jess Haley, 2026-12-11 [model fit drops
# field paths] (did_v2_go_forward_class_audit.md): `model_fit` drops `input_field` and
# `output_field`, and validate_v_eta drops the rule that required every fit block to
# begin with them. The number R17 is not reused.


# The slots of a quantity cell that are not canonicals (T14, source_unit plan,
# time_reference CHANGE 7).
# `source_numeric` is `source_value` renamed (did_v2_numeric_shape_plan.md [one shape
# for measured numbers], Jess Haley 2026-11-17). `source_text` is the datetime cell's
# raw text, its `source_value` until [three renames finished] (Jess Haley, 2026-12-28,
# did_v2_go_forward_class_audit.md): the last `source_value`, so the old name is gone.
# `aggregate` and `statistics` say what the value is and what is reported beside it
# (Decided by Jess Haley, 2026-12-27 [a value carries its statistics],
# did_v2_go_forward_class_audit.md).
_NOT_CANONICAL = ("source_unit", "source_text", "source_numeric", "approximate", "tolerance",
                  "aggregate", "statistics")


def value_cells(t):
    """{value class: its own cell}, for every class under `value` that
    declares a cell (the field named for the kind) with fields of its own."""
    out = {}
    for cn, (_, _, d) in t.classes.items():
        if cn == "value" or "value" not in t.chain(cn):
            continue
        f = kind_cell(cn, d)
        if f is not None and f.get("fields"):
            out[cn] = f
    return out


def quantity_references(t, cells):
    """Every field, at any depth, whose type names a value class, except a value
    class's own `value` cell: (class, path, value class, field)."""
    refs = []
    for cn, (_, _, d) in t.classes.items():
        for path, f in walk_fields(d.get("fields")):
            if isinstance(f.get("type"), list):
                continue   # a choice of value leaves: r19_leaf_choices
            if f.get("type") in cells and not (cn == f["type"] and path == cn):
                refs.append((cn, path, f["type"], f))
    return refs


def r18_quantity_references(t):
    """[quantity reference type] (Jess Haley, 2026-10-27; did-schema #66): a
    nested quantity names its value class as its `type` and the validators
    expand that class's cell (DID-matlab did2.schema.cache, d121479b). A nested
    field that still carries its own `fields` must be that cell exactly
    (documentation aside), so a copy can never drift from its class."""
    cells = value_cells(t)
    bad, n = [], 0
    for cn, path, vc, f in quantity_references(t, cells):
        n += 1
        if f.get("fields") and _strip_docs(f["fields"]) != _strip_docs(cells[vc]["fields"]):
            bad.append(f"{cn}.{path} names {vc} but its own `fields` differ from "
                       f"{vc}'s cell; drop them (the cell is read from {vc})")
    if not cells:
        bad.append("no value class declares a cell named for its kind")
    return n, bad


def leaf_tag(t, leaf, cell):
    """The slot that says a cell is LEAF: its first `canonical` field, else the
    first field its cell requires, else its first field (DID-matlab
    did2.schema.cache leafTag)."""
    d = t.classes[leaf][2]
    canon = d.get("canonical") or []
    if canon:
        return canon[0]["field"]
    for f in cell["fields"]:
        if f.get("mustBeNonEmpty") is True:
            return f["name"]
    return cell["fields"][0]["name"]


def r19_leaf_choices(t):
    """[a field may be typed as one of two value leaves] (Jess Haley,
    2026-12-03; did-schema #306): a field whose `type` is a list names two or
    more distinct value classes, each with a `value` cell; it declares no
    `fields`; a name two of the leaves declare is declared identically
    (documentation aside); each leaf's tag slot is its own and no other leaf
    declares it. DID-matlab's did2.schema.cache (expandLeafChoice) refuses the
    same schemas."""
    cells = value_cells(t)
    bad, n = [], 0
    for cn, (_, _, d) in t.classes.items():
        for path, f in walk_fields(d.get("fields")):
            leaves = f.get("type")
            if not isinstance(leaves, list):
                continue
            n += 1
            where = f"{cn}.{path}"
            if len(leaves) < 2 or len(set(leaves)) != len(leaves):
                bad.append(f"{where}: a list type names two or more different value classes")
                continue
            missing = [x for x in leaves if x not in cells]
            if missing:
                bad.append(f"{where}: {missing} in its type is not a value class with a cell")
                continue
            if f.get("fields"):
                bad.append(f"{where}: a choice of leaves declares no `fields` (they are the leaves')")
            seen, tags, names = {}, [], {}
            for leaf in leaves:
                names[leaf] = [x["name"] for x in cells[leaf]["fields"]]
                for x in cells[leaf]["fields"]:
                    if x["name"] in seen and _strip_docs(seen[x["name"]]) != _strip_docs(x):
                        bad.append(f"{where}: {x['name']!r} is declared differently by {leaves}")
                    seen.setdefault(x["name"], x)
                tags.append(leaf_tag(t, leaf, cells[leaf]))
            for leaf, tag in zip(leaves, tags):
                others = [o for o in leaves if o != leaf and tag in names[o]]
                if others or tags.count(tag) > 1:
                    bad.append(f"{where}: {leaf}'s tag {tag!r} does not tell it apart from {others}")
    return n, bad



# ---------------------------------------------------------------------------
# R21 one blank per type (Jess Haley, 2026-12-27 [one consistency batch] D5,
# did_v2_go_forward_class_audit.md: "one blank per type checked by
# `validate_v_eta`"). Which blank each type takes is Proposed (not decided):
# the type's own empty value, `[]` for every list, the empty term for an
# ontology term, `{}` for a block (a structure, a value cell, a choice of
# leaves). A field whose blank differs today is listed in BLANK_PENDING with
# the blank it has: changing it changes what DID-matlab writes into a blank
# document (cache.m buildBlockFromEntries) and what its NonVacuousFields check
# reads as blank (holdsOnlyBlanks compares a value with `blank_value`), so each
# waits for the team (and DID-matlab where it reads it). The list may only
# shrink: an entry that conforms, has another blank, or names no field fails.
# ---------------------------------------------------------------------------

SCALAR_BLANKS = {"char": "", "did_uid": "", "timestamp": "", "number_or_text": "",
                 "boolean": False, "double": 0.0, "integer": 0}
TERM_BLANK = {"node": "", "name": ""}


def canonical_blank(f):
    """The one blank a field of this type and scalarity takes (R21)."""
    t = f.get("type")
    if t == "ontology_term":
        return TERM_BLANK
    if f.get("mustBeScalar") is False:
        return []
    if isinstance(t, str) and t in SCALAR_BLANKS:
        return SCALAR_BLANKS[t]
    return {}


def _same_blank(a, b):
    """Equal as JSON and of one Python type, so 0 is not 0.0 and False is not 0."""
    return type(a) is type(b) and json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


BLANK_PENDING = {
    # double_left_empty: a double metric whose blank is [] (39):
    #   NonVacuousFields (DID-matlab cache.m holdsOnlyBlanks) treats a value
    #   equal to blank_value as blank, so 0.0 here would make a stored 0.0 read
    #   as not stated. Which blank a metric has is the team's.
    'contrast_tuning_calculation.contrast_tuning.interpolated_values.half_maximum_below': [],
    'contrast_tuning_calculation.contrast_tuning.model_fit.metrics.half_maximum_below': [],
    'contrast_tuning_calculation.contrast_tuning.model_fit.metrics.preferred_value': [],
    'contrast_tuning_calculation.contrast_tuning.model_fit.metrics.relative_max_gain': [],
    'contrast_tuning_calculation.contrast_tuning.model_fit.metrics.saturation_index': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.interpolated_values.full_width_half_height': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.interpolated_values.half_maximum_below': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.direction_preference': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.direction_preferred_null_ratio': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.direction_preferred_null_ratio_rectified': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.half_width_at_half_maximum': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.orientation_preference': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.orientation_preferred_orthogonal_ratio': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.metrics.orientation_preferred_orthogonal_ratio_rectified': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.interpolated_values.bandwidth': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.interpolated_values.half_maximum_above': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.interpolated_values.half_maximum_below': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.interpolated_values.high_pass_index': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.interpolated_values.low_pass_index': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.interpolated_values.preferred_value': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.model_fit.metrics.bandwidth': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.model_fit.metrics.half_maximum_above': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.model_fit.metrics.half_maximum_below': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.model_fit.metrics.preferred_value': [],
    'speed_tuning_calculation.speed_tuning.model_fit.metrics.nested_f_test_p': [],
    'speed_tuning_calculation.speed_tuning.model_fit.metrics.partial_r2': [],
    'speed_tuning_calculation.speed_tuning.model_fit.metrics.spatial_frequency_preference': [],
    'speed_tuning_calculation.speed_tuning.model_fit.metrics.speed_tuning_index': [],
    'speed_tuning_calculation.speed_tuning.model_fit.metrics.temporal_frequency_preference': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.interpolated_values.bandwidth': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.interpolated_values.half_maximum_above': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.interpolated_values.half_maximum_below': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.interpolated_values.high_pass_index': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.interpolated_values.low_pass_index': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.interpolated_values.preferred_value': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.model_fit.metrics.bandwidth': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.model_fit.metrics.half_maximum_above': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.model_fit.metrics.half_maximum_below': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.model_fit.metrics.preferred_value': [],
    # integer_sentinel: an integer whose blank says something: -1 (no key, no
    #   order), 1 (a document's first version), [] (no harmonic, no power).
    'contrast_sensitivity_calculation.contrast_sensitivity.harmonic': [],
    'data.covariates.key': -1,
    'directed_relation.order': -1,
    'document.version': 1,
    'model_fit.model_fit.coefficients.power': [],
    #   The six tuning calculators' copies of model_fit's `power` (R22, [the
    #   shared fit entry]) carry model_fit's blank, and leave with it.
    'contrast_sensitivity_calculation.contrast_sensitivity.model_fit.coefficients.power': [],
    'contrast_tuning_calculation.contrast_tuning.model_fit.coefficients.power': [],
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.coefficients.power': [],
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.model_fit.coefficients.power': [],
    'speed_tuning_calculation.speed_tuning.model_fit.coefficients.power': [],
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.model_fit.coefficients.power': [],
    'polynomial.polynomial.coefficients.power': [],
    'tuning_curve.tuning_curve.harmonic': [],
    # integer_array_zero: a statistic entry's `count`, an array with blank 0.
    'acceleration.acceleration.statistics.count': 0,
    'angle.angle.statistics.count': 0,
    'angular_velocity.angular_velocity.statistics.count': 0,
    'area.area.statistics.count': 0,
    'capacitance.capacitance.statistics.count': 0,
    'charge.charge.statistics.count': 0,
    'concentration.concentration.statistics.count': 0,
    'conductance.conductance.statistics.count': 0,
    'count.count.statistics.count': 0,
    'contrast_sensitivity_calculation.contrast_sensitivity.model_fit.coefficients.statistics.count': 0,
    'contrast_tuning_calculation.contrast_tuning.model_fit.coefficients.statistics.count': 0,
    'current.current.statistics.count': 0,
    'energy.energy.statistics.count': 0,
    'force.force.statistics.count': 0,
    'fraction.fraction.statistics.count': 0,
    'frequency.frequency.statistics.count': 0,
    'gain.gain.statistics.count': 0,
    'humidity.humidity.statistics.count': 0,
    'intensity.intensity.statistics.count': 0,
    'irradiance.irradiance.statistics.count': 0,
    'length.length.statistics.count': 0,
    'mass.mass.statistics.count': 0,
    'model_fit.model_fit.coefficients.statistics.count': 0,
    'orientation_direction_tuning_calculation.orientation_direction_tuning.model_fit.coefficients.statistics.count': 0,
    'ph.ph.statistics.count': 0,
    'polynomial.polynomial.coefficients.statistics.count': 0,
    'power.power.statistics.count': 0,
    'pressure.pressure.statistics.count': 0,
    'resistance.resistance.statistics.count': 0,
    'score.score.statistics.count': 0,
    'spatial_frequency_tuning_calculation.spatial_frequency_tuning.model_fit.coefficients.statistics.count': 0,
    'speed_tuning_calculation.speed_tuning.model_fit.coefficients.statistics.count': 0,
    'substance_amount.substance_amount.statistics.count': 0,
    'temperature.temperature.statistics.count': 0,
    'temporal_frequency_tuning_calculation.temporal_frequency_tuning.model_fit.coefficients.statistics.count': 0,
    'time.time.statistics.count': 0,
    'velocity.velocity.statistics.count': 0,
    'voltage.voltage.statistics.count': 0,
    'volume.volume.statistics.count': 0,
    # boolean_unknown: a flag whose blank is null (not stated), not false.
    'contrast_sensitivity_calculation.contrast_sensitivity.significance.modulated_response': None,
    # cell_list_braces: a kind cell declared as a list (mustBeScalar false) with
    #   the blank of one cell.
    'datetime.datetime': {},
    'label.label': {},
    'polynomial.polynomial': {},
    'position.position': {},
    # nested_quantity_number: a nested quantity (a field typed by a value kind)
    #   whose blank is the number 0.0, not a cell.
    'chemical.chemical.concentration': 0.0,
    'dose.dose.count': 0.0,
    'dose.dose.ingredients.count': 0.0,
    'dose.dose.ingredients.mass': 0.0,
    'dose.dose.ingredients.substance_amount': 0.0,
    'dose.dose.ingredients.volume': 0.0,
    'dose.dose.mass': 0.0,
    'dose.dose.substance_amount': 0.0,
    'dose.dose.volume': 0.0,
    'formulation.formulation.ingredients.concentration': 0.0,
    'formulation.formulation.ingredients.count': 0.0,
    'formulation.formulation.ingredients.mass': 0.0,
    'formulation.formulation.ingredients.substance_amount': 0.0,
    'formulation.formulation.ingredients.volume': 0.0,
    'formulation.formulation.osmolarity': 0.0,
    'formulation.formulation.ph': 0.0,
    'time_reference.clock_tolerance': 0.0,
    # nested_time_full_cell: a nested time whose blank is a whole cell of blanks.
    'directed_relation.time_reference.clock_tolerance': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'directed_relation.time_reference.repeat.gap': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'directed_relation.time_reference.repeat.period': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'interaction.time_reference.clock_tolerance': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'interaction.time_reference.repeat.gap': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'interaction.time_reference.repeat.period': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'time_reference.repeat.gap': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
    'time_reference.repeat.period': {"seconds": 0.0, "source_unit": {"node": "", "name": ""}, "source_numeric": 0.0, "approximate": False, "tolerance": {}},
}


def r21_one_blank_per_type(t, pending=None):
    """[one consistency batch] D5: every field's `blank_value` is its type's
    one blank (canonical_blank), or is listed in BLANK_PENDING with the blank
    it has."""
    pending = BLANK_PENDING if pending is None else pending
    bad, n, seen = [], 0, set()
    for cn, (_, _, d) in sorted(t.classes.items()):
        for p, f in walk_fields(d.get("fields")):
            n += 1
            path = f"{cn}.{p}"
            want, have = canonical_blank(f), f.get("blank_value")
            if path in pending:
                seen.add(path)
                if _same_blank(have, want):
                    bad.append(f"{path} now has its type's blank {json.dumps(want)}: "
                               f"remove it from BLANK_PENDING")
                elif not _same_blank(have, pending[path]):
                    bad.append(f"{path} blank {json.dumps(have)} is neither its type's "
                               f"{json.dumps(want)} nor BLANK_PENDING's "
                               f"{json.dumps(pending[path])}")
            elif not _same_blank(have, want):
                bad.append(f"{path} ({f.get('type')}, mustBeScalar "
                           f"{f.get('mustBeScalar')}) blank {json.dumps(have)}: one blank per "
                           f"type is {json.dumps(want)} (R21)")
    for path in sorted(set(pending) - seen):
        bad.append(f"BLANK_PENDING names {path}, which is no field: remove it")
    return n, bad


def _strip_docs(x):
    if isinstance(x, dict):
        return {k: _strip_docs(v) for k, v in x.items() if k != "documentation"}
    if isinstance(x, list):
        return [_strip_docs(v) for v in x]
    return x


# ---------------------------------------------------------------------------
# R22 the shared fit entry (Decided by Jess Haley, 2026-12-29 [the shared fit
# entry], did_v2_go_forward_class_audit.md; [one consistency batch] D4). The six
# tuning calculators each declare their fits as a `model_fit` list whose entry
# is ONE shape: `model_fit`'s own fields (value/model_fit.json, coefficients
# with `power`), then the optional `response_transform` and `conditions`, then
# the calculator's own `metrics`. Each calculator keeps its own copy (DID-matlab
# reads the class file it builds), so the copies are checked here: the
# model_fit fields equal model_fit.json's, documentation included; the shared
# additions and the list field itself are equal in all six (the list field's
# documentation and its `metrics` are each calculator's own). A class outside
# the list that declares a `model_fit` field fails too, so a seventh copy
# cannot drift unseen.
# ---------------------------------------------------------------------------

SHARED_FIT_CALCULATORS = (
    "contrast_sensitivity_calculation", "contrast_tuning_calculation",
    "orientation_direction_tuning_calculation", "spatial_frequency_tuning_calculation",
    "speed_tuning_calculation", "temporal_frequency_tuning_calculation",
)
SHARED_FIT_ADDED = ("response_transform", "conditions")


def _cell_fields(d):
    """The fields of a class's own cell (its one top-level structure field)."""
    top = d.get("fields") or []
    return top[0].get("fields") or [] if len(top) == 1 else []


def r22_shared_fit_entry(t):
    bad, n = [], 0
    if "model_fit" not in t.classes:
        return 0, ["model_fit is not in the tree: the shared fit entry has no source"]
    base = _cell_fields(t.doc("model_fit"))
    base_names = [f.get("name") for f in base]
    want = base_names + list(SHARED_FIT_ADDED) + ["metrics"]
    first = {}   # name -> (class, declaration) of the first copy read
    for cn, (_, _, d) in sorted(t.classes.items()):
        if cn == "model_fit":
            continue
        mf = [f for f in _cell_fields(d) if f.get("name") == "model_fit"]
        if mf and cn not in SHARED_FIT_CALCULATORS:
            bad.append(f"{cn} declares a model_fit field but is not in "
                       f"SHARED_FIT_CALCULATORS: add it, or name the field otherwise")
    for cn in SHARED_FIT_CALCULATORS:
        if cn not in t.classes:
            bad.append(f"{cn} (SHARED_FIT_CALCULATORS) is not in the tree")
            continue
        mf = [f for f in _cell_fields(t.doc(cn)) if f.get("name") == "model_fit"]
        if len(mf) != 1:
            bad.append(f"{cn}: {len(mf)} model_fit field(s), want 1")
            continue
        n += 1
        mf = mf[0]
        fields = mf.get("fields") or []
        names = [f.get("name") for f in fields]
        if names != want:
            bad.append(f"{cn}.model_fit fields {names}: the shared fit entry is {want}")
            continue
        by = dict(zip(names, fields))
        for b in base:
            if by[b["name"]] != b:
                bad.append(f"{cn}.model_fit.{b['name']} differs from model_fit's "
                           f"(value/model_fit.json): copy it exactly")
        m = by["metrics"]
        if m.get("type") != "structure" or not m.get("fields"):
            bad.append(f"{cn}.model_fit.metrics is not a structure with fields")
        shell = {k: v for k, v in mf.items() if k not in ("documentation", "fields")}
        for key, decl in [("(the list field)", shell)] + [(a, by[a]) for a in SHARED_FIT_ADDED]:
            if key not in first:
                first[key] = (cn, decl)
            elif decl != first[key][1]:
                bad.append(f"{cn}.model_fit {key} differs from {first[key][0]}'s: the "
                           f"shared fit entry is declared identically on every calculator")
    return n, bad


RULES = [
    ("R1 canonical JSON layout", lambda c: r1_format(c["tree"])),
    ("R2 one class per name, named as its file", lambda c: r2_identity(c["tree"])),
    ("R3 field definitions", lambda c: r3_fields(c["tree"], c["meta"])),
    ("R4 superclasses and edge targets resolve", lambda c: r4_references(c["tree"])),
    ("R5 retired names stay retired", lambda c: r5_retired(c["tree"])),
    ("R6 edge names (T15) and cardinality", lambda c: r6_edges(c["tree"])),
    ("R7 inherited edges (audit 2 D12)", lambda c: r7_inheritance(c["tree"])),
    ("R8 the time_reference uniqueness rule (#52)", lambda c: r8_referent_unique(c["tree"])),
    ("R9 bindings", lambda c: r9_bindings(c["tree"], c["meta"])),
    ("R10 relation `passes`, session placement and contributor roles", lambda c: r10_registry(c["tree"], c["reg"])),
    ("R11 CURIE prefix spelling", lambda c: r11_curies(c["tree"], c["reg"], c["curie"])),
    ("R12 source_unit and variable are bound terms", lambda c: r12_vocabulary_slots(c["tree"])),
    ("R13 one method shape, one entry", lambda c: r13_one_shape(c["tree"])),
    ("R14 one kind cell per value class, named for its kind", lambda c: r14_values(c["tree"])),
    ("R15 closed value sets are registered terms", lambda c: r15_value_sets(c["reg"], c["tree"].root)),
    ("R16 a value is inline or in bodies (value_inline_or_body)",
     lambda c: r16_value_inline_or_body(c["tree"])),
    ("R18 a nested quantity names its value class", lambda c: r18_quantity_references(c["tree"])),
    ("R19 a choice of value leaves can be told apart", lambda c: r19_leaf_choices(c["tree"])),
    ("R20 the layout key is gone", lambda c: r20_layout_key(c["meta"])),
    ("R21 one blank per type", lambda c: r21_one_blank_per_type(c["tree"])),
    ("R22 the shared fit entry", lambda c: r22_shared_fit_entry(c["tree"])),
    ("R23 kind_defining bindings name their entity type", lambda c: r23_kind_defining(c["reg"])),
]

def r20_layout_key(meta):
    """[no nested v2; layout switch is temporary] (Jess Haley, 2026-12-01;
    did_v2_go_forward_class_audit.md): every v2 document is flat, and the
    switch window's `layout` key ([layout key is flat or absent], 2026-12-02)
    is removed with the code that wrote nested v2 (did-schema #414). A
    `layout` key in registry/did_schema_meta.json, with any value, is
    refused."""
    if "layout" not in meta:
        return 1, []
    msg = (f"did_schema_meta.json: \"layout\" is {meta['layout']!r}; the key is "
           f"gone: every v2 document is flat ([no nested v2; layout switch is temporary])")
    return 1, [msg]



# ---------------------------------------------------------------------------
# DERIVED. Each returns {abs path: new text} for the files it would write.
# ---------------------------------------------------------------------------

# generated/index.json's header. Written by D1 like the rest of the file, so
# generated/ holds nothing authored ([schema folders by family]).
INDEX_HEADER = {
    "set_version": "did_v2",
    "schema_version_value": "did_v2",
    "based_on": "V_zeta",
    "legacy_schema_version_values": ["did_v1", "V_zeta"],
    "notes": ("GENERATED by tools/validate_v_eta.py (D1); do not edit. One row per class "
              "file under schemas/did_v2/ (its family is its folder: `core` at the top, then "
              "value/, calculation/, data_body/, time_reference/, and retiring/ for the retire "
              "classes) and per meta registry under schemas/registry/ and schemas/generated/. "
              "`disposition` and `disposition_note` are copied from the authored "
              "schemas/registry/did_v2_class_dispositions.json; every other field is read from "
              "the class file. did_v2: bare-identity entities (one `entity` class with a bound "
              "type, 2026-10-08), statements by composition (a direction plus a value kind), "
              "relations as documents (directed_relation / undirected_relation), values inline "
              "or in the two data bodies (sampled_body, opaque_body), and a hard-validated "
              "binding registry. Supersedes V_zeta. See did_v2_tenets.md."),
}


def d1_index(t):
    """generated/index.json. Every field is derived: the class fields from
    each class file, `disposition` / `disposition_note` from the authored
    registry/did_v2_class_dispositions.json. A meta registry is listed with
    its registry/ or generated/ path, so the viewer can find it."""
    p = t.path("index.json")
    disp_src = load(t.path("did_v2_class_dispositions.json")).get("classes", {})
    bad, schemas = [], []
    for base in sorted(t.meta):
        _, mp, _ = t.meta[base]
        schemas.append({"class_name": base[:-5], "family": None,
                        "class_version": None,
                        "superclasses": [], "path": SP.rel(mp, t.root),
                        "is_meta": True, "disposition": "persist"})
    for name in sorted(t.classes, key=lambda n: (n is None, n or "")):
        fam, f, d = t.classes[name]
        dc = d["document_class"]
        prev = disp_src.get(dc["class_name"], {})
        disp = prev.get("disposition")
        if disp not in DISPOSITIONS:
            bad.append(f"did_v2_class_dispositions.json: {dc['class_name']} needs a `disposition`, "
                       f"one of {sorted(DISPOSITIONS)} (it is data: add it by hand)")
        elif (disp == "retire") != (fam == SP.RETIRING):
            bad.append(f"{dc['class_name']}: disposition {disp!r} but its file is in "
                       f"{SP.rel(f, t.root)}; a retire class lives in schemas/did_v2/"
                       f"{SP.RETIRING}/ and only there ([schema folders by family])")
        e = {"class_name": dc["class_name"], "family": fam,
             "class_version": dc["class_version"],
             "superclasses": [s["class_name"] for s in dc["superclasses"]],
             "path": SP.rel(f, t.root), "disposition": disp}
        if "disposition_note" in prev:
            e["disposition_note"] = prev["disposition_note"]
        schemas.append(e)
    for extra in sorted(set(disp_src) - set(t.classes)):
        bad.append(f"did_v2_class_dispositions.json: {extra} names no class file")
    schemas.sort(key=lambda e: (0 if e.get("is_meta") else 1, e["class_name"]))
    idx = dict(INDEX_HEADER)
    idx["families"] = [SP.CORE] + list(SP.FOLDERS)
    idx["schemas"] = schemas
    return {p: dumps(idx)}, bad


def d2_term_registry(t):
    src = load(t.path("did_v2_term_registry.json"))
    out = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$id": "https://did-schema.example.org/meta/term_registry_meta.json",
        "title": "Term registry for DID/NDI V_eta",
        "description": src["description"],
        "terms": src["terms"],
    }
    return {t.path("term_registry_meta.json"): dumps(out, False)}, []


def d5_class_disposition(t, index_text):
    """The retired classes still in the tree (schemas/did_v2/retiring/), for
    did2.build to refuse.

    Reads the index D1 is about to write (index_text), so a class whose file
    is deleted in the same change drops out of the list at once."""
    idx = json.loads(index_text)
    targets = load(t.path("did_v2_migration_decisions.json"))["classes"]
    rows = []
    for e in idx["schemas"]:
        if e.get("is_meta") or e.get("disposition") != "retire":
            continue
        name = e["class_name"]
        repl = [x for x in (targets.get(name, {}).get("decided_targets") or []) if x != name]
        rows.append({"class_name": name, "replaced_by": repl, "decision": "",
                     "note": e.get("disposition_note", "")})
    out = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$id": "https://did-schema.example.org/meta/class_disposition_meta.json",
        "title": "Classes did2.build refuses to build (disposition: retire)",
        "description": ("DERIVED by tools/validate_v_eta.py (D5) from "
                        "schemas/registry/did_v2_class_dispositions.json and "
                        "schemas/registry/did_v2_migration_decisions.json; do not edit. Decided by Jess "
                        "Haley, 2026-10-24 [V2 builder refuses retired] "
                        "(did_v2_go_forward_class_audit.md). Reading v1 and the generic "
                        "migration are not affected."),
        "retired": rows,
    }
    return {t.path("class_disposition_meta.json"): dumps(out, False)}, []


def d6_quantity_list(t):
    """Every value class: its canonical slots, its `source_unit` closed list
    where the cell declares one, and the nested fields that name it."""
    cells = value_cells(t)
    used = {}
    for cn, path, vc, _ in quantity_references(t, cells):
        used.setdefault(vc, []).append(f"{cn}.{path}")
    rows = []
    for vc in sorted(cells):
        sub = cells[vc]["fields"]
        su = next((x for x in sub if x["name"] == "source_unit"), None)
        values = (((su or {}).get("constraints") or {}).get("binding") or {}).get("values")
        rows.append({"class_name": vc,
                     "canonicals": [x["name"] for x in sub if x["name"] not in _NOT_CANONICAL],
                     "has_source_unit": su is not None,
                     "source_unit_values": values if values is not None else None,
                     "named_by": sorted(used.get(vc, []))})
    out = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$id": "https://did-schema.example.org/meta/quantity_list_meta.json",
        "title": "The value classes and their cells (the quantity list)",
        "description": ("DERIVED by tools/validate_v_eta.py (D6) from the class tree; do not "
                        "edit. Decided by Jess Haley, 2026-10-27 [quantity reference type] "
                        "(did_v2_go_forward_class_audit.md; did-schema #66): a nested quantity "
                        "names its value class as its type, and this list is derived for tools "
                        "and the web viewer. It lists EVERY value class with a cell, as the decision "
                        "says (\"all value classes, including count, score, gain, ph\"); "
                        "`has_source_unit` marks the ones measured in a unit. No other "
                        "definition of a quantity is applied here. `canonicals` are the cell's slots other than "
                        "source_unit, source_text, source_numeric, approximate and tolerance; "
                        "`source_unit_values` is null where the cell declares no closed list; "
                        "`named_by` lists every nested field whose type is the class."),
        "quantities": rows,
    }
    return {t.path("quantity_list_meta.json"): dumps(out, False)}, []


def d3_relation_values(t, reg):
    out, bad = {}, []
    for carrier in ("directed_relation", "undirected_relation", "clock_alignment"):
        _, p, d = t.classes[carrier]
        d = copy.deepcopy(d)
        rows = [r["relation"] for r in reg["relation_bindings"] if r["class"] == carrier]
        if not rows:
            bad.append(f"no registry relation_bindings rows for {carrier}")
        f = next(x for x in d["fields"] if x["name"] == "relation")
        f["constraints"]["binding"]["values"] = [{"node": r["node"], "name": r["name"]}
                                                 for r in rows]
        out[p] = dumps(d)
    return out, bad


def d4_ndi_stamp(t, report, overrides):
    """Strip every ndi_mustBeNonEmpty, re-stamp from the ground truth, in a
    scratch copy; return every class file's text. OVERRIDES (path -> text) are
    the earlier derived pieces' output, so D4 stamps what D3 wrote."""
    stamp = _load_module("_veta_ndi_required_stamp", "ndi_required_stamp.py")
    tmp = tempfile.mkdtemp(prefix="veta-stamp-")
    try:
        scratch = os.path.join(tmp, "did_v2")
        os.makedirs(scratch)
        for _, p, d in t.classes.values():
            d = json.loads(overrides[p]) if p in overrides else copy.deepcopy(d)
            for e in d.get("depends_on", []):
                e.pop(stamp.MARKER, None)
            with open(os.path.join(scratch, os.path.basename(p)), "w") as f:
                f.write(dumps(d))
        res = stamp.stamp_ndi_required(scratch, t.path("did_v2_ndi_ground_truth.json"),
                                       REC.RENAME, ["."], META_FILES,
                                       deleted_phase8=REC._DELETE_PHASE8,
                                       targets_path=t.root)
        if report:
            for line in stamp.render_stamp_report(res):
                print(line)
        out = {}
        for _, p, _ in t.classes.values():
            with open(os.path.join(scratch, os.path.basename(p))) as f:
                out[p] = f.read()
        bad = [] if res.get("ground_truth_readable") else [
            "the NDI ground truth is unreadable; the stamp cannot be derived"]
        return out, bad
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; fail if a derived piece is stale")
    ap.add_argument("--veta", default=VETA, help=argparse.SUPPRESS)
    ap.add_argument("--quiet-stamp", action="store_true",
                    help="do not print the NDI required-ness stamp report")
    a = ap.parse_args(argv)

    t = Tree(a.veta)
    meta = t.meta["did_schema_meta.json"][2]
    reg = t.meta["binding_registry_meta.json"][2]
    curie = t.meta["CURIE_lookups_meta.json"][2]
    ctx = {"tree": t, "meta": meta, "reg": reg, "curie": curie}
    print(f"DENOMINATOR: {len(t.classes)} class file(s) and {len(t.meta)} meta file(s) "
          f"read from schemas/did_v2/ (top and {', '.join(SP.FOLDERS)}), registry/ and "
          f"generated/; {len(t.unreadable)} unreadable; "
          f"{len(RULES)} rule(s), 6 derived piece(s)")

    failed = 0
    for label, rule in RULES:
        n, bad = rule(ctx)
        status = "OK  " if not bad else "FAIL"
        print(f"  {status} {label}: {n} checked, {len(bad)} failure(s)")
        for b in bad[:40]:
            print(f"         {b}")
        if len(bad) > 40:
            print(f"         ... and {len(bad) - 40} more")
        failed += bool(bad)

    derived = [("D1 index.json", lambda: d1_index(t)),
               ("D2 term_registry_meta.json", lambda: d2_term_registry(t)),
               ("D3 relation binding values", lambda: d3_relation_values(t, reg)),
               ("D4 ndi_mustBeNonEmpty stamp",
                lambda: d4_ndi_stamp(t, not a.quiet_stamp, dict(writes))),
               ("D5 class_disposition_meta.json",
                lambda: d5_class_disposition(t, d1_index(t)[0][t.path("index.json")])),
               ("D6 quantity_list_meta.json", lambda: d6_quantity_list(t))]
    writes = {}
    for label, fn in derived:
        files, bad = fn()
        stale = []
        for p, text in files.items():
            cur = None
            if os.path.exists(p):
                with open(p, encoding="utf-8") as fh:
                    cur = fh.read()
            if p in writes and writes[p] != text:
                writes[p] = text        # D4 restamps what D3 wrote
            elif cur != text:
                stale.append(os.path.relpath(p, ROOT))
                writes[p] = text
        verdict = ("FAIL" if bad else ("STALE" if stale and a.check else
                                       ("WROTE" if stale else "OK  ")))
        print(f"  {verdict} {label}: {len(files)} file(s) derived, {len(stale)} differ")
        for b in bad:
            print(f"         {b}")
        for s in stale:
            print(f"         {'stale' if a.check else 'rewritten'}: {s}")
        failed += bool(bad) or (a.check and bool(stale))
    if not a.check:
        for p, text in writes.items():
            with open(p, "w", encoding="utf-8") as f:
                f.write(text)

    print(f"V_eta validated: {len(t.classes)} schemas, "
          f"{failed} rule(s) or derived piece(s) failing")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
