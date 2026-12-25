"""Descriptive statistics and opt-in release gates for binary matched verdicts."""
from fractions import Fraction
from math import sqrt


def wilson95(passes, total):
    """Approximate binomial interval; interpret only with independent representative cases."""
    rate = passes / total
    z = 1.959963984540054
    scale = 1 + z * z / total
    center = (rate + z * z / (2 * total)) / scale
    radius = z * sqrt(rate * (1 - rate) / total + z * z / (4 * total * total)) / scale
    return [max(0.0, 100 * (center - radius)), min(100.0, 100 * (center + radius))]


def exact_p(gains, losses):
    """Two-sided exact McNemar test conditioned on changed pairs."""
    n = gains + losses
    if not n:
        return None
    tail = min(gains, losses)
    term = cumulative = 1
    for k in range(1, tail + 1):
        term = term * (n - k + 1) // k
        cumulative += term
    return min(Fraction(1), Fraction(2 * cumulative, 1 << n))


def paired_evidence(transitions):
    kept, gains, losses, unchanged_bad = (transitions[k] for k in
        ("stable_pass", "improvement", "regression", "stable_fail"))
    total = kept + gains + losses + unchanged_bad
    before = kept + losses
    probability = exact_p(gains, losses)
    return {"cases": total, "baseline_pass_percent": 100 * before / total,
            "pass_gain_pp": 100 * (gains - losses) / total,
            "discordant_cases": gains + losses,
            "exact_two_sided_p": float(probability) if probability is not None else None,
            "exact_two_sided_p_fraction": str(probability) if probability is not None else None,
            "candidate_wilson95_percent": wilson95(kept + gains, total),
            "retention_percent": 100 * kept / before if before else None}


def paired_blockers(policy, evidence, transitions):
    blockers = []
    for flag, measure, label in (
        ("min_comparison_cases", "cases", "not enough matched comparison cases"),
        ("min_baseline_pass_percent", "baseline_pass_percent", "baseline pass rate below minimum"),
        ("min_pass_gain_pp", "pass_gain_pp", "paired pass-rate gain below minimum"),
        ("min_discordant_cases", "discordant_cases", "not enough changed verdicts"),
        ("min_retention_percent", "retention_percent", "baseline pass retention insufficient or undefined"),
    ):
        threshold = getattr(policy, flag)
        value = evidence[measure]
        if threshold is not None and (value is None or value < threshold):
            blockers.append(label)
    if policy.significant_gain_alpha is not None:
        p = exact_p(transitions["improvement"], transitions["regression"])
        if evidence["pass_gain_pp"] <= 0 or p is None or p > Fraction(str(policy.significant_gain_alpha)):
            blockers.append("no supported statistically significant positive paired gain")
    return blockers
