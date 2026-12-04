"""Predict, on the day an order line is created, whether it will later need a manual
"Remove Payment Block" step (about 1 in 4 lines do). Flagging these early lets
Accounts Payable chase the goods receipt or the price mismatch before the invoice stalls.

Fair test:
  - only information known at creation time is used (no later steps)
  - split by time: train on lines created Jan-Jun 2018, test on Jul-Aug 2018 (never mixed)
  - Sep 2018 onward is left out so every test line had 4+ months to reach payment
  - vendor history is learned from the training months only
  - confidence intervals resample whole purchase orders, because lines of one order are alike
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, roc_auc_score

CAT = ["company", "spend_area", "sub_spend_area", "item_type", "spend_class", "source"]
TRAIN = ("2018-01-01", "2018-07-01")
TEST = ("2018-07-01", "2018-09-01")


def build_table(ev: pd.DataFrame, cs: pd.DataFrame) -> pd.DataFrame:
    created = ev[ev.activity == "Create Purchase Order Item"].groupby("case_id").agg(
        created=("ts", "min"), creator=("resource", "first"), value=("net_worth", "first"))
    had_pr = set(ev[ev.activity == "Create Purchase Requisition Item"].case_id)
    blocked = set(ev[ev.activity == "Remove Payment Block"].case_id)
    df = cs.set_index("case_id").join(created, how="inner")
    df["label"] = df.index.isin(blocked).astype(int)
    df["had_requisition"] = df.index.isin(had_pr).astype(int)
    df["creator_is_batch"] = df.creator.str.startswith("batch").astype(int)
    df["log_value"] = np.log1p(df.value.clip(lower=0).fillna(0))
    df["weekday"] = df.created.dt.weekday
    df["month"] = df.created.dt.month
    # lines in the same purchase order created on the same day (known at creation)
    day = df.created.dt.floor("D")
    df["lines_in_po"] = df.groupby([df.po, day]).po.transform("size")
    return df


def split(df):
    tr = df[(df.created >= TRAIN[0]) & (df.created < TRAIN[1])].copy()
    te = df[(df.created >= TEST[0]) & (df.created < TEST[1])].copy()
    return tr, te


def add_vendor_history(tr, te, k=20, folds=5, seed=0):
    """Vendor's block rate in the TRAINING months, shrunk toward the average for small vendors.

    Training rows get an out-of-fold rate: purchase orders are split into 5 groups and each
    group's rate comes from the other 4. (A first version used leave-one-out, which leaks the
    label: a blocked row sees a slightly LOWER vendor rate. The model learned that backwards
    and scored below random, so it was replaced.)
    """
    prior = tr.label.mean()

    def rate_table(d):
        g = d.groupby("vendor").label.agg(["sum", "count"])
        return (g["sum"] + k * prior) / (g["count"] + k), g["count"]

    rng = np.random.default_rng(seed)
    pos = tr.po.unique()
    fold_of = dict(zip(pos, rng.integers(0, folds, len(pos))))
    f = tr.po.map(fold_of)
    tr["vendor_rate"] = prior
    for i in range(folds):
        r, _ = rate_table(tr[f != i])
        m = f == i
        tr.loc[m, "vendor_rate"] = tr.loc[m, "vendor"].map(r).fillna(prior).values
    r_all, n_all = rate_table(tr)
    te["vendor_rate"] = te.vendor.map(r_all).fillna(prior)
    tr["vendor_lines"] = tr.vendor.map(n_all).fillna(0)
    te["vendor_lines"] = te.vendor.map(n_all).fillna(0)
    return tr, te


FEATURES = CAT + ["had_requisition", "creator_is_batch", "log_value", "weekday", "lines_in_po",
                  "vendor_rate", "vendor_lines"]


def encode(tr, te):
    X_tr, X_te = tr[FEATURES].copy(), te[FEATURES].copy()
    for c in CAT:
        cats = pd.Categorical(X_tr[c]).categories
        X_tr[c] = pd.Categorical(X_tr[c], categories=cats).codes
        X_te[c] = pd.Categorical(X_te[c], categories=cats).codes   # unseen -> -1
    return X_tr, X_te


def precision_at(y, p, frac=0.10):
    k = max(1, int(len(y) * frac))
    top = np.argsort(-p)[:k]
    return float(np.mean(np.asarray(y)[top]))


def scores(y, p):
    return {"auc": float(roc_auc_score(y, p)), "avg_precision": float(average_precision_score(y, p)),
            "precision_top10pct": precision_at(y, p)}


def cluster_ci(y, p, groups, n=500, seed=0):
    rng = np.random.default_rng(seed)
    y, p, groups = np.asarray(y), np.asarray(p), np.asarray(groups)
    uniq = np.unique(groups)
    idx_by = pd.Series(np.arange(len(y))).groupby(groups).apply(list).to_dict()
    boots = {k: [] for k in ("auc", "avg_precision", "precision_top10pct")}
    for _ in range(n):
        pick = rng.choice(uniq, len(uniq))
        ii = np.concatenate([idx_by[g] for g in pick])
        if len(set(y[ii])) < 2:
            continue
        for k, v in scores(y[ii], p[ii]).items():
            boots[k].append(v)
    return {k: [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]
            for k, v in boots.items()}


def run(ev, cs, seed=0) -> dict:
    df = build_table(ev, cs)
    tr, te = split(df)
    tr, te = add_vendor_history(tr, te)
    X_tr, X_te = encode(tr, te)
    cat_mask = [c in CAT for c in FEATURES]
    model = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.06, max_leaf_nodes=63,
                                           categorical_features=cat_mask, l2_regularization=1.0,
                                           early_stopping=True, validation_fraction=0.15, random_state=seed)
    model.fit(X_tr, tr.label)
    p_model = model.predict_proba(X_te)[:, 1]
    p_vendor = te.vendor_rate.values                      # baseline 1: vendor's past rate
    p_base = np.full(len(te), tr.label.mean())            # baseline 2: same guess for everyone
    y = te.label.values
    res = {
        "train_lines": int(len(tr)), "test_lines": int(len(te)),
        "train_block_rate": round(float(tr.label.mean()), 4), "test_block_rate": round(float(y.mean()), 4),
        "test_vendors_unseen_in_train": int((~te.vendor.isin(set(tr.vendor))).sum()),
        "results": {},
    }
    for name, p in [("same_guess_for_all", p_base), ("vendor_history_only", p_vendor), ("gradient_boosting", p_model)]:
        s = {k: round(v, 3) for k, v in scores(y, p).items()}
        s["ci95"] = cluster_ci(y, p, te.po.values) if name != "same_guess_for_all" else None
        res["results"][name] = s
    # which inputs matter: drop in AUC when one input is shuffled
    from sklearn.inspection import permutation_importance
    pi = permutation_importance(model, X_te, y, scoring="roc_auc", n_repeats=3, random_state=seed)
    res["feature_importance_auc_drop"] = {f: round(float(m), 4) for f, m in
                                          sorted(zip(FEATURES, pi.importances_mean), key=lambda t: -t[1])}
    return res


# ---------------------------------------------------------------------------
# Second checkpoint: predict when the invoice is recorded (later, but more is known).
# ---------------------------------------------------------------------------
LATE_FEATURES = FEATURES + ["goods_received_before_invoice", "days_create_to_invoice",
                            "changes_before_invoice", "invoice_before_order", "steps_before_invoice"]


def build_late_table(ev, cs):
    df = build_table(ev, cs)
    ir = ev[ev.activity == "Record Invoice Receipt"].groupby("case_id").ts.min().rename("ir_ts")
    rpb = ev[ev.activity == "Remove Payment Block"].groupby("case_id").ts.min().rename("rpb_ts")
    df = df.join(ir, how="inner").join(rpb)
    df = df[~(df.rpb_ts < df.ir_ts)]               # block already removed before the invoice: not a prediction
    e = ev.merge(df[["ir_ts"]], left_on="case_id", right_index=True)
    before = e[e.ts < e.ir_ts]
    gr = before[before.activity == "Record Goods Receipt"].groupby("case_id").size()
    ch = before[before.activity.isin(["Change Price", "Change Quantity"])].groupby("case_id").size()
    vi = before[before.activity == "Vendor creates invoice"].groupby("case_id").ts.min()
    df["goods_received_before_invoice"] = df.index.isin(gr.index).astype(int)
    df["changes_before_invoice"] = df.index.map(ch).fillna(0).astype(int)
    df["steps_before_invoice"] = df.index.map(before.groupby("case_id").size()).fillna(0).astype(int)
    df["invoice_before_order"] = (df.index.map(vi) < df.created).astype(int)
    df["days_create_to_invoice"] = (df.ir_ts - df.created).dt.total_seconds() / 86400
    return df


def run_late(ev, cs, seed=0) -> dict:
    global FEATURES
    df = build_late_table(ev, cs)
    tr, te = split(df)
    tr, te = add_vendor_history(tr, te)
    saved = FEATURES
    FEATURES = LATE_FEATURES
    try:
        X_tr, X_te = encode(tr, te)
    finally:
        FEATURES = saved
    cat_mask = [c in CAT for c in LATE_FEATURES]
    model = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.06, max_leaf_nodes=63,
                                           categorical_features=cat_mask, l2_regularization=1.0,
                                           early_stopping=True, validation_fraction=0.15, random_state=seed)
    model.fit(X_tr, tr.label)
    p = model.predict_proba(X_te)[:, 1]
    y = te.label.values
    # simple rule baseline: "goods not yet received when the invoice arrives" -> will be blocked
    rule = 1 - te.goods_received_before_invoice.values + 0.001 * te.vendor_rate.values
    out = {"train_lines": int(len(tr)), "test_lines": int(len(te)), "test_block_rate": round(float(y.mean()), 4),
           "results": {}}
    for name, s in [("rule_goods_not_yet_received", rule), ("vendor_history_only", te.vendor_rate.values),
                    ("gradient_boosting", p)]:
        r = {k: round(v, 3) for k, v in scores(y, s).items()}
        r["ci95"] = cluster_ci(y, s, te.po.values)
        out["results"][name] = r
    return out
