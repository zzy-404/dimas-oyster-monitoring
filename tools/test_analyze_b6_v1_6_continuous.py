from __future__ import annotations

from analyze_b6_v1_6_continuous import validation_issues_and_catches


def _validation(*, issue_count: int = 0, parse_ok: bool = True) -> dict[str, object]:
    return {
        "parse_ok": parse_ok,
        "issue_count": issue_count,
        "unsupported_claims_count": 0,
        "domain_violations_count": 0,
    }


def test_initial_validation_catch_can_be_resolved_by_clean_second_pass() -> None:
    domains = {
        "validation": {"physiological": _validation(issue_count=1)},
        "review_validation": {
            "water": _validation(),
            "physiological": _validation(),
        },
        "review_normalization": {"issue_count": 0},
    }
    result = {
        "analysis_route": "SECOND_PASS_FINAL",
        "status": "watch",
        "risk_type": "physiological_deviation",
        "needs_human_review": False,
    }

    issues, catches = validation_issues_and_catches(domains, result)

    assert issues == []
    assert len(catches) == 1
    assert catches[0].startswith("initial.physiological:")


def test_initial_validation_catch_cannot_be_ignored_by_first_pass() -> None:
    domains = {"validation": {"physiological": _validation(parse_ok=False)}}
    result = {
        "analysis_route": "FIRST_PASS_FINAL",
        "status": "watch",
        "risk_type": "physiological_deviation",
        "needs_human_review": False,
    }

    issues, _ = validation_issues_and_catches(domains, result)

    assert issues == ["初审结构化校验发现问题后，既未进入二审，也未降级为uncertain并转人工复核"]


def test_unresolved_second_pass_requires_safe_downgrade() -> None:
    domains = {
        "validation": {"water": _validation(issue_count=1)},
        "review_validation": {"water": _validation(issue_count=1)},
        "review_normalization": {"issue_count": 0},
    }
    unsafe_result = {
        "analysis_route": "SECOND_PASS_FINAL",
        "status": "warning",
        "risk_type": "water_quality_anomaly",
        "needs_human_review": False,
    }

    issues, _ = validation_issues_and_catches(domains, unsafe_result)

    assert issues == ["二审结构化校验仍有未解决问题，最终结果未降级为uncertain并转人工复核"]


def test_unresolved_second_pass_accepts_safe_downgrade() -> None:
    domains = {
        "validation": {"water": _validation(issue_count=1)},
        "review_validation": {"water": _validation(issue_count=1)},
        "review_normalization": {"issue_count": 1},
    }
    safe_result = {
        "analysis_route": "SECOND_PASS_FINAL",
        "status": "uncertain",
        "risk_type": "insufficient_evidence",
        "needs_human_review": True,
    }

    issues, catches = validation_issues_and_catches(domains, safe_result)

    assert issues == []
    assert len(catches) == 3
