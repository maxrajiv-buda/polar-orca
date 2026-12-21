"""Run a complete offline comparison of saved Polar Orca answers."""
import argparse
import json
import sys
from pathlib import Path

from polar_eval import evaluate, read_rows
from polar_summary import read_groups, summarize


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="JSONL")
    parser.add_argument("--demo", action="store_true", help="Compare built-in synthetic answers")
    parser.add_argument("--groups", type=Path, help="Optional JSON map of case IDs to groups")
    parser.add_argument("--max-regressions", type=int, default=0)
    parser.add_argument("--min-pass-percent", type=float, default=0)
    parser.add_argument("--min-group-pass-percent", type=float,
                        help="Minimum candidate pass percentage for each group (including ungrouped)")
    parser.add_argument("--require-group-mapping", action="store_true",
                        help="Reject external evaluations with any unmapped case")
    parser.add_argument("--min-group-cases", type=int,
                        help="Require a minimum sample size per group")
    parser.add_argument("--max-group-regressions", type=int,
                        help="Limit regressions in each group even when aggregate budget passes")
    parser.add_argument("--require-critical-pass", action="store_true",
                        help="Block if any explicitly critical case fails")
    parser.add_argument("--only-group", action="append", default=[],
                        help="Evaluate only selected named groups; repeatable")
    parser.add_argument("--case-report", choices=("changed", "failures", "all"),
                        help="Include selected case evidence without answer text")
    parser.add_argument("--max-case-rows", type=int, default=25,
                        help="Limit detailed case rows (1 to 1000)")
    parser.add_argument("--min-improvements", type=int, default=0,
                        help="Require this many failing baseline cases to pass in the candidate")
    parser.add_argument("--fail-on-stable-fail", action="store_true",
                        help="Block if cases still fail in both baseline and candidate")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.max_regressions < 0 or not 0 <= args.min_pass_percent <= 100:
        parser.error("thresholds must be nonnegative and pass percentage at most 100")
    if args.min_group_pass_percent is not None:
        if not 0 <= args.min_group_pass_percent <= 100:
            parser.error("--min-group-pass-percent must be between 0 and 100")

    if args.min_group_cases is not None and args.min_group_cases < 1:
        parser.error("--min-group-cases must be a positive integer")
    if args.max_group_regressions is not None and args.max_group_regressions < 0:
        parser.error("--max-group-regressions cannot be negative")
    group_gate = (args.require_group_mapping or args.min_group_pass_percent is not None
                  or args.min_group_cases is not None or args.max_group_regressions is not None)
    if group_gate and not args.groups and not args.demo:
        parser.error("group release gates require --groups or --demo")
    if args.min_improvements < 0:
        parser.error("--min-improvements cannot be negative")
    if not 1 <= args.max_case_rows <= 1000:
        parser.error("--max-case-rows must be between 1 and 1000")
    if args.only_group and not args.groups and not args.demo:
        parser.error("--only-group requires --groups or --demo")
    if args.demo and (args.files or args.groups):
        parser.error("--demo does not accept external inputs")
    if not args.demo and len(args.files) != 3:
        parser.error("use --demo or supply manifest, baseline and candidate JSONL files")
    try:
        if args.demo:
            case = {"sample": {"required": ["customer feedback"], "critical": True}}
            baseline = {"sample": {"answer": "Ask for feedback."}}
            candidate = {"sample": {"answer": "Collect customer feedback."}}
            groups = {"sample": "product"}
        else:
            case, baseline, candidate = (read_rows(path) for path in args.files)
            groups = read_groups(args.groups) if args.groups else {}
        if args.require_group_mapping:
            unmapped = sorted(set(case) - set(groups))
            if unmapped:
                examples = ", ".join(repr(x) for x in unmapped[:3])
                raise ValueError(f"{len(unmapped)} cases have no group mapping: {examples}")
        scores = evaluate(case, baseline, candidate)
        summary = summarize(scores, groups)
        if args.only_group:
            selected = set(args.only_group)
            unknown = selected - set(summary["groups"])
            if unknown:
                raise ValueError("unknown group selection: " + ", ".join(map(repr, sorted(unknown))))
            filtered = [row for row in scores["cases"] if groups.get(row["id"], "ungrouped") in selected]
            scores = {"cases": filtered,
                      "candidate_passed": sum(row["candidate"]["pass"] for row in filtered)}
            groups = {row["id"]: groups[row["id"]] for row in filtered if row["id"] in groups}
            summary = summarize(scores, groups)
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
    passed = 100 * scores["candidate_passed"] / summary["total"]
    blockers = []
    if summary["transitions"]["regression"] > args.max_regressions:
        blockers.append("regression budget exceeded")
    if passed < args.min_pass_percent:
        blockers.append("candidate pass percentage below minimum")
    critical = [row for row in scores["cases"] if row.get("critical")]
    critical_failures = [row["id"] for row in critical if not row["candidate"]["pass"]]
    if args.require_critical_pass:
        if not critical:
            blockers.append("no cases declared critical in the selected scope")
        elif critical_failures:
            blockers.append(f"{len(critical_failures)} critical cases failed")
    if summary["transitions"]["improvement"] < args.min_improvements:
        blockers.append(f"fewer than {args.min_improvements} baseline failures were improved")
    if args.fail_on_stable_fail and summary["transitions"]["stable_fail"]:
        blockers.append("one or more cases still fail in both runs")
    group_pass_percent = {}
    group_evidence = {}
    for group, counts in summary["groups"].items():
        size = sum(counts.values())
        rate = 100 * (counts["stable_pass"] + counts["improvement"]) / size
        baseline_rate = 100 * (counts["stable_pass"] + counts["regression"]) / size
        group_evidence[group] = {"cases": size, "baseline_pass_percent": round(baseline_rate, 4),
                                 "candidate_pass_percent": round(rate, 4), "regressions": counts["regression"]}
        group_pass_percent[group] = round(rate, 4)
        if args.min_group_pass_percent is not None and rate < args.min_group_pass_percent:
            blockers.append(f"group {group!r}: candidate pass percentage below minimum")
        if args.min_group_cases is not None and size < args.min_group_cases:
            blockers.append(f"group {group!r}: only {size} cases, minimum is {args.min_group_cases}")
        if args.max_group_regressions is not None and counts["regression"] > args.max_group_regressions:
            blockers.append(f"group {group!r}: regression budget exceeded")
    report = {"passed": not blockers, "blockers": blockers, "summary": summary,
              "group_pass_percent": group_pass_percent, "group_evidence": group_evidence,
              "critical_evidence": {"cases": len(critical), "failed": len(critical_failures)},
              "selected_groups": sorted(set(args.only_group)),
              "applied_policy": {"require_critical_pass": args.require_critical_pass,
                                 "fail_on_stable_fail": args.fail_on_stable_fail,
                                 "min_improvements": args.min_improvements,
                                 "require_group_mapping": args.require_group_mapping,
                                 "min_group_cases": args.min_group_cases, "max_group_regressions": args.max_group_regressions,
                                 "min_group_pass_percent": args.min_group_pass_percent,
                                 "min_pass_percent": args.min_pass_percent, "max_regressions": args.max_regressions},
              "candidate_pass_percent": round(passed, 4), "method": "local phrase checks, not a model-quality benchmark"}
    if args.case_report:
        rows = []
        for row in scores["cases"]:
            before = row["baseline"]["pass"]
            after = row["candidate"]["pass"]
            if args.case_report == "changed" and before == after:
                continue
            if args.case_report == "failures" and after:
                continue
            outcome = {(True, True): "stable_pass", (False, True): "improvement",
                       (True, False): "regression", (False, False): "stable_fail"}[before, after]
            rows.append({"id": row["id"], "group": groups.get(row["id"], "ungrouped"),
                         "outcome": outcome, "critical": bool(row.get("critical")),
                         "candidate": {"blank": row["candidate"]["blank"],
                                       "missing_count": len(row["candidate"]["missing"]),
                                       "forbidden_count": len(row["candidate"]["forbidden"])}})
        report["case_report"] = {"mode": args.case_report, "matched": len(rows),
                                 "omitted": max(0, len(rows) - args.max_case_rows),
                                 "rows": rows[:args.max_case_rows]}
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print("POLAR ORCA / EVALUATION WORKBENCH")
        print(f"{'PASSED' if report['passed'] else 'BLOCKED'}: {passed:.1f}% candidate cases passed")
        if group_gate:
            for group, evidence in group_evidence.items():
                print(f"{group}: {evidence['baseline_pass_percent']:.1f}% → "
                      f"{evidence['candidate_pass_percent']:.1f}% passed ({evidence['cases']} cases)")
        if args.only_group:
            print("Selected groups:", ", ".join(report["selected_groups"]))
        if args.case_report:
            details = report["case_report"]
            for row in details["rows"]:
                print(f"{row['id']!r} [{row['group']!r}]: {row['outcome']}")
            if details["omitted"]:
                print(f"{details['omitted']} additional matching rows omitted")
        for msg in blockers:
            print("-", msg)
        print(report["method"])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
