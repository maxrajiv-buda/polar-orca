"""Content integrity for offline evaluation reports, not an authenticity signature."""
import json
import re

from polar_summary import read_json_bounded, MAX_REPORT_BYTES

INPUT_ROLES = ("manifest", "baseline", "candidate", "groups")
LOCK_LIMIT = 4096
SHA256 = re.compile(r"[0-9a-f]{64}")


def validate_expected_inputs(path, actual):
    """A trusted, separately retained manifest/base/groups lock is required."""
    expected = read_json_bounded(path, LOCK_LIMIT)
    required = {"manifest", "baseline", "groups"}
    if not isinstance(expected, dict) or not required <= set(expected) <= set(INPUT_ROLES):
        raise ValueError("input fingerprint file requires manifest, baseline and groups; candidate is optional")
    for role, digest in expected.items():
        if role == "groups" and digest is None:
            pass
        elif not isinstance(digest, str) or not SHA256.fullmatch(digest):
            raise ValueError(f"invalid SHA-256 for {role}")
        if digest != actual[role]:
            raise ValueError(f"input fingerprint mismatch: {role}")
    return sorted(expected)


def canonical(report):
    """Compare full JSON values including exact number/boolean types."""
    return json.dumps(report, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def verify_report(path, report):
    """Reject altered inputs, policy, scope or results even if the score agrees."""
    saved = read_json_bounded(path, MAX_REPORT_BYTES)
    if canonical(saved) != canonical(report):
        raise ValueError("saved report does not reproduce with these inputs and policy")
