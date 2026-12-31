"""tools/check_term_registry.py: one term per meaning (tenet T19)."""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check_term_registry as ctr

CURIES = {"prefixes": {
    "ncit": {"spelling": "NCIT", "synonyms": ["NCI"]},
    "empty": {"spelling": "EMPTY", "synonyms": []},
    "om": {"spelling": "om", "synonyms": []},
    "wikidata": {"spelling": "wikidata", "synonyms": ["wd"]},
}}


def registry(*terms):
    return {"description": "test", "terms": list(terms)}


def term(name, node, status="decided", definition="d", obsolete=False, number_unit=False,
         equivalent=None, synonyms=None, canonical_unit=False, factor=False):
    return {"name": name, "node": node, "status": status, "definition": definition,
            "decided": "J, 2026-10-22", "first_used_in": "test", "obsolete": obsolete,
            "number_unit": number_unit, "canonical_unit": canonical_unit, "factor": factor,
            "equivalent": equivalent or [],
            "synonyms": [] if synonyms is None else synonyms}


def run(src):
    return ctr.check(src, copy.deepcopy(src), CURIES)


def test_a_clean_registry_passes():
    src = registry(term("Median", "NCIT:C28007"), term("body midpoint", "", "staged"))
    terms, staged, failures = run(src)
    assert (len(terms), staged, failures) == (2, 1, [])


def test_two_entries_for_one_node_fail_even_spelled_differently():
    src = registry(term("Median", "NCIT:C28007"), term("median value", "NCI:C28007"))
    failures = run(src)[2]
    assert any(f.startswith("R1") for f in failures)
    assert any("is written NCIT:C28007" in f for f in failures)


def test_two_entries_for_one_name_fail_ignoring_case():
    src = registry(term("Median", "NCIT:C28007"), term("median", "EMPTY:0000001"))
    assert any(f.startswith("R2") for f in run(src)[2])


def test_two_entries_for_one_name_fail_ignoring_spaces_underscores_and_hyphens():
    # [term names match ignoring spacing] (Jess Haley, 2026-10-29): DID-matlab
    # finds "path name" as Pathname, so the two cannot both be registered
    src = registry(term("Pathname", "NCIT:C47922"), term("path_name", "EMPTY:0000001"))
    assert any(f.startswith("R2") for f in run(src)[2])
    src = registry(term("Pathname", "NCIT:C47922"), term("path names", "EMPTY:0000001"))
    assert not any(f.startswith("R2") for f in run(src)[2])


CURIES_SW = {"prefixes": dict(CURIES["prefixes"], iao={"spelling": "IAO", "synonyms": []},
                               credit={"spelling": "credit", "synonyms": []})}


def r2(src, lists):
    return [f for f in ctr.check(src, copy.deepcopy(src), CURIES_SW, lists)[2] if f.startswith("R2")]


def test_a_shared_name_passes_when_no_one_value_list_holds_both():
    # [one name per term, per value list] (Jess Haley, 2026-12-31): the entity
    # type `software` and the CRediT role `software` are in different lists
    src = registry(term("software", "IAO:0000010"), term("software", "credit:software"))
    lists = [("entity_type_bindings", ["IAO:0000010", "COB:0000022"]),
             ("directed_relation.roles", ["credit:software", "credit:methodology"])]
    assert r2(src, lists) == []
    assert ctr.shared_names(src, CURIES_SW, lists) == [
        ("'software': IAO:0000010 in entity_type_bindings; "
         "credit:software in directed_relation.roles")]
    # spelling is ignored as before (did2.schema.termNameKey)
    src = registry(term("Software", "IAO:0000010"), term("soft-ware", "credit:software"))
    assert r2(src, lists) == []


def test_a_shared_name_fails_when_one_value_list_holds_both():
    src = registry(term("software", "IAO:0000010"), term("software", "credit:software"))
    lists = [("entity_type_bindings", ["IAO:0000010"]),
             ("directed_relation.roles", ["credit:software", "iao:0000010"])]   # prefix by key
    got = r2(src, lists)
    assert len(got) == 1 and "directed_relation.roles" in got[0] and "holds 2 terms" in got[0], got


def test_a_shared_name_fails_when_either_term_is_in_no_value_list():
    # a term in no list can be written in any open slot, so its name stays one
    # per registry (Builder's choice: at least as strict as before for it)
    src = registry(term("software", "IAO:0000010"), term("software", "credit:software"))
    got = r2(src, [("entity_type_bindings", ["IAO:0000010"])])
    assert len(got) == 1 and "credit:software is in no value list" in got[0], got
    assert len(r2(src, [])) == 2
    # a staged term is in no list
    src = registry(term("software", "IAO:0000010"), term("software", "", "staged"))
    got = r2(src, [("entity_type_bindings", ["IAO:0000010"])])
    assert len(got) == 1 and "this staged term is in no value list" in got[0], got


def test_without_value_lists_a_name_is_one_per_registry():
    # check() with no lists (propose_terms.py, the tests above) keeps R2 registry-wide
    src = registry(term("software", "IAO:0000010"), term("software", "credit:software"))
    assert len(r2(src, None)) == 1


def test_value_lists_reads_every_list_a_writer_picks_from():
    docs = [{"document_class": {"class_name": "directed_relation"}, "fields": [
        {"name": "roles", "constraints": {"binding": {"strength": "preferred", "values": [
            {"node": "credit:software", "name": "software"}]}}},
        {"name": "relation", "fields": [{"name": "kind", "constraints": {"binding": {
            "strength": "required", "values": [{"node": "NCIT:C1", "name": "a"}]}}}]},
        {"name": "notes", "constraints": {}}]}]
    bindings = {
        "subject_statement_bindings": [{"variable": {"name": "v"}, "values": [{"node": "NCIT:C2", "name": "b"}]},
                                       {"variable": {"name": "w"}, "root_node": "NCIT:C9"}],
        "condition_bindings": [{"variable": {"name": "c"}, "values": [{"node": "NCIT:C3", "name": "c"}]}],
        "unit_bindings": [{"variable": {"name": "u"}, "source_units": [{"node": "om:second-Time", "name": "second"}]}],
        "entity_type_bindings": [{"type": "software", "node": "IAO:0000010"}],
        "relation_bindings": [{"relation": {"node": "BFO:0000050", "name": "part of"}}]}
    got = dict(ctr.value_lists(bindings, docs))
    assert got == {"directed_relation.roles": ["credit:software"],
                   "directed_relation.relation.kind": ["NCIT:C1"],
                   "binding 'v'": ["NCIT:C2"],
                   "condition binding 'c'": ["NCIT:C3"],
                   "unit binding 'u'": ["om:second-Time"],
                   "entity_type_bindings": ["IAO:0000010"],
                   "relation_bindings": ["BFO:0000050"]}, got


def test_status_and_node_must_agree():
    src = registry(term("a", "", "decided"), term("b", "NCIT:C1", "staged"), term("c", "NCIT:C2", "maybe"))
    failures = [f[:2] for f in run(src)[2]]
    assert failures.count("R3") == 3


def test_an_unknown_prefix_fails():
    assert any(f.startswith("R4") for f in run(registry(term("x", "WBbt:0005739")))[2])


def test_a_minted_or_staged_term_needs_a_definition():
    src = registry(term("x", "EMPTY:0000001", definition=""), term("y", "", "staged", ""))
    assert [f[:2] for f in run(src)[2]] == ["R5", "R5"]


def test_the_built_copy_must_match_the_source():
    src = registry(term("Median", "NCIT:C28007"))
    built = registry(term("Median", "NCIT:C28007"), term("extra", "NCIT:C1"))
    assert any(f.startswith("R6") for f in ctr.check(src, built, CURIES)[2])
    assert any(f.startswith("R6") for f in ctr.check(src, None, CURIES)[2])


def test_the_real_registry_passes_and_is_built():
    src = ctr._load(ctr.SOURCE)
    built = ctr._load(ctr.BUILT)
    curies = ctr._load(ctr.CURIES)
    terms, _, failures = ctr.check(src, built, curies, ctr.repo_value_lists())
    assert failures == []
    assert len(terms) > 0


def test_an_empty_term_must_carry_the_ontologys_label_and_definition():
    terms = [{"name": "target seeding OD600", "node": "EMPTY:0000105",
              "definition": "planned", "status": "decided"}]
    assert ctr.check_empty(terms, {"0000105": ("target seeding OD600", "planned")}) == []
    bad = ctr.check_empty(terms, {"0000105": ("bacterial OD600", "planned, in units")})
    assert len(bad) == 2 and all(b.startswith("R7 EMPTY:0000105") for b in bad)
    assert ctr.check_empty(terms, {}) == [
        "R7 EMPTY:0000105 (target seeding OD600): not in empty-ontology"]


def test_a_binding_variable_the_registry_names_must_carry_its_node():
    terms = [term("Species", "NCIT:C45293")]
    stale = {"subject_statement_bindings": [{"variable": {"node": "", "name": "species"}}]}
    failures, _ = ctr.check_bindings(terms, stale)
    assert len(failures) == 1 and failures[0].startswith("R8")
    built = {"subject_statement_bindings": [
        {"variable": {"node": "NCIT:C45293", "name": "species"}},
        {"variable": {"node": "", "name": "cell type"}}]}
    failures, report = ctr.check_bindings(terms, built)
    assert failures == []
    assert any("'cell type': no node, NOT in the term registry" in r for r in report)


def test_the_built_bindings_take_their_nodes_from_the_registry():
    reg = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    nodes = {r["variable"]["name"]: r["variable"]["node"]
             for r in reg["subject_statement_bindings"]}
    # named by the registered labels (Jess Haley 2026-10-22 [developmental stage])
    assert nodes["Species"] == "NCIT:C45293"
    assert nodes["Developmental Stage"] == "NCIT:C43531"


# Jess Haley, 2026-10-21 (binding variables): each decided row is named by its
# registered term's label and carries that term's node.
DECIDED_BINDING_VARIABLES = {
    "study design independent variable": "OBI:0000750",   # was `factors`
    "Gene Expression": "NCIT:C16608",                     # was `gene expression`
    "cell type": "EFO:0000324",
    "Equipment Type": "NCIT:C178920",                     # was `instrument type`
    "material type": "EMPTY:0000354",
    "culture type": "EMPTY:0000357",                     # Jess Haley, 2026-10-21
    "ethics jurisdiction": "EMPTY:0000359",               # replaces ethics assessment, 2026-10-21
    "experimental approach": "EMPTY:0000356",
    "Open or Controlled Data Access Indicator": "NCIT:C175887",  # was `accessibility`
}


def test_the_decided_binding_variables_carry_their_registered_term():
    reg = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    nodes = {r["variable"]["name"]: r["variable"]["node"]
             for r in reg["subject_statement_bindings"]}
    for name, node in DECIDED_BINDING_VARIABLES.items():
        assert nodes.get(name) == node, (name, nodes.get(name))
    for old in ("factors", "design", "gene expression", "instrument type", "accessibility",
                "study design", "ethics assessment"):
        assert old not in nodes, old
    registered = {t["node"]: t["name"] for t in ctr._load(ctr.SOURCE)["terms"] if t.get("node")}
    for name, node in DECIDED_BINDING_VARIABLES.items():
        assert registered.get(node) == name, (node, registered.get(node))


def test_no_binding_variable_is_unregistered():
    terms = [t for t in ctr._load(ctr.SOURCE)["terms"]]
    built = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    failures, report = ctr.check_bindings(terms, built)
    assert failures == []
    assert not [r for r in report if "NOT in the term registry" in r], report


# Jess Haley, 2026-10-21 (value sets): a binding row may carry a CLOSED list of
# value terms, each registered; an empty list is legal; Gene Expression is not
# term-valued.

def test_a_closed_value_list_must_hold_registered_terms():
    terms = [term("assay plate", "EMPTY:0000321"), term("Petri Dish", "NCIT:C96141")]
    ok = {"subject_statement_bindings": [
        {"variable": {"node": "EMPTY:0000354", "name": "material type"},
         "values": [{"node": "EMPTY:0000321", "name": "assay plate"},
                    {"node": "NCIT:C96141", "name": "Petri Dish"}]},
        {"variable": {"node": "EMPTY:9", "name": "empty for now"}, "values": []}]}
    failures, report, n = ctr.check_value_sets(terms, ok)
    assert failures == [] and n == 2
    assert any("closed list of 0 value(s)" in r for r in report)
    bad = {"subject_statement_bindings": [
        {"variable": {"node": "EMPTY:0000354", "name": "material type"},
         "values": [{"node": "EMPTY:0000999", "name": "made up"},
                    {"node": "NCIT:C96141", "name": "petri dish"}]}]}
    failures, _, _ = ctr.check_value_sets(terms, bad)
    assert len(failures) == 2 and all(f.startswith("R9") for f in failures)


def test_a_row_that_is_not_term_valued_is_not_a_gap():
    rows = {"subject_statement_bindings": [
        {"variable": {"node": "NCIT:C16608", "name": "Gene Expression"}, "term_valued": False}]}
    failures, report, _ = ctr.check_value_sets([], rows)
    assert failures == [] and report == ["R9   'Gene Expression': NOT TERM-VALUED (the value is data)"]


def test_the_decided_closed_value_lists():
    reg = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    rows = {r["variable"]["name"]: r for r in reg["subject_statement_bindings"]}

    def nodes(name):
        return [v["node"] for v in rows[name]["values"]]

    assert nodes("material type") == ["EMPTY:0000321", "EMPTY:0000319", "EMPTY:0000320", "NCIT:C96141"]
    assert nodes("culture type") == ["EMPTY:0000325"]
    assert nodes("Open or Controlled Data Access Indicator") == ["NCIT:C183346", "NCIT:C183345"]
    # openMINDS (latest): 197 sovereignState + 9 supranationalBody; 40 experimentalApproach
    assert len(nodes("ethics jurisdiction")) == 206
    assert all(n.startswith("wikidata:Q") for n in nodes("ethics jurisdiction"))
    assert "wikidata:Q30" in nodes("ethics jurisdiction")       # United States
    ea = nodes("experimental approach")
    assert len(ea) == 40 and "ILX:0739413" in ea and "EDAM:topic_0202" in ea
    # openMINDS (latest) technique 227 and semanticDataType 4, by openMINDS's own
    # ids (Jess Haley 2026-10-26 [census terms] T2), except three technique names
    # the registry already held (R2): brightfield and fluorescence microscopy, video tracking
    tq = nodes("Technique")
    assert len(tq) == 227 and len(set(tq)) == 227
    # and light-sheet fluorescence microscopy, now FBbi:00000369 with the openMINDS id
    # its equivalent (Jess Haley 2026-12-02 [one row for the light-sheet technique])
    assert sum(n.startswith("openminds:technique/") for n in tq) == 223
    assert "FBbi:00000369" in tq
    assert {"NCIT:C19827", "NCIT:C16856", "EMPTY:0000301"} <= set(tq)
    assert nodes("Scientific Data Type") == [
        "openminds:semanticDataType/derivedData", "openminds:semanticDataType/experimentalData",
        "openminds:semanticDataType/rawData", "openminds:semanticDataType/simulatedData"]
    assert rows["Gene Expression"]["term_valued"] is False
    assert "study design" not in rows and "ethics assessment" not in rows
    # [equipment type is the device kind list] (Jess Haley, 2026-10-29): the
    # registered device kinds, n-trode's multielectrode array first; the 17th is
    # [stimulator is SNOMED CT Stimulator] (2026-10-30); the 18th is spherical
    # treadmill EMPTY:0000598 ([terms for the library's comparison examples],
    # 2026-12-22)
    eq = nodes("Equipment Type")
    assert len(eq) == 18 and "EMPTY:0000598" in eq and eq[0] == "wikidata:Q1952355" and "SNOMEDCT:36645008" in eq
    # [format values are the best term from any vocabulary] (Jess Haley,
    # 2026-12-11): a rig's epoch file format values are a closed list; the
    # decided formats with a node; NewStim's MAT layout is EMPTY:0000585 since
    # [grating defined; stims.mat start; four parents] (2)
    ff = nodes("epoch file format")
    assert len(ff) == 12 and "EMPTY:0000549" in ff and "EMPTY:0000556" in ff
    assert "EMPTY:0000585" in ff
    # [MPEG-4 and TIFF are epoch file formats]: the Haley rig's video and image
    # files, by their registered EDAM rows
    assert "EDAM:format_3997" in ff and "EDAM:format_3591" in ff
    # [stimulus marker signal terms]: one value, active-low pulse
    assert nodes("stimulus marker signal") == ["EMPTY:0000587"]
    assert "openminds:contentTypes/application_vnd.spike2.sonpy.son" in ff
    failures, _, n = ctr.check_value_sets(ctr._load(ctr.SOURCE)["terms"], reg)
    assert failures == [] and n == 4 + 1 + 2 + 206 + 40 + 227 + 4 + 18 + 12 + 1   # epoch file format: 12 ([MPEG-4 and TIFF are epoch file formats]); Equipment Type: 18 ([terms for the library's comparison examples])


def test_every_row_has_one_shape():
    """R10: DID-matlab did2.schema.termIndex concatenates the rows, so a row with
    other keys than the rest breaks it (Jess Haley 2026-10-22 [vocabulary nodes]
    made rows carry `obsolete`)."""
    bad = term("Median", "NCIT:C28007")
    del bad["obsolete"]
    assert any(f.startswith("R10") for f in run(registry(bad))[2])


def test_an_obsolete_term_names_a_registered_term_to_consider():
    src = registry(term("onset time", "EMPTY:0000368"),
                   term("encounter onset time", "EMPTY:0000140",
                        obsolete={"consider": "EMPTY:0000368"}),
                   term("x", "EMPTY:0000001", obsolete={"consider": "EMPTY:0000999"}))
    fails = [f for f in run(src)[2] if f.startswith("R10")]
    assert len(fails) == 1 and "EMPTY:0000999" in fails[0], fails


def test_an_obsolete_term_matches_the_ontologys_obsolete_label():
    terms = [{"name": "encounter onset time", "node": "EMPTY:0000140", "definition": "d",
              "obsolete": {"consider": "EMPTY:0000368"}}]
    owl = {"0000140": ("obsolete encounter onset time", "d")}
    assert ctr.check_empty(terms, owl) == []
    terms[0]["obsolete"] = False
    assert ctr.check_empty(terms, owl) != []


def test_a_term_states_the_unit_of_its_number():
    """R12 (Jess Haley, 2026-10-26, did_v2_go_forward_class_audit.md [term-stated
    unit is generic]): when a term's definition states the unit its number takes,
    the registry row says so, as a registered unit term, and a migrator reads it
    there. First case: EMPTY:0000199, "(provided in hours)"."""
    hour = term("hour", "om:hour")
    ok = term("t", "EMPTY:0000199", number_unit={"node": "om:hour", "name": "hour"})
    assert run(registry(hour, ok))[2] == []
    bad = [term("u", "EMPTY:0000001", number_unit={"node": "om:minute", "name": "minute"}),
           term("v", "EMPTY:0000002", number_unit={"node": "om:hour", "name": "hours"}),
           term("w", "EMPTY:0000003", number_unit={"node": "NCIT:C28007", "name": "Median"}),
           term("x", "EMPTY:0000004", number_unit="hours"),
           term("Median", "NCIT:C28007")]
    fails = [f for f in run(registry(hour, *bad))[2] if f.startswith("R12")]
    assert len(fails) == 4, fails
    assert "not a registered term" in fails[0] and "registered as 'hour'" in fails[1]
    assert "not a unit term" in fails[2] and "not false or" in fails[3]


def test_a_unit_row_gives_its_canonical_unit_and_factor():
    """R16 (Jess Haley, 2026-11-17, did_v2_numeric_shape_plan.md [one shape for
    measured numbers], section 8 answer 3: "each unit's registry row gains
    canonical_unit and factor"): both false, or a registered canonical unit
    (itself canonical, factor 1) and a positive number."""
    sec = {"node": "om:second-Time", "name": "second"}
    second = term("second", "om:second-Time", canonical_unit=sec, factor=1)
    hour = term("hour", "om:hour", canonical_unit=sec, factor=3600)
    assert run(registry(second, hour))[2] == []
    bad = [term("a", "om:a", canonical_unit=sec, factor=False),
           term("b", "om:b", canonical_unit=sec, factor=0),
           term("c", "om:c", canonical_unit={"node": "om:minute", "name": "minute"}, factor=60),
           term("d", "om:d", canonical_unit={"node": "om:hour", "name": "hour"}, factor=3600),
           term("e", "om:e", canonical_unit=False, factor=2),
           term("f", "om:f", canonical_unit={"node": "om:second-Time", "name": "seconds"}, factor=1)]
    fails = [f for f in run(registry(second, hour, *bad))[2] if f.startswith("R16")]
    assert len(fails) == 6, fails
    assert "positive number" in fails[0] and "positive number" in fails[1]
    assert "not a registered term" in fails[2] and "not its own canonical unit" in fails[3]
    assert "not false or" in fails[4] and "registered as 'second'" in fails[5]


def test_the_live_registry_gives_every_canonical_unit_itself():
    terms = ctr._load(ctr.SOURCE)["terms"]
    assert ctr.check_canonical_unit_rows(terms) == []
    by = {t["node"]: t for t in terms}
    assert by["om:millivolt"]["canonical_unit"] == {"node": "om:volt", "name": "volt"}
    assert by["om:millivolt"]["factor"] == 1e-3


CELSIUS = {"node": "om:degreeCelsius", "name": "degree Celsius"}


def _celsius():
    return term("degree Celsius", "om:degreeCelsius", canonical_unit=CELSIUS, factor=1)


def _with_offset(row, offset):
    row = dict(row)
    row["offset"] = offset
    return row


def r19(*terms):
    return [f for f in run(registry(*terms))[2] if f.startswith("R19") or f.startswith("R10")]


def test_an_offset_converts_a_temperature_unit():
    """R19 (Jess Haley, 2026-12-11 [unit offsets when needed]; 2026-12-27 [common
    units are registered]): canonical = factor * value + offset, as DID-matlab
    did2.convert.toCanonical applies it (VH-Lab/DID-matlab#779)."""
    k = _with_offset(term("kelvin", "om:kelvin", canonical_unit=CELSIUS, factor=1), -273.15)
    f = _with_offset(term("degree Fahrenheit", "om:degreeFahrenheit", canonical_unit=CELSIUS,
                          factor=5 / 9), -160 / 9)
    assert r19(_celsius(), k, f) == []
    # the canonical unit may carry offset 0 explicitly
    assert r19(_with_offset(_celsius(), 0), k) == []


def test_an_offset_must_be_a_finite_number():
    for bad in ("-273.15", True, False, None, float("nan"), float("inf"), [1]):
        k = _with_offset(term("kelvin", "om:kelvin", canonical_unit=CELSIUS, factor=1), bad)
        fails = r19(_celsius(), k)
        assert len(fails) == 1 and "not a finite number" in fails[0], (bad, fails)


def test_an_offset_only_on_a_kind_that_allows_one():
    """Only a canonical unit of a kind in canonical_units.OFFSET_KINDS takes
    offset units: a pressure unit with an offset is refused."""
    mmhg = {"node": "om:millimetreOfMercury", "name": "millimetre of mercury"}
    base = term("millimetre of mercury", "om:millimetreOfMercury", canonical_unit=mmhg, factor=1)
    pa = _with_offset(term("pascal", "om:pascal", canonical_unit=mmhg, factor=0.0075), 1)
    fails = r19(base, pa)
    assert len(fails) == 1 and "OFFSET_KINDS" in fails[0], fails
    # an offset with no conversion to apply it with
    loose = _with_offset(term("kelvin", "om:kelvin"), -273.15)
    fails = r19(_celsius(), loose)
    assert len(fails) == 1 and "no canonical_unit and factor" in fails[0], fails


def test_a_canonical_unit_has_no_offset():
    fails = r19(_with_offset(_celsius(), 5))
    assert len(fails) == 1 and "its own offset is 0 or none" in fails[0], fails
    # and against the canonical-unit list
    assert any(f.startswith("R19 temperature.celsius")
               for f in ctr.check_canonical_unit_rows([_with_offset(_celsius(), 5)]))
    assert ctr.check_canonical_unit_rows([_with_offset(_celsius(), 0)]) == []


def test_offset_is_the_one_optional_row_key():
    """R10: a row may carry `offset` beyond the shared keys, and nothing else."""
    k = _with_offset(term("kelvin", "om:kelvin", canonical_unit=CELSIUS, factor=1), -273.15)
    assert r19(_celsius(), k) == []
    other = dict(_celsius())
    other["scale"] = 2
    assert any(f.startswith("R10") for f in r19(other))


def test_the_live_registry_converts_kelvin_and_fahrenheit():
    """did-schema#659: the rows DID-matlab testToCanonicalOffset expects
    (kelvin factor 1 offset -273.15; degree Fahrenheit factor 5/9 offset -160/9,
    both to degree Celsius), and no other row carries an offset."""
    terms = ctr._load(ctr.SOURCE)["terms"]
    by = {t["node"]: t for t in terms}
    k, f = by["om:kelvin"], by["om:degreeFahrenheit"]
    assert k["name"] == "kelvin" and f["name"] == "degree Fahrenheit"
    assert k["canonical_unit"] == CELSIUS and f["canonical_unit"] == CELSIUS
    assert k["factor"] == 1 and k["offset"] == -273.15
    assert abs(f["factor"] - 5 / 9) < 1e-15 and abs(f["offset"] + 160 / 9) < 1e-12
    # the conversion: 300 K is 26.85 degC, 212 degF is 100 degC, 32 degF is 0 degC
    assert abs(k["factor"] * 300 + k["offset"] - 26.85) < 1e-9
    assert abs(f["factor"] * 212 + f["offset"] - 100) < 1e-9
    assert abs(f["factor"] * 32 + f["offset"]) < 1e-9
    assert "offset" not in by["om:degreeCelsius"] or by["om:degreeCelsius"]["offset"] == 0
    assert sorted(t["node"] for t in terms if "offset" in t) == ["om:degreeFahrenheit", "om:kelvin"]
    assert ctr._offset(terms) == []


def test_the_live_registry_states_hours_for_grating_training():
    terms = ctr._load(ctr.SOURCE)["terms"]
    row = [t for t in terms if t["node"] == "EMPTY:0000199"]
    assert len(row) == 1 and row[0]["number_unit"] == {"node": "om:hour", "name": "hour"}
    assert "(provided in hours)" in row[0]["definition"]


def test_equivalents_are_curies_with_one_meaning_each():
    """R13 (Jess Haley, 2026-10-27, did_v2_go_forward_class_audit.md [term
    equivalents recorded]): `equivalent` lists the ids in other vocabularies that
    mean the same thing; each is a CURIE in a known prefix, written in its
    spelling, and no id stands for two registered meanings."""
    ok = term("Median", "NCIT:C28007", equivalent=["wikidata:Q226995"])
    assert run(registry(ok, term("mean", "NCIT:C53319")))[2] == []
    bad = [term("a", "NCIT:C1", equivalent=["XYZ:1"]),
           term("b", "NCIT:C2", equivalent=["wd:Q2"]),
           term("c", "NCIT:C3", equivalent=["NCIT:C3"]),
           term("d", "NCIT:C4", equivalent=["NCIT:C1"]),
           term("e", "NCIT:C5", equivalent=["wikidata:Q5", "wikidata:Q5"]),
           term("f", "NCIT:C6", equivalent=["wikidata:Q5"]),
           term("g", "NCIT:C7", equivalent="wikidata:Q7")]
    fails = [f for f in run(registry(*bad))[2] if f.startswith("R13")]
    assert len(fails) == 7, fails
    assert "does not know" in fails[0] and "is written wikidata:Q2" in fails[1]
    assert "own node" in fails[2] and 'registered as "a"' in fails[3]
    assert "listed twice" in fails[4] and 'equivalent of "e"' in fails[5]
    assert "not a list" in fails[6]


def test_every_live_row_has_an_equivalent_list():
    terms = ctr._load(ctr.SOURCE)["terms"]
    assert terms and all(isinstance(t.get("equivalent"), list) for t in terms)


def test_synonyms_are_spellings_of_one_term_each():
    """R14 (Jess Haley 2026-10-26, did_v2_go_forward_class_audit.md [spelling is
    notation]): the spellings a migrator maps to a term, each naming one term."""
    ok = registry(term("hertz", "om:hertz", synonyms=["Hz", "spikes/s"]),
                  term("dF/F", "EMPTY:0000397", synonyms=["dFF"]))
    assert [f for f in run(ok)[2] if f.startswith("R14")] == []
    bad = [term("a", "NCIT:C1", synonyms=["A"]),
           term("b", "NCIT:C2", synonyms=["c"]),
           term("c", "NCIT:C3", synonyms=["x", "X"]),
           term("d", "NCIT:C4", synonyms=["x"]),
           term("e", "NCIT:C5", synonyms="x"),
           term("f", "NCIT:C6", synonyms=[""])]
    fails = [f for f in run(registry(*bad))[2] if f.startswith("R14")]
    assert len(fails) == 6, fails
    assert "own name" in fails[0] and 'name of "c"' in fails[1]
    assert "listed twice" in fails[2] and 'synonym of "c"' in fails[3]
    assert "not a list" in fails[4] and "not a list" in fails[5]


def test_the_response_unit_spellings_are_recorded():
    """[spelling is notation] (3): DID-matlab jResponseVariable's spellings are
    the registered terms' synonyms (its match is trimmed and case-insensitive,
    with either delta spelled out)."""
    by_node = {t["node"]: t for t in ctr._load(ctr.SOURCE)["terms"]}
    assert all(isinstance(t.get("synonyms"), list) for t in by_node.values())

    def low(node):
        return {x.lower() for x in by_node[node]["synonyms"]}
    assert low("om:hertz") == {"hz", "spikes/s", "sp/s", "1/s", "spikes/sec",
                               "spikes per second"}
    assert low("EMPTY:0000397") == {"δf/f", "deltaf/f", "dff"}


def test_unit_bindings_name_registered_terms():
    """R15 ([allowed units are source units], Jess Haley, 2026-10-29): the shipped
    `unit_bindings` rows all resolve, and the rule can fail -- an unregistered
    unit, a renamed variable, a unit listed twice, a second row for one variable
    and an empty list are each reported."""
    terms = ctr._load(ctr.SOURCE)["terms"]
    reg = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    failures, n_rows, n_units = ctr.check_unit_bindings(terms, reg)
    assert failures == [] and n_rows >= 2 and n_units >= n_rows
    sec = {"node": "om:second-Time", "name": "second"}
    bad = {"unit_bindings": [
        {"variable": {"node": "om:Time", "name": "time"},
         "source_units": [sec, sec, {"node": "om:fortnight", "name": "fortnight"}]},
        {"variable": {"node": "om:Time", "name": "Time"}, "source_units": []},
    ]}
    failures, _, _ = ctr.check_unit_bindings(terms, bad)
    text = "\n".join(failures)
    assert "listed twice" in text
    assert "om:fortnight is not in the term registry" in text
    assert "registered as 'time'" in text
    assert "has another row" in text
    assert "not a non-empty list" in text


def test_condition_bindings_name_registered_terms():
    """R17 (did-schema#628, [the pyramid reduction terms], Jess Haley,
    2026-12-22): the shipped `condition_bindings` rows all resolve, and the
    rule can fail -- an unregistered value, a renamed variable, an unknown
    class, an unknown value form, values on a non-term form, a value listed
    twice, a second row for one variable and class, and an unregistered
    requires_condition term are each reported."""
    terms = ctr._load(ctr.SOURCE)["terms"]
    reg = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    classes = {"data_body", "sampled_body", "opaque_body", "assertion"}
    failures, n_rows, n_terms = ctr.check_condition_bindings(terms, reg, classes)
    assert failures == [] and n_rows == 5 and n_terms >= n_rows
    by_var = {r["variable"]["name"]: r for r in reg["condition_bindings"]}
    assert by_var["filter order"]["value_form"] == "count"
    assert by_var["filter type"]["value_form"] == "term"
    assert len(by_var["filter type"]["values"]) == 6
    assert by_var["Filter Cutoff Frequency"]["value_form"] == "numeric"
    # did-schema#643 (Jess Haley, 2026-12-26, [the statistics a pyramid level
    # names]): the statistic's closed list, on reduced levels only; [a
    # decimated level names its filter]: the three filter rows are required.
    # did-schema#668 (Jess Haley, 2026-12-27, [one term for maximum]): step 2
    # added STATO:0000151 beside NCIT:C25564; step 4, after the readers read
    # both and the writers write STATO, drops NCIT:C25564 from the list
    stat = by_var["statistic"]
    assert [v["node"] for v in stat["values"]] == [
        "NCIT:C53319", "STATO:0000151", "STATO:0000150", "NCIT:C25697",
        "NCIT:C53320", "wikidata:Q4202129", "EMPTY:0000595", "NCIT:C28007"]
    assert stat["values_when"] == {"field": "redundant", "equals": True}
    assert "required" not in stat
    for name in ("filter type", "filter order", "Filter Cutoff Frequency"):
        assert by_var[name]["required"] is True
        assert by_var[name]["requires_condition"]["values"] == [
            {"node": "EMPTY:0000595", "name": "anti-aliased decimation"}]
    # did-schema#653 (Jess Haley, 2026-12-27, [rig file kinds state their
    # role]): a rig file format assertion's role, a closed list of six, not
    # required until DID-matlab#741 and NDI-matlab#1497 write it
    role = by_var["epoch file role"]
    assert role["class"] == "assertion" and role["value_form"] == "term"
    assert [v["node"] for v in role["values"]] == [
        "EMPTY:0000601", "EMPTY:0000602", "EMPTY:0000603", "EMPTY:0000604",
        "EMPTY:0000605", "NCIT:C17649"]
    assert role["required"] is False and "requires_condition" not in role
    bw = {"node": "wikidata:Q1018162", "name": "Butterworth filter"}
    order = {"node": "EMPTY:0000394", "name": "filter order"}
    bad = {"condition_bindings": [
        {"variable": {"node": "EMPTY:0000596", "name": "filter type"}, "class": "data_body",
         "value_form": "term",
         "values": [bw, bw, {"node": "wikidata:Q0", "name": "no such filter"}]},
        {"variable": {"node": "EMPTY:0000596", "name": "Filter Type"}, "class": ["data_body", "nobody"],
         "value_form": "integer"},
        {"variable": order, "class": "sampled_body", "value_form": "count", "values": [],
         "requires_condition": {"variable": {"node": "EMPTY:9999999", "name": "x"}}},
        {"variable": order, "class": [], "value_form": "count"},
    ]}
    failures, _, _ = ctr.check_condition_bindings(terms, bad, classes)
    text = "\n".join(failures)
    assert "listed twice" in text
    assert "wikidata:Q0 is not in the term registry" in text
    assert "registered as 'filter type'" in text
    assert "class 'nobody' is not a class of the schema tree" in text
    assert "another row for class 'data_body'" in text
    assert "value_form 'integer' is not one of" in text
    assert "values are listed but value_form is 'count'" in text
    assert "EMPTY:9999999 is not in the term registry" in text
    assert "not a class name or a non-empty list" in text


def test_condition_bindings_values_when_and_required():
    """R17's did-schema#643 keys (Jess Haley, 2026-12-26, [the statistics a
    pyramid level names], [a decimated level names its filter]): the rule
    fails on a values_when with no values, a values_when that is not {field,
    equals}, a field the class does not hold, a required that is not a
    boolean, and a required with no requires_condition; the shipped
    `redundant` field is found on data_body through the class files."""
    import schema_paths as SP
    terms = ctr._load(ctr.SOURCE)["terms"]
    docs = [d for d in (ctr._load(f) for f in SP.class_files(ctr.ROOT)) if "document_class" in d]
    fields = ctr.class_field_names(docs)
    assert "redundant" in fields["data_body"] and "redundant" in fields["sampled_body"]
    reg = ctr._load(os.path.join(ctr.ROOT, "schemas", "registry", "binding_registry_meta.json"))
    classes = set(fields)
    failures, _, _ = ctr.check_condition_bindings(terms, reg, classes, fields)
    assert failures == []
    stat = {"node": "STATO:0000039", "name": "statistic"}
    mean = {"node": "NCIT:C53319", "name": "Arithmetic Mean"}
    order = {"node": "EMPTY:0000394", "name": "filter order"}
    need = {"variable": stat, "values": [{"node": "EMPTY:0000595", "name": "anti-aliased decimation"}]}
    bad = {"condition_bindings": [
        {"variable": stat, "class": "data_body", "value_form": "term",
         "values_when": {"field": "redundant", "equals": True}},
        {"variable": stat, "class": "sampled_body", "value_form": "term", "values": [mean],
         "values_when": {"field": "redundant"}},
        {"variable": stat, "class": "opaque_body", "value_form": "term", "values": [mean],
         "values_when": {"field": "no_such_field", "equals": True}},
        {"variable": order, "class": "data_body", "value_form": "count",
         "requires_condition": need, "required": "yes"},
        {"variable": order, "class": "sampled_body", "value_form": "count", "required": True},
    ]}
    failures, _, _ = ctr.check_condition_bindings(terms, bad, classes, fields)
    text = "\n".join(failures)
    assert "values_when is given but no values" in text
    assert "values_when is not {field, equals}" in text
    assert "values_when field 'no_such_field' is not a field of class 'opaque_body'" in text
    assert "required is not true or false" in text
    assert "required is true but there is no requires_condition" in text
    assert len(failures) == 5, failures


# did-schema#697: an open (preferred) value list in a class file names
# registered terms (R18); a required list governs its own field.

def _cls(name, strength, values, nested=False):
    field = {"name": "roles", "type": "ontology_term",
             "constraints": {"binding": {"strength": strength, "values": values}}}
    if nested:
        field = {"name": "block", "type": "structure", "fields": [field]}
    return {"document_class": {"class_name": name}, "fields": [field]}


def test_an_open_value_list_must_hold_registered_terms():
    terms = [term("Median", "NCIT:C28007"), term("software", "IAO:0000010")]
    ok = [_cls("a", "preferred", [{"node": "NCIT:C28007", "name": "Median"}], nested=True)]
    failures, report, n = ctr.check_open_value_lists(terms, ok)
    assert failures == [] and n["fields_open"] == 1 and n["values_open"] == 1
    assert report[0].startswith("R18: 1 open value list(s), 1 value(s)")
    bad = [_cls("a", "preferred", [{"node": "NCIT:C99999", "name": "made up"},
                                   {"node": "NCIT:C28007", "name": "median"}]),
           _cls("b", "extensible", [{"node": "", "name": "no node"}])]
    failures, _, n = ctr.check_open_value_lists(terms, bad)
    assert len(failures) == 3 and all(f.startswith("R18") for f in failures), failures
    assert n["fields_open"] == 2 and n["values_open"] == 3


def test_a_required_value_list_is_counted_not_checked_by_r18():
    failures, _, n = ctr.check_open_value_lists(
        [], [_cls("a", "required", [{"node": "NCIT:C99999", "name": "made up"}])])
    assert failures == [] and n["fields_required"] == 1 and n["values_required"] == 1
    assert n["fields_open"] == 0


def test_an_open_value_whose_name_another_node_holds_is_listed():
    terms = [term("software", "IAO:0000010")]
    failures, report, _ = ctr.check_open_value_lists(
        terms, [_cls("a", "preferred", [{"node": "credit:software", "name": "software"}])])
    assert failures == []
    assert any("R18 listed (not failed)" in r and "credit:software" in r and "IAO:0000010" in r
               for r in report)


def test_the_live_open_value_lists_are_registered():
    import schema_paths as SP
    docs = [d for d in (ctr._load(f) for f in SP.class_files(ctr.ROOT)) if "document_class" in d]
    failures, report, n = ctr.check_open_value_lists(ctr._load(ctr.SOURCE)["terms"], docs)
    assert n["fields_open"] > 0 and n["values_open"] > 0, report
    assert failures == [], failures
