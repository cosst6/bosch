"""Run the full study and write every number used in the README.

  python scripts/download_data.py
  python scripts/xes_to_parquet.py data/bpic19_3way_ibgr.xes data/
  python scripts/run_all.py
Writes results/analysis.json, results/prediction.json, docs/data.js and docs/p2p.bpmn.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from p2phealth import analyze, predict  # noqa: E402
from p2phealth.bpmn import load  # noqa: E402

MODEL = ROOT / "models" / "p2p_3way_invoice_before_gr.bpmn"


def main():
    model = load(MODEL)
    ev, cs = analyze.load_log(ROOT / "data")
    result = {"overview": analyze.overview(ev, cs), "compliance": analyze.compliance(ev),
              "conformance": analyze.conformance(ev, model), "bottlenecks": analyze.handovers(ev),
              "activity_stats": analyze.activity_stats(ev)}
    pred = {"at_order_creation": predict.run(ev, cs), "at_invoice_receipt": predict.run_late(ev, cs)}
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "analysis.json").write_text(json.dumps(result, indent=2, default=str))
    (ROOT / "results" / "prediction.json").write_text(json.dumps(pred, indent=2))
    # viewer data: activity stats keyed by BPMN element id
    by_name = {n.name: n.id for n in model.nodes.values() if n.is_task}
    viewer = {
        "tasks": {by_name[a]: dict(s, name=a) for a, s in result["activity_stats"].items() if a in by_name},
        "overview": result["overview"], "compliance": result["compliance"],
        "conformance": result["conformance"], "bottlenecks": result["bottlenecks"][:6],
        "prediction": {k: {m: {x: v["results"][m][x] for x in ("auc", "precision_top10pct")}
                           for m in v["results"]} | {"base_rate": v["test_block_rate"]}
                       for k, v in pred.items()},
    }
    (ROOT / "docs" / "data.js").write_text("window.P2P = " + json.dumps(viewer, indent=1, default=str) + ";\n")
    shutil.copy(MODEL, ROOT / "docs" / "p2p.bpmn")
    o, c, k = result["overview"], result["conformance"], result["compliance"]
    print(f"{o['cases']:,} order lines, {o['variants']:,} paths; {c['fitness_share']:.1%} of finished lines fit the model; "
          f"{k['any_compliance_issue']['cases']:,} lines break a rule")
    for k2, v in pred.items():
        print(k2, {m: r["auc"] for m, r in v["results"].items()})


if __name__ == "__main__":
    main()
