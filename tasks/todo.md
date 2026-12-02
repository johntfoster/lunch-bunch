# App Review login and reviewer access

- [x] Inspect app, deployment triggers, reviewer access and inherited feature branch.
- [x] Fix login layout, accessible errors, recoverable startup and session cleanup.
- [x] Verify 10 Node and 5 Python tests; browser layouts and isolated app flow pass.
- [x] Verify hosted unsigned Release iOS simulator build/launch; inspect screenshot artifact.
- [x] Commit/push initial feature changes without deploying production.
- [x] Restore only reviewer selectedGroup to existing verified App Review Demo; confirm read-back.
- [x] Independently rerun read-only live reviewer audit: all prerequisites pass.
- [ ] Account holder: resolve Apple missing/expired agreement (HTTP 403).
- [ ] Obtain exact rejection and verify App Store selected build after access is restored.
- [ ] Physical-device clean-install email login and native Apple/Google tests.
- [ ] Authorize and perform production/new signed-build rollout after remaining gates.
- [ ] Submit corrected build and verified review instructions to Apple when authorized.

## Evidence and scope

See `docs/app-review-login.md` for run links and exact limitations. Current code is on `fix/app-review-login-access`; main is unchanged. Reviewer selection repair is complete, not pending. No password reset, privilege change, App Store metadata edit, agreement acceptance, production deployment, TestFlight upload or submission was performed in the continuation.
