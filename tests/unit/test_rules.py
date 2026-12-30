import pytest

from clauseconflict.contracts import Applicability, ConflictPair, EvidenceSpan, PairIdentity
from clauseconflict.rules import classify


def pair(draft: str, source: str, applicable: bool = True) -> ConflictPair:
    return ConflictPair(
        identity=PairIdentity(
            draft_sha256="a" * 64,
            snapshot_sha256="b" * 64,
            draft_clause_id="draft:1",
            provision_version_id="pv:1",
            source_artifact_id="a",
        ),
        draft_text=draft,
        provision_quote=EvidenceSpan(
            origin="provision", start_offset=10, end_offset=10 + len(source), text=source
        ),
        applicability=Applicability.APPLICABLE if applicable else Applicability.UNKNOWN,
        applicability_reasons=("synthetic dated interval" if applicable else "unknown date",),
    )


@pytest.mark.parametrize(
    "draft,source,label",
    [
        ("tenant must file notice", "tenant must not file notice", "potential_conflict"),
        ("tenant must file notice", "tenant must file notice", "compatible"),
        ("owner must file notice", "tenant must file notice", "unrelated"),
        (
            "tenant must file notice unless exempt",
            "tenant must file notice",
            "insufficient_information",
        ),
        (
            "tenant must pay fee at least 20 VND",
            "tenant must pay fee at most 10 VND",
            "potential_conflict",
        ),
        ("tenant must pay fee at least 10 VND", "tenant must pay fee at most 20 VND", "compatible"),
        (
            "tenant must pay fee at least 10 days",
            "tenant must pay fee at most 20 VND",
            "insufficient_information",
        ),
        (
            "tenant must file notice when lease active",
            "tenant must not file notice",
            "insufficient_information",
        ),
    ],
)
def test_controlled_rules(draft: str, source: str, label: str) -> None:
    value = pair(draft, source)
    finding = classify(value)
    assert finding.label.value == label
    finding.validate_against(value)
    assert finding.evidence[1].text == source
    assert finding.rule_version == "controlled-rules/1.0.0"


def test_unknown_applicability_abstains_even_on_opposite_modalities() -> None:
    finding = classify(pair("tenant must file notice", "tenant must not file notice", False))
    assert finding.label.value == "insufficient_information"
    assert "applicability" in finding.uncertainty_reason
