"""Checker and replay tests. Each broken diagram below breaks exactly one rule."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from p2phealth.bpmn import Replayer, load  # noqa: E402
from p2phealth.lint import check  # noqa: E402

REF = ROOT / "models" / "p2p_3way_invoice_before_gr.bpmn"
HEAD = '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL"><process id="p">'
TAIL = "</process></definitions>"


def bpmn(tmp_path, body, name="m.bpmn"):
    p = tmp_path / name
    p.write_text(HEAD + body + TAIL)
    return load(p)


def flows(*pairs):
    return "".join(f'<sequenceFlow id="f{i}" sourceRef="{a}" targetRef="{b}" name="{lbl}"/>'
                   for i, (a, b, lbl) in enumerate(pairs))


OK_LINE = ('<startEvent id="s" name="go"/><task id="a" name="Do A"/><endEvent id="e" name="done"/>'
           + flows(("s", "a", ""), ("a", "e", "")))

BROKEN = {
    "B01": '<task id="a" name="Do A"/><endEvent id="e" name="done"/>' + flows(("a", "e", "")),
    "B02": OK_LINE.replace('<endEvent', '<task id="lost" name="Lost step"/><endEvent'),
    "B03": ('<startEvent id="s" name="go"/><task id="a" name="Do A"/><task id="dead" name="Dead end"/>'
            '<exclusiveGateway id="x" name="ok?"/><endEvent id="e" name="done"/>'
            + flows(("s", "a", ""), ("a", "x", ""), ("x", "e", "yes"), ("x", "dead", "no"))),
    "B04": OK_LINE.replace('name="Do A"', 'name=""'),
    "B05": ('<startEvent id="s" name="go"/><exclusiveGateway id="x" name="which?"/><task id="a" name="Do A"/>'
            '<task id="b" name="Do B"/><exclusiveGateway id="j"/><endEvent id="e" name="done"/>'
            + flows(("s", "x", ""), ("x", "a", ""), ("x", "b", ""), ("a", "j", ""), ("b", "j", ""), ("j", "e", ""))),
    "B06": ('<startEvent id="s" name="go"/><task id="a" name="Do A"/><task id="b" name="Do B"/>'
            '<parallelGateway id="g"/><task id="c" name="Do C"/><task id="d" name="Do D"/><parallelGateway id="g2"/>'
            '<endEvent id="e" name="done"/>'
            + flows(("s", "a", ""), ("s", "b", ""), ("a", "g", ""), ("b", "g", ""), ("g", "c", ""), ("g", "d", ""),
                    ("c", "g2", ""), ("d", "g2", ""), ("g2", "e", ""))),
    "B07": ('<startEvent id="s" name="go"/><task id="a" name="Check"/><task id="b" name="check"/>'
            '<endEvent id="e" name="done"/>' + flows(("s", "a", ""), ("a", "b", ""), ("b", "e", ""))),
    "B08": ('<laneSet><lane id="L" name="Team"><flowNodeRef>s</flowNodeRef><flowNodeRef>a</flowNodeRef>'
            '<flowNodeRef>e</flowNodeRef></lane></laneSet>'
            '<startEvent id="s" name="go"/><task id="a" name="Do A"/><task id="b" name="Orphan task"/>'
            '<endEvent id="e" name="done"/>' + flows(("s", "a", ""), ("a", "b", ""), ("b", "e", ""))),
    "B09": ('<startEvent id="s" name="go"/><parallelGateway id="g"/><task id="a" name="Do A"/>'
            '<task id="b" name="Do B"/><exclusiveGateway id="j"/><endEvent id="e" name="done"/>'
            + flows(("s", "g", ""), ("g", "a", ""), ("g", "b", ""), ("a", "j", ""), ("b", "j", ""), ("j", "e", ""))),
}


def test_reference_model_is_clean():
    assert check(load(REF)) == []


def test_simple_model_is_clean(tmp_path):
    assert check(bpmn(tmp_path, OK_LINE)) == []


@pytest.mark.parametrize("rule", sorted(BROKEN))
def test_each_rule_catches_its_mistake(tmp_path, rule):
    found = {i.rule for i in check(bpmn(tmp_path, BROKEN[rule]))}
    assert rule in found, found


def test_loop_back_through_split_is_not_a_false_alarm(tmp_path):
    # parallel split -> (XOR choice, task) -> parallel join -> loop back to the split
    body = ('<startEvent id="s" name="go"/><exclusiveGateway id="loop" name=""/><parallelGateway id="g"/>'
            '<exclusiveGateway id="x" name="which?"/><task id="a" name="A"/><task id="b" name="B"/>'
            '<exclusiveGateway id="xj"/><task id="c" name="C"/><parallelGateway id="pj"/>'
            '<exclusiveGateway id="again" name="again?"/><endEvent id="e" name="done"/>'
            + flows(("s", "loop", ""), ("loop", "g", ""), ("g", "x", ""), ("g", "c", ""), ("x", "a", "1"),
                    ("x", "b", "2"), ("a", "xj", ""), ("b", "xj", ""), ("xj", "pj", ""), ("c", "pj", ""),
                    ("pj", "again", ""), ("again", "loop", "yes"), ("again", "e", "no")))
    assert "B09" not in {i.rule for i in check(bpmn(tmp_path, body))}


# ---------- replay ----------
PO, VI, GR, IR, RPB, CI = ("Create Purchase Order Item", "Vendor creates invoice", "Record Goods Receipt",
                           "Record Invoice Receipt", "Remove Payment Block", "Clear Invoice")


@pytest.fixture(scope="module")
def rp():
    return Replayer(load(REF))


@pytest.mark.parametrize("trace", [
    [PO, VI, GR, IR, CI],
    [PO, GR, VI, IR, CI],
    [PO, VI, IR, GR, RPB, CI],                       # invoice before goods: allowed, then unblocked
    ["Create Purchase Requisition Item", PO, "Receive Order Confirmation", GR, VI, IR, CI],
    [PO, "Delete Purchase Order Item"],
])
def test_allowed_paths_fit(rp, trace):
    assert rp.replay(trace)[0]


@pytest.mark.parametrize("trace,bad", [
    ([PO, VI, IR, CI, GR], CI),                      # paid before goods arrived
    ([PO, GR, CI], CI),                              # paid without an invoice
    ([VI, PO, GR, IR, CI], VI),                      # invoice before order
    ([PO, VI, GR, IR, "Change Price", CI], "Change Price"),
])
def test_rule_breaking_paths_do_not_fit(rp, trace, bad):
    ok, _, first = rp.replay(trace)
    assert not ok and first == bad


def test_unfinished_case_does_not_fit(rp):
    assert rp.replay([PO, GR])[0] is False
