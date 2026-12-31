"""The canonical-unit list: each dimensioned value kind's canonical slot(s) and
the registered unit term each slot is in (tenet T14; Jess Haley 2026-10-22
[units bound], did_v2_data_body_model_plan.md).

T14 named this list `_DIM_CANON` in tools/build_v_eta.py; that script was
deleted 2026-10-21 (OPEN_WORK #128) and the list with it. It is restored here as
data, and tools/check_term_registry.py reads it (rule R11) to check that:

  * every field typed with a value kind below declares exactly these canonical
    slots, in this order, before `source_unit` (a new slot or a renamed one is
    a change to this list, made on purpose);
  * every unit term named here with a node is in the term registry under that
    node and that name;
  * every entry `unit` (covariates, conditions, method parameters) and every
    `response_unit` / fit-entry `unit` is a bound term;
  * every field declaring `fixed_unit` (Jess Haley 2026-12-27 [fixed units are
    machine-readable], did_v2_go_forward_class_audit.md) has no fields of its
    own and names a term the registry holds under that node and that name, and
    its class declares rule `fixed_unit` listing exactly those fields (DID-matlab
    +did2/+build/private/checkRules.m checks the rule, VH-Lab/DID-matlab#744);
  * every value class listed below declares its canonical field(s) and unit(s)
    in its top-level `canonical` list, exactly as listed here, in this order
    (Jess Haley 2026-11-17, did_v2_numeric_shape_plan.md [one shape for measured
    numbers], section 2: "each class declaring its canonical field and unit"),
    and no other class declares one.

A slot whose unit has no registered term yet carries node "". It is LISTED by
R11, never failed and never filled in here: choosing a unit's CURIE is a
registry decision (T19), and the canonical slot name already says the unit.

Usage: python3 tools/canonical_units.py      # print the list
"""

# kind -> [(canonical slot, unit name, unit node)]; node "" = no registered term yet
CANONICAL_UNITS = {
    "time": [("seconds", "second", "om:second-Time")],
    "volume": [("liters", "litre", "om:litre")],
    "mass": [("grams", "gram", "om:gram")],
    "length": [("meters", "metre", "om:metre")],
    "voltage": [("volts", "volt", "om:volt")],
    "current": [("amperes", "ampere", "om:ampere")],
    "frequency": [("hertz", "hertz", "om:hertz")],
    "temperature": [("celsius", "degree Celsius", "om:degreeCelsius")],
    "pressure": [("millimeters_of_mercury", "millimetre of mercury", "om:millimetreOfMercury")],
    # concentration has no single canonical: each slot is filled when the source
    # unit is computable into it. Ratio slots are named by unit (Jess Haley
    # 2026-10-22 [ratio slots named by unit]).
    "concentration": [("molar", "molar", "om:molar"), ("grams_per_liter", "gram per litre", "om:gramPerLitre"),
                      ("grams_per_gram", "gram per gram", "om:gramPerGram"), ("liters_per_liter", "Liter Per Liter", "NCIT:C105495"),
                      ("particles_per_liter", "reciprocal litre", "om:reciprocalLitre"), ("osmolar", "Unit of Osmotic Concentration", "NCIT:C67425"),
                      ("optical_density", "Absorbance Unit", "NCIT:C73686")],
    "velocity": [("meters_per_second", "metre per second", "om:metrePerSecond-Time")],
    "acceleration": [("meters_per_second_squared", "metre per second squared", "om:metrePerSecond-TimeSquared")],
    "area": [("square_meters", "square metre", "om:squareMetre")],
    "angle": [("degrees", "degree", "om:degree")],
    "angular_velocity": [("degrees_per_second", "Degrees Per Second", "NCIT:C166097")],
    "force": [("newtons", "newton", "om:newton")],
    "energy": [("joules", "joule", "om:joule")],
    "power": [("watts", "watt", "om:watt")],
    "charge": [("coulombs", "coulomb", "om:coulomb")],
    "resistance": [("ohms", "ohm", "om:ohm")],
    "conductance": [("siemens", "siemens", "om:siemens")],
    "capacitance": [("farads", "farad", "om:farad")],
    "substance_amount": [("moles", "mole", "om:mole")],
    "intensity": [("intensity", "Arbitrary Unit", "NCIT:C75765")],  # slot named for the quantity (Jess Haley 2026-11-10 [intensity slot named for the quantity])
    "irradiance": [("watts_per_square_meter", "watt per square metre", "om:wattPerSquareMetre")],
    # a part of a whole (Jess Haley 2026-10-26 [fraction value kind]); a percent is
    # kept as its source_value with source_unit om:percent.
    "fraction": [("fraction", "one", "om:one")],
    "ph": [("ph", "pH", "UO:0000196")],
    # gain: the source unit picks the slot; the two are not converted into each
    # other (Jess Haley 2026-12-27 [gain takes a ratio])
    "gain": [("decibels", "decibel", "om:decibel"), ("ratio", "one", "om:one")],
    "humidity": [("percent_relative_humidity", "percent", "om:percent")],
}

# The value kinds whose units may convert with an offset: canonical = factor *
# value + offset (DID-matlab did2.convert.toCanonical, VH-Lab/DID-matlab#779).
# Only a unit whose zero is not its canonical unit's zero has one: kelvin and
# degree Fahrenheit to degree Celsius (Jess Haley, 2026-12-11 [unit offsets
# when needed]: "the unit registry gains an offset column when the first unit
# that needs one (kelvin, degree Fahrenheit) is registered"; Jess Haley,
# 2026-12-27 [common units are registered], did_v2_go_forward_class_audit.md).
# tools/check_term_registry.py R19 refuses an `offset` on a unit of any other kind.
OFFSET_KINDS = ("temperature",)

# The entry and response `unit` slots that must be bound terms (C2 [units bound],
# M1 [remaining units bound]): (class, dotted field path). A value kind's cell
# is named for its kind ([a quantity cell is named for its kind], Jess Haley,
# 2026-12-02): `tuning_curve.tuning_curve.response_unit`. The contrast
# sensitivity cell is declared by contrast_sensitivity_calculation since the
# kind retired into it ([contrast sensitivity is its calculator's shape], Jess
# Haley, 2026-12-16; did-schema #591).
BOUND_UNIT_FIELDS = [
    ("statement", "conditions.unit"), ("data_body", "conditions.unit"),
    ("interaction", "method.parameters.unit"), ("method", "parameters.unit"),
    ("relation", "method.parameters.unit"),
    # `clock_alignment_configuration`'s copy left with the class (2026-12-15,
    # [configuration shape removed])
    # `acquisition_epoch`'s copy left with the class (2026-11-19, [retired
    # classes leave V2] step 3)
    ("data", "covariates.unit"),
    ("tuning_curve", "tuning_curve.response_unit"), ("contrast_sensitivity_calculation", "contrast_sensitivity.response_unit"),
    # bound like tuning_curve's (Jess Haley 2026-10-22 [harmonic response unit
    # bound]; 2026-12-27 [fixed units are machine-readable])
    ("harmonic_component", "harmonic_component.response_unit"),
    ("model_fit", "model_fit.independent_variables.unit"), ("model_fit", "model_fit.dependent_variable.unit"),
    # a named tuning calculator's fits are its class's own block ([one real class
    # per calculator], Jess Haley, 2026-12-11); tuning_curve keeps only the curve
    ("orientation_direction_tuning_calculation", "orientation_direction_tuning.model_fit.independent_variables.unit"),
    ("orientation_direction_tuning_calculation", "orientation_direction_tuning.model_fit.dependent_variable.unit"),
    ("orientation_direction_tuning_calculation", "orientation_direction_tuning.model_fit.coefficients.unit"),
    ("orientation_direction_tuning_calculation", "orientation_direction_tuning.model_fit.constraints.unit"),
    ("contrast_tuning_calculation", "contrast_tuning.model_fit.independent_variables.unit"),
    ("contrast_tuning_calculation", "contrast_tuning.model_fit.dependent_variable.unit"),
    ("contrast_tuning_calculation", "contrast_tuning.model_fit.coefficients.unit"),
    ("contrast_tuning_calculation", "contrast_tuning.model_fit.constraints.unit"),
    ("spatial_frequency_tuning_calculation", "spatial_frequency_tuning.model_fit.independent_variables.unit"),
    ("spatial_frequency_tuning_calculation", "spatial_frequency_tuning.model_fit.dependent_variable.unit"),
    ("spatial_frequency_tuning_calculation", "spatial_frequency_tuning.model_fit.coefficients.unit"),
    ("spatial_frequency_tuning_calculation", "spatial_frequency_tuning.model_fit.constraints.unit"),
    ("temporal_frequency_tuning_calculation", "temporal_frequency_tuning.model_fit.independent_variables.unit"),
    ("temporal_frequency_tuning_calculation", "temporal_frequency_tuning.model_fit.dependent_variable.unit"),
    ("temporal_frequency_tuning_calculation", "temporal_frequency_tuning.model_fit.coefficients.unit"),
    ("temporal_frequency_tuning_calculation", "temporal_frequency_tuning.model_fit.constraints.unit"),
    ("speed_tuning_calculation", "speed_tuning.model_fit.independent_variables.unit"),
    ("speed_tuning_calculation", "speed_tuning.model_fit.dependent_variable.unit"),
    ("speed_tuning_calculation", "speed_tuning.model_fit.coefficients.unit"),
    ("speed_tuning_calculation", "speed_tuning.model_fit.constraints.unit"),
    ("contrast_sensitivity_calculation", "contrast_sensitivity.model_fit.independent_variables.unit"),
    ("contrast_sensitivity_calculation", "contrast_sensitivity.model_fit.dependent_variable.unit"),
    # a fit coefficient or constraint is an ordinary list item, its unit bound as
    # every entry's is ([one shape for measured numbers], section 8 answer 5)
    ("model_fit", "model_fit.coefficients.unit"), ("model_fit", "model_fit.constraints.unit"),
    ("contrast_sensitivity_calculation", "contrast_sensitivity.model_fit.coefficients.unit"),
    ("contrast_sensitivity_calculation", "contrast_sensitivity.model_fit.constraints.unit"),
]


def _walk(fields, path=""):
    for f in fields or []:
        p = path + f["name"]
        yield p, f
        yield from _walk(f.get("fields"), p + ".")


def check(classes, terms):
    """classes: {name: class json}; terms: registry rows.
    Returns (failures, listed, counts)."""
    by_node = {(t.get("node") or "").lower(): t for t in terms if t.get("node")}
    fails, listed = [], []
    n_cells = 0
    for cn, d in sorted(classes.items()):
        for path, f in _walk(d.get("fields")):
            if isinstance(f.get("type"), list) or f.get("type") not in CANONICAL_UNITS:
                # a choice of value leaves ([a field may be typed as one of two
                # value leaves]) is checked through each leaf's own class
                continue
            n_cells += 1
            cell = f.get("fields")
            if not cell:
                # A reference ([quantity reference type], Jess Haley 2026-10-27):
                # the field names its value class and the cell is read from it.
                src = classes.get(f["type"]) or {}
                cell = next((x.get("fields") for x in src.get("fields", [])
                             if x["name"] == f["type"]), None) or []
            subs = [x["name"] for x in cell]
            got = subs[:subs.index("source_unit")] if "source_unit" in subs else subs
            want = [s for s, _, _ in CANONICAL_UNITS[f["type"]]]
            if got != want:
                fails.append(f"R11 {cn}.{path} ({f['type']}): canonical slots {got}, "
                             f"the list says {want}")
    n_units = 0
    for kind, slots in CANONICAL_UNITS.items():
        for slot, name, node in slots:
            n_units += 1
            if not node:
                listed.append(f"{kind}.{slot}: unit '{name}' has no registered term")
                continue
            t = by_node.get(node.lower())
            if t is None:
                fails.append(f"R11 {kind}.{slot}: unit {node} is not in the term registry")
            elif t["name"] != name:
                fails.append(f"R11 {kind}.{slot}: unit {node} is registered as "
                             f"{t['name']!r}, the list says {name!r}")
    n_declared = 0
    for cn, d in sorted(classes.items()):
        declared = d.get("canonical")
        if cn not in CANONICAL_UNITS:
            if declared is not None:
                fails.append(f"R11 {cn}: declares `canonical` but is not in the canonical-unit list")
            continue
        n_declared += 1
        want = [{"field": s, "unit": {"node": node, "name": name}}
                for s, name, node in CANONICAL_UNITS[cn]]
        if declared != want:
            fails.append(f"R11 {cn}: `canonical` is {declared!r}, the list says {want!r}")
    for cn, path in BOUND_UNIT_FIELDS:
        d = classes.get(cn)
        f = dict(_walk(d.get("fields"))).get(path) if d else None
        if f is None:
            fails.append(f"R11 {cn}.{path}: no such field")
        elif f.get("type") != "ontology_term" or not (f.get("constraints") or {}).get("binding"):
            fails.append(f"R11 {cn}.{path}: not a bound term")
    n_fixed = 0
    for cn, d in sorted(classes.items()):
        declared = sorted(p for p, f in _walk(d.get("fields")) if "fixed_unit" in f)
        for p, f in _walk(d.get("fields")):
            if "fixed_unit" not in f:
                continue
            n_fixed += 1
            u = f["fixed_unit"]
            if f.get("fields"):
                fails.append(f"R11 {cn}.{p}: declares `fixed_unit` but has fields of its own")
            if not isinstance(u, dict) or set(u) != {"node", "name"}:
                fails.append(f"R11 {cn}.{p}: `fixed_unit` {u!r} is not a term {{node, name}}")
                continue
            t = by_node.get((u.get("node") or "").lower())
            if t is None:
                fails.append(f"R11 {cn}.{p}: fixed unit {u!r} is not in the term registry")
            elif t["name"] != u.get("name"):
                fails.append(f"R11 {cn}.{p}: fixed unit {u['node']} is registered as "
                             f"{t['name']!r}, the field says {u.get('name')!r}")
        rule = [r for r in d.get("rules") or [] if r.get("name") == "fixed_unit"]
        if declared and not rule:
            fails.append(f"R11 {cn}: declares `fixed_unit` on {len(declared)} field(s) but not "
                         f"rule `fixed_unit`, so nothing checks them")
        elif rule and sorted(rule[0].get("fields") or []) != declared:
            fails.append(f"R11 {cn}: rule `fixed_unit` lists {sorted(rule[0].get('fields') or [])}, "
                         f"the fields declaring `fixed_unit` are {declared}")
    return fails, listed, {"cells": n_cells, "units": n_units, "declared": n_declared,
                           "bound_unit_fields": len(BOUND_UNIT_FIELDS),
                           "fixed_unit_fields": n_fixed}


if __name__ == "__main__":
    for kind, slots in CANONICAL_UNITS.items():
        for slot, name, node in slots:
            print(f"{kind:18} {slot:28} {name:28} {node or '(no registered term)'}")
