"""Deterministic workflow verdicts from candidate-bound evidence."""
from dataclasses import dataclass
from enum import StrEnum

class Verdict(StrEnum):
    PASS = 'PASS'
    REPAIR_REQUIRED = 'REPAIR_REQUIRED'
    BLOCKED = 'BLOCKED'
    SECURITY_REVIEW_REQUIRED = 'SECURITY_REVIEW_REQUIRED'
    HUMAN_APPROVAL_REQUIRED = 'HUMAN_APPROVAL_REQUIRED'
    WAITING_FOR_USAGE_LIMIT = 'WAITING_FOR_USAGE_LIMIT'
    CANCELLED = 'CANCELLED'
    FAILED = 'FAILED'

@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    reason: str


def decide(*, candidate: str, validation_candidate: str | None, review_candidate: str | None,
           exit_codes: list[int | None], findings: list[dict], review_verdict: str | None,
           iteration: int, max_iterations: int, approved: bool = True,
           provider_state: str = 'ready', cancelled: bool = False,
           previous_candidate: str | None = None, previous_findings: set[str] | None = None) -> Decision:
    if cancelled:
        return Decision(Verdict.CANCELLED, 'Workflow cancelled')
    if provider_state == 'usage_limit':
        return Decision(Verdict.WAITING_FOR_USAGE_LIMIT, 'Provider usage limit')
    if provider_state == 'authentication_required':
        return Decision(Verdict.BLOCKED, 'Provider authentication required')
    if not approved:
        return Decision(Verdict.HUMAN_APPROVAL_REQUIRED, 'Approval missing')
    if not candidate or validation_candidate != candidate or review_candidate != candidate:
        return Decision(Verdict.BLOCKED, 'Candidate evidence missing or stale')
    if not exit_codes or any(code is None for code in exit_codes):
        return Decision(Verdict.BLOCKED, 'Mandatory validation evidence missing')
    actionable = [f for f in findings if f.get('category', 'code') in ('code', 'security') and f.get('severity') in ('medium', 'high', 'critical')]
    environmental = [f for f in findings if f.get('category') in ('environment', 'sandbox', 'dependency')]
    if any(f.get('category') == 'security' and f.get('severity') in ('high', 'critical') for f in actionable):
        return Decision(Verdict.SECURITY_REVIEW_REQUIRED, 'Blocking security finding')
    if environmental and any(code != 0 for code in exit_codes):
        return Decision(Verdict.BLOCKED, 'Validation environment unavailable')
    if environmental and review_verdict == 'fail' and not actionable:
        return Decision(Verdict.BLOCKED, 'Reviewer environment prevents a reliable verdict')
    failed = any(code != 0 for code in exit_codes)
    if failed or actionable or review_verdict == 'fail':
        if iteration >= max_iterations:
            return Decision(Verdict.FAILED, 'Repair limit reached')
        if previous_candidate == candidate:
            return Decision(Verdict.FAILED, 'Repair produced no candidate change')
        keys = {f.get('detail', '') for f in actionable}
        if keys and previous_findings is not None and keys == previous_findings:
            return Decision(Verdict.FAILED, 'Findings repeated without progress')
        return Decision(Verdict.REPAIR_REQUIRED, 'Validation or actionable review finding')
    if review_verdict != 'pass':
        return Decision(Verdict.BLOCKED, 'Independent review evidence missing')
    return Decision(Verdict.PASS, 'Candidate validated and reviewed')
