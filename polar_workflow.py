"""Run a complete offline comparison of saved Polar Orca answers."""
import argparse
import json
import sys
from pathlib import Path

from polar_eval import evaluate, read_rows_with_fingerprint
from polar_paired import paired_evidence, paired_blockers
from polar_summary import read_groups_with_fingerprint, summarize
from polar_provenance import INPUT_ROLES, validate_expected_inputs, verify_report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="*", type=Path, metavar="JSONL")
    parser.add_argument("--release-evidence", action="store_true", help="Require a full pinned external comparison with declared quality floors")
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
    parser.add_argument("--min-comparison-cases", type=int, help="Minimum matched cases in selected scope")
    parser.add_argument("--min-baseline-pass-percent", type=float, help="Reject a weak comparison baseline")
    parser.add_argument("--min-pass-gain-pp", type=float, help="Minimum candidate minus baseline pass percentage points")
    parser.add_argument("--min-retention-percent", type=float, help="Minimum fraction of baseline passes retained")
    parser.add_argument("--min-discordant-cases", type=int, help="Require a minimum number of changed verdicts")
    parser.add_argument("--significant-gain-alpha", type=float,
                        help="Require positive gain and exact paired p-value at or below this level")
    parser.add_argument("--min-group-gain-pp", type=float, help="Each named group must meet this pass-rate delta")
    parser.add_argument("--expected-inputs", type=Path,
                        help="Trusted JSON fingerprints for manifest, baseline and groups, optionally candidate")
    parser.add_argument("--verify-report", type=Path,
                        help="Require exact reproduction of an existing complete JSON workflow report")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.release_evidence:
        if args.demo or args.only_group or not args.groups or not args.expected_inputs:
            parser.error("--release-evidence requires full saved answers, group mapping and independent input lock")
        if (args.min_comparison_cases is None or args.min_comparison_cases < 2 or
                args.min_group_cases is None or args.min_group_cases < 2 or
                args.min_group_pass_percent is None or not 0 < args.min_group_pass_percent <= 100 or
                not 0 < args.min_pass_percent <= 100 or args.max_regressions != 0 or
                args.max_group_regressions not in (None, 0)):
            parser.error("--release-evidence requires declared positive pass floors, minimum sizes of at least two and zero regressions")
        args.require_group_mapping = args.require_critical_pass = True
        args.max_group_regressions = 0
    if args.max_regressions < 0 or not 0 <= args.min_pass_percent <= 100:
        parser.error("thresholds must be nonnegative and pass percentage at most 100")
    if args.min_group_pass_percent is not None:
        if not 0 <= args.min_group_pass_percent <= 100:
            parser.error("--min-group-pass-percent must be between 0 and 100")

    if args.min_group_cases is not None and args.min_group_cases < 1:
        parser.error("--min-group-cases must be a positive integer")
    if args.max_group_regressions is not None and args.max_group_regressions < 0:
        parser.error("--max-group-regressions cannot be negative")
    for field in ('min_comparison_cases', 'min_discordant_cases'):
        value = getattr(args, field)
        if value is not None and not 1 <= value <= 10000:
            parser.error(f"--{field.replace('_', '-')} must be between 1 and 10000")
    for field, lower, upper in (('min_baseline_pass_percent', 0, 100),
                                ('min_pass_gain_pp', -100, 100),
                                ('min_retention_percent', 0, 100),
                                ('min_group_gain_pp', -100, 100)):
        value = getattr(args, field)
        if value is not None and not lower <= value <= upper:
            parser.error(f"--{field.replace('_', '-')} must be between {lower} and {upper}")
    if args.significant_gain_alpha is not None and not 0 < args.significant_gain_alpha < 1:
        parser.error("--significant-gain-alpha must be strictly between 0 and 1")
    group_gate = (args.min_group_gain_pp is not None or args.require_group_mapping or args.min_group_pass_percent is not None
                  or args.min_group_cases is not None or args.max_group_regressions is not None)
    if group_gate and not args.groups and not args.demo:
        parser.error("group release gates require --groups or --demo")
    if args.min_improvements < 0:
        parser.error("--min-improvements cannot be negative")
    if not 1 <= args.max_case_rows <= 1000:
        parser.error("--max-case-rows must be between 1 and 1000")
    if args.only_group and not args.groups and not args.demo:
        parser.error("--only-group requires --groups or --demo")
    if args.demo and (args.files or args.groups or args.expected_inputs):
        parser.error("--demo does not accept external inputs or a trusted input lock")
    if not args.demo and len(args.files) != 3:
        parser.error("use --demo or supply manifest, baseline and candidate JSONL files")
    try:
        fingerprints = dict.fromkeys(INPUT_ROLES)
        pinned = []
        if args.demo:
            case = {"sample": {"required": ["customer feedback"], "critical": True}}
            baseline = {"sample": {"answer": "Ask for feedback."}}
            candidate = {"sample": {"answer": "Collect customer feedback."}}
            groups = {"sample": "product"}
        else:
            inputs = [read_rows_with_fingerprint(path) for path in args.files]
            case, baseline, candidate = (rows for rows, _ in inputs)
            for role, (_, digest) in zip(INPUT_ROLES[:3], inputs):
                fingerprints[role] = digest
            if args.groups:
                groups, fingerprints["groups"] = read_groups_with_fingerprint(args.groups)
            else:
                groups = {}
            if args.expected_inputs:
                pinned = validate_expected_inputs(args.expected_inputs, fingerprints)
            if args.release_evidence and set(pinned) != set(INPUT_ROLES):
                raise ValueError("release evidence requires all four input fingerprints, including candidate")
        full_cases = len(case)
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
    paired = paired_evidence(summary["transitions"])
    blockers = paired_blockers(args, paired, summary["transitions"])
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
        gain = 100 * (counts["improvement"] - counts["regression"]) / size
        group_evidence[group]["pass_gain_pp"] = round(gain, 4)
        if args.min_group_gain_pp is not None and gain < args.min_group_gain_pp:
            blockers.append(f"group {group!r}: pass-rate gain below minimum")
        group_pass_percent[group] = round(rate, 4)
        if args.min_group_pass_percent is not None and rate < args.min_group_pass_percent:
            blockers.append(f"group {group!r}: candidate pass percentage below minimum")
        if args.min_group_cases is not None and size < args.min_group_cases:
            blockers.append(f"group {group!r}: only {size} cases, minimum is {args.min_group_cases}")
        if args.max_group_regressions is not None and counts["regression"] > args.max_group_regressions:
            blockers.append(f"group {group!r}: regression budget exceeded")
    report = {"report_version": 2, "passed": not blockers, "blockers": blockers, "summary": summary,
              "input_evidence": {"kind": "synthetic_demo" if args.demo else "saved_answers",
                                 "sha256": fingerprints, "pinned_input_roles": pinned,
                                 "full_cases": full_cases, "selected_cases": summary["total"],
                                 "excluded_cases": full_cases - summary["total"],
                                 "scope": "selected_groups" if args.only_group else "full"},
              "paired_evidence": paired,
              "group_pass_percent": group_pass_percent, "group_evidence": group_evidence,
              "critical_evidence": {"cases": len(critical), "failed": len(critical_failures)},
              "selected_groups": sorted(set(args.only_group)),
              "applied_policy": {"case_report": args.case_report, "max_case_rows": args.max_case_rows,
                                 "require_critical_pass": args.require_critical_pass,
                                 "fail_on_stable_fail": args.fail_on_stable_fail,
                                 "min_improvements": args.min_improvements,
                                 "require_group_mapping": args.require_group_mapping,
                                 "min_group_cases": args.min_group_cases, "max_group_regressions": args.max_group_regressions,
                                 "min_group_pass_percent": args.min_group_pass_percent,
                                 "min_pass_percent": args.min_pass_percent, "max_regressions": args.max_regressions,
                                 **{name: getattr(args, name) for name in (
                                     "min_comparison_cases", "min_baseline_pass_percent", "min_pass_gain_pp",
                                     "min_retention_percent", "min_discordant_cases", "significant_gain_alpha",
                                     "min_group_gain_pp")}},
              "candidate_pass_percent": round(passed, 4), "method": "local phrase checks, not a model-quality benchmark"}
    if args.release_evidence:
        report["release_evidence"] = {"scope": "full pinned saved answers", "model_quality_certified": False,
                                      "qualitative_review_required": True}
        report["applied_policy"]["release_evidence"] = True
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
    if args.verify_report:
        try:
            verify_report(args.verify_report, report)
        except (OSError, ValueError, TypeError, RecursionError) as error:
            parser.error(str(error))
    if args.json:
        print(json.dumps(report, sort_keys=True, allow_nan=False))
    else:
        print("POLAR ORCA / EVALUATION WORKBENCH")
        print("Synthetic demo, not evaluation evidence." if args.demo else
              f"Saved-answer evidence: {summary['total']}/{full_cases} cases in this decision; "
              f"{len(pinned)} input fingerprints matched an external lock.")
        if args.verify_report:
            print("Saved report reproduced exactly.")
        print(f"{'PASSED' if report['passed'] else 'BLOCKED'}: {passed:.1f}% candidate cases passed")
        print(f"Baseline {paired['baseline_pass_percent']:.1f}% · "
              f"paired change {paired['pass_gain_pp']:+.1f} pp · {paired['discordant_cases']} changed verdicts")
        if paired["exact_two_sided_p"] is not None:
            p_display = f"{paired['exact_two_sided_p']:.4g}" if paired["exact_two_sided_p"] else "< 5e-324"
            print(f"Exact paired p-value: {p_display}")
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
