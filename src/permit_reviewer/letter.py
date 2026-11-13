"""Owner: B. Applicant notification. Only THIS application's findings. Call only after submit_recommendation."""
from .schemas import Decision, Recommendation

def draft_letter(rec: Recommendation) -> str:
    own = [f for f in rec.findings if f.app_id == rec.app_id]
    lines = [f"Subject: Building Permit Review Notification — Application {rec.app_id}", "", "Dear Applicant,", "",
             f"Application {rec.app_id} review complete. Recommended Decision: {rec.decision.value}", ""]
    if rec.decision == Decision.APPROVE:
        lines.append("All checked requirements passed. Forwarded to a municipal officer for final sign-off.")
    else:
        lines.append("Items requiring attention:")
        for f in own:
            cites = ", ".join(f"{e.doc_id}" + (f" p.{e.page}" if e.page else "") for e in f.evidence)
            lines.append(f"- [{f.rule_id}] {f.finding} (Evidence: {cites})")
    lines.extend(["", "Sincerely,", "Municipal Building Control Review System"])
    return "\n".join(lines)
