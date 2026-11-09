"""Owner: B. Applicant notification. Only THIS application's findings. Call only after submit_recommendation."""
from .schemas import Recommendation


def draft_letter(rec: Recommendation) -> str:
    raise NotImplementedError
