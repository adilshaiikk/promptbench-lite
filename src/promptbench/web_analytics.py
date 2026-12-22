"""Result analysis helpers for the PromptBench web interface."""

from __future__ import annotations


def summarize_failure_reasons(results):
    """Count repeated failure messages and the distinct cases affected by each."""
    counts = {}
    affected = {}
    for result in results:
        for reason in set(result.failures):
            counts[reason] = counts.get(reason, 0) + 1
            affected[reason] = affected.get(reason, 0) + 1
    return [
        {"Failure reason": reason, "Occurrences": count, "Affected cases": affected[reason]}
        for reason, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    ]
