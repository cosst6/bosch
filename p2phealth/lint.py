"""BPMN model checker: modeling mistakes a process-governance review would catch
before a diagram is published (e.g. in SAP Signavio Process Manager).

Each rule has an id, a severity, a plain reason and a fix.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .bpmn import Model


@dataclass
class Issue:
    rule: str
    severity: str     # error = diagram is wrong, warning = hard to read / govern
    node: str
    message: str


RULES = {
    "B01": ("error", "Process has a start and an end event",
            "Without them nobody can tell where the process begins or what 'done' means."),
    "B02": ("error", "Every step is connected",
            "A box with no arrows in or out is never reached; it is usually a leftover."),
    "B03": ("error", "Every step can be reached from the start and can reach an end",
            "Otherwise work can get stuck (dead end) or a step can never happen."),
    "B04": ("warning", "Every task and event has a name",
            "Unnamed boxes can't be reviewed, measured or matched to system data."),
    "B05": ("warning", "Paths out of an exclusive (XOR) gateway are labelled",
            "Readers must know which condition picks which path."),
    "B06": ("warning", "A gateway either splits or joins, not both",
            "Mixing both in one diamond hides the real logic; BPMN style guides advise two gateways."),
    "B07": ("warning", "Task names are unique",
            "Two tasks with the same name can't be told apart in reports or in process mining."),
    "B08": ("warning", "Every task has an owner (sits in a lane)",
            "Governance needs a responsible role for every step."),
    "B09": ("error", "Parallel paths are joined by a parallel gateway",
            "Joining parallel branches with an XOR gateway makes the next step run twice."),
}


def _reach(model: Model, starts, forward=True, stop=None):
    seen, q = set(starts), deque(starts)
    while q:
        n = q.popleft()
        for m in (model.succ(n) if forward else model.pred(n)):
            if m in model.nodes and m not in seen and m != stop:
                seen.add(m)
                q.append(m)
    return seen


def check(model: Model) -> list[Issue]:
    out: list[Issue] = []
    nodes = model.nodes
    starts = [n.id for n in model.by_kind("startEvent")]
    ends = [n.id for n in model.by_kind("endEvent")]
    if not starts:
        out.append(Issue("B01", "error", "-", "no start event"))
    if not ends:
        out.append(Issue("B01", "error", "-", "no end event"))

    for n in nodes.values():
        if n.kind == "boundaryEvent":
            continue
        if not n.incoming and not n.outgoing:
            out.append(Issue("B02", "error", n.id, f"'{n.name or n.id}' has no arrows in or out"))

    if starts and ends:
        fwd = _reach(model, starts, True)
        back = _reach(model, ends, False)
        for n in nodes.values():
            if n.kind == "boundaryEvent" or (not n.incoming and not n.outgoing):
                continue
            if n.id not in fwd:
                out.append(Issue("B03", "error", n.id, f"'{n.name or n.id}' can't be reached from the start"))
            elif n.id not in back:
                out.append(Issue("B03", "error", n.id, f"'{n.name or n.id}' can't reach an end (dead end)"))

    for n in nodes.values():
        if (n.is_task or n.kind in ("intermediateCatchEvent", "intermediateThrowEvent")) and not n.name:
            out.append(Issue("B04", "warning", n.id, f"{n.kind} {n.id} has no name"))

    for g in model.by_kind("exclusiveGateway", "inclusiveGateway"):
        if len(g.outgoing) > 1:
            unlabeled = [f for f in g.outgoing if not model.flows[f].name and not model.flows[f].has_condition]
            if unlabeled:
                out.append(Issue("B05", "warning", g.id,
                                 f"gateway '{g.name or g.id}': {len(unlabeled)} of {len(g.outgoing)} paths have no label"))

    for g in nodes.values():
        if g.is_gateway and len(g.incoming) > 1 and len(g.outgoing) > 1:
            out.append(Issue("B06", "warning", g.id, f"gateway '{g.name or g.id}' both joins and splits"))

    seen = {}
    for n in nodes.values():
        if n.is_task and n.name:
            key = n.name.lower()
            if key in seen:
                out.append(Issue("B07", "warning", n.id, f"task name '{n.name}' also used by {seen[key]}"))
            else:
                seen[key] = n.id

    if model.has_lanes:
        for n in nodes.values():
            if n.is_task and not n.lane:
                out.append(Issue("B08", "warning", n.id, f"task '{n.name or n.id}' is not in any lane"))

    # B09: a branch opened by a parallel split must not be closed by an XOR join.
    for g in model.by_kind("parallelGateway"):
        if len(g.outgoing) < 2:
            continue
        branch_targets = [model.flows[f].target for f in g.outgoing]
        # follow each branch without looping back through the split itself
        reach_sets = [_reach(model, [t], stop=g.id) for t in branch_targets]
        common = set.intersection(*reach_sets) if reach_sets else set()
        # first common node in BFS order from the first branch
        order = list(_bfs_order(model, branch_targets[0], stop=g.id))
        join = next((x for x in order if x in common), None)
        if join and nodes[join].kind == "exclusiveGateway":
            out.append(Issue("B09", "error", join,
                             f"parallel split '{g.name or g.id}' is joined by exclusive gateway '{nodes[join].name or join}'"))
    return out


def _bfs_order(model, start, stop=None):
    seen, q = {start}, deque([start])
    while q:
        n = q.popleft()
        yield n
        for m in model.succ(n):
            if m not in seen and m != stop:
                seen.add(m)
                q.append(m)
