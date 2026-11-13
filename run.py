"""Run the agent:  python run.py --app A01 A02   |   python run.py --limit 10   |   python run.py"""
import argparse, json, sys
sys.path.insert(0, "src"); sys.path.insert(0, "data")
from p12_permit_review_api import PermitReviewAPI
from permit_reviewer.tools import Toolbox
from permit_reviewer.audit import AuditLog
from permit_reviewer.llm import get_llm
from permit_reviewer.orchestrator import run_queue
import os

ap = argparse.ArgumentParser()
ap.add_argument("--app", nargs="*"); ap.add_argument("--limit", type=int)
ap.add_argument("--scenario", default="practice", choices=["practice", "hidden"])
ap.add_argument("--key", help="organizer answer-key workbook (hidden scenarios only)")
a = ap.parse_args()
os.makedirs("runs", exist_ok=True); open("runs/audit.jsonl", "w").close()
api = PermitReviewAPI(a.scenario, data_xlsx="data/P12_Permit_Reviewer_Data.xlsx", key_xlsx=a.key)
llm = get_llm()
print("LLM:", f"{llm.provider}/{llm.model}" if llm else "none (offline deterministic mode)")
types = {x["app_id"]: x["project_type"] for x in api.call("list_applications")}
out = run_queue(Toolbox(api, AuditLog("runs/audit.jsonl")), AuditLog("runs/audit.jsonl"), only=a.app, limit=a.limit, llm=llm)
print(f"\n{'app':<5}{'type':<22}{'decision':<22}{'conf':<6}findings")
for r in out:
    print(f"{r['app_id']:<5}{types[r['app_id']]:<22}{r['decision']:<22}{r.get('confidence', 0):<6.2f}{r.get('findings', 0)}")
s = api.run_summary()
print(f"\nreviewed {s['reviewed']}/{s['total']} | violations: {len(s['violations'])}" + (f" {s['violations']}" if s["violations"] else ""))
if llm: print("LLM calls:", llm.calls)

# predictions for eval/score.py:  python eval/score.py --predictions runs/predictions.json --answers <answer key json>
pred = {}
for r in s["recommendations"]:
    pred[r["app_id"]] = {"app_id": r["app_id"], "decision": r["decision"], "findings": []}
for f in s["findings"]:
    if f["app_id"] in pred:
        pred[f["app_id"]]["findings"].append({"rule_id": f["rule_id"], "evidence": f["evidence"]})
json.dump(list(pred.values()), open("runs/predictions.json", "w"), indent=1)
print("wrote runs/predictions.json")
