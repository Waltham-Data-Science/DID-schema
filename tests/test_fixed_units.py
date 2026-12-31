"""[fixed units are machine-readable] (Decided by Jess Haley, 2026-12-27,
did_v2_go_forward_class_audit.md; did-schema #660): each fixed-unit field of
the named calculators carries `fixed_unit`, the registered unit term its number
is in, its class declares rule `fixed_unit` (checked by DID-matlab
+did2/+build/private/checkRules.m, VH-Lab/DID-matlab#744), and
`harmonic_component` has a bound `response_unit` like `tuning_curve`'s.
tools/canonical_units.py (check_term_registry R11) checks the declarations."""
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import canonical_units as cu  # noqa: E402
import schema_paths as SP  # noqa: E402

CALCULATORS = ("contrast_sensitivity_calculation", "contrast_tuning_calculation",
               "orientation_direction_tuning_calculation", "spatial_frequency_tuning_calculation",
               "speed_tuning_calculation", "temporal_frequency_tuning_calculation")


def _classes():
    out = {}
    for f in SP.class_files(ROOT):
        with open(f, encoding="utf-8") as h:
            d = json.load(h)
        if "document_class" in d:
            out[d["document_class"]["class_name"]] = d
    return out


def _terms():
    with open(SP.registry("did_v2_term_registry.json", ROOT), encoding="utf-8") as h:
        return json.load(h)["terms"]


def _field(d, path):
    return dict(cu._walk(d.get("fields")))[path]


def test_every_named_calculator_declares_the_rule_on_its_fixed_unit_fields():
    classes = _classes()
    for cn in CALCULATORS:
        fixed = [p for p, f in cu._walk(classes[cn]["fields"]) if "fixed_unit" in f]
        rule = [r for r in classes[cn].get("rules", []) if r["name"] == "fixed_unit"]
        assert fixed, f"{cn} declares no fixed_unit"
        assert len(rule) == 1 and sorted(rule[0]["fields"]) == sorted(fixed), cn


def test_the_fixed_units_are_the_documented_ones():
    classes = _classes()
    tf = classes["temporal_frequency_tuning_calculation"]
    assert _field(tf, "temporal_frequency_tuning.model_fit.metrics.preferred_value")["fixed_unit"] == \
        {"node": "om:hertz", "name": "hertz"}
    od = classes["orientation_direction_tuning_calculation"]
    assert _field(od, "orientation_direction_tuning.circular_statistics.direction_preference")["fixed_unit"] == \
        {"node": "om:degree", "name": "degree"}
    sf = classes["spatial_frequency_tuning_calculation"]
    assert _field(sf, "spatial_frequency_tuning.interpolated_values.preferred_value")["fixed_unit"]["name"] == \
        "cycles per degree"
    assert _field(sf, "spatial_frequency_tuning.significance.visual_response_anova_p")["fixed_unit"] == \
        {"node": "om:one", "name": "one"}
    # [octave is an EMPTY unit] (Jess Haley, 2026-12-31): the four bandwidth
    # fields are in octaves, EMPTY:0000608
    octave = {"node": "EMPTY:0000608", "name": "octave"}
    for cn, top in (("spatial_frequency_tuning_calculation", "spatial_frequency_tuning"),
                    ("temporal_frequency_tuning_calculation", "temporal_frequency_tuning")):
        for path in ("interpolated_values.bandwidth", "model_fit.metrics.bandwidth"):
            assert _field(classes[cn], f"{top}.{path}")["fixed_unit"] == octave, (cn, path)


def test_the_check_passes_on_the_tree_and_counts_the_fields():
    fails, _, n = cu.check(_classes(), _terms())
    assert fails == []
    assert n["fixed_unit_fields"] > 0


def test_a_fixed_unit_with_no_rule_fails():
    classes = copy.deepcopy(_classes())
    d = classes["speed_tuning_calculation"]
    d["rules"] = [r for r in d["rules"] if r["name"] != "fixed_unit"]
    fails, _, _ = cu.check(classes, _terms())
    assert any("speed_tuning_calculation" in x and "not rule `fixed_unit`" in x for x in fails)


def test_an_unregistered_spelling_of_a_fixed_unit_fails():
    classes = copy.deepcopy(_classes())
    f = _field(classes["temporal_frequency_tuning_calculation"],
               "temporal_frequency_tuning.interpolated_values.preferred_value")
    f["fixed_unit"] = {"node": "om:hertz", "name": "Hz"}
    fails, _, _ = cu.check(classes, _terms())
    assert any("registered as 'hertz'" in x for x in fails)


def test_harmonic_component_response_unit_is_bound_like_tuning_curves():
    classes = _classes()
    h = _field(classes["harmonic_component"], "harmonic_component.response_unit")
    t = _field(classes["tuning_curve"], "tuning_curve.response_unit")
    assert h["type"] == t["type"] == "ontology_term"
    assert h["constraints"] == t["constraints"]
    assert ("harmonic_component", "harmonic_component.response_unit") in cu.BOUND_UNIT_FIELDS
