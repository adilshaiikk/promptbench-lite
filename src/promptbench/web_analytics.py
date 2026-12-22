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

def filter_results(results, status: str = "All cases", query: str = ""):
    """Filter evaluation results by status and a case-insensitive ID substring."""
    normalized_query = query.strip().casefold()
    filtered = []
    for result in results:
        if status == "Failed only" and result.passed:
            continue
        if status == "Passed only" and not result.passed:
            continue
        if normalized_query and normalized_query not in result.id.casefold():
            continue
        filtered.append(result)
    return filtered
