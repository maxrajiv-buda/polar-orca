"""Compare two sets of saved Polar Orca answers against a local evaluation manifest."""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path


def normalized(value):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", value.casefold())))


MAX_ROW_BYTES = 65_536
MAX_ROWS = 10_000


def unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate object key")
        obj[key] = value
    return obj


def invalid_constant(value):
    raise ValueError(f"non-JSON numeric constant: {value}")


def read_rows(path, *, digest=None):
    rows = {}
    with path.open("rb") as stream:
        for number, line in enumerate(iter(lambda: stream.readline(MAX_ROW_BYTES + 1), b""), 1):
            if number > MAX_ROWS or len(line) > MAX_ROW_BYTES:
                raise ValueError(f"{path.name}:{number}: input limit exceeded")
            if digest is not None:
                digest.update(line)
            if not line.strip():
                continue
            try:
                row = json.loads(line.decode("utf-8"), object_pairs_hook=unique_object,
                                 parse_constant=invalid_constant)
            except (ValueError, RecursionError):
                raise ValueError(f"{path.name}:{number}: malformed JSON") from None
            if (not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip() or not row["id"].isprintable()
                    or row["id"].strip() != row["id"] or len(row["id"]) > 128):
                raise ValueError(f"{path.name}:{number}: missing string id")
            if row["id"] in rows:
                raise ValueError(f"{path.name}:{number}: duplicate id")
            rows[row["id"]] = row
    if not rows:
        raise ValueError(f"{path.name}: no cases")
    return rows


def read_rows_with_fingerprint(path):
    digest = hashlib.sha256()
    rows = read_rows(path, digest=digest)
    return rows, digest.hexdigest()


def evaluate(cases, baseline, candidate):
    expected = set(cases)
    mismatches = []
    for lane, rows in (("baseline", baseline), ("candidate", candidate)):
        for label, ids in (("missing", expected - set(rows)), ("unexpected", set(rows) - expected)):
            if ids:
                sample = ", ".join(repr(ident) for ident in sorted(ids)[:3])
                mismatches.append(f"{lane} {label} {len(ids)} ({sample})")
    if mismatches:
        raise ValueError("case IDs must match exactly in all three files: " + "; ".join(mismatches))
    entries = []
    for ident, case in sorted(cases.items()):
        if "critical" in case and not isinstance(case["critical"], bool):
            raise ValueError(f"{ident}: critical must be a boolean")
        required, forbidden = case.get("required", []), case.get("forbidden", [])
        for criteria in (required, forbidden):
            if not isinstance(criteria, list) or any(not isinstance(x, str) or not normalized(x) for x in criteria):
                raise ValueError(f"{ident}: criteria must be lists of nonempty phrases")
        must, must_not = {normalized(x) for x in required}, {normalized(x) for x in forbidden}
        if len(must) != len(required) or len(must_not) != len(forbidden):
            raise ValueError(f"{ident}: duplicate normalized criteria")
        if must & must_not:
            raise ValueError(f"{ident}: required and forbidden criteria conflict")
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

        entry = {"id": ident, "baseline": score(baseline[ident]), "candidate": score(candidate[ident])}
        if case.get("critical", False):
            entry["critical"] = True
        entries.append(entry)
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
