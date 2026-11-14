"""Optional: build a single-file HTML report from the last run (no server needed).

Run from the repo root after `python run.py`:
    python demo/make_report.py          ->  writes demo/report.html (open it in any browser)
Reads runs/predictions.json and runs/audit.jsonl only. Never changes the agent.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PRED = ROOT / "runs" / "predictions.json"
AUDIT = ROOT / "runs" / "audit.jsonl"
OUT = Path(__file__).resolve().parent / "report.html"

TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Building Permit Reviewer - Report</title>
<style>
:root{--bg:#f6f7f9;--card:#fff;--ink:#1c2430;--mute:#5d6a7a;--line:#dfe3e8;--ok:#1f7a4d;--fix:#b26a00;--esc:#b3261e}
@media (prefers-color-scheme:dark){:root{--bg:#12161c;--card:#1b212a;--ink:#e8ecf1;--mute:#9aa6b5;--line:#2c3541;--ok:#4cc38a;--fix:#e5a23a;--esc:#ff7b72}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,sans-serif}
main{max-width:1100px;margin:0 auto;padding:20px 16px 48px}
h1{font-size:22px;margin:0}.sub{color:var(--mute);margin:4px 0 18px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin-bottom:18px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px;cursor:pointer}
.stat b{display:block;font-size:26px}.stat span{color:var(--mute);font-size:13px}
.stat.on{outline:2px solid var(--ink)}
.grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:16px}
@media(max-width:800px){.grid{grid-template-columns:1fr}}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line)}
th{color:var(--mute);font-weight:600;font-size:13px}tr.row{cursor:pointer}tr.row:hover,tr.sel{background:var(--bg)}
.tag{font-weight:600;font-size:13px}.APPROVE{color:var(--ok)}.REQUEST{color:var(--fix)}.ESCALATE{color:var(--esc)}
ul{margin:6px 0;padding-left:18px}code{background:var(--bg);padding:1px 5px;border-radius:4px}
details{border-top:1px solid var(--line);padding:5px 0}summary{cursor:pointer;font-size:13px}
pre{white-space:pre-wrap;word-break:break-word;font-size:12px;background:var(--bg);padding:8px;border-radius:6px;margin:6px 0}
.note{color:var(--mute);font-size:13px;margin-top:14px}
</style></head><body><main>
<h1>Building Permit Reviewer Agent</h1>
<p class="sub">AgentX@CCI 2026 - Problem 12. The agent only recommends; a human officer signs every approval.</p>
<div class="stats" id="stats"></div>
<div class="grid">
  <div class="card"><table><thead><tr><th>App</th><th>Decision</th><th>Findings</th></tr></thead><tbody id="rows"></tbody></table></div>
  <div class="card" id="detail"><p class="note">Click an application to see its findings and audit trail.</p></div>
</div>
<p class="note">Generated from runs/predictions.json and runs/audit.jsonl. Click a box above to filter.</p>
</main>
<script>
const PRED=__PRED__, AUDIT=__AUDIT__;
const LABEL={"APPROVE":"Approve (recommend)","REQUEST CORRECTIONS":"Request corrections","ESCALATE":"Escalate"};
const cls=d=>d.split(" ")[0];
let filter=null, selected=null;
const esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function stats(){
  const n=d=>PRED.filter(p=>p.decision===d).length;
  const boxes=[[null,"Reviewed",PRED.length],...Object.keys(LABEL).map(d=>[d,LABEL[d],n(d)])];
  document.getElementById("stats").innerHTML=boxes.map(([d,l,v])=>
    `<div class="stat ${filter===d?"on":""}" onclick="setFilter(${d?`'${d}'`:"null"})"><b>${v}</b><span>${l}</span></div>`).join("");
}
function setFilter(d){filter=filter===d?null:d;stats();rows();}
function rows(){
  document.getElementById("rows").innerHTML=PRED.filter(p=>!filter||p.decision===filter).map(p=>
    `<tr class="row ${selected===p.app_id?"sel":""}" onclick="show('${p.app_id}')"><td>${esc(p.app_id)}</td>
     <td><span class="tag ${cls(p.decision)}">${esc(p.decision)}</span></td><td>${p.findings.length}</td></tr>`).join("");
}
function ev(e){return e.doc_id==="documents_list"?"documents list":`${esc(e.doc_id)} p.${e.page}`}
function show(id){
  selected=id;rows();
  const p=PRED.find(x=>x.app_id===id), log=AUDIT.filter(a=>a.app_id===id);
  const f=p.findings.length?"<ul>"+p.findings.map(x=>`<li><b>${esc(x.rule_id)}</b> - evidence: ${(x.evidence||[]).map(ev).join(", ")||"none"}</li>`).join("")+"</ul>":"<p>No findings.</p>";
  const trail=log.map(a=>`<details><summary>${esc(a.kind)} | ${esc(a.agent)} | ${esc(a.action)}</summary>
    <pre>${esc(JSON.stringify({inputs:a.inputs,outputs:a.outputs,reason:a.reason},null,1))}</pre></details>`).join("");
  document.getElementById("detail").innerHTML=
    `<h2 style="margin:0 0 6px;font-size:18px">${esc(id)}: <span class="tag ${cls(p.decision)}">${esc(p.decision)}</span></h2>
     <h3 style="font-size:14px;margin:10px 0 0">Findings</h3>${f}
     <h3 style="font-size:14px;margin:10px 0 0">Audit trail (${log.length} steps)</h3>${trail}`;
}
stats();rows();if(PRED.length)show(PRED[0].app_id);
</script></body></html>"""


def main():
    if not PRED.exists():
        raise SystemExit("No runs/predictions.json yet. Run `python run.py` first.")
    preds = json.loads(PRED.read_text())
    audit = []
    if AUDIT.exists():
        for line in AUDIT.read_text().splitlines():
            try:
                audit.append(json.loads(line))
            except ValueError:
                pass

    def dump(o):  # safe to embed inside <script>
        return json.dumps(o).replace("</", "<\\/")

    OUT.write_text(TEMPLATE.replace("__PRED__", dump(preds)).replace("__AUDIT__", dump(audit)), encoding="utf-8")
    print(f"wrote {OUT} ({len(preds)} applications)")


if __name__ == "__main__":
    main()
