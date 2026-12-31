"""tools/accept_term_suggestion.py: the accept step honours only Jess Haley's
`accepted` label, reads the issue's data block and her review, and holds the
whole issue rather than write a row the gate would refuse (#605;
did_v2_go_forward_class_audit.md [only Jess Haley accepts terms into the
registry], [one suggestion issue per submission])."""
import json
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import accept_term_suggestion as ats  # noqa: E402
import check_term_registry as ctr  # noqa: E402

CURIES = {"prefixes": {
    "ncit": {"spelling": "NCIT", "synonyms": ["NCI"]},
    "empty": {"spelling": "EMPTY", "synonyms": []},
    "uberon": {"spelling": "UBERON", "synonyms": []},
}}
ROW = {"definition": "d", "status": "decided", "decided": "J, 2026-10-19",
       "first_used_in": "Haley", "obsolete": False, "number_unit": False,
       "canonical_unit": False, "factor": False, "equivalent": [], "synonyms": []}
REGISTRY = {"terms": [dict(ROW, name="Arithmetic Mean", node="NCIT:C53319")]}
BINDINGS = {"title": "t", "unit_bindings": [{"variable": "x", "source_units": []}],
            "subject_statement_bindings": []}
OWL = {"0000400": ("plate wiping", "Wiping a plate.")}
DATASET = "0123456789abcdef01234567"


def block(obj):
    return "```json\n" + json.dumps(obj, indent=2) + "\n```"


def relay_issue(terms=(), bindings=(), author="ndi-cloud[bot]"):
    """Shaped as ndi-cloud-node term-suggestion.filing.ts files it (version 2)."""
    return {"user": {"login": author}, "body": "\n".join([
        "<!-- ndi-term-suggestion v2 submission:abc kind:registry -->",
        "## Term and binding suggestion from NDI Cloud", "", "### Machine-readable", "",
        block({"format": "ndi-term-suggestion", "version": 2,
               "policy": "github/term-suggestion@2", "submission_id": "abc",
               "dataset_id": DATASET, "part": 1, "parts": 1,
               "terms": list(terms), "bindings": list(bindings)})])}


def review(terms=None, bindings=None, who="jesshaley"):
    return {"user": {"login": who}, "body": "ok\n\n" + block(
        {"format": "ndi-term-review", "version": 1,
         "terms": terms or {}, "bindings": bindings or {}})}


def labeled(login, name="accepted"):
    return {"event": "labeled", "label": {"name": name}, "actor": {"login": login}}


def run(issue, comments=(), owl=OWL):
    data, rv, problems = ats.read_submission(issue, list(comments))
    assert problems == []
    return ats.plan(data, rv, REGISTRY, BINDINGS, CURIES, owl, "o/r#9", "2026-12-31")


T_EXISTING = {"row": 1, "label": "brain", "ontology": "UBERON", "node": "UBERON:0000955",
              "unsupported": False}
T_EMPTY = {"row": 2, "label": "plate wiping", "ontology": "EMPTY", "node": "",
           "unsupported": False}


def test_only_jess_haleys_label_counts():
    assert ats.acceptance([labeled("jesshaley")], ["accepted"])[0] == "accepted"
    assert ats.acceptance([labeled("someone")], ["accepted"]) == ("refused", "someone")
    # the last one to add it counts
    ev = [labeled("jesshaley"), labeled("someone")]
    assert ats.acceptance(ev, ["accepted"])[0] == "refused"
    assert ats.acceptance([labeled("jesshaley")], ["term-suggestion"])[0] == "absent"
    assert ats.acceptance([labeled("jesshaley", "V2")], ["accepted"])[0] == "refused"


def test_relay_rows_become_registry_rows():
    p = run(relay_issue([T_EXISTING, T_EMPTY]))
    assert p["status"] == "ready", p["problems"]
    by = {r["name"]: r for r in p["terms"]}
    assert sorted(by) == ["brain", "plate wiping"]
    # the new EMPTY term takes the node and definition empty-ontology V2 gives it
    assert by["plate wiping"]["node"] == "EMPTY:0000400"
    assert by["plate wiping"]["definition"] == "Wiping a plate."
    assert by["brain"]["decided"].startswith("Jess Haley, 2026-12-31, accepted in o/r#9")
    assert DATASET in by["brain"]["first_used_in"]


def test_a_new_empty_term_waits_for_empty_ontology():
    p = run(relay_issue([dict(T_EMPTY, label="plate drying")]))
    assert p["status"] == "hold"
    assert "not in empty-ontology V2 yet" in p["problems"][0]
    p = run(relay_issue([T_EMPTY]), owl=None)
    assert p["status"] == "hold"


def test_review_rejects_and_fills_rows():
    rv = review({"1": {"keep": False, "reason": "use UBERON:0000956"},
                 "2": {"first_used_in": "Haley et al."}})
    p = run(relay_issue([T_EXISTING, T_EMPTY]), [rv])
    assert p["status"] == "ready"
    assert [r["name"] for r in p["terms"]] == ["plate wiping"]
    assert p["terms"][0]["first_used_in"] == "Haley et al."
    assert p["rejected"] == [("term", "1", "brain", "use UBERON:0000956")]


def test_a_review_by_anyone_else_is_ignored():
    rv = review({"1": {"keep": False, "reason": "x"}}, who="someone")
    p = run(relay_issue([T_EXISTING]), [rv])
    assert [r["name"] for r in p["terms"]] == ["brain"]


def test_rows_from_anyone_but_the_author_are_ignored():
    forged = {"user": {"login": "someone"}, "body": block(
        {"format": "ndi-term-suggestion", "terms": [dict(T_EXISTING, row=5, label="liver",
                                                         node="UBERON:0002107")]})}
    p = run(relay_issue([T_EXISTING]), [forged])
    assert [r["name"] for r in p["terms"]] == ["brain"]


def test_a_gate_failure_holds_everything():
    # an unknown prefix (an unsupported ontology) fails R4: the lookup lands first
    bad = {"row": 3, "label": "thing", "ontology": "ZZZ", "node": "ZZZ:1", "unsupported": True}
    p = run(relay_issue([T_EXISTING, bad]))
    assert p["status"] == "hold"
    assert any("R4" in x for x in p["problems"])


def test_registered_terms_add_nothing():
    p = run(relay_issue([dict(T_EXISTING, label="Arithmetic Mean", node="NCIT:C53319")]))
    assert p["status"] == "nothing"
    assert p["verdicts"][0][0] == "REGISTERED"


def test_a_binding_needs_its_row_from_the_review():
    b = {"row": 1, "variable": {"node": "UBERON:0000955", "term": ""}, "units": [],
         "values": [], "ontologies": ["UBERON"]}
    p = run(relay_issue([], [b]))
    assert p["status"] == "hold"
    entry = {"variable": "UBERON:0000955", "source_units": ["mm"]}
    p = run(relay_issue([], [b]), [review(bindings={"1": {"list": "unit_bindings",
                                                           "entry": entry}})])
    assert p["status"] == "ready", p["problems"]
    assert p["bindings"] == [("unit_bindings", entry)]
    p = run(relay_issue([], [b]), [review(bindings={"1": {"list": "title", "entry": entry}})])
    assert p["status"] == "hold"


def test_review_naming_a_missing_row_holds():
    p = run(relay_issue([T_EXISTING]), [review({"7": {"keep": True}})])
    assert p["status"] == "hold"


def test_written_files_keep_their_format_and_pass_the_gate():
    registry, bindings = ctr._load(ats.TERMS), ctr._load(ats.BINDINGS)
    with open(ats.TERMS, encoding="utf-8") as f:
        assert ats.dump_registry(registry) == f.read()
    with open(ats.BINDINGS, encoding="utf-8") as f:
        assert ats.dump_bindings(bindings) == f.read()
    curies = ctr._load(ctr.CURIES)
    data, rv, _ = ats.read_submission(relay_issue([
        {"row": 1, "label": "a term nobody has", "ontology": "NCIT", "node": "NCIT:C99999999",
         "unsupported": False}]), [])
    p = ats.plan(data, rv, registry, bindings, curies, None, "o/r#9", "2026-12-31")
    assert p["status"] == "ready", p["problems"]
    reg, _ = ats.apply(registry, bindings, p)
    assert len(reg["terms"]) == len(registry["terms"]) + 1
    assert reg["terms"][-1]["node"] == "NCIT:C99999999"
    assert set(reg["terms"][-1]) == set(registry["terms"][0])
    # the gate's own check over the result finds nothing new
    before = ctr.check(registry, copy_of(registry), curies)[2]
    after = ctr.check(reg, copy_of(reg), curies)[2]
    assert after == before


def copy_of(x):
    return json.loads(json.dumps(x))


def test_the_issue_form_block_is_read():
    with open(os.path.join(REPO, ".github", "ISSUE_TEMPLATE", "term-suggestion.yml")) as f:
        form = f.read()
    # read without a YAML parser (none is a test dependency): the top-level
    # keys are one line each, and the data field's value is a `|` block
    assert re.search(r'^labels: \["term-suggestion"\]$', form, re.MULTILINE)
    assert re.search(r'^assignees: \["jesshaley"\]$', form, re.MULTILINE)
    field = form[form.index("id: data"):]
    assert re.search(r"^      render: json$", field, re.MULTILINE)
    m = re.search(r"^      value: \|\n((?:        .*\n|\n)+)", field, re.MULTILINE)
    value = json.loads("".join(ln[8:] + "\n" for ln in m.group(1).splitlines()))
    assert value["format"] == ats.DATA_FORMAT
    filled = dict(value, terms=[dict(value["terms"][0], label="brain", ontology="UBERON",
                                     node="UBERON:0000955", first_used_in="Smith")],
                  bindings=[])
    issue = {"user": {"login": "x"}, "body": "### Machine-readable block\n\n" + block(filled)}
    p = run(issue)
    assert p["status"] == "ready", p["problems"]
    assert p["terms"][0]["first_used_in"] == "Smith"


def test_codeowners_names_jess_haley_on_both_registries():
    with open(os.path.join(REPO, ".github", "CODEOWNERS")) as f:
        rules = [ln.split() for ln in f if ln.strip() and not ln.startswith("#")]
    owned = {r[0]: r[1:] for r in rules}
    for path in ("/schemas/registry/did_v2_term_registry.json",
                 "/schemas/registry/binding_registry_meta.json"):
        assert owned.get(path) == ["@jesshaley"], path
        assert os.path.exists(os.path.join(REPO, path.lstrip("/")))
