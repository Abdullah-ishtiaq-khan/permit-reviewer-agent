"""Timing: python time_run.py            (offline, all 40)
          python time_run.py --llm --limit 5   (with your LLM from .env, first 5 apps)"""
import argparse, os, sys, time, tempfile
sys.path[:0] = ["src", "data"]
from p12_permit_review_api import PermitReviewAPI
from permit_reviewer.tools import Toolbox
from permit_reviewer.audit import AuditLog
from permit_reviewer.llm import get_llm
from permit_reviewer.orchestrator import run_queue

ap = argparse.ArgumentParser()
ap.add_argument("--llm", action="store_true"); ap.add_argument("--limit", type=int)
a = ap.parse_args()
llm = get_llm() if a.llm else None
if a.llm and llm is None:
    sys.exit("No LLM configured: check LLM_PROVIDER / MODEL_NAME / LLM_BASE_URL in .env")
d = tempfile.mkdtemp()
api = PermitReviewAPI("practice", data_xlsx="data/P12_Permit_Reviewer_Data.xlsx", log_path=os.path.join(d, "a.jsonl"))
audit = AuditLog(os.path.join(d, "audit.jsonl"))
t = time.perf_counter()
out = run_queue(Toolbox(api, audit), audit, limit=a.limit, llm=llm)
sec = time.perf_counter() - t
n = len(out)
print(f"mode: {'LLM ' + llm.provider + '/' + llm.model if llm else 'offline (no LLM)'}")
print(f"applications: {n} | total: {sec:.1f} s | per application: {sec / n:.2f} s")
if llm:
    print(f"LLM calls: {llm.calls} | about {sec / max(llm.calls, 1):.1f} s per call")
    print(f"estimate for all 40 apps: {sec / n * 40 / 60:.1f} min")
print("violations:", len(api.run_summary()["violations"]))
