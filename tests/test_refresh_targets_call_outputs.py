"""refresh_migration_targets.py reads a value kind through the function that
returns it (did-schema#554).

`metadata_editor`'s release date is written by `+entities/entityDoc.m` as

    [cells, kind] = did2.convert.dateValue(cellstr(string(v)), '');
    docs{end+1} = did2.build.statement('assertion', ..., 'ValueKind', kind);

and `dateValue` sets `kind = did2.convert.dateLeaf(cache)`, which returns the
literal 'datetime'. The derivation used to stop at `kind` (a dynamic class
name, `assertion + kind`), so the row stayed PARTIAL and kept a stale
`assertion + date`. These tests build a small `+convert` tree and check the
derivation follows a call's output into the callee, and that anything it
cannot read as literals stays UNRESOLVED (absence never becomes a value).
"""
import importlib.util
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))


def _rmt():
    spec = importlib.util.spec_from_file_location(
        "_rmt_call_outputs", TOOLS / "refresh_migration_targets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MIGRATOR = """function bodies = fakedate(preBody)
%FAKEDATE a migrator whose value kind is the second output of a helper.
[cells, kind] = did2.convert.fakeDateValue({'2021'}, '');
bodies = {did2.build.statement('assertion', 'x', 'release date', ...
    cells, 'ValueKind', kind)};
end
"""

VALUE = """function [cells, kind] = fakeDateValue(texts, precision)
kind = did2.convert.fakeDateLeaf();
cells = {texts};
end
"""


def _tree(tmp_path, leaf_body, value=VALUE):
    conv = tmp_path / "+convert"
    (conv / "+migrators_j").mkdir(parents=True)
    (conv / "+migrators").mkdir()
    (conv / "+migrators_j" / "fakedate.m").write_text(MIGRATOR)
    (conv / "fakeDateValue.m").write_text(value)
    (conv / "fakeDateLeaf.m").write_text(leaf_body)
    return conv


def _targets(monkeypatch, conv):
    rmt = _rmt()
    monkeypatch.setattr(rmt, "CONVERT", str(conv))
    an = rmt.Analyser()
    names, unresolved, _carry, _path = an.targets_for("fakedate")
    return names, unresolved


def test_a_value_kind_returned_by_a_helper_is_resolved(tmp_path, monkeypatch):
    conv = _tree(tmp_path, "function name = fakeDateLeaf(cache)\nname = 'datetime';\nend\n")
    names, unresolved = _targets(monkeypatch, conv)
    assert names == {"assertion + datetime"}, (names, unresolved)
    assert unresolved == []


def test_every_literal_the_helper_can_return_is_a_target(tmp_path, monkeypatch):
    conv = _tree(tmp_path, ("function name = fakeDateLeaf(cache)\n"
                            "if isempty(cache)\n    name = 'datetime';\n"
                            "else\n    name = 'date';\nend\nend\n"))
    names, unresolved = _targets(monkeypatch, conv)
    assert names == {"assertion + datetime", "assertion + date"}
    assert unresolved == []


def test_a_helper_output_that_is_not_a_literal_stays_unresolved(tmp_path, monkeypatch):
    conv = _tree(tmp_path, ("function name = fakeDateLeaf(cache)\n"
                            "name = 'datetime';\nname = lower(cache.leaf);\nend\n"))
    names, unresolved = _targets(monkeypatch, conv)
    assert names == set()
    assert any("assertion + kind" in why for why, _where in unresolved), unresolved


def test_an_output_that_is_a_parameter_stays_unresolved(tmp_path, monkeypatch):
    conv = _tree(tmp_path, "function name = fakeDateLeaf(name)\nend\n",
                 value=VALUE.replace("did2.convert.fakeDateLeaf()",
                                     "did2.convert.fakeDateLeaf(precision)"))
    names, unresolved = _targets(monkeypatch, conv)
    assert names == set()
    assert unresolved


def test_a_helper_that_does_not_exist_stays_unresolved(tmp_path, monkeypatch):
    conv = _tree(tmp_path, "function name = fakeDateLeaf(cache)\nname = 'datetime';\nend\n",
                 value=VALUE.replace("fakeDateLeaf", "noSuchLeaf"))
    names, unresolved = _targets(monkeypatch, conv)
    assert names == set()
    assert unresolved


def test_a_call_inside_an_expression_is_not_its_output(tmp_path, monkeypatch):
    conv = _tree(tmp_path, "function name = fakeDateLeaf(cache)\nname = 'datetime';\nend\n",
                 value=VALUE.replace("kind = did2.convert.fakeDateLeaf();",
                                     "kind = [did2.convert.fakeDateLeaf() 'x'];"))
    names, unresolved = _targets(monkeypatch, conv)
    assert names == set()
    assert unresolved
