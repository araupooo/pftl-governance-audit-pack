## Post-quantum extension

`pq-extension/` extends this pack with a consolidated post-quantum
governance audit of postfiatl1v2 at the new pin
`3e0eeaffd1edcbb87d14749c0d1d11904a9c031c` ("CI: cancel a pull request's
superseded runs when a newer commit is pushed (#557)",
2026-12-06T01:50:00Z): governance parameter / upgrade / treasury /
key-holder controls, release-signing controls, live verification of
the published `v0.5.0-devnet2` release, rollback / downgrade
simulations, and a 15-criterion migration table. It re-verifies this
pack's inventory at the new pin (113 checks: 112 passed, 0 failed,
1 UNTESTABLE) and does not recreate it.

Principal finding: release signing is ML-DSA-65-only and governance
authorizations are ML-DSA-65-only — there is no hybrid Ed25519 +
ML-DSA-65 design and no firmware signing in the pinned source — so
the strongest supported design is ML-DSA-only, hardened
(independent release-key holders, HSM custody, a written 2-of-3
compromise procedure, an enforced minimum-compatibility comparison
plus a protocol-version non-regression policy, branch protection on
`main`); meanwhile the
protocol-version downgrade gap is still open, both compromise
procedures break at the quorum they need, and all three release keys
are held by one person.

See `pq-extension/README.md` for the extension and
`pq-extension/index.html` for the results page.
