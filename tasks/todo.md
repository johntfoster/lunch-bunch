# App Review login and reviewer access

- [x] Inspect app, deployment triggers, reviewer access and inherited feature branch.
- [x] Fix login layout, accessible errors, recoverable startup and session cleanup.
- [x] Verify 10 Node and 5 Python tests; browser layouts and isolated app flow pass.
- [x] Verify hosted unsigned Release iOS simulator build/launch; inspect screenshot artifact.
- [x] Commit/push initial feature changes without deploying production.
- [x] Restore only reviewer selectedGroup to existing verified App Review Demo; confirm read-back.
- [x] Independently rerun read-only live reviewer audit: all prerequisites pass.
- [x] Account holder resolved updated Apple agreement; read-only API inspection succeeds.
- [x] Obtain exact 2.1(a) rejection and verify selected build 85 predates fixes.
- [x] Signed TestFlight build 87 archive/export/upload succeeds; Apple processing VALID.
- [ ] Validate clean-install device behavior for build 87.
- [ ] Physical-device clean-install email login and native Apple/Google tests.
- [ ] Authorize and perform production/new signed-build rollout after remaining gates.
- [ ] Submit corrected build and verified review instructions to Apple when authorized.

## Evidence and scope

See `docs/app-review-login.md` for run links and exact limitations. Current code is on `fix/app-review-login-access`; main is unchanged. Reviewer selection repair is complete, not pending. No password reset, privilege change, App Store metadata edit, agreement acceptance, production deployment, TestFlight upload or submission was performed in the continuation.

- [x] Complete build 87 export-compliance prompt; TestFlight availability email received.
- [ ] Before April 2027: migrate CI runner/Xcode to iOS 27 SDK and update SDK verification (ITMS-90725).


## Two-role demo follow-up

- [x] Existing manager retained as sole manager of populated App Review Demo.
- [x] Distinct email/password member created and pre-approved using manager credentials.
- [x] Independent read-only authentication/selection/membership/role/pending-state checks pass for both accounts.
- [x] Private App Review notes updated and verified with manager/member instructions and both credentials.
- [x] Protected full-app live-browser role/login/logout/relogin verification passes for both accounts (46982814409).
- [ ] Physical-device iPhone/iPad validation remains required; no App Review reply/submission sent.

- [ ] Separately harden approval enforcement: repository `firestore.rules` currently permits any authenticated user to create member documents. Manager-written demo provisioning does not exercise that permissive path; deployed rules were not inspected or changed here.
