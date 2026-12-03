#!/usr/bin/env python3
"""Mutation tests: deliberately broken source must FAIL the checks.

Each test mutates ONE file in a fixture copy of the pinned source
(only the files the harness reads: crates/ plus the docs files in
audit/parameters.py SOURCE_FILES), then runs the harness in a FRESH
process against the mutated fixture and asserts the harness exits
non-zero with the expected check in its FAILED list. A mutation the
checks do not catch means the fail-closed wiring is broken, and
this script exits non-zero.

Why a fixture copy: the harness reads the source read-only, so a
mutation must land in a copy. The fixture lives in a temp directory
(tempfile.mkdtemp, deleted afterwards) and is never inside the
pack. The harness is run as a subprocess (fresh interpreter, no
shared in-memory state), so a check cannot agree with itself.

Mutations (each targets one check in audit/run_audit.py):
  1. quorum_formula_wrong -- bft_quorum_threshold (2n/3)+1 -> (2n/2)+1.
     Must trip quorum/consensus-formula.
  2. freeze_cap_wrong -- MAX_PQ_EXIT_FREEZE_BLOCKS 604_800 -> 604_801.
     Must trip emergency/freeze-cap.
  3. veto_window_broken -- the veto rejection pattern
     `block_height <= amendment.veto_until_height` is altered, so
     the lifecycle rejection check cannot find it.
     Must trip lifecycle/veto-window.
  4. one_way_marker_removed -- the "one-way" marker is removed from
     the fastpay_fee_v1 accessor doc, so the #489 commit-message
     four are no longer all marked one-way in the accessor docs.
     Must trip fix489/one-way-four.
  5. replay_table_row_deleted -- one row is deleted from the
     replay-test classification table, so it no longer has 33 rows
     covering exactly the 32 handled kinds.
     Must trip kinds/table-size.
  6. halt_pattern_added -- an `emergency_stop` comment is added to
     a governance file, so the no-chain-halt search finds a hit.
     Must trip emergency/no-halt.
  7. tally_added -- a `tally` comment is added to a governance
     file, so the no-vote-tally search finds a hit.
     Must trip vote/no-tally.
  8. freeze_days_expected_wrong (fresh process, parameters.py) --
     the EXPECTED freeze length in a COPY of audit/parameters.py is
     changed to 7.1 days and the harness is run against the REAL
     (unmutated) source. Must trip emergency/freeze-days. This
     proves the check compares the source-measured cap (604,800
     blocks = 7.0 days at 1 s blocks) against the table instead of
     agreeing with itself.

Usage: python3 scripts/mutation_tests.py   (run from the pack directory)
Writes nothing into the pack; every run is in a temp directory.
Exit 0 iff every mutation is detected (the harness fails with the
expected marker); exit 1 otherwise.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

PACK = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PACK / "audit"))
import parameters as P  # noqa: E402

PIN = P.PIN
HARNESS = PACK / "audit" / "run_audit.py"


def resolve_source() -> Path:
    """Same resolution as scripts/run_all.sh (no cloning here)."""
    env = os.environ.get("GOV_SOURCE_DIR")
    if env and Path(env).is_dir():
        return Path(env)
    if (PACK / ".source" / "postfiatl1v2").is_dir():
        return PACK / ".source" / "postfiatl1v2"
    if Path("/tmp/pftl1v2").is_dir():
        return Path("/tmp/pftl1v2")
    raise SystemExit(
        "mutation_tests.py: no pinned postfiatl1v2 checkout found; "
        "set GOV_SOURCE_DIR or place a checkout at .source/postfiatl1v2 "
        "or /tmp/pftl1v2 (see scripts/run_all.sh)")


def build_fixture(source: Path) -> Path:
    """Copy only what the harness reads: the SOURCE_FILES plus all
    of crates/types/src (the kinds/total-consts check counts
    GOVERNANCE_KIND_* constants across that whole directory, so a
    SOURCE_FILES-only fixture would undercount and fail the
    baseline). The harness's SOURCE_FILES check and its
    crates/-scoped greps are all satisfied by this set. Small by
    design (~3 MB): /tmp is a 512 MB tmpfs shared with the pinned
    checkout, so a full crates/ copy does not fit next to it."""
    tmp = Path(tempfile.mkdtemp(prefix="gov-audit-mut-fixture-"))
    shutil.copytree(source / "crates" / "types" / "src",
                    tmp / "crates" / "types" / "src",
                    ignore=shutil.ignore_patterns("__pycache__"))
    for rel in P.SOURCE_FILES:
        src_file = source / rel
        dst_file = tmp / rel
        dst_file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_file, dst_file)
    missing = [rel for rel in P.SOURCE_FILES
               if not (tmp / rel).is_file()]
    assert not missing, f"fixture missing source files: {missing}"
    return tmp


def run_baseline(fixture: Path) -> bool:
    """The unmutated fixture must pass the harness (pin/head is
    skipped there — no .git — and nothing else may fail). A
    baseline failure means the fixture is incomplete, not that a
    mutation was detected."""
    code, out = run_harness_fresh(fixture)
    failed = re.findall(r"CHECK (\S+) FAIL", out)
    skipped = re.findall(r"CHECK (\S+) SKIP", out)
    ok = (code == 0 and not failed and skipped == ["pin/head"])
    print(f"  baseline (unmutated fixture): harness exit {code}; "
          f"failed: {failed if failed else '(none)'}; "
          f"skipped: {skipped}")
    return ok


def run_harness_fresh(source_dir: Path, audit_dir: Path | None = None) -> tuple[int, str]:
    """Run the harness in a fresh interpreter. audit_dir, when
    given, is a copy of audit/ to run instead of the pack's own
    (used by the parameters-mutation test). Returns (exit code,
    combined output)."""
    harness = (audit_dir / "run_audit.py") if audit_dir else HARNESS
    out_dir = Path(tempfile.mkdtemp(prefix="gov-audit-mut-out-"))
    try:
        proc = subprocess.run(
            [sys.executable, str(harness),
             "--source-dir", str(source_dir),
             "--out-dir", str(out_dir)],
            capture_output=True, text=True,
            env={"PATH": "/usr/bin:/bin",
                 "PYTHONDONTWRITEBYTECODE": "1",
                 "PYTHONHASHSEED": "0"})
        return proc.returncode, proc.stdout + proc.stderr
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)


def _test(fixture: Path, name: str, marker: str, mutate) -> bool:
    """Apply `mutate` to the fixture, run the harness fresh, restore;
    return True iff the mutation was detected with the expected
    marker."""
    saved = mutate(fixture)
    try:
        code, out = run_harness_fresh(fixture)
    finally:
        saved()
    failed = re.findall(r"CHECK (\S+) FAIL", out)
    detected = (code != 0) and (marker in failed)
    print(f"  {'DETECTED' if detected else 'NOT DETECTED'} {name}: "
          f"harness exit {code}; failed checks: "
          f"{failed if failed else '(none)'} "
          f"(expected marker: {marker})")
    return detected


def _replace_once(path: Path, old: str, new: str):
    text = path.read_text()
    assert old in text, f"mutation anchor not found in {path}: {old!r}"
    assert text.count(old) == 1, (
        f"mutation anchor not unique in {path}: {old!r} "
        f"({text.count(old)} occurrences)")
    path.write_text(text.replace(old, new, 1))

    def restore():
        path.write_text(text)
    return restore


def _quorum_formula_wrong(fixture: Path):
    return _replace_once(
        fixture / "crates/ordering_fast/src/lib.rs",
        "Ok((doubled / 3) + 1)",
        "Ok((doubled / 2) + 1)")


def _freeze_cap_wrong(fixture: Path):
    return _replace_once(
        fixture / "crates/types/src/shielded_bridge_governance.rs",
        "pub const MAX_PQ_EXIT_FREEZE_BLOCKS: u64 = 604_800;",
        "pub const MAX_PQ_EXIT_FREEZE_BLOCKS: u64 = 604_801;")


def _veto_window_broken(fixture: Path):
    # Change the comparison operator, not the identifier: the
    # harness searches for the literal pattern
    # `block_height <= amendment.veto_until_height`, so appending
    # to the identifier would still match as a regex prefix and
    # the mutation would not be detected.
    return _replace_once(
        fixture / "crates/node/src/execution_actions.rs",
        "if amendment.veto_until_height > 0 && block_height <= "
        "amendment.veto_until_height {",
        "if amendment.veto_until_height > 0 && block_height < "
        "amendment.veto_until_height {")


def _one_way_marker_removed(fixture: Path):
    return _replace_once(
        fixture / "crates/types/src/shielded_bridge_governance.rs",
        "/// Execution gate for Train A FastPay fee & owned-object "
        "spam guard; one-way.",
        "/// Execution gate for Train A FastPay fee & owned-object "
        "spam guard; reversible.")


def _replay_table_row_deleted(fixture: Path):
    path = (fixture / "crates/node/src/tests"
            / "governance_amendment_replay_tests.rs")
    text = path.read_text()
    m = re.search(
        r"        \(GOVERNANCE_KIND_[A-Z_0-9]+, "
        r"KindSemantics::(?:EarliestWins|LastWins|LastWinsBinary)\),\n",
        text)
    assert m, "no replay-table row found to delete"
    path.write_text(text[:m.start()] + text[m.end():])

    def restore():
        path.write_text(text)
    return restore


def _halt_pattern_added(fixture: Path):
    path = fixture / "crates/node/src/governance.rs"
    text = path.read_text()
    path.write_text(text + "\n// emergency_stop: mutation-test hook\n")

    def restore():
        path.write_text(text)
    return restore


def _tally_added(fixture: Path):
    path = fixture / "crates/node/src/governance.rs"
    text = path.read_text()
    path.write_text(text + "\n// tally: mutation-test hook\n")

    def restore():
        path.write_text(text)
    return restore


def _fresh_process_parameters_test() -> bool:
    """Test 8: change the EXPECTED freeze length in a COPY of audit/
    and run the harness against the REAL (unmutated) source in a
    fresh interpreter. The check must fail: it compares the
    source-measured cap (604,800 blocks = 7.0 days at 1 s blocks)
    against the table, so a wrong table cannot agree with the
    source."""
    tmp = Path(tempfile.mkdtemp(prefix="gov-audit-mut-params-"))
    try:
        shutil.copytree(PACK / "audit", tmp / "audit",
                        ignore=shutil.ignore_patterns("__pycache__"))
        params = tmp / "audit" / "parameters.py"
        text = params.read_text()
        old = '"freeze_days_at_1s": 7.0'
        assert old in text, "freeze-days expectation not found in copy"
        params.write_text(text.replace(old,
                                       '"freeze_days_at_1s": 7.1', 1))
        code, out = run_harness_fresh(resolve_source(),
                                      audit_dir=tmp / "audit")
        failed = re.findall(r"CHECK (\S+) FAIL", out)
        detected = (code != 0) and ("emergency/freeze-days" in failed)
        print(f"  {'DETECTED' if detected else 'NOT DETECTED'} "
              f"freeze_days_expected_wrong (EXPECTED 7.0 -> 7.1 days): "
              f"harness exit {code}; failed checks: "
              f"{failed if failed else '(none)'} "
              f"(expected marker: emergency/freeze-days)")
        if not detected:
            print("  fresh-process output (tail):")
            print("\n".join(out.strip().splitlines()[-8:]))
        return detected
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    print("=== mutation tests (broken source must FAIL) ===")
    source = resolve_source()
    fixture = build_fixture(source)
    try:
        if not run_baseline(fixture):
            print("RESULT: FAIL — baseline failed; the fixture is "
                  "incomplete, so no mutation result is meaningful")
            return 1
        tests = [
            ("quorum_formula_wrong ((2n/3)+1 -> (2n/2)+1)",
             "quorum/consensus-formula", _quorum_formula_wrong),
            ("freeze_cap_wrong (604_800 -> 604_801)",
             "emergency/freeze-cap", _freeze_cap_wrong),
            ("veto_window_broken (rejection pattern altered)",
             "lifecycle/veto-window", _veto_window_broken),
            ("one_way_marker_removed (fastpay_fee accessor doc)",
             "fix489/one-way-four", _one_way_marker_removed),
            ("replay_table_row_deleted (33 -> 32 rows)",
             "kinds/table-size", _replay_table_row_deleted),
            ("halt_pattern_added (emergency_stop comment)",
             "emergency/no-halt", _halt_pattern_added),
            ("tally_added (tally comment)",
             "vote/no-tally", _tally_added),
        ]
        results = []
        for name, marker, mutate in tests:
            results.append(_test(fixture, name, marker, mutate))
    finally:
        shutil.rmtree(fixture, ignore_errors=True)
    # Test 8 does not fit the _test() shape (parameters mutation,
    # real source) and runs separately.
    results.append(_fresh_process_parameters_test())
    print("")
    if all(results):
        print(f"RESULT: all {len(results)} mutations DETECTED")
        return 0
    print(f"RESULT: FAIL — {results.count(False)} of {len(results)} "
          "mutations NOT detected")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
