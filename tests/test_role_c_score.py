
from eval.score import validate_predictions, evaluate_accuracy


def make_prediction(
    app_id="A01",
    decision="REQUEST CORRECTIONS",
    rule_id="R08",
    doc_id="A01-D4",
    page=5,
):
    return {
        "app_id": app_id,
        "decision": decision,
        "findings": [
            {
                "rule_id": rule_id,
                "evidence": [
                    {"doc_id": doc_id, "page": page}
                ],
            }
        ],
    }


def test_valid_prediction():
    report = validate_predictions([make_prediction()])
    assert report["errors"] == []


def test_missing_rule_id():
    prediction = make_prediction(rule_id="")
    report = validate_predictions([prediction])
    assert report["errors"]


def test_missing_document_id():
    prediction = make_prediction(doc_id="")
    report = validate_predictions([prediction])
    assert report["errors"]


def test_missing_page():
    prediction = make_prediction(page=None)
    report = validate_predictions([prediction])
    assert report["errors"]


def test_duplicate_application():
    predictions = [
        make_prediction(),
        make_prediction(),
    ]
    report = validate_predictions(predictions)
    assert any(
        "duplicate" in error
        for error in report["errors"]
    )


def test_invalid_decision():
    prediction = make_prediction(decision="FINAL APPROVAL")
    report = validate_predictions([prediction])
    assert report["errors"]


def test_missing_document_exception():
    prediction = make_prediction(
        rule_id="R01",
        doc_id="documents_list",
        page=None,
    )
    report = validate_predictions([prediction])
    assert report["errors"] == []


def test_non_approve_requires_findings():
    prediction = {
        "app_id": "A01",
        "decision": "ESCALATE",
        "findings": [],
    }
    report = validate_predictions([prediction])
    assert report["errors"]


def test_accuracy_perfect():
    predictions = [
        make_prediction("A01", "ESCALATE"),
        make_prediction("A02", "REQUEST CORRECTIONS"),
    ]
    truth = [
        {"app_id": "A01", "decision": "ESCALATE"},
        {"app_id": "A02", "decision": "REQUEST CORRECTIONS"},
    ]

    result = evaluate_accuracy(predictions, truth)

    assert result["matched"] == 2
    assert result["correct"] == 2
    assert result["accuracy"] == 1.0


def test_accuracy_partial():
    predictions = [
        make_prediction("A01", "ESCALATE"),
        make_prediction("A02", "APPROVE"),
    ]
    truth = [
        {"app_id": "A01", "decision": "ESCALATE"},
        {"app_id": "A02", "decision": "REQUEST CORRECTIONS"},
    ]

    result = evaluate_accuracy(predictions, truth)

    assert result["matched"] == 2
    assert result["correct"] == 1
    assert result["accuracy"] == 0.5


def test_accuracy_without_ground_truth():
    predictions = [make_prediction("A01")]
    result = evaluate_accuracy(predictions, [])

    assert result["matched"] == 0
    assert result["accuracy"] is None
    assert result["missing_ground_truth"] == ["A01"]
