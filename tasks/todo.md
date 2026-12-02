# App Review login and reviewer access

- [x] Inspect instructions, existing reviewer/email login, native config, and deployment triggers.
- [x] Reproduce login layout and authenticated-startup failure modes.
- [x] Fix login accessibility and recoverable startup failures; add regression checks.
- [ ] Verify build/static assets and reviewer-access prerequisites without modifying production.
- [ ] Commit/push feature branch only; report evidence and outstanding device/reviewer gates.

## Scope
No production deployment, account/data mutations, App Store submission, or external messaging. `main` deploys production automatically; this work uses a feature branch. Exact rejection text and current reviewer-account configuration are pending upstream evidence.

## Verification so far

Nine isolated regression tests pass; all four Chrome layout viewports pass. Capacitor iOS sync succeeds with no tracked generated changes. Exact Apple rejection, live reviewer password/provider/member configuration, and physical-device login remain unverified. Unsigned hosted simulator verification is queued by the feature-branch push.
