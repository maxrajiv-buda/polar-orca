# Polar Orca Evaluation Workbench

**Launch scope:** offline source tools for developers and small teams comparing two sets of saved answers on the same test cases. The workbench checks explicit text criteria. It does not call an AI service, run the model, train it, or claim to measure overall quality.

## Run it

Requirements: Python 3.10 or newer. The workbench uses the standard library. No GPU, weights, package installation, or account is needed for the evaluation commands.

```sh
python polar_workflow.py --demo
python polar_workflow.py --demo --json
python polar_workflow.py manifest.jsonl baseline.jsonl candidate.jsonl --max-regressions 0 --min-pass-percent 80
```

The demo uses built-in synthetic answers and reports one improvement. For file-based runs, use the same ID in each file. Manifest rows provide `required` and/or `forbidden` phrase lists; baseline and candidate rows each provide an `answer` string. Matching is case-insensitive with punctuation normalization. A threshold failure returns 1; usage or invalid input returns 2.

Use fictional or approved sample answers and score qualitative behavior separately. The workbench release does not distribute or change model weights.

[View the local brand demo](brand/demo.html).

To prevent a strong aggregate from hiding a weak segment, supply `--groups groups.json --min-group-pass-percent 60`. The floor applies to each group, including unmapped cases collected under `ungrouped`. The CLI exits 1 when any group misses the floor and reports rates in JSON as `group_pass_percent`. Without the floor flag, group rates are reported in JSON without blocking a release.

For stricter offline release checks, add `--require-group-mapping` to reject missing labels, `--min-group-cases N` to require evidence per group, or `--max-group-regressions N` to stop a local regression from hiding within the overall budget. JSON reports sample counts, baseline and candidate pass rates, and regression counts per group, plus the policy used to reach the decision.

Set a manifest row’s `"critical": true` and pass `--require-critical-pass` to gate on those cases. Use `--fail-on-stable-fail` when unresolved failures are not acceptable. `--only-group NAME` (repeatable) narrows the release decision explicitly after checking input coverage. `--case-report changed|failures|all` explains sample outcomes without echoing answers or criterion text; `--max-case-rows N` bounds details and reports omissions.

When the change promises measurable improvement rather than parity, apply `--min-improvements N` to require at least that many baseline failures to pass in the candidate.

## Interpret matched comparisons

The JSON report includes baseline pass rate, paired gain in percentage points, the
number of changed verdicts, baseline-pass retention, a candidate Wilson 95% interval,
and an exact two-sided McNemar p-value (null when no verdict changed). Group evidence
includes paired gain per group. P-values that are below floating-point range may
serialize as zero; the significance gate compares exact rational probabilities.
Intervals and significance assume suitable independent, representative cases;
passing automated phrase checks is not proof of actual model quality.

Optional gates: `--min-comparison-cases`, `--min-baseline-pass-percent`,
`--min-pass-gain-pp`, `--min-retention-percent`, `--min-discordant-cases`,
`--significant-gain-alpha`, and `--min-group-gain-pp`. All apply to the selected
scope; group gain applies to each group in scope. A retention gate requires at
least one passing baseline case. Significance requires positive gain as well
as meeting the p-value cutoff. Avoid treating repeated trials on one fixture
or post-hoc selected groups as independent evidence.

Market references: [MLflow paired evaluation](https://www.mlflow.org/articles/pairwise-llm-evaluation/)
and [MLflow metric-threshold documentation](https://www.mlflow.org/docs/latest/api_reference/python_api/mlflow.models.html).
