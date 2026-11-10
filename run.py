"""Run the agent:  python run.py --app A01 A02   |   python run.py --limit 10   |   python run.py"""
import argparse, json, sys
sys.path.insert(0, "src"); sys.path.insert(0, "data")
from p12_permit_review_api import PermitReviewAPI
from permit_reviewer.tools import Toolbox
from permit_reviewer.audit import AuditLog
from permit_reviewer.orchestrator import run_queue

ap = argparse.ArgumentParser()
ap.add_argument("--app", nargs="*"); ap.add_argument("--limit", type=int)
a = ap.parse_args()
api = PermitReviewAPI("practice", data_xlsx="data/P12_Permit_Reviewer_Data.xlsx")
audit = AuditLog("runs/audit.jsonl")
open("runs/audit.jsonl", "w").close()
out = run_queue(Toolbox(api, audit), audit, only=a.app, limit=a.limit)
for r in out: print(r)
s = api.run_summary()
print("violations:", s["violations"], "| reviewed:", s["reviewed"], "/", s["total"])
