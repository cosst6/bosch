"""Process mining + compliance checks on a purchase-to-pay event log.

Input: data/events.parquet (case_id, activity, ts, resource, net_worth) and data/cases.parquet.
Output: one dictionary with the numbers used in the report and the viewer.
"""
from __future__ import annotations

import pandas as pd

from .bpmn import Model, Replayer

END_STEPS = {"Clear Invoice", "Delete Purchase Order Item"}
LOG_START = pd.Timestamp("2018-01-01", tz="UTC")


def load_log(data_dir) -> tuple[pd.DataFrame, pd.DataFrame]:
    ev = pd.read_parquet(f"{data_dir}/events.parquet")
    cs = pd.read_parquet(f"{data_dir}/cases.parquet")
    for c in ("case_id", "activity", "resource"):
        ev[c] = ev[c].astype(str)
    ev = ev.sort_values(["case_id", "ts"], kind="stable").reset_index(drop=True)
    return ev, cs


def first_time(ev, activity):
    return ev[ev.activity == activity].groupby("case_id").ts.min()


def is_human(res: pd.Series) -> pd.Series:
    return res.str.startswith("user_")


# ---------------------------------------------------------------- overview
def overview(ev: pd.DataFrame, cs: pd.DataFrame) -> dict:
    traces = ev.groupby("case_id").activity.agg(tuple)
    vc = traces.value_counts()
    start = ev.groupby("case_id").ts.min()
    end = ev.groupby("case_id").ts.max()
    paid = first_time(ev, "Clear Invoice")
    created = first_time(ev, "Create Purchase Order Item")
    days = ((paid - created.reindex(paid.index)).dt.total_seconds() / 86400).dropna()
    days = days[days >= 0]
    return {
        "cases": int(len(traces)), "events": int(len(ev)), "activities": int(ev.activity.nunique()),
        "purchase_orders": int(cs.po.nunique()), "vendors": int(cs.vendor.nunique()),
        "variants": int(len(vc)),
        "top_variants": [{"path": " > ".join(v), "cases": int(n), "share": round(n / len(traces), 4)}
                         for v, n in vc.head(10).items()],
        "top10_variant_share": round(float(vc.head(10).sum() / len(traces)), 4),
        "paid_cases": int(paid.notna().sum()),
        "days_create_to_paid": {"median": round(float(days.median()), 1),
                                "p25": round(float(days.quantile(.25)), 1),
                                "p75": round(float(days.quantile(.75)), 1),
                                "p90": round(float(days.quantile(.9)), 1)},
        "log_period": [str(start.min()), str(end.max())],
    }


# ---------------------------------------------------------------- bottlenecks
def handovers(ev: pd.DataFrame, top: int = 12) -> list[dict]:
    """Directly-follows pairs (A then B in the same case) with the median wait between them."""
    nxt = ev.groupby("case_id").shift(-1)
    pairs = pd.DataFrame({"a": ev.activity, "b": nxt.activity,
                          "wait_days": (nxt.ts - ev.ts).dt.total_seconds() / 86400}).dropna()
    g = pairs.groupby(["a", "b"]).wait_days.agg(["count", "median"]).reset_index()
    g = g[g["count"] >= 500].sort_values("median", ascending=False)
    return [{"from": r.a, "to": r.b, "cases": int(r["count"]), "median_wait_days": round(float(r["median"]), 1)}
            for _, r in g.head(top).iterrows()]


def activity_stats(ev: pd.DataFrame) -> dict:
    """Per activity: how often, and the median wait from the previous step (used by the viewer)."""
    prev = ev.groupby("case_id").ts.shift(1)
    w = (ev.ts - prev).dt.total_seconds() / 86400
    df = pd.DataFrame({"a": ev.activity, "w": w, "c": ev.case_id})
    g = df.groupby("a").agg(events=("c", "size"), cases=("c", "nunique"), median_wait=("w", "median"),
                            has_prev=("w", lambda x: x.notna().mean()))
    # a step that is usually FIRST has no "wait before"; showing the rare cases would mislead
    return {a: {"events": int(r.events), "cases": int(r.cases),
                "median_wait_days": None if (pd.isna(r.median_wait) or r.has_prev < 0.5)
                else round(float(r.median_wait), 1)}
            for a, r in g.iterrows()}


# ---------------------------------------------------------------- compliance
def compliance(ev: pd.DataFrame) -> dict:
    """Each rule returns the set of order lines (cases) that break it."""
    gr, ir = first_time(ev, "Record Goods Receipt"), first_time(ev, "Record Invoice Receipt")
    ci, vi = first_time(ev, "Clear Invoice"), first_time(ev, "Vendor creates invoice")
    po = first_time(ev, "Create Purchase Order Item")
    idx = ci.index
    rules = {}

    paid_no_gr = set(idx[gr.reindex(idx).isna()])
    paid_before_gr = set(idx[(ci < gr.reindex(idx)).fillna(False)])
    rules["C1"] = ("Paid before the goods arrived",
                   "3-way match: an invoice may be recorded early but must stay blocked until goods are received.",
                   paid_no_gr | paid_before_gr)
    rules["C2"] = ("Paid without a recorded invoice",
                   "Clearing needs an invoice receipt to match against.",
                   set(idx[ir.reindex(idx).isna() | (ir.reindex(idx) > ci)]))
    rules["C3"] = ("Invoice dated before the order existed ('after-the-fact' order)",
                   "Ordering after the vendor already invoiced skips approval: classic maverick buying.",
                   set(vi.index[(vi < po.reindex(vi.index)).fillna(False)]))
    cp = ev[ev.activity == "Change Price"].groupby("case_id").ts.max()
    rules["C4"] = ("Price changed after the invoice was recorded",
                   "Changing the order to fit the invoice defeats the price check.",
                   set(cp.index[(cp > ir.reindex(cp.index)).fillna(False)]))

    def same_person(a, b):
        A = ev[(ev.activity == a) & is_human(ev.resource)][["case_id", "resource"]].drop_duplicates()
        B = ev[(ev.activity == b) & is_human(ev.resource)][["case_id", "resource"]].drop_duplicates()
        return set(A.merge(B).case_id)

    rules["C5"] = ("Same person ordered and confirmed the goods arrived",
                   "Segregation of duties: the buyer should not also confirm receipt.",
                   same_person("Create Purchase Order Item", "Record Goods Receipt"))
    rules["C6"] = ("Same person recorded the invoice and released its payment block",
                   "Segregation of duties: whoever enters an invoice should not approve paying it.",
                   same_person("Record Invoice Receipt", "Remove Payment Block"))
    rules["C7"] = ("Date outside the log period (data quality)",
                   "Events before 2018 in a 2018 purchasing log point to bad system dates.",
                   set(ev[ev.ts < LOG_START - pd.Timedelta(days=365)].case_id))

    total = ev.case_id.nunique()
    out = {}
    for rid, (title, why, cases) in rules.items():
        ex = sorted(cases)[:3]
        out[rid] = {"title": title, "why": why, "cases": len(cases), "share": round(len(cases) / total, 4),
                    "examples": ex}
    any_c = set().union(*[r[2] for k, r in rules.items() if k != "C7"])
    out["any_compliance_issue"] = {"cases": len(any_c), "share": round(len(any_c) / total, 4)}
    return out


# ---------------------------------------------------------------- conformance
def conformance(ev: pd.DataFrame, model: Model) -> dict:
    """Replay every case through the reference BPMN (each distinct path is replayed once)."""
    traces = ev.groupby("case_id").activity.agg(tuple)
    finished = traces.apply(lambda t: bool(END_STEPS & set(t)))
    rp = Replayer(model)
    cache = {}
    for v in traces[finished].unique():
        cache[v] = rp.replay(list(v))
    res = traces[finished].map(cache)
    fits = res.map(lambda r: r[0])
    first_bad = res[~fits].map(lambda r: r[2])
    model_acts = {n.name for n in model.nodes.values() if n.is_task}
    log_acts = set(ev.activity)
    return {
        "finished_cases": int(finished.sum()), "open_cases": int((~finished).sum()),
        "fit_cases": int(fits.sum()), "fitness_share": round(float(fits.mean()), 4),
        "variants_replayed": len(cache),
        "top_first_deviation": {k: int(v) for k, v in first_bad.value_counts().head(8).items()},
        "activities_not_in_model": sorted(log_acts - model_acts),
    }


def run(data_dir, model: Model) -> dict:
    ev, cs = load_log(data_dir)
    return {"overview": overview(ev, cs), "compliance": compliance(ev), "conformance": conformance(ev, model),
            "bottlenecks": handovers(ev), "activity_stats": activity_stats(ev)}
