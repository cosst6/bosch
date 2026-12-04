# P2P Process Health Check

**A toolkit for the work a BPM platform team does: check process diagrams before they're published,
replay real system data against them, find rule breaks and slow hand-overs, and predict where
manual work will pile up.** It's built on a real purchasing log from a large multinational company
(BPI Challenge 2019).

![Dashboard: the reference purchase-to-pay diagram with real counts and waiting times](docs/media/screenshot.png)

*The dashboard (`docs/index.html`, made with bpmn-js) draws the reference BPMN model and shows, on each step, how many
order lines reached it and how long they waited.*

## In plain words

- **BPMN** is the standard way to draw a business process: boxes are tasks, diamonds are decisions,
  and lanes show who does what. Tools like SAP Signavio Process Manager save diagrams as BPMN 2.0 XML.
- **Process mining** reads the event log a system like SAP already records ("order created",
  "goods received", "invoice paid", with times and users) and shows what *really* happens.
- **Conformance checking** replays each real order through the official diagram to see whether it followed the rules.

## What it does

| Part | What it does | Matching duty in the Bosch Signavio role |
|---|---|---|
| `p2phealth/lint.py` | Checks BPMN 2.0 files against 9 modeling rules (missing start/end, dead ends, unlabeled decisions, parallel paths closed by the wrong gateway, tasks with no owner lane, …) | Process Governance, expert consulting on users' models |
| `.github/workflows/ci.yml` | Runs the checker on every `.bpmn` file in each pull request ("governance as code") | Platform quality, compliance |
| `p2phealth/bpmn.py` | Replays real traces through any BPMN diagram (token replay: exclusive and parallel gateways) | Process Manager ↔ process data |
| `p2phealth/analyze.py` | Paths, bottlenecks, and 7 purchasing-control checks, including segregation of duties | Process Intelligence / mining (Celonis, Signavio) |
| `p2phealth/predict.py` | Predicts which order lines will need a manual payment-block release | AI / data engineering |
| `docs/index.html` | JavaScript dashboard: the diagram with live numbers on each step | Journey/insight views for users |

## Results on 217,406 real order lines

**The data:** BPI Challenge 2019 is a real purchasing log from a multinational coatings and paints company.
This slice holds all "3-way match, invoice before goods receipt" order lines: 217,406 lines (86% of the
full log), 61,246 purchase orders, 1,310 vendors and 1,214,244 events from 2018.

### How work really flows

- **7,388 different paths** through the process. The 10 most common cover only 62.7% of order lines.
- **80.2% of finished order lines** (144,526 of 180,233) fit the reference diagram exactly.
  Most of the others leave it at a **Change Quantity** (10,285) or **Change Price** (6,739) step.
- **Median order-to-payment time: 77 days.** The single biggest wait is *Record Invoice Receipt → Clear Invoice*:
  a median of **37.3 days**, across **124,531** order lines.

### Purchasing rules broken (8,464 order lines, 3.9%)

| Check | Order lines |
|---|---|
| C1 Paid before the goods arrived | 652 |
| C2 Paid without a recorded invoice | 399 |
| C3 Invoice dated before the order existed ("after-the-fact" order) | 2,689 |
| C4 Price changed after the invoice was recorded | 2,077 |
| C5 Same person ordered **and** confirmed the goods arrived (segregation of duties) | 1,943 |
| C6 Same person recorded the invoice **and** released its payment block (segregation of duties) | 1,327 |
| C7 Date outside the log period (data quality, e.g. a 1948 timestamp) | 62 |

These are signals for an auditor to review, not proof of fraud. Example case IDs are in `results/analysis.json`.

### Predicting manual payment blocks

About 1 in 4 order lines needs someone to manually release a payment block. The test is fair: trained on order lines created
Jan–Jun 2018 and tested on Jul–Aug 2018, using only what was known at that moment. The 95% intervals resample whole purchase orders.

| When we predict | Method | AUC (95% CI) | Hit rate in the 10% most-flagged |
|---|---|---|---|
| Order created (25.9% get blocked) | Same guess for everyone | 0.500 | 25.4% |
| | Vendor's past block rate | 0.619 (0.595–0.642) | 44.9% |
| | Gradient-boosting model | **0.655** (0.628–0.679) | 44.6% |
| Invoice recorded (27.7% get blocked) | Rule: "goods not received yet" | 0.685 (0.664–0.707) | 71.6% |
| | Vendor's past block rate | 0.628 (0.607–0.651) | 50.6% |
| | Gradient-boosting model | **0.756** (0.736–0.776) | **77.6%** |

*AUC: if you pick one blocked and one unblocked order line at random, it's how often the model ranks the blocked one higher.
0.5 is a coin flip; 1.0 is perfect.*

**Honest reading:** on the day the order is created, the model is only slightly better than looking up the vendor's
history, and the two are equal on the top-10% list. Once the invoice arrives, it is clearly better than the simple rule.
In the 10% of lines it flags, 78% really get blocked, against 28% on average.

## Things that went wrong, and how they were caught

1. **A hidden leak in the first model.** I first computed each vendor's past block rate by leaving out each row's own label
   ("leave-one-out"). That leaks the answer: a blocked row sees a slightly *lower* rate. The model scored **below random
   (AUC 0.445)** while the simple vendor baseline scored 0.619. That mismatch exposed the bug. The fix was out-of-fold encoding,
   where each group of orders gets rates computed from the other groups.
2. **A false alarm in the BPMN checker.** On real diagrams generated by a mining algorithm, rule B09 ("parallel paths joined
   by an XOR gateway") fired wrongly when a loop led back through the parallel split. Fixed, with a test for that exact shape.
3. **No AGPL code.** pm4py, the popular process-mining library, uses the AGPL license, which can force a company to publish
   its own code. So replay, mining and checks are written here in plain Python and pandas.

## Run it

```bash
pip install -r requirements.txt
python -m pytest -q tests                                # 24 tests, no download needed
python -m p2phealth lint models/*.bpmn                   # check BPMN files (works on Signavio exports)
python -m p2phealth rules                                # what each rule checks and why
python -m p2phealth replay models/p2p_3way_invoice_before_gr.bpmn \
  "Create Purchase Order Item" "Vendor creates invoice" "Record Invoice Receipt" "Clear Invoice"
#  -> does NOT fit: problem at step 4 (Clear Invoice)    (paid before goods receipt)

python scripts/download_data.py                          # 560 MB from Zenodo, checksum verified
python scripts/xes_to_parquet.py data/bpic19_3way_ibgr.xes data/
python scripts/run_all.py                                # every number in this README
cd docs && python -m http.server                         # open http://localhost:8000
```

## Limits

- I don't have access to SAP Signavio, so nothing here calls its API. The checker and replay read standard
  BPMN 2.0 XML, which Signavio Process Manager can export and import.
- One company, one year, one purchasing flow. The rule checks follow the BPI Challenge 2019 description of this flow,
  and a real company would tune them to its own policy.
- Users in the log are anonymised, so segregation-of-duties checks compare IDs, not job roles.
- The replay handles exclusive and parallel gateways. Inclusive and event gateways are only approximated.

## Layout

```
p2phealth/   bpmn.py (read + replay), lint.py (9 rules), analyze.py (mining + checks), predict.py, CLI
models/      reference BPMN for the flow + the script that draws it
scripts/     download, convert XES -> Parquet, run everything
results/     analysis.json, prediction.json (all reported numbers)
docs/        dashboard (index.html + data.js), screenshot
tests/       24 tests: one broken diagram per rule, replay cases, compliance rules on a hand-made log
```

## Sources

- B. F. van Dongen (2019). *BPI Challenge 2019*. 4TU.ResearchData, doi:10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1
- A. R. A. Qureshi (2025). *BPIC19 event logs: 3-way matching, invoice before goods receipt*. Zenodo, doi:10.5281/zenodo.17295283 (CC BY 4.0)
- C. Buhrmann (2020). "Bosch: Process Mining—A Corporate Consulting Perspective". In *Process Mining in Action*, Springer, doi:10.1007/978-3-030-40172-6_16
- OMG, *Business Process Model and Notation (BPMN) 2.0*; bpmn-js (bpmn.io) for drawing the diagram
