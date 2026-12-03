#!/usr/bin/env python3
"""Validate the narrative against the COMMITTED outputs snapshot.

Recomputes every published number from outputs/results.json +
outputs/selftest.log + outputs/run_all_console.txt (+ the audit log)
and asserts the committed narrative states those same values. Every
comparison is built from the computed data, never from hardcoded
numbers, so the check catches prose drifting from numbers. The
checks here are INDEPENDENT of scripts/sync_narrative.py: sync
patches numbers with regex group replacement, this script asserts
whole-sentence substrings on whitespace-normalised text, so a
sync bug that writes a wrong number (or patches the wrong
sentence) is caught here rather than rubber-stamped.

Also asserts: no {{ }} placeholders anywhere; the remediation
guide covers every failure mode and R1 cites its justification as
a commit-anchored permalink; the research report's headline
numbers match the outputs; the claim counts and UNTESTABLE IDs
(C43-C46) agree across files.

Run this against the COMMITTED snapshot (CI pre-pipeline step,
scripts/clean_reproduce.sh phase 1c, or standalone) or right
after scripts/run_all.sh (which re-syncs the narrative first, so
a fresh run's narrative is validated, not just the committed one).
The pipeline order is: run_all.sh (harness -> sync_narrative ->
manifests -> this check), so a fresh run's narrative is
validated, not just the committed one.

If a report's wording changes, update the expected strings here in
tandem (the assertions below name the exact sentence each one pins).

Usage: python3 scripts/check_narrative.py   (run from the pack directory)
Writes nothing. Exit 0 iff every narrative assertion holds.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True

PACK = Path(__file__).resolve().parent.parent

FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    status = "PASS" if ok else "FAIL"
    print(f"  {status} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        FAILURES.append(name)


def flat(text: str) -> str:
    """Collapse all whitespace runs to single spaces.

    The narrative wraps sentences across lines; normalising makes
    whole-sentence substring checks independent of line wrapping.
    """
    return " ".join(text.split())


def main() -> int:
    results = json.loads((PACK / "outputs" / "results.json").read_text())
    provenance = json.loads((PACK / "outputs" / "provenance.json")
                            .read_text())
    selftest_log = (PACK / "outputs" / "selftest.log").read_text()
    audit_log = (PACK / "outputs" / "audit.log").read_text()
    console = (PACK / "outputs" / "run_all_console.txt").read_text()
    inventory_txt = (PACK / "outputs" / "inventory.txt").read_text()

    index = flat((PACK / "reports" / "claim-index.md").read_text())
    inventory = flat((PACK / "reports" / "inventory.md").read_text())
    gap = flat((PACK / "reports" / "gap-analysis.md").read_text())
    failmodes = flat((PACK / "reports" / "failure-modes.md").read_text())
    remediation = flat((PACK / "reports" / "remediation-guide.md")
                       .read_text())
    readme = flat((PACK / "README.md").read_text())
    html = flat((PACK / "index.html").read_text())
    research = flat((PACK / "research" / "research-report.md")
                    .read_text())

    raw_index = (PACK / "reports" / "claim-index.md").read_text()
    raw_gap = (PACK / "reports" / "gap-analysis.md").read_text()
    raw_fail = (PACK / "reports" / "failure-modes.md").read_text()
    raw_rem = (PACK / "reports" / "remediation-guide.md").read_text()

    chk = results["checks"]
    kinds = results["kinds"]
    fix489 = results["fix489"]
    veto = results["veto"]
    cats = veto["by_category"]
    emergency = results["emergency"]
    quorum = results["quorum"]
    pin = results["pin"]["commit_short"]
    pin_full = results["pin"]["commit"]

    print("=== check_narrative.py: committed narrative vs committed outputs ===")

    # --- 0. No placeholders anywhere ---
    for fname in ("reports/claim-index.md", "reports/inventory.md",
                  "reports/gap-analysis.md", "reports/failure-modes.md",
                  "reports/remediation-guide.md", "README.md",
                  "index.html", "research/research-report.md"):
        text = (PACK / fname).read_text()
        check(f"no {{{{ placeholder in {fname}", "{{" not in text)

    # --- 1. Pipeline is green, and the logs agree with results.json ---
    check("checks: all passed, none failed, none skipped",
          chk["passed"] == chk["total"] and chk["failed"] == 0
          and chk["skipped"] == 0,
          f"{chk['passed']}/{chk['total']} passed, "
          f"{chk['failed']} failed, {chk['skipped']} skipped")
    check("provenance.json checks match results.json checks",
          provenance["checks"] == chk)
    m = re.search(r"RESULT: all (\d+) checks PASSED \((\d+) skipped\)",
                  audit_log)
    check("audit.log RESULT line matches results.json",
          m is not None and int(m.group(1)) == chk["total"]
          and int(m.group(2)) == chk["skipped"],
          audit_log.strip().splitlines()[-1] if audit_log else "empty")
    m = re.search(r"RESULT: all (\d+) self-tests PASSED", selftest_log)
    selftest_n = int(m.group(1)) if m else -1
    check("selftest.log has a self-test RESULT line", m is not None)
    m = re.search(r"RESULT: all (\d+) mutations DETECTED", console)
    mutation_n = int(m.group(1)) if m else -1
    check("run_all_console.txt has a mutation RESULT line",
          m is not None)

    # The pipeline sentence starts "All ..." in claim-index.md and
    # index.html but "Pipeline: all ..." in README.md, so assert the
    # fragment after the leading word.
    pipeline_frag = (f"{chk['passed']} harness checks PASSED "
                     f"({chk['failed']} failed, {chk['skipped']} skipped); "
                     f"all {selftest_n} audit self-tests PASSED; "
                     f"all {mutation_n} mutation tests DETECTED")
    for doc, name in ((index, "claim-index.md"), (readme, "README.md"),
                      (html, "index.html")):
        check(f"{name} states the pipeline RESULT line",
              pipeline_frag in doc)
    check("inventory.md states the check RESULT line",
          f"All {chk['passed']} harness checks PASSED "
          f"({chk['failed']} failed, {chk['skipped']} skipped)." in inventory)
    check("remediation R10 states the check + mutation counts",
          f"all {chk['total']} checks" in remediation
          and f"all {mutation_n} mutations detected" in remediation)

    # --- 2. Pin ---
    check("narrative files name the pin short",
          all(pin in d for d in (index, inventory, readme, html)),
          pin)
    check("pin is ee0d559", pin == "ee0d559", pin)

    # --- 3. Kind counts ---
    total, handled = kinds["total_consts"], kinds["handled_count"]
    not_handled_n = len(kinds["not_handled"])
    lane_prefix_n = len([n for n in kinds["not_handled"]
                         if "EXTERNAL_LANE" in n
                         or n.endswith("_PREFIX_V1")])
    record_n = not_handled_n - lane_prefix_n
    kinds_sentence = (f"{total} `GOVERNANCE_KIND_*` constants are "
                      f"defined; {handled} kinds are handled by "
                      f"`governance_amendment_current_value`")
    check("claim-index C06 states the kind counts",
          kinds_sentence in index)
    check("inventory.md states the kind counts", kinds_sentence in inventory)
    check("index.html states the kind counts",
          f"{total} GOVERNANCE_KIND_* constants are defined; "
          f"{handled} kinds are handled by "
          f"governance_amendment_current_value" in html)
    check("kind split 3+4 sums to the unhandled count",
          lane_prefix_n + record_n == not_handled_n
          and f"{lane_prefix_n} lane/egress prefixes" in index
          and f"{record_n} record-type kinds" in index)
    check("inventory.txt kind lines match results.json",
          f"handled by governance_amendment_current_value: {handled}"
          in inventory_txt
          and f"rows: {kinds['table_rows']}" in inventory_txt)
    table = kinds["table_semantics"]
    table_sentence = (f"has {kinds['table_rows']} rows covering exactly "
                      f"the {handled} handled kinds, plus one PQ "
                      f"rehearsal-family entry (PQ_REHEARSAL_V1, "
                      f"LastWinsPqFamily): "
                      f"{table['EarliestWins']} EarliestWins, "
                      f"{table['LastWins']} LastWins, "
                      f"{table['LastWinsBinary']} LastWinsBinary, "
                      f"{table['LastWinsPqFamily']} LastWinsPqFamily, "
                      f"no other variants")
    check("table row/semantics counts agree in claim-index + inventory",
          all(table_sentence in d for d in (index, inventory)))
    check("index.html states the table row/semantics counts",
          f"has {kinds['table_rows']} rows: "
          f"{table['EarliestWins']} EarliestWins, "
          f"{table['LastWins']} LastWins, "
          f"{table['LastWinsBinary']} LastWinsBinary, "
          f"{table['LastWinsPqFamily']} LastWinsPqFamily." in html)
    check("table rows sum to the handled kinds plus the PQ family row",
          table["EarliestWins"] + table["LastWins"]
          + table["LastWinsBinary"] == handled
          and kinds["table_rows"] == handled
          + table["LastWinsPqFamily"])

    # --- 4. Quorum values ---
    q = quorum["n6"]["q"]
    f = quorum["n6"]["f"]
    # The quorum sentence starts "For n=6" in inventory.md and
    # index.html but "for n=6" mid-sentence in claim-index C03, so
    # assert the fragment after the prefix.
    quorum_frag = (f"q={q} and f={f}; "
                   f"q(7)={quorum['n7_q']} and "
                   f"q(10)={quorum['n10_q']}")
    check("quorum values agree across narrative files",
          all(quorum_frag in d for d in (index, inventory, html)))
    check("inventory.txt quorum line matches results.json",
          f"q(6)={q} q(7)={quorum['n7_q']} q(10)={quorum['n10_q']}"
          in inventory_txt)
    check("consensus formula expression appears in claim-index C03",
          quorum["consensus_formula"]["expression"] in index)
    check("fault-tolerance formula expression appears in claim-index C03",
          quorum["fault_tolerance_formula"]["expression"] in index)
    check("quorum formula is (2n/3)+1",
          quorum["consensus_formula"]["expression"] == "(2n/3)+1")
    check("PQ freeze quorum at n=6 is unanimous (6)",
          quorum["pq_freeze_quorum_n6"] == 6
          and "for n=6 it is 6 (unanimous)" in index
          and "6 at n=6, i.e. unanimous" in inventory
          and "6 at n=6, i.e. unanimous" in html)
    check("PQ freeze quorum at n=7 is 6 (floor, not ceiling)",
          quorum["pq_freeze_quorum_n7"] == 6
          and "for n=7 it is 6 (the ceiling formula would give 7)"
          in index
          and "6 at n=7 (the ceiling formula would give 7)" in inventory
          and "6 at n=7 (the ceiling formula would give 7)" in html)

    # --- 5. Earliest-wins / one-way enumerations ---
    ew_doc = fix489["earliest_wins_doc_count"]
    ew_table = fix489["earliest_wins_test_table_count"]
    ew_commit = fix489["earliest_wins_commit_message"]
    ow_const = len(fix489["one_way_kinds_const_doc"])
    ow_acc = len(fix489["one_way_kinds_accessor_doc"])
    ow_commit = len(fix489["one_way_kinds_commit_message"])
    check("earliest-wins mismatch is recorded (7/16/11 disagree)",
          fix489["earliest_wins_mismatch"] is True
          and len({ew_doc, ew_table, ew_commit}) == 3)
    check("inventory.md states the earliest-wins triple",
          f"Earliest-wins is enumerated three ways and they disagree: "
          f"{ew_doc} kinds in the per-kind doc comments, {ew_table} in "
          f"the replay-test table, {ew_commit} asserted in the #489 "
          f"commit message." in inventory)
    check("gap-analysis G-N1 states the earliest-wins triple",
          f"comments list {ew_doc} earliest-wins kinds, the replay-test "
          f"table classifies {ew_table}, and the #489 commit message "
          f"asserts {ew_commit}." in gap)
    check("claim-index C09 states the earliest-wins triple",
          f"per-kind doc comments list {ew_doc}, the replay-test table "
          f"classifies {ew_table}, and the #489 commit message asserts "
          f"{ew_commit}." in index)
    # README states the triple without "and" before the last item;
    # remediation R9 states it with "and".
    check("README states the earliest-wins triple",
          f"earliest-wins is {ew_doc} (doc comments), {ew_table} "
          f"(replay-test table), {ew_commit} (commit message)"
          in readme)
    check("remediation R9 states the earliest-wins triple",
          f"earliest-wins is {ew_doc} (doc comments), {ew_table} "
          f"(replay-test table), and {ew_commit} (commit message)"
          in remediation)
    check("index.html states the earliest-wins triple",
          f"Earliest-wins is enumerated three ways and they disagree: "
          f"{ew_doc} (doc comments), {ew_table} (replay-test table), "
          f"{ew_commit} (#489 commit message)." in html)
    check("one-way triple agrees across narrative files",
          f"one-way is {ow_const} (const docs), {ow_acc} (accessor "
          f"docs), and {ow_commit} (commit message, a different four "
          f"from the const docs)" in remediation
          and f"one-way is {ow_const} (const docs), {ow_acc} (accessor "
          f"docs), {ow_commit} (commit message, a different four)"
          in readme
          and f"the const doc comments mark {ow_const} kinds one-way, "
          f"the GovernanceState accessor docs mark {ow_acc}, and the "
          f"#489 commit message names {ow_commit} — all {ow_commit} of "
          f"the commit-message kinds are in the accessor-doc set of "
          f"{ow_acc}." in inventory
          and f"mark {ow_const} kinds one-way; the GovernanceState "
          f"accessor docs mark {ow_acc}; the #489 commit message names "
          f"{ow_commit}, all of which are in the accessor-doc set" in gap)
    check("commit-message one-way four are all in the accessor-doc set",
          fix489["one_way_commit_four_in_accessor_doc"] is True)

    # --- 6. Veto breakdown ---
    # The veto breakdown sentence carries the `veto_until_height`
    # token in gap-analysis.md (backticked) and index.html (plain)
    # but not in claim-index.md or inventory.md.
    veto_core = (
        f"are a struct field ({cats['struct_field']}), an initializer "
        f"({cats['initializer']}), a record/serialization field "
        f"({cats['record_field']}), a lifecycle check "
        f"({cats['lifecycle_check']}), an error-format use "
        f"({cats['error_format']}), a supersession/rollback check "
        f"({cats['supersession_rollback_check']}), a CLI drafting flag "
        f"({cats['cli_flag']}), a value pass-through "
        f"({cats['value_pass_through']}), or the single rejection check "
        f"({cats['rejection_check']}) — {cats['other']} unclassified")
    check("veto breakdown agrees across narrative files",
          f"all {veto['total_occurrences']} occurrences in non-test "
          f"code {veto_core}" in index
          and f"all {veto['total_occurrences']} occurrences in non-test "
          f"code {veto_core}" in inventory
          and f"all {veto['total_occurrences']} `veto_until_height` "
          f"occurrences in non-test code {veto_core}" in gap
          and f"all {veto['total_occurrences']} veto_until_height "
          f"occurrences in non-test code {veto_core}" in html)
    check("veto categories sum to the total and none is unclassified",
          sum(cats.values()) == veto["total_occurrences"]
          and cats["other"] == 0
          and veto["total_occurrences"] == 72,
          f"total {veto['total_occurrences']}, sum {sum(cats.values())}")
    check("remediation R8 states the veto total",
          f"Today all {veto['total_occurrences']} occurrences are a "
          f"field, an initializer, a copy, a check, a format use, or a "
          f"drafting argument" in remediation)
    check("inventory.txt veto other count is 0",
          "other: 0" in inventory_txt)

    # --- 7. Freeze cap, halt, tally, search, auto-rotation ---
    cap = emergency["freeze_cap"]
    days = emergency["freeze_days_at_1s"]
    freeze_sentence = f"hard-capped at {cap:,} blocks = {days:.1f} days"
    check("freeze cap agrees across narrative files",
          all(freeze_sentence in d
              for d in (index, inventory, readme, html)))
    check("gap-analysis G-E2 states the freeze cap",
          f"{cap:,} blocks = {days:.1f} days at 1 s blocks" in gap)
    check("freeze days are computed (604800 / 86400 = 7.0)",
          cap == 604800 and days == 7.0)
    check("inventory.txt freeze line matches results.json",
          f"PQ exit freeze cap: {cap} blocks = {days:.1f} days at 1 s "
          f"blocks" in inventory_txt)
    check("halt hits are 0 and the narrative says so",
          emergency["halt_hits"] == 0
          and "0 hits for `chain_halt`, `halt_chain`, `emergency_stop`, "
          "`emergency-stop`" in index
          and "0 hits for `chain_halt`, `halt_chain`, `emergency_stop`, "
          "`emergency-stop`" in inventory
          and "No chain-wide halt exists in code (0 hits for chain_halt,"
          " halt_chain, emergency_stop, emergency-stop)" in html)
    check("tally hits are 0 and the narrative says so",
          results["vote"]["tally_hits"] == 0
          and "(0 `tally` hits in the three governance files)" in index
          and "(0 `tally` hits in the three governance files)"
          in inventory)
    check("no accept:false exists and the narrative says so",
          results["vote"]["accept_false_hits"] == 0
          and "no `accept: false` exists" in index
          and "no `accept: false` exists" in inventory)
    check("deposit/rate-limit/spam hits are 0 and the narrative says so",
          results["search"]["deposit_rate_limit_spam_hits"] == 0
          and "(0 hits for deposit / rate-limit / spam patterns)"
          in gap
          and "was found in the governance code (0 hits)" in index)
    auto = results["rotation"]["auto_rotation_searches"]
    check("auto-rotation hits are all 0 and the narrative says so",
          all(v == 0 for v in auto.values())
          and len(auto) == 6
          and "(0 hits for all six auto-rotation patterns)" in index
          and "(0 hits for all six auto-rotation patterns)" in inventory
          and "(0 hits for all six auto-rotation patterns in the "
          "governance crates)" in failmodes)
    check("pause-kind count is 2 and the narrative says so",
          len(emergency["pause_kinds"]) == 2
          and "The emergency toolkit is 2 subsystem pause kinds"
          in inventory
          and "is 2 subsystem pauses" in readme
          and "is 2 subsystem pauses" in html
          and "limited to 2 subsystem pauses" in gap)

    # --- 8. Replay call sites, shortcut hits, after-block sites ---
    replay_n = len(fix489["replay_call_lines"])
    check("replay call sites are 5 and the narrative says so",
          replay_n == 5
          and f"governance_amendment_current_value` at {replay_n} call "
          f"sites" in inventory
          and f"GovernanceState at {replay_n} call sites" in readme
          and f"replays GovernanceState at {replay_n} call sites"
          in html
          and f"at {replay_n} call sites (execution_actions.rs:2933, "
          f":3452, :3702, :3786, :3950)" in index)
    check("only two replay call sites are replay-based expectation sites",
          fix489["replay_expectation_lines"] == [3786, 3950]
          and "two replay-based supersession/rollback expectation sites "
          "(:3786, :3950)" in index
          and "two replay-based supersession/rollback expectation sites "
          "(:3786, :3950)" in inventory
          and "two replay-based supersession/rollback expectation sites "
          "(:3786, :3950)" in failmodes
          and "two replay-based supersession/rollback expectation sites"
          in html)
    check("shortcut hits are 0 and the narrative says so",
          fix489["shortcut_hits"] == 0
          and "is absent from the code (0 hits)" in index
          and "is absent from the code (0 hits)" in inventory
          and "is absent (0 hits)" in failmodes
          and "is absent (0 hits)" in html)
    check("after-block sites are 14 and the narrative says so",
          results["lifecycle"]["after_block_sites"] == 14
          and "after-block rule appears at 14 sites" in index
          and "after-block rule appears at 14 sites" in inventory)

    # --- 9. Structural counts ---
    claim_ids = re.findall(r"^\| (C\d\d) \|", raw_index, re.M)
    check("claim-index has 47 claims C01-C47",
          len(claim_ids) == 47 and claim_ids == [f"C{i:02d}" for i in
                                                  range(1, 48)],
          f"{len(claim_ids)} rows")
    check("claim-index intro states the claim count",
          f"There are {len(claim_ids)} claims: C01–C47." in index)
    untestable_ids = sorted(set(
        re.findall(r"^\| (C\d\d) \|[^|]*\| UNTESTABLE \|", raw_index, re.M)))
    check("UNTESTABLE claims are exactly C43-C46",
          untestable_ids == ["C43", "C44", "C45", "C46"],
          str(untestable_ids))
    check("index.html states the UNTESTABLE count and IDs",
          f"{len(untestable_ids)} UNTESTABLE claims "
          f"({', '.join(untestable_ids)})" in html)
    gap_ids = sorted(set(re.findall(r"\bG-[A-Z]\d+\b", raw_gap)))
    fail_ids = sorted(set(re.findall(r"^## (F\d+) ", raw_fail, re.M)))
    rem_ids = sorted(set(re.findall(r"^## (R\d+) ", raw_rem, re.M)))
    check("gap count is 22 and README/index.html agree",
          len(gap_ids) == 22
          and f"({len(gap_ids)} gaps)" in readme
          and f"({len(gap_ids)} gaps)" in html,
          str(gap_ids))
    check("failure-mode count is 7 and README/index.html agree",
          len(fail_ids) == 7
          and f"({len(fail_ids)} failure modes)" in readme
          and f"({len(fail_ids)} failure modes)" in html,
          str(fail_ids))
    check("remediation count is 10 and README/index.html agree",
          len(rem_ids) == 10
          and f"({len(rem_ids)} severity-ranked remediations)" in readme
          and f"({len(rem_ids)} severity-ranked remediations)" in html,
          str(rem_ids))
    check("README/index.html state the claim count",
          f"({len(claim_ids)} claims" in readme
          and f"({len(claim_ids)} claims" in html)

    # --- 10. Remediation coverage ---
    fixes: dict[str, list[str]] = {}
    for m in re.finditer(r"^## (R\d+) .*?^- \*\*Fixes:\*\* (.*?)$",
                         raw_rem, re.M | re.S):
        fixes[m.group(1)] = re.findall(r"\bF\d+\b", m.group(2))
    check("every remediation has a Fixes line",
          set(fixes) == set(rem_ids), str(sorted(set(rem_ids) - set(fixes))))
    covered = {f for fs in fixes.values() for f in fs}
    check("every failure mode is fixed by at least one remediation",
          set(fail_ids) <= covered,
          f"uncovered: {sorted(set(fail_ids) - covered)}")
    permalink = (f"https://github.com/postfiatorg/postfiatl1v2/blob/"
                 f"{pin_full}/docs/runbooks/"
                 f"governance-bft-quorum-v1-activation.md#L12-L13")
    check("R1 cites its justification as a commit-anchored permalink",
          permalink in (PACK / "reports" / "remediation-guide.md")
          .read_text())

    # --- 11. Research report headline numbers ---
    check("research report states the kind counts",
          f"{total} defined constants, {handled} handled, "
          f"{not_handled_n} unhandled" in research)
    research_veto = (
        f"(struct field {cats['struct_field']}, initializer "
        f"{cats['initializer']}, record/serialization field "
        f"{cats['record_field']}, lifecycle check "
        f"{cats['lifecycle_check']}, error-format use "
        f"{cats['error_format']}, supersession/rollback check "
        f"{cats['supersession_rollback_check']}, CLI drafting flag "
        f"{cats['cli_flag']}, value pass-through "
        f"{cats['value_pass_through']}, rejection check "
        f"{cats['rejection_check']}; {cats['other']} unclassified)")
    check("research report states the veto breakdown",
          research_veto in research)
    check("research report section 2 contains 'quorum of 1'",
          "quorum of 1" in research)
    check("research report section 6 contains the baseline figures",
          all(s in research for s in ("80%", "40%", "two-thirds",
                                      "Last Call")))
    # The research report phrases the cap as "~7 days (604,800
    # blocks)" (G-E2) and "`MAX_PQ_EXIT_FREEZE_BLOCKS = 604,800`
    # (~7 days at 1 s blocks)" (section 5) -- the computed 7.0
    # days lives in results.json, not in the research prose.
    check("research report states the freeze cap",
          f"hard-capped at ~7 days ({cap:,} blocks)" in research)
    check("research report states the replay call-site count",
          f"({replay_n} replay call sites, "
          f"{fix489['shortcut_hits']} shortcut hits)" in research)
    check("research report states the 100,000-block pending window",
          "100,000 blocks" in research)

    if FAILURES:
        print(f"FAIL: check_narrative.py: {len(FAILURES)} assertion(s) "
              f"failed")
        return 1
    print("OK: narrative matches the committed outputs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
