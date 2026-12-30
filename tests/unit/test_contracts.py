from __future__ import annotations

import pytest
from pydantic import ValidationError

from clauseconflict.contracts import (
    Applicability,
    ConflictFinding,
    ConflictPair,
    EvidenceSpan,
    FindingLabel,
    PairIdentity,
)


def test_conflict_contract_rejects_mismatched_references_and_quotes() -> None:
    identity = PairIdentity(
        draft_sha256="a" * 64,
        draft_clause_id="draft:1",
        snapshot_sha256="b" * 64,
        provision_version_id="version:1",
        source_artifact_id="artifact:1",
    )
    draft = EvidenceSpan(origin="draft", start_offset=0, end_offset=3, text="abc")
    provision = EvidenceSpan(origin="provision", start_offset=42, end_offset=45, text="xyz")
    pair = ConflictPair(
        identity=identity,
        draft_text=draft.text,
        provision_quote=provision,
        applicability=Applicability.APPLICABLE,
        applicability_reasons=("synthetic test",),
    )
    finding = ConflictFinding(
        identity=identity,
        label=FindingLabel.POTENTIAL_CONFLICT,
        applicability=pair.applicability,
        applicability_reasons=pair.applicability_reasons,
        evidence=(draft, provision),
        category="opposite_modality",
        explanation="Synthetic example.",
        rule_version="test/1",
    )
    restored = ConflictFinding.model_validate_json(finding.model_dump_json())
    restored.validate_against(pair)
    forged_pair = pair.model_copy(
        update={"identity": identity.model_copy(update={"snapshot_sha256": "c" * 64})}
    )
    with pytest.raises(ValueError, match="identity"):
        restored.validate_against(forged_pair)
    with pytest.raises(ValueError, match="evidence"):
        restored.validate_against(pair.model_copy(update={"draft_text": "xyz"}))
    raw = finding.model_dump(mode="json")
    with pytest.raises(ValidationError, match="schema_version"):
        ConflictFinding.model_validate({**raw, "schema_version": "2.0.0"})
    with pytest.raises(ValidationError, match="established applicability"):
        ConflictFinding.model_validate({**raw, "applicability": "unknown"})


def test_citation_resolution_requires_exact_registry_entry() -> None:
    from clauseconflict.contracts import CitationReference

    citation = CitationReference(
        source_artifact_id="a",
        start_offset=3,
        end_offset=6,
        text="xyz",
        document_id="d",
        document_version_id="dv",
        provision_id="p",
        provision_version_id="pv",
        canonical_path=("1",),
    )
    pair = ConflictPair(
        identity=PairIdentity(
            draft_sha256="a" * 64,
            draft_clause_id="draft:1",
            snapshot_sha256="b" * 64,
            provision_version_id="pv",
            source_artifact_id="a",
        ),
        draft_text="abc",
        citation=citation,
        provision_quote=EvidenceSpan(origin="provision", start_offset=3, end_offset=6, text="xyz"),
        applicability=Applicability.UNKNOWN,
        applicability_reasons=("date unknown",),
    )
    pair.resolve("b" * 64, {"pv": citation})
    with pytest.raises(ValueError, match="unresolved"):
        pair.resolve("b" * 64, {})
    with pytest.raises(ValueError, match="snapshot"):
        pair.resolve("c" * 64, {"pv": citation})
    with pytest.raises(ValidationError):
        EvidenceSpan(origin="draft", start_offset=1, end_offset=2, text="long")
