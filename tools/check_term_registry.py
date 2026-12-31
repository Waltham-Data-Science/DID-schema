#!/usr/bin/env python3
"""The term registry's own gate (tenet T19; did_v2_term_registry_plan.md).

schemas/registry/did_v2_term_registry.json lists every ontology term an NDI v2 import
writes in a vocabulary slot, and did2.build refuses a term that is not in it
(strictMode 'TermRegistry'). That only works if the list itself has ONE term
per meaning, so this checks, and fails on any of:

  R1  two entries with the same node (prefix read by key, spelling or synonym,
      ignoring case, as did2.schema.curieKey reads it)
  R2  two entries with the same name, ignoring case, spaces, underscores and
      hyphens (DID-matlab did2.schema.termNameKey finds a term that way:
      [term names match ignoring spacing], Jess Haley, 2026-10-29), when one
      value list holds both, or when either is in no value list at all
      ([one name per term, per value list], Jess Haley, 2026-12-31,
      did_v2_go_forward_class_audit.md: R2 is scoped to each value list, so
      two terms can share a name when no one value list holds both). A value
      list is a class field binding's `values` (any strength), a
      subject_statement_bindings row's `values`, a condition_bindings row's
      `values`, a unit_bindings row's `source_units`, the entity types
      (entity_type_bindings) and the relation terms (relation_bindings), each
      read by node. A staged term (no node) is in no list. Without the lists
      (check() called with lists None, as propose_terms.py does) every term
      is in no list, so the name is one per registry, as before.
  R3  a status other than `decided` (a node) or `staged` (no node yet)
  R4  a node whose prefix the CURIE registry does not know, or that is not
      written in the registry's `spelling` (did_v2_prefix_spelling_plan.md)
  R5  a term we mint (EMPTY) or a staged term with no definition
  R6  the built schemas/generated/term_registry_meta.json listing other
      terms than the source (run tools/validate_v_eta.py)
  R7  an EMPTY term whose name or definition is not the ontology's own label
      or definition, read from an empty-ontology checkout ($EMPTY_ONTOLOGY,
      else a sibling `empty-ontology` folder). Without a checkout R7 is
      reported NOT CHECKED, never passed. A term marked `obsolete` matches
      the label either as written or with the ontology's "obsolete " prefix.
  R8  a binding variable (binding_registry_meta.json subject_statement_bindings)
      with no node while the registry holds a term of that name (the builder
      filled it until 2026-10-21; the JSON is the source now, so write it there). Variables the registry does
      not hold are LISTED, not failed: naming them is a decision.
  R9  a binding row's closed `values` list (Jess Haley, 2026-10-21) naming a
      term the registry does not hold, or holds under another name. An empty
      list is legal (nothing admitted yet). Each row is reported with its
      admissible set: a closed list (and its size), an ontology subtree,
      any registered term (node_form curie), or NOT TERM-VALUED
      (`term_valued: false`, the value is data, e.g. Gene Expression) --
      the last is not a gap.

  R10 every entry carries the same keys (name, node, definition, status,
      decided, first_used_in, obsolete, number_unit, canonical_unit, factor,
      equivalent, synonyms), and may carry one more, `offset` (R19): one
      shape per row keeps the registry readable as a table. `offset` is the
      one optional key, on the few units that convert with one (Jess Haley,
      2026-12-11 [unit offsets when needed]); every reader in DID-matlab and
      NDI-matlab V2 (did2.schema.termIndex and the rest) reads the rows one
      at a time, so a row with an extra key is read as the others. `obsolete` is false or {consider: <node>} (a term the ontology made obsolete, kept while
      something still writes it), and the node it names is registered.

  R12 `number_unit` is false, or {node, name} naming a registered unit term
      (an OM or UO node, registered under that name): the unit a term's
      definition says its accompanying number takes, read by the generic
      migration from the registry rather than from migrator code (Jess Haley,
      2026-10-26, did_v2_go_forward_class_audit.md [term-stated unit is generic]).

  R13 `equivalent` (Jess Haley, 2026-10-27, did_v2_go_forward_class_audit.md
      [term equivalents recorded]) is a list of CURIE strings: the ids in other
      vocabularies that mean the same thing as the term (e.g. openMINDS, Wikidata),
      for variable nodes too. Each has a prefix the CURIE registry knows, written
      in its spelling; none is the row's own node, none is listed twice in a row,
      none is listed on two rows, and none is another row's node (that would be
      two entries for one meaning, as R1).

  R15 `unit_bindings` (binding_registry_meta.json; Jess Haley, 2026-10-29,
      did_v2_go_forward_class_audit.md [allowed units are source units]): each
      row names a registered variable once and a non-empty list of registered
      source units, each once, every {node, name} as registered.

  R16 `canonical_unit` and `factor` (Jess Haley, 2026-11-17,
      did_v2_numeric_shape_plan.md [one shape for measured numbers], section 8
      answer 3: "each unit's registry row gains canonical_unit and factor"):
      both false, or `canonical_unit` {node, name} naming a registered
      term (registered under that name) that is its own canonical unit with
      factor 1, and `factor` a positive finite number. Every
      canonical unit in tools/canonical_units.py is its own, with factor 1.

  R14 `synonyms` (Jess Haley, 2026-10-26, did_v2_go_forward_class_audit.md
      [spelling is notation]) is a list of non-empty strings: the spellings a
      migrator maps to the term (e.g. "Hz", "spikes/s" -> om:hertz), so the
      mapping is documented and reversible as a set. Read trimmed and ignoring
      case, a synonym is not the row's own name, not listed twice in a row, and
      not another row's name or synonym (one spelling, one term).

  R17 `condition_bindings` (binding_registry_meta.json; did-schema#628,
      Jess Haley, 2026-12-22, did_v2_go_forward_class_audit.md [the pyramid
      reduction terms]): each row names a registered variable, a `class` (a
      class name or a non-empty list of them) that is a class of the schema
      tree, one row per variable and class, a `value_form` of term, numeric,
      count, text or logical, `values` only with term (a list of registered
      terms, each once), and a `requires_condition` (when given) whose
      variable and values are registered terms. did-schema#643 (Jess Haley,
      2026-12-26, [the statistics a pyramid level names], [a decimated level
      names its filter]) adds two keys: `values_when` {field, equals} only
      beside `values`, its field a field of every class the row names
      (inherited fields count) and `equals` one JSON scalar; and `required`
      true or false, true only beside a `requires_condition`. DID-matlab's
      did2.build checks documents against the rows
      (did2.schema.conditionBindingProblems).

  R18 an open value list (did-schema#697): a class field whose binding lists
      `values` with a strength other than `required` (a `preferred` list,
      which admits other terms) names a term the registry does not hold, or
      holds under another name. T19 and TEAM-SIGN-OFF [term registry]
      (did_v2_term_registry_plan.md): the registry holds every term a v2
      import writes in a vocabulary slot, and an open list is the terms
      writers are pointed to. A required list governs its own field and is
      counted only. A value whose node is unregistered while its name is
      another node's registered name is LISTED, not failed: which term takes
      the name is a decision.

  R19 `offset` (Jess Haley, 2026-12-11 [unit offsets when needed]; Jess
      Haley, 2026-12-27 [common units are registered],
      did_v2_go_forward_class_audit.md): a unit whose zero is not its
      canonical unit's zero converts as canonical = factor * value + offset
      (DID-matlab did2.convert.toCanonical and did2.schema.termIndex,
      VH-Lab/DID-matlab#779). The column, when a row has it, is a finite
      number; the row gives a canonical_unit and factor (R16); that canonical
      unit is a canonical unit of a value kind tools/canonical_units.py lists
      in OFFSET_KINDS (temperature); and a canonical unit itself has offset
      0 or no column. Every canonical unit in tools/canonical_units.py has
      offset 0 or none.

  R11 the canonical-unit list (tools/canonical_units.py; T14; Jess Haley
      2026-10-22 [units bound]): every value-kind cell declares the listed
      canonical slots, every listed unit term with a node is registered under
      that node and name, every entry / response `unit` is a bound term, and
      every `fixed_unit` is a registered term on a field its class's rule
      `fixed_unit` lists (Jess Haley 2026-12-27 [fixed units are
      machine-readable]).
      A canonical unit with no registered term is LISTED, not failed.

It prints its denominator first and checks NOTHING against an ontology over
the network: that a node's label is the ontology's label is recorded when the
term is decided, not re-fetched on every run.

Usage: python3 tools/check_term_registry.py
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, "schemas", "registry", "did_v2_term_registry.json")
BUILT = os.path.join(ROOT, "schemas", "generated", "term_registry_meta.json")
CURIES = os.path.join(ROOT, "schemas", "registry", "CURIE_lookups_meta.json")
STATUSES = {"decided", "staged"}
ROW_KEYS = ["name", "node", "definition", "status", "decided", "first_used_in",
            "obsolete", "number_unit", "canonical_unit", "factor", "equivalent", "synonyms"]
# R10/R19: the one key a row may carry beyond ROW_KEYS
OPTIONAL_ROW_KEYS = ["offset"]
# R12: the prefixes of unit terms (OM, T14; UO for pH, [pH unit is UO pH])
UNIT_PREFIXES = ("om", "uo")


def prefix_index(curies):
    """lower(name) -> registry key, for each entry's key, spelling and synonyms."""
    names, spelling = {}, {}
    for key, e in curies.get("prefixes", {}).items():
        spelling[key] = e.get("spelling") or key
        for n in [key, e.get("spelling") or ""] + list(e.get("synonyms") or []):
            if n:
                names.setdefault(n.lower(), key)
    return names, spelling


def name_key(name):
    """The form in which a term's name is looked up: lowercased, with spaces,
    underscores and hyphens removed, as DID-matlab did2.schema.termNameKey."""
    return re.sub(r"[\s_\-]", "", name).lower()


def node_key(node, names):
    """The R1 key of NODE (`<registry prefix key>:<local>`), or '' when its
    prefix is unknown or it has no local part."""
    pre, _, local = (node or "").strip().partition(":")
    key = names.get(pre.lower())
    return f"{key}:{local}" if key and local else ""


def value_lists(bindings, class_docs):
    """R2's value lists: [(where, {node key spelled as written, lowercased})].
    Each is one list a writer picks a term from: a class field binding's
    `values` (any strength), a subject_statement_bindings or
    condition_bindings row's `values`, a unit_bindings row's `source_units`,
    every entity type (entity_type_bindings) and every relation term
    (relation_bindings). The nodes are read as written; check() keys them as
    R1 does."""
    out = []

    def nodes(vals):
        return [v.get("node") for v in vals or [] if isinstance(v, dict) and v.get("node")]

    for d in class_docs or []:
        cn = (d.get("document_class") or {}).get("class_name", "?")
        for path, f in _walk_fields(d.get("fields")):
            b = (f.get("constraints") or {}).get("binding") or {}
            if isinstance(b, dict) and b.get("values"):
                out.append((f"{cn}.{path}", nodes(b["values"])))
    b = bindings or {}
    for row in b.get("subject_statement_bindings", []):
        if row.get("values"):
            out.append((f"binding {(row.get('variable') or {}).get('name')!r}", nodes(row["values"])))
    for row in b.get("condition_bindings", []):
        if row.get("values"):
            out.append((f"condition binding {(row.get('variable') or {}).get('name')!r}",
                        nodes(row["values"])))
    for row in b.get("unit_bindings", []):
        out.append((f"unit binding {(row.get('variable') or {}).get('name')!r}",
                    nodes(row.get("source_units"))))
    out.append(("entity_type_bindings", [r.get("node") for r in b.get("entity_type_bindings", [])
                                         if r.get("node")]))
    out.append(("relation_bindings", nodes([r.get("relation") for r in b.get("relation_bindings", [])])))
    return [(w, ns) for w, ns in out if ns]


def _shared_names(groups, lists, names):
    """R2 over the name groups {name key: [(where, node, name)]} with 2+ rows.
    LISTS None: every shared name fails (one name per registry). Otherwise a
    shared name fails when a row is in no value list, or one list holds two of
    its rows. Returns (failures, the shared names that pass)."""
    failures, passed = [], []
    keyed = None
    if lists is not None:
        keyed = [(w, {node_key(n, names) for n in ns} - {""}) for w, ns in lists]
    for rows in groups.values():
        if len(rows) < 2:
            continue
        first = rows[0]
        if keyed is None:
            for where, node, _ in rows[1:]:
                failures.append(f'R2 {where}: the name is already used for {first[1] or "a staged term"}')
            continue
        bad = []
        homes = {}
        for where, node, name in rows:
            k = node_key(node, names) if node else ""
            homes[where] = [w for w, ks in keyed if k and k in ks]
            if not homes[where]:
                bad.append(f'R2 {where}: the name is also {", ".join(r[1] or "a staged term" for r in rows if r[0] != where)}'
                           f', and {node or "this staged term"} is in no value list')
        for w, ks in keyed:
            both = [r for r in rows if r[1] and node_key(r[1], names) in ks]
            if len(both) > 1:
                bad.append(f'R2 {w}: one value list holds {len(both)} terms named '
                           f'{rows[0][2]!r} ({", ".join(r[1] for r in both)})')
        if bad:
            failures += bad
        else:
            passed.append(f'{first[2]!r}: ' + "; ".join(
                f'{node} in {", ".join(homes[where])}' for where, node, _ in rows))
    return failures, passed


def shared_names(source, curies, lists):
    """The shared names R2 lets pass, for the report."""
    names, _ = prefix_index(curies)
    return _shared_names(_name_groups(source.get("terms", [])), lists, names)[1]


def _name_groups(terms):
    groups = {}
    for i, t in enumerate(terms):
        name = (t.get("name") or "").strip()
        if name:
            groups.setdefault(name_key(name), []).append(
                (f'term {i + 1} ("{name}")', (t.get("node") or "").strip(), name))
    return groups


def check(source, built, curies, lists=None):
    """R1-R6, R10, R12-R14, R16, R19 over the registry. LISTS (value_lists()) scopes
    R2; None keeps R2 registry-wide."""
    terms = source.get("terms", [])
    names, spelling = prefix_index(curies)
    failures = []
    by_key = {}
    staged = 0
    for i, t in enumerate(terms):
        if sorted(k for k in t if k not in OPTIONAL_ROW_KEYS) != sorted(ROW_KEYS):
            failures.append(f"R10 term {i + 1} ({t.get('name')!r}): keys {sorted(t)}, "
                            f"not the row shape {ROW_KEYS} (and optionally {OPTIONAL_ROW_KEYS})")
        name = (t.get("name") or "").strip()
        node = (t.get("node") or "").strip()
        where = f'term {i + 1} ("{name}")'
        if not name:
            failures.append(f"{where}: no name")
        status = t.get("status")
        if status not in STATUSES:
            failures.append(f"R3 {where}: status {status!r}, not one of {sorted(STATUSES)}")
        elif status == "decided" and not node:
            failures.append(f"R3 {where}: decided but has no node")
        elif status == "staged" and node:
            failures.append(f"R3 {where}: staged but has node {node}")
        staged += status == "staged"
        if node:
            pre, _, local = node.partition(":")
            key = names.get(pre.lower())
            if not key or not local:
                failures.append(f"R4 {where}: node {node} has a prefix the CURIE registry does not know")
            else:
                if pre != spelling[key]:
                    failures.append(f"R4 {where}: node {node} is written {spelling[key]}:{local}")
                k = f"{key}:{local}"
                if k in by_key:
                    failures.append(f'R1 {where}: node {node} is already "{by_key[k]}"')
                by_key.setdefault(k, name)
            if pre.upper() == "EMPTY" and not (t.get("definition") or "").strip():
                failures.append(f"R5 {where}: an EMPTY term with no definition")
        elif not (t.get("definition") or "").strip():
            failures.append(f"R5 {where}: a staged term with no definition")
    failures += _shared_names(_name_groups(terms), lists, names)[0]
    failures += _obsolete(terms, names)
    failures += _number_unit(terms, names)
    failures += _equivalent(terms, names, spelling)
    failures += _synonyms(terms)
    failures += _canonical_unit(terms)
    failures += _offset(terms)
    if built is None:
        failures.append("R6 the built term_registry_meta.json does not exist (run tools/validate_v_eta.py)")
    elif built.get("terms") != terms:
        failures.append("R6 the built term_registry_meta.json differs from the source (run tools/validate_v_eta.py)")
    return terms, staged, failures


def _obsolete(terms, names):
    """R10: `obsolete` is false, or {consider: <a registered node>}."""
    out, nodes = [], set()
    for t in terms:
        node = (t.get("node") or "").strip()
        if node:
            pre, _, local = node.partition(":")
            nodes.add(f"{names.get(pre.lower(), pre)}:{local}".lower())
    for i, t in enumerate(terms):
        where = f'term {i + 1} ("{t.get("name")}")'
        ob = t.get("obsolete")
        if ob is False:
            continue
        if not (isinstance(ob, dict) and set(ob) == {"consider"} and isinstance(ob["consider"], str)):
            out.append(f"R10 {where}: `obsolete` is {ob!r}, not false or {{consider: <node>}}")
            continue
        c = ob["consider"]
        pre, _, local = c.partition(":")
        if f"{names.get(pre.lower(), pre)}:{local}".lower() not in nodes:
            out.append(f"R10 {where}: obsolete, but the term to consider ({c}) is not registered")
    return out


def _number_unit(terms, names):
    """R12: `number_unit` is false, or {node, name} of a registered unit term."""
    out, by_key = [], {}
    for t in terms:
        node = (t.get("node") or "").strip()
        if node:
            pre, _, local = node.partition(":")
            by_key[f"{names.get(pre.lower(), pre.lower())}:{local}"] = t
    for i, t in enumerate(terms):
        nu = t.get("number_unit", False)
        if nu is False:
            continue
        where = f'term {i + 1} ("{t.get("name")}")'
        if not (isinstance(nu, dict) and set(nu) == {"node", "name"}
                and all(isinstance(v, str) and v for v in nu.values())):
            out.append(f"R12 {where}: `number_unit` is {nu!r}, not false or {{node, name}}")
            continue
        pre, _, local = nu["node"].partition(":")
        key = names.get(pre.lower())
        reg = by_key.get(f"{key}:{local}") if key else None
        if reg is None:
            out.append(f"R12 {where}: number_unit {nu['node']} is not a registered term")
        elif key not in UNIT_PREFIXES:
            out.append(f"R12 {where}: number_unit {nu['node']} is not a unit term "
                       f"(prefix not one of {', '.join(UNIT_PREFIXES)})")
        elif reg.get("name") != nu["name"]:
            out.append(f"R12 {where}: number_unit {nu['node']} is named {nu['name']!r}, "
                       f"registered as {reg.get('name')!r}")
    return out


def _canonical_unit(terms):
    """R16: `canonical_unit` and `factor` are both false, or a registered
    canonical unit (itself canonical, factor 1) and a positive finite number."""
    import math
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    out = []
    for i, t in enumerate(terms):
        where = f'term {i + 1} ("{t.get("name")}")'
        cu_, f = t.get("canonical_unit", False), t.get("factor", False)
        if cu_ is False and f is False:
            continue
        if not (isinstance(cu_, dict) and set(cu_) == {"node", "name"}
                and all(isinstance(v, str) and v for v in cu_.values())):
            out.append(f"R16 {where}: `canonical_unit` is {cu_!r}, not false or {{node, name}}")
            continue
        if isinstance(f, bool) or not isinstance(f, (int, float)) or not math.isfinite(f) or f <= 0:
            out.append(f"R16 {where}: `factor` is {f!r}, not a positive number (or false with canonical_unit false)")
            continue
        reg = by_node.get(cu_["node"].lower())
        if reg is None:
            out.append(f"R16 {where}: canonical_unit {cu_['node']} is not a registered term")
        elif reg.get("name") != cu_["name"]:
            out.append(f"R16 {where}: canonical_unit {cu_['node']} is named {cu_['name']!r}, "
                       f"registered as {reg.get('name')!r}")
        elif reg.get("canonical_unit") != {"node": reg["node"], "name": reg["name"]} or reg.get("factor") != 1:
            out.append(f"R16 {where}: canonical_unit {cu_['node']} is not its own canonical unit with factor 1")
    return out


def _offset_canonical_nodes():
    """lower(node) of every canonical unit of a value kind in OFFSET_KINDS."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import canonical_units as cu
    return {node.lower() for kind in cu.OFFSET_KINDS
            for _slot, _name, node in cu.CANONICAL_UNITS.get(kind, []) if node}


def _offset(terms):
    """R19: `offset`, when a row has it, is a finite number on a unit that gives
    a canonical unit and factor, that canonical unit is of a kind in
    OFFSET_KINDS, and a canonical unit itself has offset 0."""
    import math
    allowed = _offset_canonical_nodes()
    out = []
    for i, t in enumerate(terms):
        if "offset" not in t:
            continue
        where = f'term {i + 1} ("{t.get("name")}")'
        o = t["offset"]
        if isinstance(o, bool) or not isinstance(o, (int, float)) or not math.isfinite(o):
            out.append(f"R19 {where}: `offset` is {o!r}, not a finite number")
            continue
        cu_ = t.get("canonical_unit")
        if not isinstance(cu_, dict) or not cu_.get("node") or t.get("factor") is False:
            out.append(f"R19 {where}: has an `offset` but no canonical_unit and factor to apply it with")
            continue
        if cu_["node"].lower() not in allowed:
            out.append(f"R19 {where}: has an `offset`, but its canonical unit {cu_['node']} is not a "
                       f"canonical unit of a value kind whose units may convert with one "
                       f"(tools/canonical_units.py OFFSET_KINDS)")
            continue
        if cu_["node"].lower() == (t.get("node") or "").lower() and o != 0:
            out.append(f"R19 {where}: a canonical unit with offset {o!r}; its own offset is 0 or none")
    return out


def check_canonical_unit_rows(terms):
    """R16, against the canonical-unit list: every canonical unit the list names
    that the registry holds is its own canonical unit, with factor 1."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import canonical_units as cu
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    out = []
    for kind, slots in cu.CANONICAL_UNITS.items():
        for slot, name, node in slots:
            t = by_node.get(node.lower()) if node else None
            if t is not None and (t.get("canonical_unit") != {"node": t["node"], "name": t["name"]}
                                  or t.get("factor") != 1):
                out.append(f"R16 {kind}.{slot}: canonical unit {node} does not name itself with factor 1")
            if t is not None and t.get("offset", 0) != 0:
                out.append(f"R19 {kind}.{slot}: canonical unit {node} has offset {t['offset']!r}, not 0 or none")
    return out


def _equivalent(terms, names, spelling):
    """R13: `equivalent` is a list of CURIEs in known prefixes, one meaning each."""
    out, nodes, seen = [], {}, {}

    def key(curie):
        pre, _, local = curie.partition(":")
        k = names.get(pre.lower())
        return (f"{k}:{local}" if k and local else None), pre, k

    for t in terms:
        node = (t.get("node") or "").strip()
        k = key(node)[0] if node else None
        if k:
            nodes[k] = t.get("name")
    for i, t in enumerate(terms):
        where = f'term {i + 1} ("{t.get("name")}")'
        eq = t.get("equivalent", [])
        if not (isinstance(eq, list) and all(isinstance(e, str) and e.strip() for e in eq)):
            out.append(f"R13 {where}: `equivalent` is {eq!r}, not a list of CURIEs")
            continue
        own = key((t.get("node") or "").strip())[0]
        row = set()
        for e in eq:
            k, pre, reg = key(e.strip())
            if not k:
                out.append(f"R13 {where}: equivalent {e} has a prefix the CURIE registry does not know")
                continue
            if pre != spelling[reg]:
                out.append(f"R13 {where}: equivalent {e} is written {spelling[reg]}:{e.partition(':')[2]}")
            if k == own:
                out.append(f"R13 {where}: equivalent {e} is the term's own node")
            elif k in nodes:
                out.append(f'R13 {where}: equivalent {e} is registered as "{nodes[k]}"')
            if k in row:
                out.append(f"R13 {where}: equivalent {e} is listed twice")
            elif k in seen:
                out.append(f'R13 {where}: equivalent {e} is also an equivalent of "{seen[k]}"')
            row.add(k)
            seen.setdefault(k, t.get("name"))
    return out


def _synonyms(terms):
    """R14: each row's `synonyms` is a list of spellings, each naming one term."""
    out = []
    names = {}
    for t in terms:
        n = (t.get("name") or "").strip().lower()
        if n:
            names.setdefault(n, t.get("name"))
    seen = {}
    for i, t in enumerate(terms):
        where = f'term {i + 1} ("{t.get("name")}")'
        syn = t.get("synonyms", [])
        if not (isinstance(syn, list) and all(isinstance(x, str) and x.strip() for x in syn)):
            out.append(f"R14 {where}: `synonyms` is {syn!r}, not a list of spellings")
            continue
        own = (t.get("name") or "").strip().lower()
        row = set()
        for x in syn:
            k = x.strip().lower()
            if k == own:
                out.append(f"R14 {where}: synonym {x!r} is the term's own name")
            elif k in names:
                out.append(f'R14 {where}: synonym {x!r} is the name of "{names[k]}"')
            if k in row:
                out.append(f"R14 {where}: synonym {x!r} is listed twice")
            elif k in seen:
                out.append(f'R14 {where}: synonym {x!r} is also a synonym of "{seen[k]}"')
            row.add(k)
            seen.setdefault(k, t.get("name"))
    return out


def empty_ontology_terms():
    """{local id: (label, definition)} from an empty-ontology checkout, or None."""
    cands = [os.environ.get("EMPTY_ONTOLOGY", ""),
             os.path.join(os.path.dirname(ROOT), "empty-ontology"),
             "/home/user/empty-ontology"]
    for c in cands:
        f = os.path.join(c, "src", "ontology", "empty-edit.owl") if c else ""
        if f and os.path.exists(f):
            with open(f) as fh:
                owl = fh.read()
            labels = dict(re.findall(r'rdfs:label obo:EMPTY_(\d+) "([^"]*)"@en', owl))
            defs = dict(re.findall(r'IAO_0000115 obo:EMPTY_(\d+) "([^"]*)"', owl))
            return {k: (labels.get(k), defs.get(k)) for k in set(labels) | set(defs)}, f
    return None, None


def check_empty(terms, owl):
    """R7: every EMPTY term is named and defined as the ontology names and defines it."""
    out = []
    for t in terms:
        node = t.get("node") or ""
        if not node.upper().startswith("EMPTY:"):
            continue
        k = node.split(":", 1)[1]
        if k not in owl:
            out.append(f"R7 {node} ({t.get('name')}): not in empty-ontology")
            continue
        label, definition = owl[k]
        if t.get("obsolete") and label == "obsolete " + (t.get("name") or ""):
            label = t.get("name")
        if label != t.get("name"):
            out.append(f"R7 {node}: name {t.get('name')!r}, the ontology's label {label!r}")
        if definition != t.get("definition"):
            out.append(f"R7 {node} ({t.get('name')}): definition differs from the ontology's")
    return out


def check_bindings(terms, bindings):
    """R8. Returns (failures, report lines)."""
    by_name = {}
    for t in terms:
        if t.get("node"):
            by_name.setdefault(t["name"].lower(), []).append(t["node"])
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    failures, report = [], []
    for row in bindings.get("subject_statement_bindings", []):
        var = row.get("variable") or {}
        name, node = var.get("name", ""), var.get("node", "")
        if node:
            t = by_node.get(node.lower())
            report.append(f"R8   {name!r}: {node} " + (
                f"registered as {t['name']!r}" if t else "NOT in the term registry"))
        elif name.lower() in by_name:
            failures.append(f"R8 binding variable {name!r} has no node, but the "
                            f"registry names it {' or '.join(by_name[name.lower()])} "
                            f"(write that node on the row in binding_registry_meta.json)")
        else:
            report.append(f"R8   {name!r}: no node, NOT in the term registry")
    return failures, report


def check_unit_bindings(terms, bindings):
    """R15 (Jess Haley, 2026-10-29 [allowed units are source units]): each
    `unit_bindings` row names a registered variable term, at most once, and a
    non-empty list of registered unit terms, each once, every {node, name} as
    the term registry holds it. Returns (failures, rows, units)."""
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    failures, seen, n_units = [], set(), 0
    rows = bindings.get("unit_bindings", [])

    def term(where, v):
        if not (isinstance(v, dict) and v.get("node") and v.get("name")):
            failures.append(f"R15 {where}: {v!r} is not a {{node, name}} term")
            return
        t = by_node.get(v["node"].lower())
        if t is None:
            failures.append(f"R15 {where}: {v['node']} is not in the term registry")
        elif t["name"] != v["name"]:
            failures.append(f"R15 {where}: {v['node']} is named {v['name']!r}, "
                            f"registered as {t['name']!r}")
    for i, row in enumerate(rows):
        var = row.get("variable") or {}
        where = f"unit_bindings[{i}] ({var.get('name', '?')})"
        term(where + " variable", var)
        if (var.get("node") or "").lower() in seen:
            failures.append(f"R15 {where}: the variable has another row")
        seen.add((var.get("node") or "").lower())
        units = row.get("source_units")
        if not isinstance(units, list) or not units:
            failures.append(f"R15 {where}: source_units is not a non-empty list")
            continue
        nodes = [(u.get("node") or "").lower() for u in units if isinstance(u, dict)]
        if len(nodes) != len(set(nodes)):
            failures.append(f"R15 {where}: a unit is listed twice")
        for u in units:
            n_units += 1
            term(where + " unit", u)
    return failures, len(rows), n_units


CONDITION_VALUE_FORMS = ("term", "numeric", "count", "text", "logical")


def check_condition_bindings(terms, bindings, class_names=None, class_fields=None):
    """R17 (did-schema#628; Jess Haley, 2026-12-22 [the pyramid reduction
    terms]): each `condition_bindings` row names a registered variable, a
    class (or list of classes) the schema tree holds, one row per variable
    and class, a known `value_form`, `values` only with `term` (registered
    terms, each once), and a `requires_condition` whose terms are
    registered; a `values_when` {field, equals} only beside `values`, its
    field a field of each class the row names; a `required` true or false,
    true only beside `requires_condition` (did-schema#643, [the statistics a
    pyramid level names], [a decimated level names its filter]).
    CLASS_NAMES is the set of class names (None: not checked); CLASS_FIELDS
    maps a class name to its field names, inherited ones included (None: the
    `values_when` field is not checked). Returns (failures, rows, terms
    compared)."""
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    failures, seen, n_terms = [], set(), 0
    rows = bindings.get("condition_bindings", [])

    def term(where, v):
        nonlocal n_terms
        n_terms += 1
        if not (isinstance(v, dict) and v.get("node") and v.get("name")):
            failures.append(f"R17 {where}: {v!r} is not a {{node, name}} term")
            return
        t = by_node.get(v["node"].lower())
        if t is None:
            failures.append(f"R17 {where}: {v['node']} is not in the term registry")
        elif t["name"] != v["name"]:
            failures.append(f"R17 {where}: {v['node']} is named {v['name']!r}, "
                            f"registered as {t['name']!r}")

    def term_list(where, vals):
        if not isinstance(vals, list):
            failures.append(f"R17 {where}: values is not a list")
            return
        nodes = [(v.get("node") or "").lower() for v in vals if isinstance(v, dict)]
        if len(nodes) != len(set(nodes)):
            failures.append(f"R17 {where}: a value is listed twice")
        for v in vals:
            term(where + " value", v)

    if not isinstance(rows, list):
        return ["R17 condition_bindings is not a list"], 0, 0
    for i, row in enumerate(rows):
        var = row.get("variable") or {}
        where = f"condition_bindings[{i}] ({var.get('name', '?')})"
        term(where + " variable", var)
        classes = row.get("class")
        classes = [classes] if isinstance(classes, str) else classes
        if not (isinstance(classes, list) and classes
                and all(isinstance(c, str) and c for c in classes)):
            failures.append(f"R17 {where}: class is not a class name or a non-empty list of them")
            classes = []
        for c in classes:
            if class_names is not None and c not in class_names:
                failures.append(f"R17 {where}: class {c!r} is not a class of the schema tree")
            key = ((var.get("node") or "").lower(), c)
            if key in seen:
                failures.append(f"R17 {where}: the variable has another row for class {c!r}")
            seen.add(key)
        form = row.get("value_form")
        if form not in CONDITION_VALUE_FORMS:
            failures.append(f"R17 {where}: value_form {form!r} is not one of "
                            f"{', '.join(CONDITION_VALUE_FORMS)}")
        if "values" in row:
            if form != "term":
                failures.append(f"R17 {where}: values are listed but value_form is {form!r}, not term")
            term_list(where, row["values"])
        need = row.get("requires_condition")
        if need is not None:
            if not isinstance(need, dict) or "variable" not in need:
                failures.append(f"R17 {where}: requires_condition is not {{variable, values}}")
            else:
                term(where + " requires_condition variable", need["variable"])
                if "values" in need:
                    term_list(where + " requires_condition", need["values"])
        if "values_when" in row:
            when = row["values_when"]
            if "values" not in row:
                failures.append(f"R17 {where}: values_when is given but no values")
            if not (isinstance(when, dict) and set(when) == {"field", "equals"}
                    and isinstance(when["field"], str) and when["field"]
                    and isinstance(when["equals"], (bool, int, float, str))):
                failures.append(f"R17 {where}: values_when is not {{field, equals}} with a field "
                                f"name and one scalar")
            elif class_fields is not None:
                for c in classes:
                    if c in class_fields and when["field"] not in class_fields[c]:
                        failures.append(f"R17 {where}: values_when field {when['field']!r} is not "
                                        f"a field of class {c!r}")
        if "required" in row:
            if not isinstance(row["required"], bool):
                failures.append(f"R17 {where}: required is not true or false")
            elif row["required"] and need is None:
                failures.append(f"R17 {where}: required is true but there is no requires_condition")
    return failures, len(rows), n_terms


def class_field_names(class_docs):
    """{class name: its field names, inherited ones included}, from the
    parsed class files CLASS_DOCS (a superclass the files do not hold adds
    nothing)."""
    own, supers = {}, {}
    for d in class_docs:
        dc = d.get("document_class") or {}
        name = dc.get("class_name")
        if not name:
            continue
        own[name] = {f.get("name") for f in d.get("fields", []) if isinstance(f, dict)}
        supers[name] = [s.get("class_name") for s in dc.get("superclasses") or []
                        if isinstance(s, dict)]
    out = {}

    def resolve(name, seen):
        if name in out:
            return out[name]
        names = set(own.get(name, set()))
        for s in supers.get(name, []):
            if s and s not in seen:
                names |= resolve(s, seen | {s})
        out[name] = names
        return names

    for name in own:
        resolve(name, {name})
    return out


def check_value_sets(terms, bindings):
    """R9. Returns (failures, report lines, number of listed values)."""
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    failures, report, n = [], [], 0
    for row in bindings.get("subject_statement_bindings", []):
        name = (row.get("variable") or {}).get("name", "")
        if row.get("term_valued") is False:
            report.append(f"R9   {name!r}: NOT TERM-VALUED (the value is data)")
            continue
        if "values" in row:
            vals = row["values"] or []
            report.append(f"R9   {name!r}: closed list of {len(vals)} value(s)")
            for v in vals:
                n += 1
                node = (v.get("node") or "") if isinstance(v, dict) else ""
                t = by_node.get(node.lower())
                if t is None:
                    failures.append(f"R9 binding {name!r}: value {v!r} is not in the term registry")
                elif t["name"] != v.get("name"):
                    failures.append(f"R9 binding {name!r}: value {node} is named "
                                    f"{v.get('name')!r}, registered as {t['name']!r}")
        elif row.get("root_node"):
            report.append(f"R9   {name!r}: subtree {row.get('ontology')} {row['root_node']}")
        elif row.get("node_form") == "curie":
            report.append(f"R9   {name!r}: any registered term (node_form curie)")
        else:
            report.append(f"R9   {name!r}: NO ADMISSIBLE SET STATED")
    return failures, report, n


def _walk_fields(fields, path=""):
    for f in fields or []:
        if not isinstance(f, dict):
            continue
        p = path + str(f.get("name"))
        yield p, f
        yield from _walk_fields(f.get("fields"), p + ".")


def check_open_value_lists(terms, class_docs):
    """R18. Returns (failures, report lines, counts).

    Every value a class field's binding lists, when the binding is not
    `required` (an open list: `preferred`, or any other strength), is a term
    the registry holds under that node and name. A required list governs its
    own field and is counted, not checked here. A listed value whose node the
    registry does not hold while its name is already another node's
    registered name is LISTED, not failed: which of the two terms takes the
    name is a decision (as R8 and R11 list what needs one)."""
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    by_name = {(t.get("name") or "").strip().lower(): t for t in terms if t.get("name")}
    failures, listed = [], []
    n = {"fields_open": 0, "values_open": 0, "fields_required": 0, "values_required": 0}
    for d in class_docs:
        cn = (d.get("document_class") or {}).get("class_name", "?")
        for path, f in _walk_fields(d.get("fields")):
            b = (f.get("constraints") or {}).get("binding") or {}
            if not isinstance(b, dict) or "values" not in b:
                continue
            vals = b.get("values") or []
            if b.get("strength") == "required":
                n["fields_required"] += 1
                n["values_required"] += len(vals)
                continue
            n["fields_open"] += 1
            where = f"{cn}.{path} ({b.get('strength')})"
            for v in vals:
                n["values_open"] += 1
                node = (v.get("node") or "") if isinstance(v, dict) else ""
                name = (v.get("name") or "") if isinstance(v, dict) else ""
                t = by_node.get(node.lower()) if node else None
                if t is None:
                    other = by_name.get(name.strip().lower())
                    if node and other is not None:
                        listed.append(f"{where}: {node} {name!r} is not registered; the name is "
                                      f"registered for {other.get('node')} (a naming decision)")
                    else:
                        failures.append(f"R18 {where}: value {v!r} is not in the term registry")
                elif t["name"] != name:
                    failures.append(f"R18 {where}: value {node} is named {name!r}, "
                                    f"registered as {t['name']!r}")
    report = [(f"R18: {n['fields_open']} open value list(s), {n['values_open']} value(s) compared with "
               f"the registry; {n['fields_required']} required list(s) ({n['values_required']} value(s)) "
               f"govern their own field, not checked here; {len(listed)} listed (not failed)")]
    report += [f"  R18 listed (not failed): {x}" for x in listed]
    return failures, report, n


def check_canonical_units(terms):
    """R11. Returns (failures, report lines)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import canonical_units as cu
    import schema_paths as SP
    classes = {}
    for f in SP.class_files(ROOT):
        d = _load(f)
        if "document_class" in d:
            classes[d["document_class"]["class_name"]] = d
    fails, listed, n = cu.check(classes, terms)
    report = [(f"R11: {n['cells']} value-kind cell(s) in {len(classes)} class(es) checked against "
               f"{len(cu.CANONICAL_UNITS)} kind(s); {n['declared']} class `canonical` declaration(s) "
               f"compared with the list; {n['units']} canonical unit(s), "
               f"{n['units'] - len(listed)} with a registered term; "
               f"{n['bound_unit_fields']} unit field(s) checked bound; "
               f"{n['fixed_unit_fields']} fixed-unit field(s) checked registered and ruled")]
    report += [f"  R11 listed (not failed): {x}" for x in listed]
    return fails, report


def _load(path):
    with open(path) as f:
        return json.load(f)


def repo_value_lists():
    """R2's value lists in this tree (value_lists() over the binding registry
    and every class file), or None when there is no binding registry to read,
    which keeps R2 registry-wide: the lists main() reads, for a tool or test
    that re-runs check() over the real registry, so it scopes R2 as the gate
    does."""
    import schema_paths as SP
    bindings_path = os.path.join(ROOT, "schemas", "registry", "binding_registry_meta.json")
    if not os.path.exists(bindings_path):
        return None
    all_docs = [d for d in (_load(f) for f in SP.class_files(ROOT)) if "document_class" in d]
    return value_lists(_load(bindings_path), all_docs)


def main():
    source = _load(SOURCE)
    built = _load(BUILT) if os.path.exists(BUILT) else None
    curies = _load(CURIES)
    import schema_paths as SP
    bindings_path = os.path.join(ROOT, "schemas", "registry", "binding_registry_meta.json")
    all_docs = [d for d in (_load(f) for f in SP.class_files(ROOT)) if "document_class" in d]
    # R2 is scoped to the value lists only when the bindings are there to read
    lists = (value_lists(_load(bindings_path), all_docs)
             if os.path.exists(bindings_path) else None)
    terms, staged, failures = check(source, built, curies, lists)
    print(f"DENOMINATOR: {len(terms)} term(s) read from schemas/registry/did_v2_term_registry.json "
          f"({len(terms) - staged} decided, {staged} staged)")
    if lists is None:
        print("R2: no binding_registry_meta.json, so no value lists: one name per registry")
    else:
        shared = shared_names(source, curies, lists)
        print(f"R2: {len(terms)} name(s) compared within {len(lists)} value list(s) "
              f"({sum(len(ns) for _, ns in lists)} listed node(s)); "
              f"{len(shared)} name(s) shared by terms no one value list holds together")
        for line in shared:
            print("  R2 shared: " + line)
    owl, owl_path = empty_ontology_terms()
    n_empty = sum(1 for t in terms if (t.get("node") or "").upper().startswith("EMPTY:"))
    if owl is None:
        print(f"R7 NOT CHECKED: no empty-ontology checkout ({n_empty} EMPTY term(s) unread "
              f"against it; set EMPTY_ONTOLOGY)")
    else:
        print(f"R7: {n_empty} EMPTY term(s) compared with {owl_path}")
        failures = failures + check_empty(terms, owl)
    if os.path.exists(bindings_path):
        bindings = _load(bindings_path)
        n_var = len(bindings.get("subject_statement_bindings", []))
        bfail, breport = check_bindings(terms, bindings)
        print(f"R8: {n_var} binding variable(s) compared with the registry")
        for line in breport:
            print("  " + line)
        failures = failures + bfail
        vfail, vreport, nvals = check_value_sets(terms, bindings)
        print(f"R9: {n_var} binding row(s), {nvals} closed-list value(s) compared with the registry")
        for line in vreport:
            print("  " + line)
        failures = failures + vfail
        ufail, n_urows, n_units = check_unit_bindings(terms, bindings)
        print(f"R15: {n_urows} unit_bindings row(s), {n_units} source unit(s) compared with the registry")
        failures = failures + ufail
        import schema_paths as SP
        class_names = set()
        class_docs = []
        for f in SP.class_files(ROOT):
            d = _load(f)
            if "document_class" in d:
                class_names.add(d["document_class"]["class_name"])
                class_docs.append(d)
        cfail, n_crows, n_cterms = check_condition_bindings(
            terms, bindings, class_names, class_field_names(class_docs))
        print(f"R17: {n_crows} condition_bindings row(s), {n_cterms} term(s) compared with the "
              f"registry, classes compared with {len(class_names)} class name(s)")
        failures = failures + cfail
    else:
        print("R8 NOT CHECKED: no built binding_registry_meta.json")
    cfail, creport = check_canonical_units(terms)
    for line in creport:
        print(line)
    failures = failures + cfail
    import schema_paths as SP
    ofail, oreport, _ = check_open_value_lists(
        terms, [d for d in (_load(f) for f in SP.class_files(ROOT)) if "document_class" in d])
    for line in oreport:
        print(line)
    failures = failures + ofail
    n_obs = sum(1 for t in terms if t.get("obsolete"))
    print(f"R10: {len(terms)} row(s) checked for one shape; {n_obs} obsolete term(s)")
    n_nu = sum(1 for t in terms if t.get("number_unit"))
    print(f"R12: {len(terms)} row(s) checked; {n_nu} state the unit of their number")
    n_eq = sum(len(t.get("equivalent") or []) for t in terms)
    n_eq_rows = sum(1 for t in terms if t.get("equivalent"))
    print(f"R13: {len(terms)} row(s) checked; {n_eq} equivalent id(s) on {n_eq_rows} row(s)")
    n_cu = sum(1 for t in terms if t.get("canonical_unit"))
    failures = failures + check_canonical_unit_rows(terms)
    print(f"R16: {len(terms)} row(s) checked; {n_cu} give a canonical unit and factor")
    n_off = sum(1 for t in terms if "offset" in t)
    n_off_nz = sum(1 for t in terms if t.get("offset") not in (None, 0))
    print(f"R19: {len(terms)} row(s) checked; {n_off} carry an offset column, {n_off_nz} of them non-zero")
    n_syn = sum(len(t.get("synonyms") or []) for t in terms)
    n_syn_rows = sum(1 for t in terms if t.get("synonyms"))
    print(f"R14: {len(terms)} row(s) checked; {n_syn} synonym(s) on {n_syn_rows} row(s)")
    for f in failures:
        print("  FAIL " + f)
    print(f"term registry terms read: {len(terms)}")
    if failures:
        print(f"FAIL: {len(failures)} problem(s)")
        return 1
    print("OK: one term per node, one per name within each value list, every node's prefix known and spelled")
    return 0


if __name__ == "__main__":
    sys.exit(main())
