# Login and App Review verification

## Confirmed code defects addressed

- Expanding email sign-in in a short viewport centered overflowing content above the scroll origin. In a 375×400 Chromium viewport the original logo top was −65.5 px. Login now uses a non-shrinking, safely centered scrollable content wrapper with safe-area padding.
- Successful Firebase authentication did not mean successful app startup: rejected profile writes/reads escaped the async auth observer, and offline writes could wait indefinitely. Startup now has a visible account-opening state, bounded operations, Retry and Sign Out. Stale callbacks are ignored after auth changes.
- A transient saved-group fetch failure cleared the selected group. Only confirmed stale membership now clears that preference; connectivity/permission failures preserve it for retry.
- Auth changes/retries/sign-out now cancel existing group listeners and the voting-status interval so old sessions do not keep updating the next login.
- Older groups without `settings` triggered a manager-only Firestore update even for ordinary members. Settings initialization now runs only for managers.
- Email failures disappeared in a toast and all failures claimed bad credentials. Persistent accessible feedback now distinguishes network, throttling, disabled-provider/account and invalid-credential failures. Native form submission supports keyboard Enter without duplicate requests.

These are verified defects, not a claim that any one is Apple's exact rejection cause. Exact rejection text is required to close that attribution.

## Local checks

```sh
npm ci
npm test
CHROME_PATH=/usr/bin/google-chrome npm run test:login-layout
npx cap sync ios
```

The browser check strips JavaScript/external fonts for layout checks at 320×568, 375×400, 667×375 and 1024×768; it also runs actual email keyboard submission with network-failure feedback. A separate full-app run replaces the Firebase SDK with an isolated fixture, then verifies reviewer voting, sign-out, profile failure and retry with no page errors. The fixture never contacts Firebase and accepts only artificial test credentials. The Node tests execute the actual auth/startup functions with isolated Firebase/DOM fakes; they do not prove a live reviewer password works. `playwright-core` is locked in package.json/package-lock.json; browser binaries are supplied separately, not installed in the app.

The `Verify login (no distribution)` workflow runs these checks and an unsigned Release iOS simulator build/launch with short-retention screenshot/app/log artifacts. It never reads signing keys, uploads to TestFlight, or submits to review. `main` and `dev` pushes have deployment side effects in existing workflows; keep this work on its feature branch until a specific production deployment is authorized.

## Reviewer-access acceptance gate (protected live configuration)

Before claiming review-ready, independently verify all of the following using the exact submitted build and App Store Connect credentials entry:

1. Firebase project's Email/Password provider is enabled; the reviewer user is not disabled and actually has a password provider. A Gmail address is **not** proof the Google social-login route is appropriate.
2. The protected `ASC_REVIEWER_PASSWORD` value matches the dedicated review account. Never copy it into Git, screenshots, logs or this document.
3. The user's Firestore `selectedGroup` points to the demo group, the user UID has a member document, and the email has manager access if the review notes promise it. The account must not wait for approval or a real purchase.
4. From a clean install, choose **Sign in with Email** and verify the demo group's voting, results, history and manager settings. Also verify invalid-password, offline/retry, sign-out/re-login and a small-screen keyboard flow.
5. Verify Apple's selected build includes the email-login UI and these fixes. Hosting changes alone do not update the bundled Capacitor iOS app. Simulator startup is not proof of Apple/Google native-provider sign-in on a physical device.
6. Keep notes accurate: current script promises voting closes at **11:59 PM America/Chicago**, not unrestricted 24-hour voting. Verify the demo settings and membership; do not add an authentication bypass.

No live account, App Store metadata, production deployment, purchase or submission is performed by these checks. Read-only inspection and successful auth may still cause the running app's normal profile/push writes; do not use a real account for isolated regression checks.

## Protected reviewer audit CLI

`scripts/verify_reviewer_access.py` uses only Python's standard library. With `ASC_REVIEWER_PASSWORD` injected by an authorized protected environment, run:

```sh
python3 scripts/verify_reviewer_access.py
```

Optional `ASC_REVIEWER_EMAIL` overrides the existing dedicated review address. Do not put either credential on the command line. The tool performs password authentication, then GETs the reviewer's profile, selected demo group, and member document under that user's permissions. It prints booleans only, never tokens/passwords, and fails if the group is not the promised App Review Demo or lacks membership/manager access, restaurants, active status, or the voting settings promised in review notes. It makes no Firestore writes or account-configuration changes. Authentication itself has Firebase's normal sign-in bookkeeping effects. It does not prove voting writes, App Store selected-build correctness, native provider login, or physical-device behavior.

Run its isolated tests without credentials/network:

```sh
python3 -m unittest discover -s tests -p test_reviewer_access.py
```

## Observed live configuration mismatch (2026-12-02)

The existing protected GitHub reviewer password successfully authenticated. Reviewer profile/group/member reads succeeded. The selected group was active with restaurants, but it was **not** the group promised in review notes, and the reviewer was not a manager there. Its close time did not match the notes.

Read-only discovery found exactly one **App Review Demo** group. The reviewer already has both membership and manager access there; the demo is active, has restaurants and matches 23:59 America/Chicago. The precise remaining live repair is the reviewer's `users/{uid}.selectedGroup` preference, not a password reset or privilege change.

Evidence:

- Initial acceptance failure: https://github.com/johntfoster/lunch-bunch/actions/runs/46964906735
- Read-only discovery: https://github.com/johntfoster/lunch-bunch/actions/runs/46965149628

No repair was applied during the initial investigation (superseded by the continuation below). The assigned write scope explicitly excluded live account/data changes. After specific authorization, the audit tool's **opt-in** `--restore-demo-selection` flag is a concrete one-field repair: it rechecks unique demo identity, current membership/manager status, active state, restaurants and promised settings, PATCHes only `selectedGroup` with an update mask, then confirms by GET. It refuses an incomplete/ambiguous demo. Five isolated tests cover default no-write behavior, exact one-field update, read-back and refusal without writes.

The hosted workflow's manual `restore_demo_selection` input defaults to **false**. Push-triggered runs always remain read-only. Do not enable the restore input without authorization. This opt-in operation changes the preference only: no password/provider, group membership, manager list, subscription, voting settings, App Store metadata or review submission is changed.


## Continuation: reviewer configuration repaired (2026-12-02)

Following the owner's instruction to continue fixing the app/reviewer access, the guarded one-field repair was applied on the feature branch. Only the reviewer profile's `selectedGroup` was updated to the already-existing, verified App Review Demo. The protected existing credential was used without disclosure; no password, membership, manager, subscription, or group settings changed.

- Repair and read-back succeeded: https://github.com/johntfoster/lunch-bunch/actions/runs/46975339586
- A separate subsequent **read-only** audit passed every prerequisite: https://github.com/johntfoster/lunch-bunch/actions/runs/46975459994
- Independently confirmed successful browser and unsigned Release simulator checks: https://github.com/johntfoster/lunch-bunch/actions/runs/46963922941
- Downloaded simulator/layout artifacts and visually inspected the simulator login screenshot: Apple, Google and Email controls and sign-in help are visible within the screen. This is not an expanded-keyboard or physical-device authentication test.
- Reran 10 Node regression tests and 5 isolated Python tests locally: all pass. Verified no app/native/backend/config changes between verified source `9109969` and inherited feature HEAD `8967fa1`.

### Current Apple-side blocker

Read-only App Store Connect inspection failed before returning versions or selected builds:
https://github.com/johntfoster/lunch-bunch/actions/runs/46975412312

Apple returned HTTP 403 with `FORBIDDEN.REQUIRED_AGREEMENTS_MISSING_OR_EXPIRED`: a required agreement is missing/expired, with a `/business` link. The account holder must inspect and accept the applicable agreement in App Store Connect Business and/or Apple Developer. No agreement was accepted by the agent. The precise agreement is not identified by this API response. This proves an API-access blocker, **not** the cause of the original review rejection.

After the agreement issue is resolved, rerun the existing App Store Connect workflow with `action=inspect` (never `resubmit` merely for inspection), obtain the exact rejection and selected-build evidence, then complete clean-install physical-device tests. Production deployment, signed TestFlight distribution and review submission have not been performed in this continuation.


### Authenticated browser agreement evidence

The owner logged in to the Hamilton relay browser. App Store Connect Business explicitly identifies the **updated Apple Developer Program License Agreement** as requiring Account Holder review and acceptance at https://developer.apple.com/account before updating/submitting apps. Paid Apps Agreement is Active; Free Apps Agreement is Active (New Agreement Available). No agreement was accepted by the agent. This narrows the earlier generic API error to an actionable account-holder requirement.


## Exact App Review evidence recovered (2026-12-02)

Authenticated browser source: https://appstoreconnect.apple.com/apps/6759299977/distribution/reviewsubmissions/details/0ca96a48-060d-474b-9892-1173f35cfa41

- Apple message dated September 2, 2026; Guideline **2.1(a), Information Needed**.
- Reviewers could not access all/part of the app and require a fully verified/approved demo account with all account-type functionality and pre-populated content. A demo video alone does not suffice.
- Reviewed version **1.0 (85)** on **iPhone 17 Pro Max** and **iPad Air 11-inch (M3)**.
- Distribution page still selects build **85**, ID `d728d197-7f41-4ed9-89fa-84ffbd560c4d`. Email-login instructions and the dedicated reviewer account are already present; no metadata was edited.
- Existing iOS workflow sets CFBundleVersion to GitHub run_number. Successful run 85 (`33403357768`) built source `01edf71c25d554c42fc125ef0b24644ba707a9a4`; it has email sign-in but not today's layout/startup fixes. Run 86 exists from September 3, but is also older than today's fixes. Do not simply resubmit either old build.
- Owner reports agreement accepted. Rechecks `46976584853` and `46976854848` still failed; access restoration is not yet verified.
- New signed candidate workflow manually started from feature source `73fb68d19afec350eb2ab794b1c2435a7a682922`: https://github.com/johntfoster/lunch-bunch/actions/runs/46977063462 . Its upload/processing/device tests are pending, not yet proven.

A response draft is in `docs/app-review-response-draft.md`. No reply, selected-build change, metadata edit or App Review submission has been sent.


### Agreement access restored

After the owner's acceptance propagated, read-only ASC inspection succeeded: https://github.com/johntfoster/lunch-bunch/actions/runs/46977610891 . Version 1.0 remains REJECTED with build 85 selected; both old builds 85 and 86 report `expired=True` (TestFlight expiry). The agreement blocker is resolved, not pending. Signed candidate is build **87**, currently compiling. Apple rejection screenshot attachment download timed out; the detailed rejection text and device/build information were successfully read directly in the authenticated browser.


### App Review credential entry verified

Protected inspect run https://github.com/johntfoster/lunch-bunch/actions/runs/46977856707 succeeded and reported `reviewerPasswordMatchesProtected=True`. This compares Apple's stored demo password with the protected password already proven by the separate Firebase audit, without logging either value. No credential change was needed.


### Signed candidate upload completed

Build **1.0 (87)** from feature source `73fb68d19afec350eb2ab794b1c2435a7a682922` completed archive, IPA export and TestFlight upload successfully: https://github.com/johntfoster/lunch-bunch/actions/runs/46977063462 . Upload reported success at 21:49:53 UTC on December 2, 2026. Later feature commits modify inspection tooling/docs only, not the bundled app. Production Hosting/main remains unchanged and build 85 is still selected for review. Device acceptance is still unverified.


ASC inspection https://github.com/johntfoster/lunch-bunch/actions/runs/46978872956 now lists build **87**, ID `66d2cddc-a0ee-4bc5-865d-6a7007884abf`, `expired=False`, `processingState=PROCESSING`. Upload is confirmed independently, but processing completion is not yet confirmed.


Processing completed: https://github.com/johntfoster/lunch-bunch/actions/runs/46979138397 confirms build **87** has `processingState=VALID`, `expired=False`. Physical-device testing, selecting the new build for review and sending/submitting the response remain outstanding.


### TestFlight setup and Apple upload-warning email

Completed build 87's export-compliance questionnaire in the authenticated browser (None of the algorithms mentioned above); the Provide Export Compliance Information prompt disappeared on read-back. This is the only App Store build metadata mutation made; no review submission or response was sent. App-source review found no custom cryptographic implementation. Apple reference: https://developer.apple.com/documentation/security/complying-with-encryption-export-regulations .

At the owner's request, read the Apple email in the existing Gmail account:
- Message `1a238bd398f50719`, December 2, 2026 15:50 CST, subject “The uploaded build for Lunch Bunch - Group Voting has one or more issues.”
- **ITMS-90725: SDK version issue**: build 87 uses iOS 26.2 SDK; Apple's notice says iOS 27 SDK/Xcode 27 or later becomes required starting **April 2027**. The email explicitly says delivery succeeded. This is a future requirement warning, not a current invalid build or the original September review rejection.
- Newer TestFlight email at 15:57 CST (`1a238c2dca9de53d`) confirms 1.0 (87) is available to test. No email was sent by the agent.

Current workflow selects latest-stable Xcode on macos-15 and verifies SDK major 26. Before April 2027, move to a runner with Xcode 27/iOS 27 available and update the SDK verification gate together; do not blindly change the SDK grep while the runner still uses Xcode 26.


## Two-role demo configuration (owner authorized, 2026-12-02)

Owner clarified one paying manager plus free members approved by that manager, and authorized preparing two accounts and reviewer notes.

- Manager: `lunchbunchappreview@gmail.com` (existing identity and existing protected password retained).
- Member: `lunchbunchappreview+member@gmail.com` (distinct Firebase Email/Password identity, distinct generated password). This is a plus-address alias; no new mailbox or email-provider account was required. The app does not require an email-verification message for password login.
- Existing populated App Review Demo has **exactly one manager**. New member is not a manager, is already approved by a membership document written using the manager's token, selects that same group, and has no pending request. No manager list, payment/subscription entitlement or group voting settings were changed. Demo access does not prove sandbox purchase/renewal flows.
- Credentials are stored only in protected GitHub secrets and Apple's private reviewer fields/notes. Member password is `ASC_REVIEWER_MEMBER_PASSWORD`; do not print/recover it into logs or Git.
- Guarded provisioning: https://github.com/johntfoster/lunch-bunch/actions/runs/46982458063
- Separate read-only two-role acceptance: https://github.com/johntfoster/lunch-bunch/actions/runs/46982568253
- Private App Review notes updated and exact read-back verified: https://github.com/johntfoster/lunch-bunch/actions/runs/46982649541 . Primary manager credential fields were preserved; notes label BOTH roles, member credential and email-login steps. This was authorized metadata preparation, not an App Review reply or submission.
- Eleven isolated Python tests pass, covering no-write default audit, guarded identity creation, manager-token membership approval, idempotency, refusal on extra manager/pending approval/missing credentials, and earlier selected-group repair tests.
- Protected full-app live-browser check: https://github.com/johntfoster/lunch-bunch/actions/runs/46982814409 (SUCCESS). Both manager and member passed live email login, correct demo, expected settings role, logout/relogin and no-page-error checks. It performs real email logins, checks manager settings visibility by role, signs out/relogs in, and emits only booleans. No vote/purchase/email or approval-request trigger is performed; normal dedicated-user startup profile writes still occur. This is browser evidence, not a physical iOS-device test.

Setup/audit commands are manual-only through the existing Reviewer access workflow `member_action`: `audit`, `provision`, `update-notes`, or `browser-audit`. Default `none` performs no dual-account provisioning or notes update. Do not regenerate/overwrite the member password secret after provisioning; a conflicting existing identity is deliberately not reset or taken over.
