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
    if args.demo and (args.files or args.groups):
        parser.error("--demo does not accept external inputs")
    if not args.demo and len(args.files) != 3:
        parser.error("use --demo or supply manifest, baseline and candidate JSONL files")
    try:
        if args.demo:
            case = {"sample": {"required": ["customer feedback"]}}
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
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
    passed = 100 * scores["candidate_passed"] / summary["total"]
    blockers = []
    if summary["transitions"]["regression"] > args.max_regressions:
        blockers.append("regression budget exceeded")
    if passed < args.min_pass_percent:
        blockers.append("candidate pass percentage below minimum")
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
              "applied_policy": {"require_group_mapping": args.require_group_mapping,
                                 "min_group_cases": args.min_group_cases, "max_group_regressions": args.max_group_regressions,
                                 "min_group_pass_percent": args.min_group_pass_percent,
                                 "min_pass_percent": args.min_pass_percent, "max_regressions": args.max_regressions},
              "candidate_pass_percent": round(passed, 4), "method": "local phrase checks, not a model-quality benchmark"}
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print("POLAR ORCA / EVALUATION WORKBENCH")
        print(f"{'PASSED' if report['passed'] else 'BLOCKED'}: {passed:.1f}% candidate cases passed")
        if group_gate:
            for group, evidence in group_evidence.items():
                print(f"{group}: {evidence[\x27baseline_pass_percent\x27]:.1f}% → "
                      f"{evidence[\x27candidate_pass_percent\x27]:.1f}% passed ({evidence[\x27cases\x27]} cases)")
        for msg in blockers:
            print("-", msg)
        print(report["method"])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
