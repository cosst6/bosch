window.P2P = {
 "tasks": {
  "t_ci": {
   "events": 179458,
   "cases": 172812,
   "median_wait_days": 35.0,
   "name": "Clear Invoice"
  },
  "t_po": {
   "events": 217406,
   "cases": 217406,
   "median_wait_days": null,
   "name": "Create Purchase Order Item"
  },
  "t_pr": {
   "events": 41918,
   "cases": 41918,
   "median_wait_days": null,
   "name": "Create Purchase Requisition Item"
  },
  "t_del": {
   "events": 7722,
   "cases": 7691,
   "median_wait_days": 2.0,
   "name": "Delete Purchase Order Item"
  },
  "t_oc": {
   "events": 31015,
   "cases": 31011,
   "median_wait_days": 0.1,
   "name": "Receive Order Confirmation"
  },
  "t_gr": {
   "events": 220629,
   "cases": 205263,
   "median_wait_days": 2.6,
   "name": "Record Goods Receipt"
  },
  "t_ir": {
   "events": 208018,
   "cases": 198510,
   "median_wait_days": 7.0,
   "name": "Record Invoice Receipt"
  },
  "t_rpb": {
   "events": 54458,
   "cases": 53429,
   "median_wait_days": 4.2,
   "name": "Remove Payment Block"
  },
  "t_vi": {
   "events": 202293,
   "cases": 197502,
   "median_wait_days": 3.4,
   "name": "Vendor creates invoice"
  }
 },
 "overview": {
  "cases": 217406,
  "events": 1214244,
  "activities": 28,
  "purchase_orders": 61246,
  "vendors": 1310,
  "variants": 7388,
  "top_variants": [
   {
    "path": "Create Purchase Order Item > Vendor creates invoice > Record Goods Receipt > Record Invoice Receipt > Clear Invoice",
    "cases": 47959,
    "share": 0.2206
   },
   {
    "path": "Create Purchase Order Item > Record Goods Receipt > Vendor creates invoice > Record Invoice Receipt > Clear Invoice",
    "cases": 29410,
    "share": 0.1353
   },
   {
    "path": "Create Purchase Order Item > Vendor creates invoice > Record Goods Receipt > Record Invoice Receipt > Remove Payment Block > Clear Invoice",
    "cases": 10854,
    "share": 0.0499
   },
   {
    "path": "Create Purchase Order Item > Receive Order Confirmation > Record Goods Receipt > Vendor creates invoice > Record Invoice Receipt > Clear Invoice",
    "cases": 9694,
    "share": 0.0446
   },
   {
    "path": "Create Purchase Order Item > Vendor creates invoice > Record Invoice Receipt > Record Goods Receipt > Remove Payment Block > Clear Invoice",
    "cases": 8835,
    "share": 0.0406
   },
   {
    "path": "Create Purchase Requisition Item > Create Purchase Order Item > Vendor creates invoice > Record Goods Receipt > Record Invoice Receipt > Clear Invoice",
    "cases": 8673,
    "share": 0.0399
   },
   {
    "path": "Create Purchase Order Item > Record Goods Receipt > Vendor creates invoice > Record Invoice Receipt > Remove Payment Block > Clear Invoice",
    "cases": 7694,
    "share": 0.0354
   },
   {
    "path": "Create Purchase Order Item > Delete Purchase Order Item",
    "cases": 4807,
    "share": 0.0221
   },
   {
    "path": "Create Purchase Order Item > Receive Order Confirmation > Vendor creates invoice > Record Goods Receipt > Record Invoice Receipt > Clear Invoice",
    "cases": 4222,
    "share": 0.0194
   },
   {
    "path": "Create Purchase Requisition Item > Create Purchase Order Item > Vendor creates invoice > Record Goods Receipt > Record Invoice Receipt",
    "cases": 4155,
    "share": 0.0191
   }
  ],
  "top10_variant_share": 0.627,
  "paid_cases": 172812,
  "days_create_to_paid": {
   "median": 77.0,
   "p25": 55.2,
   "p75": 105.2,
   "p90": 126.9
  },
  "log_period": [
   "1948-01-26 22:59:00+00:00",
   "2019-01-18 13:34:00+00:00"
  ]
 },
 "compliance": {
  "C1": {
   "title": "Paid before the goods arrived",
   "why": "3-way match: an invoice may be recorded early but must stay blocked until goods are received.",
   "cases": 652,
   "share": 0.003,
   "examples": [
    "4507001238_00140",
    "4507001697_00010",
    "4507002186_00010"
   ]
  },
  "C2": {
   "title": "Paid without a recorded invoice",
   "why": "Clearing needs an invoice receipt to match against.",
   "cases": 399,
   "share": 0.0018,
   "examples": [
    "4507000703_00010",
    "4507001456_00040",
    "4507002186_00010"
   ]
  },
  "C3": {
   "title": "Invoice dated before the order existed ('after-the-fact' order)",
   "why": "Ordering after the vendor already invoiced skips approval: classic maverick buying.",
   "cases": 2689,
   "share": 0.0124,
   "examples": [
    "4507000373_00030",
    "4507000540_00010",
    "4507000844_00010"
   ]
  },
  "C4": {
   "title": "Price changed after the invoice was recorded",
   "why": "Changing the order to fit the invoice defeats the price check.",
   "cases": 2077,
   "share": 0.0096,
   "examples": [
    "4507000229_00010",
    "4507000229_00020",
    "4507000236_00010"
   ]
  },
  "C5": {
   "title": "Same person ordered and confirmed the goods arrived",
   "why": "Segregation of duties: the buyer should not also confirm receipt.",
   "cases": 1943,
   "share": 0.0089,
   "examples": [
    "4507000588_00010",
    "4507000588_00020",
    "4507000594_00020"
   ]
  },
  "C6": {
   "title": "Same person recorded the invoice and released its payment block",
   "why": "Segregation of duties: whoever enters an invoice should not approve paying it.",
   "cases": 1327,
   "share": 0.0061,
   "examples": [
    "4507000238_00100",
    "4507000238_00350",
    "4507000325_00020"
   ]
  },
  "C7": {
   "title": "Date outside the log period (data quality)",
   "why": "Events before 2018 in a 2018 purchasing log point to bad system dates.",
   "cases": 62,
   "share": 0.0003,
   "examples": [
    "4507004931_00010",
    "4507004931_00020",
    "4507004931_00030"
   ]
  },
  "any_compliance_issue": {
   "cases": 8464,
   "share": 0.0389
  }
 },
 "conformance": {
  "finished_cases": 180233,
  "open_cases": 37173,
  "fit_cases": 144526,
  "fitness_share": 0.8019,
  "variants_replayed": 6351,
  "top_first_deviation": {
   "Change Quantity": 10285,
   "Change Price": 6739,
   "Vendor creates invoice": 4458,
   "Vendor creates debit memo": 3245,
   "Record Goods Receipt": 3112,
   "Record Invoice Receipt": 2245,
   "Change Approval for Purchase Order": 1502,
   "Delete Purchase Order Item": 1132
  },
  "activities_not_in_model": [
   "Block Purchase Order Item",
   "Cancel Goods Receipt",
   "Cancel Invoice Receipt",
   "Cancel Subsequent Invoice",
   "Change Approval for Purchase Order",
   "Change Currency",
   "Change Delivery Indicator",
   "Change Final Invoice Indicator",
   "Change Price",
   "Change Quantity",
   "Change Storage Location",
   "Change payment term",
   "Reactivate Purchase Order Item",
   "Record Subsequent Invoice",
   "Release Purchase Order",
   "Release Purchase Requisition",
   "Set Payment Block",
   "Update Order Confirmation",
   "Vendor creates debit memo"
  ]
 },
 "bottlenecks": [
  {
   "from": "Clear Invoice",
   "to": "Cancel Invoice Receipt",
   "cases": 1755,
   "median_wait_days": 91.9
  },
  {
   "from": "Vendor creates invoice",
   "to": "Clear Invoice",
   "cases": 706,
   "median_wait_days": 58.4
  },
  {
   "from": "Record Invoice Receipt",
   "to": "Clear Invoice",
   "cases": 124531,
   "median_wait_days": 37.3
  },
  {
   "from": "Remove Payment Block",
   "to": "Clear Invoice",
   "cases": 47291,
   "median_wait_days": 27.7
  },
  {
   "from": "Change Approval for Purchase Order",
   "to": "Vendor creates invoice",
   "cases": 649,
   "median_wait_days": 25.5
  },
  {
   "from": "Change Price",
   "to": "Record Invoice Receipt",
   "cases": 828,
   "median_wait_days": 21.2
  }
 ],
 "prediction": {
  "at_order_creation": {
   "same_guess_for_all": {
    "auc": 0.5,
    "precision_top10pct": 0.254
   },
   "vendor_history_only": {
    "auc": 0.619,
    "precision_top10pct": 0.449
   },
   "gradient_boosting": {
    "auc": 0.655,
    "precision_top10pct": 0.446
   },
   "base_rate": 0.2589
  },
  "at_invoice_receipt": {
   "rule_goods_not_yet_received": {
    "auc": 0.685,
    "precision_top10pct": 0.716
   },
   "vendor_history_only": {
    "auc": 0.628,
    "precision_top10pct": 0.506
   },
   "gradient_boosting": {
    "auc": 0.756,
    "precision_top10pct": 0.776
   },
   "base_rate": 0.2769
  }
 }
};
