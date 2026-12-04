"""Write the reference ("should be") BPMN model for the 3-way match, invoice-before-goods-receipt
purchasing flow, with layout so any BPMN viewer (bpmn.io, SAP Signavio import) can draw it.

Rules it encodes (from the BPI Challenge 2019 description of this flow):
  - an order item is created (optionally from a purchase requisition), optionally confirmed by the vendor
  - goods receipt and invoice can happen in either order (parallel), but
  - the invoice is only cleared (paid) after BOTH goods receipt and invoice receipt
  - a payment block may have to be removed before clearing
  - an item may instead be deleted
"""
from pathlib import Path

LANES = [("lane_purch", "Purchasing", 0), ("lane_vendor", "Vendor", 1),
         ("lane_wh", "Warehouse", 2), ("lane_ap", "Accounts Payable", 3)]
LANE_H, X0, Y0 = 150, 160, 80

# id, kind, name, lane index, x
NODES = [
    ("start", "startEvent", "Purchase need", 0, 200),
    ("gw_pr", "exclusiveGateway", "Requisition?", 0, 280),
    ("t_pr", "userTask", "Create Purchase Requisition Item", 0, 360),
    ("gw_pr_join", "exclusiveGateway", "", 0, 500),
    ("t_po", "userTask", "Create Purchase Order Item", 0, 580),
    ("gw_del", "exclusiveGateway", "Still needed?", 0, 720),
    ("t_del", "userTask", "Delete Purchase Order Item", 0, 800),
    ("end_del", "endEvent", "Item cancelled", 0, 940),
    ("gw_oc", "exclusiveGateway", "Confirmation?", 0, 1010),
    ("t_oc", "userTask", "Receive Order Confirmation", 0, 1090),
    ("gw_oc_join", "exclusiveGateway", "", 0, 1230),
    ("gw_split", "parallelGateway", "", 0, 1310),
    ("t_vi", "task", "Vendor creates invoice", 1, 1400),
    ("t_gr", "userTask", "Record Goods Receipt", 2, 1400),
    ("t_ir", "userTask", "Record Invoice Receipt", 3, 1560),
    ("gw_join", "parallelGateway", "", 3, 1720),
    ("gw_blk", "exclusiveGateway", "Blocked?", 3, 1800),
    ("t_rpb", "userTask", "Remove Payment Block", 3, 1880),
    ("gw_blk_join", "exclusiveGateway", "", 3, 2020),
    ("t_ci", "userTask", "Clear Invoice", 3, 2100),
    ("end_paid", "endEvent", "Invoice paid", 3, 2240),
]
# id, source, target, label
FLOWS = [
    ("f1", "start", "gw_pr", ""), ("f2", "gw_pr", "t_pr", "yes"), ("f3", "gw_pr", "gw_pr_join", "no"),
    ("f4", "t_pr", "gw_pr_join", ""), ("f5", "gw_pr_join", "t_po", ""), ("f6", "t_po", "gw_del", ""),
    ("f7", "gw_del", "t_del", "no"), ("f8", "t_del", "end_del", ""), ("f9", "gw_del", "gw_oc", "yes"),
    ("f10", "gw_oc", "t_oc", "yes"), ("f11", "gw_oc", "gw_oc_join", "no"), ("f12", "t_oc", "gw_oc_join", ""),
    ("f13", "gw_oc_join", "gw_split", ""), ("f14", "gw_split", "t_vi", ""), ("f15", "gw_split", "t_gr", ""),
    ("f16", "t_vi", "t_ir", ""), ("f17", "t_ir", "gw_join", ""), ("f18", "t_gr", "gw_join", ""),
    ("f19", "gw_join", "gw_blk", ""), ("f20", "gw_blk", "t_rpb", "yes"), ("f21", "gw_blk", "gw_blk_join", "no"),
    ("f22", "t_rpb", "gw_blk_join", ""), ("f23", "gw_blk_join", "t_ci", ""), ("f24", "t_ci", "end_paid", ""),
]
SIZE = {"startEvent": (36, 36), "endEvent": (36, 36), "exclusiveGateway": (50, 50),
        "parallelGateway": (50, 50), "userTask": (110, 80), "task": (110, 80)}


def geom(n):
    _, kind, _, lane, x = n
    w, h = SIZE[kind]
    y = Y0 + lane * LANE_H + (LANE_H - h) / 2
    return x, y, w, h


def main():
    by = {n[0]: n for n in NODES}
    g = {n[0]: geom(n) for n in NODES}
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL" '
           'xmlns:bpmndi="http://www.omg.org/spec/BPMN/20100524/DI" '
           'xmlns:dc="http://www.omg.org/spec/DD/20100524/DC" '
           'xmlns:di="http://www.omg.org/spec/DD/20100524/DI" '
           'id="defs_p2p" targetNamespace="https://github.com/cosst6/bosch">',
           '  <collaboration id="collab">',
           '    <participant id="pool" name="Purchase to Pay (3-way match, invoice before goods receipt)" processRef="p2p"/>',
           '  </collaboration>',
           '  <process id="p2p" name="Purchase to Pay: 3-way match, invoice before goods receipt" isExecutable="false">',
           '    <laneSet id="lanes">']
    for lid, lname, li in LANES:
        out.append(f'      <lane id="{lid}" name="{lname}">')
        out += [f'        <flowNodeRef>{n[0]}</flowNodeRef>' for n in NODES if n[3] == li]
        out.append('      </lane>')
    out.append('    </laneSet>')
    for nid, kind, name, _, _ in NODES:
        ins = "".join(f"<incoming>{f[0]}</incoming>" for f in FLOWS if f[2] == nid)
        outs = "".join(f"<outgoing>{f[0]}</outgoing>" for f in FLOWS if f[1] == nid)
        out.append(f'    <{kind} id="{nid}" name="{name}">{ins}{outs}</{kind}>')
    for fid, s, t, label in FLOWS:
        out.append(f'    <sequenceFlow id="{fid}" sourceRef="{s}" targetRef="{t}" name="{label}"/>')
    out.append('  </process>')
    total_w = max(x + w for x, _, w, _ in g.values()) + 60 - X0
    out += ['  <bpmndi:BPMNDiagram id="diagram">', '    <bpmndi:BPMNPlane id="plane" bpmnElement="collab">',
            f'      <bpmndi:BPMNShape id="pool_di" bpmnElement="pool" isHorizontal="true">'
            f'<dc:Bounds x="{X0 - 30}" y="{Y0}" width="{total_w + 30}" height="{LANE_H * len(LANES)}"/></bpmndi:BPMNShape>']
    for lid, _, li in LANES:
        out.append(f'      <bpmndi:BPMNShape id="{lid}_di" bpmnElement="{lid}" isHorizontal="true">'
                   f'<dc:Bounds x="{X0}" y="{Y0 + li * LANE_H}" width="{total_w}" height="{LANE_H}"/></bpmndi:BPMNShape>')
    for nid in by:
        x, y, w, h = g[nid]
        out.append(f'      <bpmndi:BPMNShape id="{nid}_di" bpmnElement="{nid}">'
                   f'<dc:Bounds x="{x}" y="{y}" width="{w}" height="{h}"/></bpmndi:BPMNShape>')
    for fid, s, t, label in FLOWS:
        sx, sy, sw, sh = g[s]
        tx, ty, tw, th = g[t]
        a = (sx + sw, sy + sh / 2)
        b = (tx, ty + th / 2)
        between = [n for n in NODES if n[3] == by[s][3] and sx + sw < n[4] < tx]
        if abs(a[1] - b[1]) < 1 and between:
            # skip path: go over the top of the boxes it jumps past
            top = Y0 + by[s][3] * LANE_H + 18
            pts = [(sx + sw / 2, sy), (sx + sw / 2, top), (tx + tw / 2, top), (tx + tw / 2, ty)]
        elif abs(a[1] - b[1]) < 1:
            pts = [a, b]
        elif by[t][1].endswith("Gateway") and b[1] > a[1]:
            # into a gateway in a lower lane: across to its centre, then down into its top
            pts = [a, (tx + tw / 2, a[1]), (tx + tw / 2, ty)]
        elif by[s][1].endswith("Gateway"):
            # out of a gateway into another lane: down from its bottom, then across
            pts = [(sx + sw / 2, sy + sh), (sx + sw / 2, b[1]), b]
        else:
            mx = (a[0] + b[0]) / 2
            pts = [a, (mx, a[1]), (mx, b[1]), b]
        wps = "".join(f'<di:waypoint x="{px:.0f}" y="{py:.0f}"/>' for px, py in pts)
        lbl = ""
        if label:   # put yes/no just after the gateway, above the line
            lx, ly = pts[0][0] + 6, pts[0][1] - 18
            if pts[0][1] > sy + sh / 2:          # leaving from the bottom of the gateway
                lx, ly = pts[0][0] + 6, pts[0][1] + 2
            elif pts[0][1] <= sy + 0.5:          # leaving from the top (skip path)
                lx, ly = pts[0][0] + 6, pts[1][1] - 16
            lbl = (f'<bpmndi:BPMNLabel><dc:Bounds x="{lx:.0f}" y="{ly:.0f}" width="24" height="14"/>'
                   f'</bpmndi:BPMNLabel>')
        out.append(f'      <bpmndi:BPMNEdge id="{fid}_di" bpmnElement="{fid}">{wps}{lbl}</bpmndi:BPMNEdge>')
    out += ['    </bpmndi:BPMNPlane>', '  </bpmndi:BPMNDiagram>', '</definitions>']
    p = Path(__file__).parent / "p2p_3way_invoice_before_gr.bpmn"
    p.write_text("\n".join(out) + "\n", encoding="utf-8")
    print("wrote", p)


if __name__ == "__main__":
    main()
