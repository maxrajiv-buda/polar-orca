"""Compare two sets of saved Polar Orca answers against a local evaluation manifest."""
import argparse
import json
import re
import sys
from pathlib import Path


def normalized(value):
    return " ".join(re.findall(r"\w+", value.casefold()))


def read_rows(path):
    rows = {}
    with path.open(encoding="utf-8") as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError:
                raise ValueError(f"{path.name}:{number}: malformed JSON") from None
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
                raise ValueError(f"{path.name}:{number}: missing string id")
            if row["id"] in rows:
                raise ValueError(f"{path.name}:{number}: duplicate id")
            rows[row["id"]] = row
    if not rows:
        raise ValueError(f"{path.name}: no cases")
    return rows


def evaluate(cases, baseline, candidate):
    if set(cases) != set(baseline) or set(cases) != set(candidate):
        raise ValueError("case IDs must match exactly in all three files")
    entries = []
    for ident, case in sorted(cases.items()):
        required, forbidden = case.get("required", []), case.get("forbidden", [])
        for criteria in (required, forbidden):
            if not isinstance(criteria, list) or any(not isinstance(x, str) or not normalized(x) for x in criteria):
                raise ValueError(f"{ident}: criteria must be lists of nonempty phrases")
        if not required and not forbidden:
            raise ValueError(f"{ident}: at least one criterion is required")

        def score(row):
            answer = row.get("answer")
            if not isinstance(answer, str):
                raise ValueError(f"{ident}: missing string answer")
            text = " " + normalized(answer) + " "
            contains = lambda phrase: " " + normalized(phrase) + " " in text
            missing = [item for item in required if not contains(item)]
            found = [item for item in forbidden if contains(item)]
            return {"pass": bool(normalized(answer)) and not missing and not found,
                    "missing": missing, "forbidden": found, "blank": not bool(normalized(answer))}

        entries.append({"id": ident, "baseline": score(baseline[ident]), "candidate": score(candidate[ident])})
    regressions = sum(e["baseline"]["pass"] and not e["candidate"]["pass"] for e in entries)
    return {"cases": entries, "baseline_passed": sum(e["baseline"]["pass"] for e in entries),
            "candidate_passed": sum(e["candidate"]["pass"] for e in entries), "regressions": regressions}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("manifest", "baseline", "candidate"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--fail-on-regression", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = evaluate(*(read_rows(p) for p in (args.manifest, args.baseline, args.candidate)))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 1 if args.fail_on_regression and report["regressions"] else 0


if __name__ == "__main__":
    sys.exit(main())
