"""Owner: A. Per application: list_applications -> load_package -> plan -> run checks -> log_finding for each
non-pass -> decide (guardrails) -> submit_recommendation -> draft_notification (AFTER the recommendation)
-> escalate_to_officer if ESCALATE. Retries on {"error"}; every step goes to the audit log."""
def review_application(tb, app_id: str): raise NotImplementedError
def run_queue(tb): raise NotImplementedError
