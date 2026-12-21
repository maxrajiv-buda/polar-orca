"""Summarize Polar Orca evaluator results without invoking a model."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path


def summarize(report, groups):
    entries = report.get("cases") if isinstance(report, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("expected a nonempty polar_eval case report")
    seen = set()
    totals = Counter()
    matrix = defaultdict(Counter)
    failures = Counter()
    details = defaultdict(list)
    for case in entries:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str):
            raise ValueError("each case needs a string id")
        ident = case["id"]
        if ident in seen:
            raise ValueError("report contains duplicate case IDs")
        seen.add(ident)
        for lane in ("baseline", "candidate"):
            score = case.get(lane)
            if not isinstance(score, dict) or not isinstance(score.get("pass"), bool):
                raise ValueError("scores must include boolean pass values")
            if not isinstance(score.get("blank"), bool) or any(not isinstance(score.get(k), list) for k in ("missing", "forbidden")):
                raise ValueError("scores must include blank and criteria diagnostics")
            if score["pass"] == bool(score["blank"] or score["missing"] or score["forbidden"]):
                raise ValueError("score pass contradicts its diagnostics")
        base, new = case["baseline"]["pass"], case["candidate"]["pass"]
        outcome = {(True, True): "stable_pass", (True, False): "regression",
                   (False, True): "improvement", (False, False): "stable_fail"}[base, new]
        totals[outcome] += 1
        matrix[groups.get(ident, "ungrouped")][outcome] += 1
        details[outcome].append(ident)
        if not new:
            for flag in ("blank", "missing", "forbidden"):
                if case["candidate"][flag]:
                    failures[flag] += 1
    if set(groups) - seen:
        raise ValueError("group mapping references unknown case IDs")
    delta = totals["improvement"] - totals["regression"]
    keys = ("stable_pass", "regression", "improvement", "stable_fail")
    counts = lambda tally: {k: tally[k] for k in keys}
    return {"total": len(entries), "transitions": counts(totals),
            "delta_percentage_points": round(100 * delta / len(entries), 4),
            "groups": {g: counts(v) for g, v in sorted(matrix.items())},
            "candidate_failure_reasons": dict(failures),
            "changed_case_ids": {k: sorted(details[k]) for k in ("improvement", "regression")}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--groups", type=Path, help="Optional JSON object mapping case IDs to group names")
    parser.add_argument("--max-regressions", type=int, help="Exit 1 if the regression count exceeds this budget")
    args = parser.parse_args(argv)
    if args.max_regressions is not None and args.max_regressions < 0:
        parser.error("--max-regressions must not be negative")
    try:
        report = json.loads(args.report.read_text(encoding="utf-8"))
        groups = json.loads(args.groups.read_text(encoding="utf-8")) if args.groups is not None else {}
        if not isinstance(groups, dict) or any(not isinstance(v, str) or not v.strip() for v in groups.values()):
            raise ValueError("groups must map case IDs to nonblank group names")
        summary = summarize(report, groups)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(summary, sort_keys=True))
    return 1 if args.max_regressions is not None and summary["transitions"]["regression"] > args.max_regressions else 0


if __name__ == "__main__":
    raise SystemExit(main())
