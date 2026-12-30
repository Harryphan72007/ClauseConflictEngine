"""Conservative rules for a closed synthetic grammar, not general legal interpretation."""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from clauseconflict.contracts import (
    Applicability,
    ConflictFinding,
    ConflictPair,
    EvidenceSpan,
    FindingLabel,
)

RULE_VERSION = "controlled-rules/1.0.0"
# Full match is deliberate: exceptions, compound actions and unsupported language abstain.
_PATTERN = re.compile(
    r"(?P<actor>tenant|owner|operator) (?P<modality>must not|must) "
    r"(?P<action>file notice|transfer land|pay fee)"
    r"(?: (?P<bound>at least|at most|exactly) (?P<amount>[0-9]+(?:\.[0-9]+)?) "
    r"(?P<unit>VND|days|m2))?"
    r"(?: when (?P<condition>permit granted|lease active))?\.?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class Norm:
    actor: str
    modality: str
    action: str
    bound: str | None
    amount: Decimal | None
    unit: str | None
    condition: str | None


def parse(text: str) -> Norm | None:
    match = _PATTERN.fullmatch(text.strip())
    if match is None:
        return None
    fields = match.groupdict()
    return Norm(
        fields["actor"].casefold(),
        fields["modality"].casefold(),
        fields["action"].casefold(),
        fields["bound"].casefold() if fields["bound"] else None,
        Decimal(fields["amount"]) if fields["amount"] else None,
        fields["unit"].casefold() if fields["unit"] else None,
        fields["condition"].casefold() if fields["condition"] else None,
    )


def classify(pair: ConflictPair) -> ConflictFinding:
    """Classify a pair after its caller resolves citation identities against the snapshot."""
    label = FindingLabel.INSUFFICIENT_INFORMATION
    reason = "unsupported controlled grammar or insufficient evidence"
    category = None
    left, right = parse(pair.draft_text), parse(pair.provision_quote.text)
    if pair.applicability != Applicability.APPLICABLE:
        reason = "applicability is not established: " + "; ".join(pair.applicability_reasons)
    elif left is not None and right is not None:
        if (left.actor, left.action) != (right.actor, right.action):
            label, reason = FindingLabel.UNRELATED, "different actor or action"
        elif left.condition != right.condition:
            reason = "conditions differ; their overlap is not established"
        elif (left.amount is None) != (right.amount is None) or left.unit != right.unit:
            reason = "numeric scope or units differ"
        elif left.amount is not None and right.amount is not None:
            if left.modality != "must" or right.modality != "must":
                reason = "numeric prohibitions are outside the controlled rules"
            else:

                def interval(norm: Norm) -> tuple[Decimal, Decimal]:
                    assert norm.amount is not None
                    return (
                        norm.amount if norm.bound in ("at least", "exactly") else Decimal(0),
                        norm.amount
                        if norm.bound in ("at most", "exactly")
                        else Decimal("Infinity"),
                    )

                low1, high1 = interval(left)
                low2, high2 = interval(right)
                conflict = max(low1, low2) > min(high1, high2)
                label = FindingLabel.POTENTIAL_CONFLICT if conflict else FindingLabel.COMPATIBLE
                category = "numeric_threshold"
                reason = (
                    "disjoint numeric intervals"
                    if conflict
                    else "numeric intervals can both be satisfied"
                )
        else:
            opposite = left.modality != right.modality
            label = FindingLabel.POTENTIAL_CONFLICT if opposite else FindingLabel.COMPATIBLE
            category = "obligation_prohibition"
            reason = (
                "opposite modalities for the same act" if opposite else "same controlled obligation"
            )
    finding = ConflictFinding(
        identity=pair.identity,
        label=label,
        applicability=pair.applicability,
        applicability_reasons=pair.applicability_reasons,
        evidence=(
            EvidenceSpan(
                origin="draft",
                start_offset=0,
                end_offset=len(pair.draft_text),
                text=pair.draft_text,
            ),
            pair.provision_quote,
        ),
        category=category,
        explanation=reason,
        rule_version=RULE_VERSION,
        uncertainty_reason=reason if label == FindingLabel.INSUFFICIENT_INFORMATION else None,
    )
    finding.validate_against(pair)
    return finding
