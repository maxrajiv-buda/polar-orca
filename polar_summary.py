"""Summarize Polar Orca evaluator results without invoking a model."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from polar_eval import invalid_constant, unique_object

MAX_GROUP_BYTES = 65_536
MAX_REPORT_BYTES = 16 * 1024 * 1024


def read_json_bounded(path, limit, *, digest=None):
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"{path.name}: JSON input exceeds {limit} bytes")
    if digest is not None:
        digest.update(raw)
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                          parse_constant=invalid_constant)
    except (ValueError, RecursionError) as error:
        raise ValueError(f"{path.name}: invalid JSON ({error})") from None


def read_groups(path, *, digest=None):
    groups = read_json_bounded(path, MAX_GROUP_BYTES, digest=digest)
    if not isinstance(groups, dict) or any(
        not isinstance(value, str) or not value.strip() or not value.isprintable()
        for value in groups.values()
    ):
        raise ValueError(f"{path.name}: groups must map case IDs to nonblank printable names")
    return groups


def read_groups_with_fingerprint(path):
    digest = hashlib.sha256()
    groups = read_groups(path, digest=digest)
    return groups, digest.hexdigest()


def summarize(report, groups):
    entries = report.get("cases") if isinstance(report, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError("expected a nonempty polar_eval case report")
    if "ungrouped" in groups.values() and any(
        isinstance(case, dict) and isinstance(case.get("id"), str) and case["id"] not in groups
        for case in entries
    ):
        raise ValueError("an explicit group named ungrouped would hide cases with no group mapping")
    seen = set()
    totals = Counter()
    matrix = defaultdict(Counter)
    failures = Counter()
    details = defaultdict(list)
    for case in entries:
        if not isinstance(case, dict) or not isinstance(case.get("id"), str):
            raise ValueError("each case needs a string id")
        ident = case["id"]
        if not ident.strip() or ident.strip() != ident or not ident.isprintable() or len(ident) > 128:
            raise ValueError("report contains an invalid case ID")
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
    # A saved report can omit envelope counts; if it supplies them, they must match the evidence.
    audited_counts = {
        "baseline_passed": totals["stable_pass"] + totals["regression"],
        "candidate_passed": totals["stable_pass"] + totals["improvement"],
        "regressions": totals["regression"],
    }
    for name, count in audited_counts.items():
        if name in report and (type(report[name]) is not int or report[name] != count):
            raise ValueError(f"report {name} contradicts case evidence")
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
        report = read_json_bounded(args.report, MAX_REPORT_BYTES)
        groups = read_groups(args.groups) if args.groups is not None else {}
        summary = summarize(report, groups)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(json.dumps(summary, sort_keys=True))
    return 1 if args.max_regressions is not None and summary["transitions"]["regression"] > args.max_regressions else 0


if __name__ == "__main__":
    raise SystemExit(main())
