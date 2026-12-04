"""Compliance rules and conformance on a tiny hand-made log (no download needed)."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from p2phealth import analyze  # noqa: E402
from p2phealth.bpmn import load  # noqa: E402

PO, VI, GR, IR, RPB, CI = ("Create Purchase Order Item", "Vendor creates invoice", "Record Goods Receipt",
                           "Record Invoice Receipt", "Remove Payment Block", "Clear Invoice")

# case: list of (activity, day, user)
CASES = {
    "good":        [(PO, 1, "batch_1"), (VI, 2, "NONE"), (GR, 3, "user_1"), (IR, 4, "user_2"), (CI, 30, "user_3")],
    "pay_early":   [(PO, 1, "batch_1"), (VI, 2, "NONE"), (IR, 3, "user_2"), (CI, 5, "user_3"), (GR, 9, "user_1")],
    "no_invoice":  [(PO, 1, "batch_1"), (GR, 2, "user_1"), (CI, 9, "user_3")],
    "late_po":     [(VI, 1, "NONE"), (PO, 5, "user_4"), (GR, 6, "user_1"), (IR, 7, "user_2"), (CI, 30, "user_3")],
    "price_fix":   [(PO, 1, "batch_1"), (VI, 2, "NONE"), (IR, 3, "user_2"), ("Change Price", 4, "user_5"),
                    (GR, 5, "user_1"), (RPB, 6, "user_6"), (CI, 30, "user_3")],
    "sod_buy_get": [(PO, 1, "user_7"), (VI, 2, "NONE"), (GR, 3, "user_7"), (IR, 4, "user_2"), (CI, 30, "user_3")],
    "sod_inv_pay": [(PO, 1, "batch_1"), (VI, 2, "NONE"), (IR, 3, "user_8"), (GR, 4, "user_1"),
                    (RPB, 5, "user_8"), (CI, 30, "user_3")],
    "open":        [(PO, 1, "batch_1"), (GR, 3, "user_1")],
}


def make_log():
    rows = []
    t0 = pd.Timestamp("2018-03-01", tz="UTC")
    for cid, steps in CASES.items():
        for act, day, user in steps:
            rows.append((cid, act, t0 + pd.Timedelta(days=day), user, 100.0))
    ev = pd.DataFrame(rows, columns=["case_id", "activity", "ts", "resource", "net_worth"])
    return ev.sort_values(["case_id", "ts"]).reset_index(drop=True)


def test_each_rule_finds_its_case():
    c = analyze.compliance(make_log())
    want = {"C1": {"pay_early"}, "C2": {"no_invoice"}, "C3": {"late_po"}, "C4": {"price_fix"},
            "C5": {"sod_buy_get"}, "C6": {"sod_inv_pay"}}
    for rid, cases in want.items():
        assert set(c[rid]["examples"]) == cases, (rid, c[rid])
    assert c["C1"]["cases"] == 1 and c["any_compliance_issue"]["cases"] == 6


def test_conformance_counts():
    r = analyze.conformance(make_log(), load(ROOT / "models" / "p2p_3way_invoice_before_gr.bpmn"))
    assert r["open_cases"] == 1 and r["finished_cases"] == 7
    # fit: good, sod_buy_get, sod_inv_pay (rule breaks by WHO, not by ORDER)
    assert r["fit_cases"] == 3
