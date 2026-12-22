"""tools/check_carry_register.py: the carry register's gate (Jess Haley,
2026-10-26, did_v2_go_forward_class_audit.md [carry register], [one correct
reading])."""
import copy
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
import check_carry_register as ccr

DEC = {"document": "did_v2_go_forward_class_audit.md", "tag": "small unread settings"}
DO_NOT = {"line": "do not add OS links to `method`", "class": "method",
          "fields": ["operating_system_id"]}


def row(kind, **kw):
    r = {"id": kw.pop("id", "carry-001"), "v1_class": "sorting_parameters",
         "fields": ["app.os"], "when": "w", "kind": kind, "kind_basis": "stated",
         "decision": dict(DEC)}
    extra = {"awaiting_home": {"open_work": 128, "home": "h"},
             "needs_mapping": {"homes": ["a", "b"], "decides": "d", "resolved_by": "r"},
             "not_modelled": {"do_not": copy.deepcopy(DO_NOT)},
             "malformed": {}}.get(kind, {})
    r.update(extra)
    r.update(kw)
    return r


def reg(*rows):
    return {"description": "t", "kinds": list(ccr.KINDS), "rows": list(rows)}


TREE = {
    "base": ({"id", "session_id"}, []),
    "method": ({"term", "software_id"}, ["base"]),
    "interaction": ({"operating_system_id", "software_id"}, ["base"]),
    "calculation": ({"input_id"}, ["interaction"]),
}


def test_the_four_kinds_and_their_keys_pass():
    rows = [row(k, id=f"carry-{i}") for i, k in enumerate(ccr.KINDS)]
    assert ccr.check_shape(reg(*rows)) == []


def test_the_kind_list_is_the_decided_one():
    r = reg(row("malformed"))
    r["kinds"] = ["awaiting_home", "not_modelled", "malformed"]
    assert any(f.startswith("C1 `kinds`") for f in ccr.check_shape(r))


def test_a_row_missing_its_kind_keys_or_with_an_unknown_kind_fails():
    bad = row("needs_mapping")
    del bad["resolved_by"]
    fails = ccr.check_shape(reg(bad, row("orphaned", id="carry-002"),
                                row("malformed", id="carry-001")))
    assert len(fails) == 3, fails
    assert "missing ['resolved_by']" in fails[0]
    assert "kind 'orphaned'" in fails[1]
    assert "used twice" in fails[2]


def test_a_field_scoped_needs_mapping_row_passes():
    # [one-field carry in the migration report] (did_v2_standing_wiring_plan.md,
    # Jess Haley, 2026-11-19): the document converts; one field is held in the
    # migration report's carried fields.
    one = row("needs_mapping", fields=["depends_on subject_id"], scope="field")
    whole = row("needs_mapping", id="carry-002", scope="document")
    assert ccr.check_shape(reg(one, whole, row("malformed", id="carry-003"))) == []


def test_a_field_scoped_row_of_another_kind_fails():
    fails = ccr.check_shape(reg(row("malformed", scope="field")))
    assert len(fails) == 1 and "kind needs_mapping" in fails[0], fails


def test_a_field_scoped_row_names_exactly_one_field():
    fails = ccr.check_shape(reg(row("needs_mapping", fields=["a", "b"], scope="field")))
    assert len(fails) == 1 and "exactly one field" in fails[0], fails


def test_an_unknown_scope_fails():
    fails = ccr.check_shape(reg(row("needs_mapping", scope="fields")))
    assert len(fails) == 1 and "scope 'fields'" in fails[0], fails


def test_the_register_holds_the_field_scoped_element_subject_row():
    rows = ccr._load(ccr.REGISTER)["rows"]
    hits = [r for r in rows if r.get("scope") == "field" and r["v1_class"] == "element"
            and r["fields"] == ["depends_on subject_id"]]
    assert len(hits) == 1, hits
    assert hits[0]["kind"] == "needs_mapping"
    assert hits[0]["decision"]["tag"] == "one-field carry in the migration report"
    assert ccr.check_shape({"kinds": list(ccr.KINDS), "rows": rows}) == []


def test_open_work_is_a_row_number():
    assert ccr.check_shape(reg(row("awaiting_home", open_work=128))) == []
    fails = ccr.check_shape(reg(row("awaiting_home", open_work="#128")))
    assert len(fails) == 1 and "open_work" in fails[0]


def test_awaiting_home_with_no_open_work_row_fails():
    # Jess Haley, 2026-10-26: fail when the open work entry is missing.
    fails = ccr.check_shape(reg(row("awaiting_home", open_work=None)))
    assert len(fails) == 1 and "open_work" in fails[0]


def test_open_work_number_must_be_an_open_row():
    text = ("# t\n\n## OPEN\n\n| # | item |\n|---|---|\n| 128 | x -> issue |\n"
            "\n## COMPLETED\n\n| 7 | done |\n\n## DECISIONS RECORDED\n| 9 | old |\n")
    known = ccr.open_rows(text)
    assert known == {128}
    assert ccr.check_open_work([row("awaiting_home", open_work=128)], known) == ([], 1)
    fails, n = ccr.check_open_work([row("awaiting_home", open_work=7)], known)
    assert n == 1 and len(fails) == 1 and "#7" in fails[0]


def test_an_unregistered_v1_class_fails():
    fails = ccr.check_v1_classes([row("malformed", v1_class="nosuch")], {"sorting_parameters"})
    assert len(fails) == 1 and "nosuch" in fails[0]


def test_every_decision_must_resolve():
    def resolve(document, tag):
        return {"resolved": tag == "small unread settings", "why": "no line"}
    rows = [row("malformed"), row("malformed", id="carry-002",
                                  decision={"document": DEC["document"], "tag": "invented"})]
    fails, ok = ccr.check_decisions(rows, resolve)
    assert ok == 1 and len(fails) == 1 and "[invented]" in fails[0]


def test_a_not_modelled_line_holds_while_the_class_does_not_declare_the_field():
    fails, n = ccr.check_do_not([row("not_modelled")], TREE)
    assert (fails, n) == ([], 1)


def test_a_class_gaining_a_forbidden_field_fails_quoting_the_do_not_line():
    tree = dict(TREE)
    tree["method"] = ({"term", "operating_system_id"}, ["base"])
    fails, n = ccr.check_do_not([row("not_modelled")], tree)
    assert n == 1 and len(fails) == 1
    assert "method declares 'operating_system_id'" in fails[0]
    assert '"do not add OS links to `method`"' in fails[0]


def test_a_forbidden_field_arriving_by_inheritance_fails():
    tree = dict(TREE)
    tree["method"] = ({"term"}, ["interaction"])
    fails, _ = ccr.check_do_not([row("not_modelled")], tree)
    assert len(fails) == 1 and "inherited from interaction" in fails[0]


def test_a_do_not_naming_no_class_cannot_pass():
    r = row("not_modelled")
    r["do_not"]["class"] = "nosuch"
    fails, n = ccr.check_do_not([r], TREE)
    assert n == 0 and len(fails) == 1 and "cannot be checked" in fails[0]


def test_the_live_register():
    """The committed register: its denominator is non-zero, every kind is one
    of the four, and the gate passes on it."""
    live = ccr._load(ccr.REGISTER)
    rows = live["rows"]
    assert len(rows) > 0
    assert ccr.check_shape(live) == []
    assert {r["kind"] for r in rows} <= set(ccr.KINDS)
    assert any(r["kind"] == "not_modelled" for r in rows)
    tree = ccr.class_tree()
    assert len(tree) > 0
    fails, n = ccr.check_do_not(rows, tree)
    assert fails == [] and n > 0


def test_any_class_row_is_allowed_and_a_wrong_class_is_not():
    # [renames carry is temporary] (Jess Haley, 2026-10-26): `*` = any class.
    assert ccr.check_v1_classes([row("malformed", v1_class="*")], {"filter"}) == []
    fails = ccr.check_v1_classes([row("malformed", v1_class="nope")], {"filter"})
    assert len(fails) == 1 and "nope" in fails[0]


# [awaiting carry rows cite an issue] (Jess Haley, 2026-11-19,
# did_v2_go_forward_class_audit.md): a row waiting for a home may cite a
# GitHub issue instead of an OPEN_WORK row, since did_v2_OPEN_WORK.md is frozen.
def _issue_row(issue):
    r = row("awaiting_home", issue=issue)
    del r["open_work"]
    return r


def test_an_awaiting_home_row_may_cite_an_issue_as_owner_repo_number():
    assert ccr.check_shape(reg(_issue_row("Waltham-Data-Science/did-schema#286"))) == []


def test_an_awaiting_home_row_may_cite_an_issue_by_url():
    r = _issue_row("https://github.com/Waltham-Data-Science/did-schema/issues/286")
    assert ccr.check_shape(reg(r)) == []


def test_an_awaiting_home_row_citing_neither_fails():
    # the control: no OPEN_WORK row and no issue, so no home is awaited tracked
    r = row("awaiting_home")
    del r["open_work"]
    fails = ccr.check_shape(reg(r))
    assert len(fails) == 1 and "exactly one of ['open_work', 'issue']" in fails[0], fails


def test_an_awaiting_home_row_citing_both_fails():
    r = row("awaiting_home", issue="Waltham-Data-Science/did-schema#286")
    fails = ccr.check_shape(reg(r))
    assert len(fails) == 1 and "exactly one of" in fails[0], fails


def test_an_issue_citation_that_is_not_an_issue_fails():
    for bad in ("#286", "did-schema#286", "Waltham-Data-Science/did-schema",
                "https://github.com/Waltham-Data-Science/did-schema/pull/286",
                "Waltham-Data-Science/did-schema#0", 286, None):
        fails = ccr.check_shape(reg(_issue_row(bad)))
        assert len(fails) == 1 and "`issue`" in fails[0], (bad, fails)


def test_an_issue_citation_is_only_for_an_awaiting_home_row():
    r = row("malformed", issue="Waltham-Data-Science/did-schema#286")
    fails = ccr.check_shape(reg(r))
    assert len(fails) == 1 and "unexpected ['issue']" in fails[0], fails


def test_an_issue_cited_row_has_no_open_work_number_to_check():
    known = {128}
    assert ccr.check_open_work([_issue_row("Waltham-Data-Science/did-schema#286")],
                               known) == ([], 0)


def test_the_register_holds_the_spike_interface_sorting_row():
    # [spike interface sorting carried as v1] (Jess Haley, 2026-11-19): carried
    # whole as v1 with a carry row, waiting for a dataset; the row cites
    # did-schema #286 ([awaiting carry rows cite an issue]).
    rows = [r for r in ccr._load(ccr.REGISTER)["rows"]
            if r["v1_class"] == "SpikeInterfaceSortingOutputs"]
    assert len(rows) == 1, rows
    r = rows[0]
    assert r["kind"] == "awaiting_home"
    assert r["issue"] == "Waltham-Data-Science/did-schema#286" and "open_work" not in r
    assert r["decision"] == {"document": "did_v2_go_forward_class_audit.md",
                             "tag": "spike interface sorting carried as v1"}


# ---- settled_by_map (Jess Haley, 2026-12-15, did_v2_go_forward_class_audit.md
# [a class only a dataset map can settle is settled by the map]) -------------

SBM = {"map": "the Dab map", "corpora": ["Dab"]}


def test_a_needs_mapping_row_may_name_the_map_that_settles_it():
    assert ccr.check_shape(reg(row("needs_mapping", settled_by_map=dict(SBM)))) == []


def test_settled_by_map_on_another_kind_or_a_field_row_fails():
    for r in (row("awaiting_home", settled_by_map=dict(SBM)),
              row("malformed", settled_by_map=dict(SBM)),
              row("needs_mapping", scope="field", settled_by_map=dict(SBM))):
        fails = ccr.check_shape(reg(r))
        assert any("`settled_by_map` is only for a whole-document needs_mapping row"
                   in f for f in fails), fails


def test_settled_by_map_needs_a_map_and_corpora():
    for bad in ("the Dab map", {"map": "the Dab map"}, {"map": "", "corpora": ["Dab"]},
                {"map": "the Dab map", "corpora": []},
                {"map": "the Dab map", "corpora": ["Dab"], "extra": 1}):
        fails = ccr.check_shape(reg(row("needs_mapping", settled_by_map=bad)))
        assert any("`settled_by_map` is not {map, corpora}" in f for f in fails), (bad, fails)


def test_carry_165_is_settled_by_the_dab_map():
    import json
    with open(ccr.REGISTER) as fh:
        d = json.load(fh)
    r = next(x for x in d["rows"] if x["id"] == "carry-165")
    assert r["v1_class"] == "openminds_stimulus"
    assert r["kind"] == "needs_mapping"
    assert r["settled_by_map"] == {"map": "the Dab map", "corpora": ["Dab"]}
    assert r["decision"]["tag"] == ("a class only a dataset map can settle is "
                                    "settled by the map")


# ---- settled_by_map as a list, with its basis; waits_for_dataset (the
# 2026-12-16 corpus carries round) -------------------------------------------

def _basis(*tags):
    return [{"document": "did_v2_go_forward_class_audit.md", "tag": t} for t in tags]


def test_settled_by_map_may_be_one_map_per_corpus_with_its_basis():
    v = [{"map": "the Dab map", "corpora": ["Dab"], "basis": _basis("a")},
         {"map": "the JH dataset map", "corpora": ["JH"]}]
    assert ccr.check_shape(reg(row("needs_mapping", settled_by_map=v))) == []


def test_settled_by_map_naming_a_corpus_twice_or_a_bad_basis_fails():
    twice = [{"map": "the Dab map", "corpora": ["Dab"]},
             {"map": "another map", "corpora": ["Dab"]}]
    fails = ccr.check_shape(reg(row("needs_mapping", settled_by_map=twice)))
    assert any("names corpus ['Dab'] twice" in f for f in fails), fails
    for bad_basis in ([], ["a tag"], [{"tag": "a"}]):
        v = {"map": "the Dab map", "corpora": ["Dab"], "basis": bad_basis}
        fails = ccr.check_shape(reg(row("needs_mapping", settled_by_map=v)))
        assert any("`settled_by_map` is not {map, corpora}" in f
                   for f in fails), (bad_basis, fails)


def test_waits_for_dataset_shape():
    ok = {"until": "a dataset holds X", "basis": _basis("corpora first")}
    assert ccr.check_shape(reg(row("needs_mapping", waits_for_dataset=ok))) == []
    for bad in ({"until": "x"}, {"until": "", "basis": _basis("a")}, "x"):
        fails = ccr.check_shape(reg(row("needs_mapping", waits_for_dataset=bad)))
        assert any("`waits_for_dataset` is not {until, basis}" in f for f in fails), bad
    fails = ccr.check_shape(reg(row("malformed", waits_for_dataset=ok)))
    assert any("`waits_for_dataset` is only for a whole-document" in f for f in fails)
    both = row("needs_mapping", waits_for_dataset=ok, settled_by_map=dict(SBM))
    assert any("not both" in f for f in ccr.check_shape(reg(both)))


def test_a_basis_that_does_not_resolve_fails_c3():
    r = row("needs_mapping", settled_by_map={"map": "m", "corpora": ["Dab"],
                                             "basis": _basis("good", "missing")})
    fails, _ = ccr.check_decisions(
        [r], resolve=lambda doc, tag: {"resolved": tag != "missing", "why": "no line"})
    assert any("basis [missing]" in f for f in fails), fails
    assert not any("basis [good]" in f for f in fails)


# ---- a settled_by_map entry scoped to classes ([Dab bath units are
# Dabrowska's], Jess Haley, 2026-11-03: carry-155, a row for any class) ------

def test_a_row_for_any_class_may_scope_its_map_to_classes():
    v = [dict(SBM, classes=["stimulus_bath"])]
    assert ccr.check_shape(reg(row("needs_mapping", v1_class="*", settled_by_map=v))) == []


def test_classes_on_a_row_that_names_its_class_or_empty_fails():
    for r in (row("needs_mapping", settled_by_map=[dict(SBM, classes=["stimulus_bath"])]),
              row("needs_mapping", v1_class="*", settled_by_map=[dict(SBM, classes=[])]),
              row("needs_mapping", v1_class="*", settled_by_map=[dict(SBM, classes="x")])):
        fails = ccr.check_shape(reg(r))
        assert any("`settled_by_map` is not {map, corpora}" in f for f in fails), (r, fails)


def test_carry_155_is_settled_by_the_dab_map_for_baths_only():
    import json
    with open(ccr.REGISTER) as fh:
        d = json.load(fh)
    r = next(x for x in d["rows"] if x["id"] == "carry-155")
    assert r["v1_class"] == "*"
    assert r["settled_by_map"] == [{
        "map": "the Dab map", "corpora": ["Dab"], "classes": ["stimulus_bath"],
        "basis": [{"document": "did_v2_go_forward_class_audit.md",
                   "tag": "Dab bath units are Dabrowska's"}]}]
