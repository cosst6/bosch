"""Turn the BPI Challenge 2019 XES file (an XML event log) into two small tables.

  python scripts/xes_to_parquet.py data/bpic19_3way_ibgr.xes data/
Writes data/events.parquet (one row per step) and data/cases.parquet (one row per order line).
Reads the file piece by piece, so a 560 MB log fits in normal memory.
"""
import sys
from pathlib import Path

import pandas as pd
from lxml import etree

NS = "{http://www.xes-standard.org/}"
CASE_KEYS = {
    "concept:name": "case_id", "Purchasing Document": "po", "Item": "item", "Vendor": "vendor",
    "Company": "company", "Spend area text": "spend_area", "Sub spend area text": "sub_spend_area",
    "Item Type": "item_type", "Item Category": "item_category", "Document Type": "doc_type",
    "Spend classification text": "spend_class", "Source": "source",
    "GR-Based Inv. Verif.": "gr_based_iv", "Goods Receipt": "goods_receipt",
}


def value(el):
    v = el.get("value")
    tag = el.tag.replace(NS, "")
    if tag == "boolean":
        return v == "true"
    if tag == "float":
        return float(v)
    return v


def main(src, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    cases, events = [], []
    for _, trace in etree.iterparse(src, events=("end",), tag=f"{NS}trace", huge_tree=True):
        case = {}
        for child in trace:
            if child.tag == f"{NS}event":
                ev = {}
                for a in child:
                    ev[a.get("key")] = value(a)
                events.append((case.get("case_id"), ev.get("concept:name"), ev.get("time:timestamp"),
                               ev.get("org:resource"), ev.get("Cumulative net worth (EUR)")))
            elif child.get("key") in CASE_KEYS:
                case[CASE_KEYS[child.get("key")]] = value(child)
        # case_id may come after some events in the file: patch rows of this trace
        cid = case.get("case_id")
        i = len(events) - 1
        while i >= 0 and events[i][0] is None:
            events[i] = (cid,) + events[i][1:]
            i -= 1
        cases.append(case)
        trace.clear()
        while trace.getprevious() is not None:
            del trace.getparent()[0]
    ev = pd.DataFrame(events, columns=["case_id", "activity", "ts", "resource", "net_worth"])
    ev["ts"] = pd.to_datetime(ev["ts"], utc=True)
    for c in ("case_id", "activity", "resource"):
        ev[c] = ev[c].astype("category")
    ev.to_parquet(out / "events.parquet", index=False)
    pd.DataFrame(cases).to_parquet(out / "cases.parquet", index=False)
    print(f"{len(cases):,} cases, {len(ev):,} events, {ev.activity.nunique()} activities")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
