"""Versioned pair inputs and evidence-backed conflict findings."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal["1.0.0"] = "1.0.0"


class Applicability(StrEnum):
    APPLICABLE = "applicable"
    INAPPLICABLE = "inapplicable"
    UNKNOWN = "unknown"


class FindingLabel(StrEnum):
    POTENTIAL_CONFLICT = "potential_conflict"
    COMPATIBLE = "compatible"
    UNRELATED = "unrelated"
    INSUFFICIENT_INFORMATION = "insufficient_information"


class EvidenceSpan(Contract):
    origin: Literal["draft", "provision"]
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    text: str = Field(min_length=1)

    @model_validator(mode="after")
    def offsets_match_length(self) -> Self:
        if self.end_offset - self.start_offset != len(self.text):
            raise ValueError("span offsets must match the quoted Unicode text length")
        return self


class PairIdentity(Contract):
    draft_sha256: Sha256
    draft_clause_id: Identifier
    snapshot_sha256: Sha256
    provision_version_id: Identifier
    source_artifact_id: Identifier


class CitationReference(Contract):
    """Wire-compatible with HybridClauseSearch Citation v1; source offsets are Unicode."""

    source_artifact_id: Identifier
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)
    text: str = Field(min_length=1)
    document_id: Identifier
    document_version_id: Identifier
    provision_id: Identifier
    provision_version_id: Identifier
    canonical_path: tuple[Identifier, ...]

    @model_validator(mode="after")
    def exact_length(self) -> Self:
        if self.end_offset - self.start_offset != len(self.text):
            raise ValueError("citation offsets disagree with text length")
        return self


class ConflictPair(Contract):
    identity: PairIdentity
    draft_text: str = Field(min_length=1)
    provision_quote: EvidenceSpan
    applicability: Applicability
    applicability_reasons: tuple[Identifier, ...] = Field(min_length=1)
    review_date: date | None = None
    citation: CitationReference | None = None

    @model_validator(mode="after")
    def provision_origin(self) -> Self:
        if self.provision_quote.origin != "provision":
            raise ValueError("provision quote must reference provision evidence")
        if self.citation is not None:
            c = self.citation
            if (
                c.provision_version_id != self.identity.provision_version_id
                or c.source_artifact_id != self.identity.source_artifact_id
                or c.text != self.provision_quote.text
                or c.start_offset != self.provision_quote.start_offset
                or c.end_offset != self.provision_quote.end_offset
            ):
                raise ValueError("citation and pair identities or evidence disagree")
        return self

    def resolve(self, snapshot_sha256: str, citations: Mapping[str, CitationReference]) -> None:
        """Boundary requiring references from a trusted, already validated snapshot."""
        if self.identity.snapshot_sha256 != snapshot_sha256:
            raise ValueError("snapshot identity mismatch")
        expected = citations.get(self.identity.provision_version_id)
        if self.citation is None or expected != self.citation:
            raise ValueError("unresolved or altered citation")


class ConflictFinding(Contract):
    identity: PairIdentity
    label: FindingLabel
    applicability: Applicability
    applicability_reasons: tuple[Identifier, ...] = Field(min_length=1)
    evidence: tuple[EvidenceSpan, ...] = ()
    category: Identifier | None = None
    explanation: Identifier
    rule_version: Identifier
    uncertainty_reason: Identifier | None = None

    @model_validator(mode="after")
    def validate_decision(self) -> Self:
        if self.label == FindingLabel.INSUFFICIENT_INFORMATION:
            if self.uncertainty_reason is None:
                raise ValueError("abstention requires an uncertainty reason")
        else:
            if self.applicability != Applicability.APPLICABLE:
                raise ValueError("decisions require established applicability")
            if {span.origin for span in self.evidence} != {"draft", "provision"}:
                raise ValueError("decisions require evidence from both sides")
            if self.label == FindingLabel.POTENTIAL_CONFLICT and self.category is None:
                raise ValueError("a potential conflict requires a category")
        return self

    def validate_against(self, pair: ConflictPair) -> None:
        """Bind every finding reference and quote to its supplied pair."""
        if (
            self.identity != pair.identity
            or self.applicability != pair.applicability
            or self.applicability_reasons != pair.applicability_reasons
        ):
            raise ValueError("finding identity or applicability disagrees with the pair")
        for span in self.evidence:
            if span.origin == "draft":
                text, base = pair.draft_text, 0
            else:
                text = pair.provision_quote.text
                base = pair.provision_quote.start_offset
            start, end = span.start_offset - base, span.end_offset - base
            if start < 0 or end > len(text) or text[start:end] != span.text:
                raise ValueError("finding evidence does not match the pair")
