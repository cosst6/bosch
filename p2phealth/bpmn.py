"""Read a BPMN 2.0 process diagram (the XML that SAP Signavio, Camunda, bpmn.io and
most BPM tools export) into a small graph, and replay event-log traces through it.

BPMN in one line: tasks (boxes), events (circles: start/end), gateways (diamonds:
exclusive = choose one path, parallel = do all paths), joined by sequence flows (arrows).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree as ET

BPMN_NS = "http://www.omg.org/spec/BPMN/20100524/MODEL"
TASK_TAGS = {"task", "userTask", "serviceTask", "manualTask", "scriptTask", "sendTask",
             "receiveTask", "businessRuleTask", "callActivity", "subProcess"}
EVENT_TAGS = {"startEvent", "endEvent", "intermediateCatchEvent", "intermediateThrowEvent", "boundaryEvent"}
GATEWAY_TAGS = {"exclusiveGateway", "parallelGateway", "inclusiveGateway", "eventBasedGateway", "complexGateway"}


@dataclass
class Node:
    id: str
    kind: str            # BPMN tag, e.g. "userTask", "exclusiveGateway"
    name: str = ""
    lane: str | None = None
    incoming: list[str] = field(default_factory=list)   # flow ids
    outgoing: list[str] = field(default_factory=list)

    @property
    def is_task(self):
        return self.kind in TASK_TAGS

    @property
    def is_gateway(self):
        return self.kind in GATEWAY_TAGS


@dataclass
class Flow:
    id: str
    source: str
    target: str
    name: str = ""
    has_condition: bool = False


@dataclass
class Model:
    name: str
    nodes: dict[str, Node]
    flows: dict[str, Flow]
    file: str = ""
    has_lanes: bool = False

    def by_kind(self, *kinds):
        return [n for n in self.nodes.values() if n.kind in kinds]

    def succ(self, nid):
        return [self.flows[f].target for f in self.nodes[nid].outgoing]

    def pred(self, nid):
        return [self.flows[f].source for f in self.nodes[nid].incoming]


def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def load(path: str | Path) -> Model:
    root = ET.parse(path).getroot()
    procs = [e for e in root.iter() if _local(e.tag) == "process"]
    if not procs:
        raise ValueError(f"{path}: no <process> element")
    proc = procs[0]
    nodes, flows = {}, {}
    for el in proc.iter():
        tag = _local(el.tag)
        if tag in TASK_TAGS | EVENT_TAGS | GATEWAY_TAGS:
            nodes[el.get("id")] = Node(el.get("id"), tag, (el.get("name") or "").strip())
        elif tag == "sequenceFlow":
            cond = any(_local(c.tag) == "conditionExpression" for c in el)
            flows[el.get("id")] = Flow(el.get("id"), el.get("sourceRef"), el.get("targetRef"),
                                       (el.get("name") or "").strip(), cond)
    has_lanes = False
    for lane in proc.iter():
        if _local(lane.tag) == "lane":
            has_lanes = True
            for ref in lane:
                if _local(ref.tag) == "flowNodeRef" and ref.text and ref.text.strip() in nodes:
                    nodes[ref.text.strip()].lane = lane.get("name") or lane.get("id")
    for f in flows.values():
        if f.source in nodes:
            nodes[f.source].outgoing.append(f.id)
        if f.target in nodes:
            nodes[f.target].incoming.append(f.id)
    return Model(proc.get("name") or Path(path).stem, nodes, flows, str(path), has_lanes)


# ---------------------------------------------------------------------------
# Replay: does a real trace (a list of activity names) fit the diagram?
#
# A "marking" = how many tokens sit on each sequence flow. Tasks consume a token
# from their incoming flow and put one on each outgoing flow. Gateways move
# tokens silently: an exclusive split picks ONE outgoing flow, a parallel split
# puts a token on ALL, a parallel join waits for a token on EVERY incoming flow.
# A trace fits if its tasks can fire in order and we can then reach an end event.
# ---------------------------------------------------------------------------

class Replayer:
    def __init__(self, model: Model, max_states: int = 5000):
        self.m = model
        self.max_states = max_states
        self.task_by_name: dict[str, list[str]] = {}
        for n in model.nodes.values():
            if n.is_task:
                self.task_by_name.setdefault(n.name.lower(), []).append(n.id)
        starts = model.by_kind("startEvent")
        self.start = frozenset(self._fire_out(starts[0].id, {}).items()) if starts else frozenset()

    # -- token helpers --
    def _fire_out(self, nid, mk: dict) -> dict:
        mk = dict(mk)
        for f in self.m.nodes[nid].outgoing:
            mk[f] = mk.get(f, 0) + 1
        return mk

    @staticmethod
    def _take(mk: dict, f: str) -> dict:
        mk = dict(mk)
        mk[f] -= 1
        if mk[f] == 0:
            del mk[f]
        return mk

    def _silent_moves(self, mk: frozenset):
        """All markings reachable by gateway / intermediate-event moves only (no task fires)."""
        seen, stack = {mk}, [mk]
        while stack and len(seen) < self.max_states:
            d = dict(stack.pop())
            nexts = []
            for nid, n in self.m.nodes.items():
                marked = [f for f in n.incoming if d.get(f)]
                if not marked:
                    continue
                if n.kind == "parallelGateway":
                    if all(d.get(f) for f in n.incoming):       # join waits for every branch
                        base = d
                        for f in n.incoming:
                            base = self._take(base, f)
                        nexts.append(self._fire_out(nid, base))  # split starts every branch
                elif n.kind in ("exclusiveGateway", "eventBasedGateway", "complexGateway", "inclusiveGateway"):
                    for f in marked:
                        base = self._take(d, f)
                        for o in n.outgoing:                     # choose ONE path
                            nx = dict(base)
                            nx[o] = nx.get(o, 0) + 1
                            nexts.append(nx)
                        if n.kind == "inclusiveGateway" and len(n.outgoing) > 1:
                            nexts.append(self._fire_out(nid, base))   # ...or all of them
                elif n.kind in ("intermediateCatchEvent", "intermediateThrowEvent"):
                    for f in marked:
                        nexts.append(self._fire_out(nid, self._take(d, f)))
            for nx in nexts:
                fz = frozenset(nx.items())
                if fz not in seen:
                    seen.add(fz)
                    stack.append(fz)
        return seen

    def _fire_task(self, mk: frozenset, tid: str):
        """A task fires if any incoming flow has a token (several incoming = 'any of them')."""
        d = dict(mk)
        n = self.m.nodes[tid]
        f = next((f for f in n.incoming if d.get(f)), None)
        if f is None:
            return None
        return frozenset(self._fire_out(tid, self._take(d, f)).items())

    def _can_end(self, mk: frozenset) -> bool:
        ends = {f for e in self.m.by_kind("endEvent") for f in e.incoming}
        for s in self._silent_moves(mk):
            d = dict(s)
            if d and all(f in ends for f in d):
                return True
        return False

    def replay(self, trace: list[str]) -> tuple[bool, int, str | None]:
        """Returns (fits, steps_replayed, first_unexpected_activity)."""
        states = self._silent_moves(self.start)
        for i, act in enumerate(trace):
            tids = self.task_by_name.get(act.lower())
            if not tids:
                return False, i, act
            nxt = set()
            for s in states:
                for t in tids:
                    r = self._fire_task(s, t)
                    if r is not None:
                        nxt |= self._silent_moves(r)
                if len(nxt) > self.max_states:
                    break
            if not nxt:
                return False, i, act
            states = nxt
        ok = any(self._can_end(s) for s in states)
        return ok, len(trace), None if ok else "(stopped before the end)"
