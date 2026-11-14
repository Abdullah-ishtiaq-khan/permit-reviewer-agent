"""Optional demo UI. It only RUNS run.py and READS runs/*.json(l). It never changes the agent.

Run from the repo root:   pip install streamlit   then   streamlit run demo/app.py
"""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
PRED = ROOT / "runs" / "predictions.json"
AUDIT = ROOT / "runs" / "audit.jsonl"

st.set_page_config(page_title="Building Permit Reviewer", layout="wide")
st.title("Building Permit Reviewer Agent")
st.caption("AgentX@CCI 2026 - Problem 12. The agent only recommends; a human officer signs every approval.")


def load_predictions():
    if not PRED.exists():
        return []
    return json.loads(PRED.read_text())


def load_audit():
    if not AUDIT.exists():
        return []
    rows = []
    for line in AUDIT.read_text().splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            pass
    return rows


# ---- sidebar: run the agent ----
with st.sidebar:
    st.header("Run the agent")
    mode = st.radio("Which applications?", ["First 5", "All 40", "Pick one"])
    app_pick = st.text_input("Application ID", "A01") if mode == "Pick one" else ""
    if st.button("Run review", type="primary"):
        cmd = [sys.executable, "run.py"]
        if mode == "First 5":
            cmd += ["--limit", "5"]
        elif mode == "Pick one":
            cmd += ["--app", app_pick.strip()]
        with st.spinner("Reviewing..."):
            res = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if res.returncode != 0:
            st.error("Run failed")
            st.code(res.stderr[-1500:] or res.stdout[-1500:])
        else:
            st.success("Done")
            st.code(res.stdout[-1200:])
    st.caption("Uses the local LLM only if it is set in .env. Works without it.")

preds = load_predictions()
audit = load_audit()

if not preds:
    st.info("No results yet. Click **Run review** in the sidebar.")
    st.stop()

# ---- summary ----
counts = pd.Series([p["decision"] for p in preds]).value_counts()
c1, c2, c3, c4 = st.columns(4)
c1.metric("Reviewed", len(preds))
c2.metric("Approve (recommend)", int(counts.get("APPROVE", 0)))
c3.metric("Request corrections", int(counts.get("REQUEST CORRECTIONS", 0)))
c4.metric("Escalate", int(counts.get("ESCALATE", 0)))

table = pd.DataFrame(
    [{"Application": p["app_id"], "Decision": p["decision"], "Findings": len(p["findings"])} for p in preds]
)
st.dataframe(table, hide_index=True)

# ---- one application ----
st.divider()
app_id = st.selectbox("Open an application", [p["app_id"] for p in preds])
p = next(x for x in preds if x["app_id"] == app_id)
left, right = st.columns(2)

with left:
    st.subheader(f"{app_id}: {p['decision']}")
    if not p["findings"]:
        st.write("No findings.")
    for f in p["findings"]:
        ev = ", ".join(
            e["doc_id"] if e["doc_id"] == "documents_list" else f"{e['doc_id']} p.{e.get('page')}"
            for e in f.get("evidence", [])
        )
        st.markdown(f"- **{f['rule_id']}** - evidence: {ev or 'none'}")

with right:
    st.subheader("Audit trail")
    rows = [a for a in audit if a.get("app_id") == app_id]
    st.caption(f"{len(rows)} logged steps (plan, tool calls, guardrails, hand-offs)")
    for a in rows:
        label = f"{a.get('kind')} | {a.get('agent')} | {a.get('action')}"
        with st.expander(label):
            st.json({k: a.get(k) for k in ("inputs", "outputs", "reason")})
