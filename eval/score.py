
"""Evaluate Building Permit Reviewer predictions.

Usage:
    python -m eval.score
    python -m eval.score --predictions runs/predictions.json
    python -m eval.score --truth path/to/ground_truth.json
"""

import argparse
import json
from pathlib import Path

VALID_DECISIONS = {
    "APPROVE",
    "REQUEST CORRECTIONS",
    "ESCALATE",
}

MISSING_DOC_ID = "documents_list"


def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a JSON list")

    return data


def validate_predictions(predictions):
    errors = []
    seen = set()
    total_findings = 0
    total_evidence = 0

    for index, app in enumerate(predictions):
        if not isinstance(app, dict):
            errors.append(f"Entry {index}: not an object")
            continue

        app_id = app.get("app_id")

        if not isinstance(app_id, str) or not app_id:
            errors.append(f"Entry {index}: missing app_id")
            continue

        if app_id in seen:
            errors.append(f"{app_id}: duplicate application")
        seen.add(app_id)

        if app.get("decision") not in VALID_DECISIONS:
            errors.append(f"{app_id}: invalid decision")

        findings = app.get("findings")

        if not isinstance(findings, list):
            errors.append(f"{app_id}: findings must be a list")
            continue

        if (
            app.get("decision") != "APPROVE"
            and not findings
        ):
            errors.append(
                f"{app_id}: non-APPROVE decision has no findings"
            )

        for finding in findings:
            total_findings += 1

            if not isinstance(finding, dict):
                errors.append(f"{app_id}: invalid finding")
                continue

            rule_id = finding.get("rule_id")

            if not isinstance(rule_id, str) or not rule_id:
                errors.append(f"{app_id}: missing rule_id")

            evidence = finding.get("evidence")

            if not isinstance(evidence, list) or not evidence:
                errors.append(
                    f"{app_id}: missing finding evidence"
                )
                continue

            for ev in evidence:
                total_evidence += 1

                if not isinstance(ev, dict):
                    errors.append(f"{app_id}: invalid evidence")
                    continue

                doc_id = ev.get("doc_id")
                page = ev.get("page")

                if not isinstance(doc_id, str) or not doc_id:
                    errors.append(f"{app_id}: missing doc_id")
                    continue

                if doc_id == MISSING_DOC_ID:
                    if page is not None:
                        errors.append(
                            f"{app_id}: documents_list should not have a page"
                        )
                    continue

                if (
                    not isinstance(page, int)
                    or isinstance(page, bool)
                    or page < 1
                ):
                    errors.append(
                        f"{app_id}: invalid page for {doc_id}"
                    )

    return {
        "applications": len(predictions),
        "findings": total_findings,
        "evidence_references": total_evidence,
        "errors": errors,
    }


def evaluate_accuracy(predictions, truth):
    truth_map = {
        app["app_id"]: app["decision"]
        for app in truth
        if isinstance(app, dict)
        and "app_id" in app
        and "decision" in app
    }

    matched = 0
    correct = 0
    missing = []

    for app in predictions:
        if not isinstance(app, dict):
            continue

        app_id = app.get("app_id")

        if app_id not in truth_map:
            missing.append(app_id)
            continue

        matched += 1

        if app.get("decision") == truth_map[app_id]:
            correct += 1

    accuracy = correct / matched if matched else None

    return {
        "matched": matched,
        "correct": correct,
        "accuracy": accuracy,
        "missing_ground_truth": missing,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Validate and score permit reviewer predictions"
    )

    parser.add_argument(
        "--predictions",
        default="runs/predictions.json",
        help="Path to predictions JSON",
    )

    parser.add_argument(
        "--truth",
        default=None,
        help="Optional ground-truth JSON file",
    )

    args = parser.parse_args()

    predictions_path = Path(args.predictions)

    if not predictions_path.is_file():
        parser.error(
            f"Predictions file not found: {predictions_path}"
        )

    try:
        predictions = load_json(predictions_path)
        report = validate_predictions(predictions)

        print("=== Building Permit Reviewer Evaluation ===")
        print("Applications:", report["applications"])
        print("Findings:", report["findings"])
        print(
            "Evidence references:",
            report["evidence_references"],
        )
        print("Validation errors:", len(report["errors"]))

        for error in report["errors"]:
            print("ERROR:", error)

        if args.truth:
            truth = load_json(Path(args.truth))
            scores = evaluate_accuracy(predictions, truth)

            print("\n=== Decision Accuracy ===")
            print("Matched applications:", scores["matched"])
            print("Correct decisions:", scores["correct"])

            if scores["accuracy"] is None:
                print("Accuracy: N/A")
            else:
                print(
                    f"Accuracy: {scores['accuracy']:.2%}"
                )

            print(
                "Missing ground truth:",
                len(scores["missing_ground_truth"]),
            )
        else:
            print(
                "\nAccuracy: Not calculated "
                "(no ground-truth file supplied)"
            )

        if report["errors"]:
            print("\nVALIDATION FAILED")
            return 1

        print("\nVALIDATION PASSED")
        return 0

    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Evaluation error: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
