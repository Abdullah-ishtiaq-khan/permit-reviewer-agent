"""Run from repo root: python smoke_test.py   (proves the data + API load and tools work)"""
import sys; sys.path.insert(0, "data")
from p12_permit_review_api import PermitReviewAPI
api = PermitReviewAPI("practice", data_xlsx="data/P12_Permit_Reviewer_Data.xlsx")
apps = api.call("list_applications")
print("applications:", len(apps), "| first:", apps[0]["app_id"], apps[0]["project_type"])
a = api.call("get_application", {"app_id": "A01"}); print("A01 plot:", a["plot_id"])
docs = api.call("list_documents", {"app_id": "A01"}); print("A01 docs:", [d["document_type"] for d in docs])
d4 = api.call("parse_document", {"doc_id": "A01-D4"}); print("A01-D4 fields:", len(d4["fields"]))
print("zoning:", api.call("lookup_zoning", {"plot_id": a["plot_id"]})["zone"])
print("calc:", api.call("calculate", {"expression": "(446+421.5)/1130.3"}))
print("bad evidence ->", api.call("log_finding", dict(app_id="A01", rule_id="R08", finding="x", action="correct", evidence=[{"doc_id": "A02-D1", "page": 1}])))
print("violations:", len(api.run_summary()["violations"]))
print("ALL OK")
