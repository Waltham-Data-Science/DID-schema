"""A PARTIAL row whose only unread sites are a value kind drops stale names.

`treatment.m` writes `jStatement(preBody, 'manipulation', ..., 'ValueKind',
kind)`, with `kind` read from the term registry's `number_unit`. The class is
a literal; only the kind is data. Before this, the row could only GAIN, so
`treatment` kept `session_relative_reference`, `absolute_time_reference` and
`relative_time_reference` long after the migrator stopped writing them. These
tests build a small `+convert` tree and check that such a site leaves the
class open (`<class> + <kind>` may still be emitted) while a name no site can
produce is dropped, and that a site whose CLASS is unread still drops nothing.
"""
import importlib.util
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))


def _rmt():
    spec = importlib.util.spec_from_file_location(
        "_rmt_open_kinds", TOOLS / "refresh_migration_targets.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


WRAPPER = """function doc = fakeStatement(preBody, leafClass, variable, value, varargin)
doc = did2.build.statement(leafClass, 'x', variable, value, varargin{:});
end
"""

MIGRATOR = """function v2Body = faketreat(preBody)
%FAKETREAT a migrator whose value kind is data.
kind = lookupKind(preBody);
anchor = did2.build.document('time_reference', 'x');
v2Body = {fakeStatement(preBody, CLASSARG, 'v', 1, 'ValueKind', kind), anchor};
end

function kind = lookupKind(preBody)
kind = preBody.kind;
end
"""


def _tree(tmp_path, class_arg="'manipulation'"):
    conv = tmp_path / "+convert"
    (conv / "+migrators_j" / "private").mkdir(parents=True)
    (conv / "+migrators").mkdir()
    (conv / "+migrators_j" / "faketreat.m").write_text(
        MIGRATOR.replace("CLASSARG", class_arg))
    (conv / "+migrators_j" / "private" / "fakeStatement.m").write_text(WRAPPER)
    return conv


def _analyse(monkeypatch, conv):
    rmt = _rmt()
    monkeypatch.setattr(rmt, "CONVERT", str(conv))
    an = rmt.Analyser()
    names, unresolved, _carry, _path = an.targets_for("faketreat")
    return rmt, an, names, unresolved


def test_an_unread_kind_of_a_literal_class_leaves_that_class_open(tmp_path, monkeypatch):
    _rmt_, an, names, unresolved = _analyse(monkeypatch, _tree(tmp_path))
    assert "time_reference" in names, names
    assert unresolved, "the kind is still an unresolved site"
    assert an.open_kinds["faketreat"] == ["manipulation"]


def test_a_name_no_site_can_produce_is_dropped(tmp_path, monkeypatch):
    rmt, an, names, _unres = _analyse(monkeypatch, _tree(tmp_path))
    existing = ["manipulation + temperature", "relative_time_reference",
                "observation + term", "manipulation", "time_reference"]
    new = rmt.partial_targets(existing, names, an.open_kinds["faketreat"])
    assert new == ["manipulation + temperature", "manipulation", "time_reference"]


def test_an_unread_class_keeps_every_name(tmp_path, monkeypatch):
    conv = _tree(tmp_path, class_arg="lookupKind(preBody)")
    rmt, an, names, unresolved = _analyse(monkeypatch, conv)
    assert unresolved
    assert an.open_kinds["faketreat"] is None
    existing = ["relative_time_reference", "observation + term"]
    new = rmt.partial_targets(existing, names, an.open_kinds["faketreat"])
    assert new[:2] == existing
