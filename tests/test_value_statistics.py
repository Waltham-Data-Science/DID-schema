"""A quantity value carries what it is and what is reported beside it.

Decided by Jess Haley, 2026-12-27 [a value carries its statistics]
(did_v2_go_forward_class_audit.md; did-schema#663): every quantity value kind
gets two optional fields in its shared cell, `aggregate` (a term saying what the
value is: mean, median, maximum, ...; absent = a single measurement) and
`statistics` (an open list of what is reported alongside the value, each entry
in the shared entry shape). Fit coefficients take the same `statistics`, and,
by [fit coefficients carry their uncertainty] (did-schema#658), the same
`approximate` and `tolerance` as every other numeric entry. Decided by Jess
Haley, 2026-12-27 [one term for maximum]: `aggregate` draws its maximum and
minimum from STATO.

Each quantity kind's class file declares its own copy of the cell (there is no
shared template), so these tests pin the two new fields IDENTICAL, documentation
included, on every quantity cell: a copy edited alone fails here.

`time` and `count` were held until DID-matlab accepted the fields there
(CLAUDE.md section 3, siblings first): VH-Lab/DID-matlab#766 (merged into V2 at
8d2615b1) made `testBuildTimeCells` accept a time cell with or without them and
`numericShapeFields`' `isCountCell` recognise a count cell that declares them.
Both now declare them (did-schema#663). `count` has no `source_unit`, so it is
added to the quantity cells by name.

Decided by Jess Haley, 2026-12-29 [a confidence interval is two entries]: a
confidence interval is two `statistics` entries, lower confidence limit
(STATO:0000315) and upper confidence limit (STATO:0000314).
"""
import glob
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
V = os.path.join(REPO, "schemas", "did_v2")
REGISTRY = os.path.join(REPO, "schemas", "registry", "did_v2_term_registry.json")
AGGREGATE = {"NCIT:C53319", "NCIT:C28007", "STATO:0000151", "STATO:0000150"}
STATISTIC_TERMS = {"STATO:0000237", "STATO:0000037", "STATO:0000035", "STATO:0000088",
                   "STATO:0000314", "STATO:0000315"}
# `conditions` last: a confidence limit's level ([a confidence interval is two
# entries]; the statement's own `conditions` declaration, copied).
ENTRY = ["variable", "unit", "source_unit", "approximate", "numeric", "source_numeric",
         "tolerance", "count", "conditions"]


def _load(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def _quantity_cells():
    """{kind: its cell's fields}, for every value kind whose cell declares a
    `source_unit` and a `source_numeric` (a measured number with a unit), and
    `count` (a whole number, no unit)."""
    out = {}
    files = sorted(glob.glob(os.path.join(V, "value", "*.json")))
    assert files, "no value class files read"
    for p in files:
        d = _load(p)
        cn = d["document_class"]["class_name"]
        cell = next((x for x in d["fields"] if x["name"] == cn), None)
        if not cell or not cell.get("fields"):
            continue
        names = [x["name"] for x in cell["fields"]]
        if ("source_unit" in names and "source_numeric" in names) or cn == "count":
            out[cn] = {x["name"]: x for x in cell["fields"]}
    return out


def _strip(f):
    return {k: v for k, v in f.items() if k != "documentation"}


def test_every_quantity_cell_declares_both_identically():
    cells = _quantity_cells()
    assert len(cells) == 31, f"read {len(cells)} quantity cells: {sorted(cells)}"
    assert {"time", "count"} <= set(cells)
    first = None
    for k, c in sorted(cells.items()):
        assert "aggregate" in c and "statistics" in c, k
        pair = (c["aggregate"], c["statistics"])
        first = first or (k, pair)
        assert pair == first[1], f"{k}'s aggregate/statistics differ from {first[0]}'s"


def test_both_are_optional_and_shaped_as_decided():
    cells = _quantity_cells()
    c = cells["mass"]
    agg, st = c["aggregate"], c["statistics"]
    assert agg["type"] == "ontology_term" and agg["mustBeNonEmpty"] is False
    assert agg["mustBeScalar"] is True
    b = agg["constraints"]["binding"]
    assert {v["node"] for v in b["values"]} == AGGREGATE
    assert "[a value carries its statistics]" in agg["documentation"]
    assert st["type"] == "structure" and st["mustBeNonEmpty"] is False
    assert st["mustBeScalar"] is False
    assert [x["name"] for x in st["fields"]] == ENTRY
    sub = {x["name"]: x for x in st["fields"]}
    assert sub["variable"]["mustBeNonEmpty"] is True     # every bound variable required
    # a series value's entry holds one number per position
    for n in ("numeric", "source_numeric", "count"):
        assert sub[n]["mustBeScalar"] is False, n
    assert "[a value carries its statistics]" in st["documentation"]
    assert "[a confidence interval is two entries]" in st["documentation"]
    for node in ("STATO:0000314", "STATO:0000315"):
        assert node in sub["variable"]["documentation"], node
    # never a canonical: the quantity list leaves them out
    meta = _load(os.path.join(REPO, "schemas", "generated", "quantity_list_meta.json"))
    rows = meta["quantities"]
    assert rows, "quantity list read empty"
    for r in rows:
        assert not {"aggregate", "statistics"} & set(r["canonicals"]), r["class_name"]


def test_statistic_entry_is_the_condition_entry_in_part():
    """The shared entry shape: each statistics slot is declared as a
    condition's slot of the same name is (documentation and the series
    arrays aside)."""
    st = {x["name"]: x for x in _quantity_cells()["mass"]["statistics"]["fields"]}
    cond = {x["name"]: x for x in next(
        f for f in _load(os.path.join(V, "statement.json"))["fields"]
        if f["name"] == "conditions")["fields"]}
    for n in ("variable", "unit", "source_unit", "approximate", "tolerance"):
        assert _strip(st[n]) == _strip(cond[n]), n
    assert st["numeric"]["type"] == cond["numeric"]["type"] == "matrix"
    assert st["count"]["type"] == cond["count"]["type"] == "integer"
    # a limit's level: the statement's `conditions` declaration, verbatim
    # ([a confidence interval is two entries]; DID-matlab's
    # statisticsConditionsSchema test helper writes the same copy)
    decl = next(f for f in _load(os.path.join(V, "statement.json"))["fields"]
                if f["name"] == "conditions")
    assert st["conditions"] == decl


def test_fit_coefficients_carry_approximate_tolerance_and_statistics():
    mass_stats = _strip(_quantity_cells()["mass"]["statistics"])
    for cls in ("model_fit", "polynomial"):
        d = _load(os.path.join(V, "value", f"{cls}.json"))
        cell = next(x for x in d["fields"] if x["name"] == cls)
        coef = {x["name"]: x for x in next(
            x for x in cell["fields"] if x["name"] == "coefficients")["fields"]}
        for n in ("approximate", "tolerance", "statistics"):
            assert n in coef, f"{cls}.coefficients.{n}"
            assert coef[n]["mustBeNonEmpty"] is False
        assert "[fit coefficients carry their uncertainty]" in coef["tolerance"]["documentation"]
        assert _strip(coef["statistics"]) == mass_stats, cls


TUNING_FITS = ("orientation_direction_tuning", "contrast_tuning", "contrast_sensitivity",
               "spatial_frequency_tuning", "temporal_frequency_tuning", "speed_tuning")


def _calculator_coefficients():
    """{calculator: its `model_fit.coefficients` fields}, for every class under
    calculation/ whose own block declares a `model_fit` with `coefficients`."""
    out = {}
    files = sorted(glob.glob(os.path.join(V, "calculation", "*.json")))
    assert files, "no calculation class files read"
    for p in files:
        d = _load(p)
        cn = d["document_class"]["class_name"]
        blk = next((x for x in d["fields"] if x["name"] == cn.replace("_calculation", "")), None)
        fit = next((x for x in (blk or {}).get("fields", []) if x["name"] == "model_fit"), None)
        coef = next((x for x in (fit or {}).get("fields", []) if x["name"] == "coefficients"), None)
        if coef:
            out[cn.replace("_calculation", "")] = {x["name"]: x for x in coef["fields"]}
    return out


def test_tuning_fit_coefficients_match_model_fits():
    """Decided by Jess Haley, 2026-12-28 [tuning fits carry their uncertainty]
    (did_v2_go_forward_class_audit.md; did-schema#658): each tuning calculator
    keeps its own copy of the fit's coefficients, and every copy declares
    `approximate`, `tolerance` and `statistics` IDENTICALLY to `model_fit`'s and
    `polynomial`'s, documentation included, so a copy edited alone fails here.
    The calculators' other coefficient slots match `model_fit`'s too, `power`
    included since the calculators declare the shared fit entry (Decided by
    Jess Haley, 2026-12-29 [the shared fit entry]; validate_v_eta R22 checks
    the whole entry)."""
    calcs = _calculator_coefficients()
    assert sorted(calcs) == sorted(TUNING_FITS), f"read {len(calcs)}: {sorted(calcs)}"
    ref = {}
    for cls in ("model_fit", "polynomial"):
        d = _load(os.path.join(V, "value", f"{cls}.json"))
        cell = next(x for x in d["fields"] if x["name"] == cls)
        ref[cls] = {x["name"]: x for x in next(
            x for x in cell["fields"] if x["name"] == "coefficients")["fields"]}
    mf = ref["model_fit"]
    for cls, coef in sorted(calcs.items()):
        for n in ("approximate", "tolerance", "statistics"):
            assert n in coef, f"{cls}.model_fit.coefficients.{n}"
            assert coef[n] == mf[n] == ref["polynomial"][n], f"{cls}.{n} differs from model_fit's"
        assert set(coef) == set(mf), (cls, sorted(coef))
        for n, f in coef.items():
            assert f == mf[n], f"{cls}.model_fit.coefficients.{n} differs from model_fit's"


def test_the_terms_are_registered():
    nodes = {t["node"] for t in _load(REGISTRY)["terms"]}
    assert len(nodes) > 1000, f"read {len(nodes)} registered nodes"
    assert AGGREGATE <= nodes, sorted(AGGREGATE - nodes)
    assert STATISTIC_TERMS <= nodes, sorted(STATISTIC_TERMS - nodes)


def test_calculation_inputs_are_ordered():
    """Decided by Jess Haley, 2026-12-27 [calculation inputs are ordered]
    (did-schema#666)."""
    d = _load(os.path.join(V, "calculation", "calculation.json"))
    e = next(x for x in d["depends_on"] if x["name"] == "input_id")
    assert e["ordered"] is True
    assert "[calculation inputs are ordered]" in e["documentation"]
