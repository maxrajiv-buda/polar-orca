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
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.max_regressions < 0 or not 0 <= args.min_pass_percent <= 100:
        parser.error("thresholds must be nonnegative and pass percentage at most 100")
    if args.min_group_pass_percent is not None:
        if not 0 <= args.min_group_pass_percent <= 100:
            parser.error("--min-group-pass-percent must be between 0 and 100")
        if not args.groups and not args.demo:
            parser.error("--min-group-pass-percent requires --groups or --demo")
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
    for group, counts in summary["groups"].items():
        rate = 100 * (counts["stable_pass"] + counts["improvement"]) / sum(counts.values())
        group_pass_percent[group] = round(rate, 4)
        if args.min_group_pass_percent is not None and rate < args.min_group_pass_percent:
            blockers.append(f"group {group!r}: candidate pass percentage below minimum")
    report = {"passed": not blockers, "blockers": blockers, "summary": summary,
              "group_pass_percent": group_pass_percent,
              "candidate_pass_percent": round(passed, 4), "method": "local phrase checks, not a model-quality benchmark"}
    if args.json:
        print(json.dumps(report, sort_keys=True))
    else:
        print("POLAR ORCA / EVALUATION WORKBENCH")
        print(f"{'PASSED' if report['passed'] else 'BLOCKED'}: {passed:.1f}% candidate cases passed")
        if args.min_group_pass_percent is not None:
            for group, rate in group_pass_percent.items():
                print(f"{group}: {rate:.1f}% candidate cases passed")
        for msg in blockers:
            print("-", msg)
        print(report["method"])
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
