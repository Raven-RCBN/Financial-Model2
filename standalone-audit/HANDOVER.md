> **Current production — 23 October 2026:** Live on Malaysia `76.13.218.53`.
> Read [audit current deployment](deploy/CURRENT-PRODUCTION.md) before deployment. Migration and activation
> are complete. The dated first-install/cutover/India/placeholder instructions below
> are historical; do not rerun them or deploy to India.

# Audit development and deployment handover

Prepared 6 October 2026, Asia/Kuala_Lumpur. This is the canonical technical handover for the new Audit project chat. The originating chat is now FM2-only. User explicitly requested this separation; this handover does not authorize production activation.

## Where work continues

- New project: `/Users/admin/Documents/Audit`.
- Independent source checkout: `/Users/admin/Documents/Audit/source`.
- Shared Git remote: `git@github.com:Raven-RCBN/Financial-Model2.git`.
- Preparation branch: `codex/audit-standalone-domain`; baseline commit `d2351cd`.
- New Audit chat uses branch `codex/audit-project-handover` in its own checkout. Future Audit branches should use `codex/audit-*`.
- Original source chat ID: `01a10a43-e7e8-7a40-8880-26a8e6ce816b`, previously titled “Add corrective action tracking”. It retains the conversation history; this handover summarizes decisions, delivered work and pending work.
- Private local access details: `../Audit-Deployment-Access.md`; prepared APK and code-only archives: `../artifacts/` relative to this checkout. No secret contents belong in Git/chat.

## User decisions and delivered history

1. Each finding supports corrective actions with a responsible person, email, due date, status, response/reply history and follow-up dates for monitoring overdue actions.
2. Separate Audit directory and roles: creator records observations/findings; corrective-action author adds recommendations, assignees and deadlines; assigned respondent replies and updates assigned actions. Admin manages users and setup. Audit accounts see Audit only, with server-side FM2 restrictions.
3. Responsible-person selection uses the active Audit directory and automatically resolves email, excluding administrator accounts.
4. Five FM2 directory names were provisioned as real Audit sign-in accounts. Those directory entries did not contain existing login credentials, so separate initial passwords were generated and handed over privately. Do not claim old FM2 passwords were copied. Existing Audit password hashes must be preserved during the standalone migration.
5. Milo has all three Audit workflow roles (create/recommend/respond), without administrator or FM2 permissions. Do not grant him admin on migration.
6. Web/mobile use AgIntel green and gold styling with light, readable type; the user explicitly rejected heavy bold text.
7. Android APK uses the same Audit account credentials/roles as the webapp. The user approved online login and download before offline work. Offline drafts, photos and queued finding/action/reply operations persist and sync later with duplicate/retry/conflict controls and per-user isolation.
8. User requested the entire Audit app be separated from FM2 to audit.digitalpalm.ai, including necessary management settings, directory, roles, reports and APK. Preparation is complete; live activation remains pending confirmation.
9. User now requests all further Audit development/deployment in the Audit chat; this source chat remains FM2-only. Do not restart/deploy FM2 from Audit work. Coordinate FM2-side cutover through its chat/user rather than silently making changes.

## Git and components

- `standalone-audit/server.mjs`: independent HTTP app, audit_session cookie, required independent secret, own data files and admin authentication, Audit APIs and static allowlist. No finance endpoints.
- `standalone-audit/app.js`, `index.html`, `styles.css`: Audit desktop capture/report and administrator management. Company/project, directory/roles, years/departments/areas, branding and report settings are included.
- `audit/audit-permissions.mjs`, `audit-store.mjs`, `mobile-sync.mjs`, `render_audit_pdf.py`: shared workflow/store/sync/PDF code. `audit/evidence/`, `audit/source-reports/`: required report assets.
- `mobile/web/`: service worker, offline storage, mockup and sync UI. `mobile/android/`: native Java WebView wrapper with camera/gallery and location support.
- `standalone-audit/scripts/build-release.mjs`: produces a standalone code-only release, rewrites shared module imports, isolates Mongo config under AUDIT_MONGODB_URI, and copies no FM2 server or financial database. Generated JSON store writes atomically and fails on corrupt data.
- `export-data.mjs`, `verify-snapshot.mjs`, `init-instance.mjs`: read-only scoped export, checksums/count/media verification and new standalone administrator/session initialization.
- Audit deployment only: `standalone-audit/deploy/`. FM2 deployment only: `deployments/fm2/`. FM2 freeze/redirect templates have been moved OUT of the Audit release.
- Main root `server.mjs`, `app.js`, `public/fm/app.js` contain pending FM2 freeze/redirect support. They belong to FM2 deployment, not the standalone Audit release.

Historical commits: b8f75f4 (accounts/actions isolation), ea17a32 (green/gold UI), 9dc9790 (offline APK and directory dropdown), d2351cd (standalone preparation and compatible APK). The handover adds documentation and deployment-folder separation; it does not merge or deploy the preparation branch.

## Verified infrastructure and current state

At the preparation check on 6 October 2026:

- Domain/TLS valid: https://audit.digitalpalm.ai. HTTPS /healthz reported deployment-ready, applicationDeployed:false.
- Host 187.127.167.149, SSH account deploy_audit, protected existing key path `/Users/admin/.ssh/digitalpalm_deploy_ed25519` (reference only; never copy key).
- App `/home/deploy_audit/app`, foreground launcher `start.sh`, service `audit-web.service`, loopback port8900, runtime user deploy_audit.
- Own persistent data `/home/deploy_audit/data`; env `/home/deploy_audit/app.env` mode0600 (empty at inspection); releases/backups under the same home.
- Only sudo helper `/usr/local/sbin/audit-service status|restart|logs` is allowed. No Nginx/TLS/general sudo. Existing infrastructure should be reused.
- Code-only baseline staged and checksum checked at `/home/deploy_audit/releases/audit-standalone-prepared-20261006`. This is baseline d2351cd packaging and predates the handover's deployment-file cleanup; rebuild/restage from current Git before cutover.
- Live app remains placeholder; no live records/credentials/photos have been transferred. Live FM2 remains unchanged by standalone preparation. Recheck current state before any future work; this is a dated observation.
- Do not touch retired iPlant `/opt/audit/app` or its credentials/backups.

## Activation checkpoint and next steps

The user has NOT yet confirmed new-domain activation or the direct migration. Obtain that confirmation in the Audit chat. Destination: `/home/deploy_audit/data` on the existing server. Read `deploy/RUNBOOK.md` first.

A previous attempt to copy a live-data snapshot to this Mac was rejected by automatic approval review because that sensitive-data destination was not explicitly authorized. It did not execute. No live snapshot is available locally. Do not retry or route around the rejection. The proposed next migration is direct server-side transfer after scope/destination approval.

Recheck active storage backend before using the JSON exporter (stop if Mongo; do not export stale JSON fallback). Coordinate the FM2 maintenance freeze with the FM2 chat and server administrator. All users sync old APK to zero pending first. Export only Audit users/hashes/roles, context, findings/actions/replies/sync receipts and referenced images/branding. Preserve original data; verify counts, checksums and all media references. Activate one authoritative writer; never expose two independent writable copies.

Audit first-install script requires AUDIT_DEPLOY_CONFIRMED=audit.digitalpalm.ai, refuses existing data/nonempty env, backs up the placeholder, initializes an independent admin credential and session secret, installs Python dependencies in an Audit venv and restarts only Audit. Do not rerun initialization for routine updates. The new admin credential goes into a private server handover; FM2 admin stays unchanged.

The FM2 systemd freeze/redirect step requires an administrator; deploy_fm2 cannot edit service drop-ins. This remains FM2-chat work. After activation verify HTTPS/login/roles/settings/PDF/photos/sync and counts, then coordinate old endpoint retirement. Preserve both datasets if rollback follows new writes.

## APK handover

Prepared artifact: `../artifacts/AgIntel-Audit-new-domain-test.apk`; package ai.agrinexus.audit, versionCode2, versionName0.2.0-test, target audit.digitalpalm.ai. Same debug certificate as previous APK: SHA256 31cae0b8ba0c41ca8a7bd3210f791ee8924e2917d76bc8ad485a711b34a3f161.

Build from mobile/android with JDK17, Gradle8.13, Android SDK35 (min26):

```sh
gradle --no-daemon -PauditHost=audit.digitalpalm.ai -PauditVersionCode=2 -PauditVersionName=0.2.0-test :app:assembleDebug :app:lintDebug
```

Default build properties still target FM2; ALWAYS specify the Audit host for new Audit builds. Update versionCode when distributing subsequent updates. Existing debug keystore is on this Mac; do not replace it or commit it. A release-signing strategy is still needed before a production distribution.

The new APK cannot production-login until activation. Each domain has separate WebView storage. Users MUST sync the old APK to zero pending before update, then log in online/download on the new host. Never uninstall/clear storage with pending work; there is no automatic cross-domain migration of offline drafts. Native camera/GPS needs a physical Android test; no device/emulator test was completed.

## Validation already completed at baseline

- 18 tests: audit-workflow, mobile-sync and audit-cutover. Roles, directory selection, retries/conflicts, freeze503 and redirect307/API410 while FM2 finance login remains available.
- Standalone browser/admin tests: own cookie, admin directory/settings persistence, PDF including photos, role restrictions, no FM2 APIs/private financial files, no browser JS errors.
- Mobile browser against standalone: initial login, offline reload, persisted drafts/photos, dependent finding/action/reply queue, retry idempotency and account/role isolation.
- Synthetic migration export/checksum/count/media verification; no real production migration performed.
- Android assembleDebug/lintDebug/signature and matching certificate passed. PDF renderer's existing undefined DARK_BLUE bug fixed when photo tests exposed it.

Run unit tests from repository root:

```sh
node --test tests/audit-workflow.test.mjs tests/mobile-sync.test.mjs tests/audit-cutover.test.mjs
```

Browser tests require a SYNTHETIC fixture only; never point them at production. `tests/standalone-audit-browser.mjs`, `tests/mobile-browser.mjs` document expectations. Previous local preview: http://127.0.0.1:4188/app and /mobile-app/index.html. It used `/tmp/audit-domain-prep/test-data`; temporary preview files may disappear and are not required deployment data.

## Local tool paths and private references

Node: `/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node`.
Playwright module: `/Users/admin/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright/index.mjs`; Chrome channel available.
Android SDK: `/Users/admin/Library/Mobile Documents/com~apple~CloudDocs/Documents/Wildlife management/android-sdk`.
JDK: `/Users/admin/Library/Mobile Documents/com~apple~CloudDocs/Documents/Wildlife management/jdk/jdk-17.0.19+10/Contents/Home`.
Gradle: `/Users/admin/.gradle/wrapper/dists/gradle-8.13-bin/5xuhj0ry160q40clulazy9h7d/gradle-8.13/bin/gradle`.

Original workspace: `/Users/admin/Library/Mobile Documents/com~apple~CloudDocs/T7 CODEX/Archived Projects/Financial Model 2`.
Prior account handover remains private at that workspace's `AgIntel-Audit-Testing/Audit-account-handover.txt`; passwords are not copied into this handover or Git. Existing domain-preparation archives are in `Audit-Domain-Migration/`. No live account export should be inferred from these code-only artifacts.

## 12 October 2026 — offline Android programmer handover

User requested the mobile APK source for a programmer and confirmed that login,
roles and company scope must match the webapp. Prepared source ZIP and test APK
in the local Audit `artifacts` folder (`Audit-Mobile-Programmer-Source-20261012.zip`
and `Audit-Mobile-0.3.0-test.apk`). `mobile/PROGRAMMER-HANDOVER.md` is the build,
auth/API, offline-photo sync and limitation reference. The reproducible package
script uses an explicit code allowlist, strips historical seed records from the
packaged store and excludes runtime data, credentials, original reports and keys.

Changed Android's default host to `audit.digitalpalm.ai`, default version to
0.3.0-test/code 3, generated the Gradle 8.13 wrapper and made the native user-agent
use BuildConfig version. APK assets are bundled, so web deployments do not update
installed mobile UI. Existing Audit debug certificate is retained, no key included.
No production data or deployed server files were changed for this task.

Android assembleDebug/lintDebug passed (one expected JavaScript-enabled WebView
warning; zero errors). Nineteen focused unit tests passed. The synthetic localhost
browser test passed offline reload/draft/photo persistence, ordered dependent
sync, authenticated evidence, retry deduplication, shared web/mobile session,
server respondent write denial and selected-company isolation. Hardware camera,
GPS and lifecycle remain to be validated on a physical Android device.

The current mobile device autosave is distinct from server Draft status; server
Draft editing/finalization stays in the webapp. Sync is foreground-only and fetches
all permitted records/photos; selected offline packs, bounded storage, delta sync
and native background upload remain potential programmer improvements.

## 13 October 2026 — report download control

Removed the print icon, leaving one Download report PDF button. Blob URLs remain
valid for 60 seconds rather than being revoked immediately. Added visible progress,
server error messages, PDF content/signature validation, timeout and duplicate-click
guard. Synthetic browser test `tests/audit-download-browser.mjs` verified an actual
PDF download containing all six findings beyond the five-row page, error recovery,
and invalid HTML-response rejection. Parsed the three-page PDF and viewed page 1.

Deployed only standalone-audit/app.js (SHA256
78ac83f0b6d4c731f3002d8b6bc02d24e4bc40fa00d876a944eab0c47efa4e54).
Server backup: /home/deploy_audit/backups/before-download-fix-20261013/app.js.
No service restart or data changes. Live authenticated frontend checks confirm the
print icon is absent and delayed URL cleanup is served.

User approved server-only verification after automatic review rejected a broad
live report diagnostic. No report bytes or credentials were copied to the Mac.
Both OBAN year exports returned HTTP 200: 2024 has 24 findings including all 22
imported sections, produces 59 pages (55 original plus additional-record appendix),
6,822,626 bytes. 2025 has all 22 imported sections and produces 107 pages,
27,165,044 bytes, SHA256 identical to the uploaded original. No corrective actions
were present in either year at verification. Existing export behavior preserves
original pages and appends additional records; it does not re-typeset the imported
narrative. User's current report download fix leaves that export behavior intact.

## 13 October 2026 — recommendation and assignee corrective-action workflow

Auditor-authored description is now labelled Recommendation in data entry,
tracking, user-role labels, notification text and generated PDF follow-up sections.
Assignee response is labelled Corrective action taken. Data entry shows a disabled
corrective-action textbox and photo controls under each recommendation, explaining
that they open only after finalization. Existing schema/records are unchanged.

Standalone workflowOptions now enables lockFinalized. Non-admin users cannot
change finalized findings, recommendations or assignments, or add recommendations;
only assigned respondents with respond permission can submit corrective-action
replies/photos/status. Draft creator editing and draft validation remain unchanged.
Administrator corrections/deadline extensions and the existing overdue lock remain.
The shared validator gates this behavior on the standalone option, leaving FM2's
options unchanged. Mobile sync enforces it too, including observation updates;
idempotent acknowledgements remain accepted. Older mobile builds that attempt to
add recommendations after saving an Open finding receive the new explicit 403 and
retain the queued change for review. Future mobile UI work must assemble the
recommendations before finalization or support server Draft finalization; the
previous programmer source ZIP/test APK was not rebuilt in this webapp task.

Validation: 18 workflow/photo/mobile unit tests passed; synthetic browser verified
visible disabled draft controls, editable recommendation, pre-finalization reply
rejection, post-finalization edit rejection for creator/respondent, and assigned
corrective action with photo/server author/time. No production test records created.

Deployed six source files only from audit-recommendation-workflow-20261013.tar.gz
(SHA256 4c4fd768377d5e3c930170f92ad1915cb89c54d93fa79f0db6f16f1cb9659050).
Code backup: /home/deploy_audit/backups/before-recommendation-workflow-20261013/source.tar.gz.
Only Audit service restarted. Runtime data and FM2 unchanged.

## 17 October 2026 — draft editing/deletion, evidence retention and administrator reopening

Detailed Findings now shows Edit at the top of drafts owned by the current creator
(or any draft for an administrator). Edit opens the populated Data Entry form,
including all observation photos. Delete draft requires confirmation and the exact
saved revision; the API enforces creator/admin permissions, rejects finalized or
imported records and stale writes, and prevents a stale editor recreating a deleted
draft. Deletion retains a private recovery record in data/deleted-drafts and keeps
photo files to avoid breaking shared references.

Administrators can select Reopen as draft on finalized webapp-created findings.
Imported OBAN PDF findings remain locked, per explicit user choice. Reopening
preserves the original creator and corrective-action/photo history, pauses assignee
updates, and records the administrator/time. The creator/admin can revise and
finalize again. Recommendations with existing responses cannot be removed while
editing. Server-owned lifecycle notification revisions notify the creator and
assigned users on reopening and re-finalization through the existing persistent
email ledger/retry worker. Original draft creation still sends no assignment mail.

Removed the shared normalizer's silent 12-observation-photo truncation. Desktop
save/edit/report/PDF preserves every attached observation photo. Saving waits for
photo preparation. Mobile's existing capture limit remains 12 new photos per
upload, but replying to desktop entries with more photos no longer rejects them.
Earlier unlinked uploads were not reassociated: ownership is uncertain and the
user expressly prohibited changes to existing records during testing.

Validation: 29 workflow, mobile, draft and notification unit tests passed. A
synthetic localhost browser test uploaded 16 photos, saved/reloaded/edited/deleted
a draft, checked cancel/stale-save/unauthorized deletion, exercised admin reopen,
creator re-finalization and assignee lock. Generated PDF contains all 16 captions
and 16 image placements over three pages. Email tests use a simulated sender and
verify retries/deduplication; no test messages sent to real users. The temporary
fixture has a known synthetic-only administrator login for these tests.

Deployed six source files only from audit-draft-reopen-photos-20261017.tar.gz,
SHA256 5cd1d6871d0b3532ca54c8c7527701c4dc4f6fefe171e28df024dedd9267ab9b.
Backup: /home/deploy_audit/backups/before-draft-reopen-photos-20261017/source.tar.gz.
Compared live source before installation; canonical standalone store/import
transforms retained. Restarted audit-web.service only. Health passed, all six
installed source hashes matched, and findings/context/users remained byte-for-byte
unchanged across deployment. SMTP configuration checked without revealing values.

Git synchronization on 17 October: verified the eight changed desktop/backend
source files against live checksums. Updated the remaining mobile/web/app.js
version-label change with a source backup at
/home/deploy_audit/backups/before-mobile-label-20261017/app.js. Public health passed;
findings, settings and user directory checksums were unchanged. Included the
previously packaged mobile programmer guide in the checkout, with current
finalization restrictions documented. No APK rebuild was performed in this sync.

## 18 October 2026 — local-only formatting and image-preview review

User explicitly requested local implementation and preview before deployment.
Uncommitted working tree adds accessible image dialogs (click/keyboard, Escape,
Close, focus return and actual-size toggle) for observation and response evidence.
Data-entry findings, impact, recommendations, assignee corrective-action text and
observation captions have only Bold/Italic/Underline toolbar buttons. Plain text
remains unchanged in the schema; optional character-range style arrays are saved
alongside it, normalized on persistence, escaped on display and rendered in the
standalone PDF. Emails/search and existing mobile clients continue reading plain
text. Text ranges count Unicode code points. Pasted content is plain text only.

New dependency audit/text-format.mjs must accompany the shared store/permissions;
the release and programmer-package allowlists include it. Frontend app.js is now
loaded as a module, and the standalone server explicitly serves this one helper.
No arbitrary HTML is stored/rendered. Imported source-PDF pages remain unchanged.

31 unit tests passed. Synthetic browser checked all three selected-text styles,
draft save/reload/finalization, report display, image dialog keyboard/close/focus,
and generated PDF; PDF fonts confirm bold and italic. Screenshots and synthetic
PDF are outside Git at ../artifacts/local-formatting-preview-20261018. Local server
port4187 uses temporary fictional fixture data and SMTP is disabled. No production
files, records, emails, deployment or Git push performed for this preview.

Local preview refinement: B/I/U buttons are 28px square. Writing areas grow up to
192px then scroll internally; image captions use shorter scrolling editors.
Screen evidence uses compact thumbnail grids (96px image height), retaining the
full-size image dialog and unchanged PDF rendering. Browser check with eight
unsaved sample paragraphs confirmed 192px client height, 1080px scroll height and
scrolling to the last paragraph (scrollTop 888). The existing synthetic report
thumbnail measured 196x96px and opened its enlarged dialog; Escape closed it.
No records were saved or changed during these layout checks.

## 18 October 2026 — approved formatting deployment

User approved Git and webapp publication after local review. View & Report now
also scrolls long text on screen, preserves B/I/U and uses compact clickable
thumbnails. Screen-only rules leave printed text unbounded; PDF generation keeps
the complete text and evidence images.

31 unit tests passed, plus synthetic browser checks for draft deletion/reopening
and 16-photo PDF retention, finalized assignee updates, and compact editor/report
scrolling with keyboard access and unrestricted print height. Browser regression
selectors now identify their own records when the fixture contains other entries.

Deployed nine source files only from audit-formatting-update-20261018.tar.gz,
SHA256 59854ff62e358c55ac605ce0b90f14b081a3a936c17eecd60d58d64084d4887a.
Backup: /home/deploy_audit/backups/before-formatting-20261018/source.tar.gz.
Preflight matched live files to the previous Git version with standalone import
and storage transforms. Restarted audit-web.service only. Installed hashes and
public HTTPS health passed for audit.digitalpalm.ai and audit.agrinexus.ai.
Records, directory, settings and uploaded-photo fingerprints remained unchanged.

## 18 October 2026 — email alert review and Audit mailbox switch

Reviewed the reported message against its specific live record on the server;
company, year, finding and recommendation matched the saved values. No record
correction was made. Alert templates now consistently include item identity,
company/year, department/area/location, finding/impact, recommendations, assignee
email and deadline/timezone, including reopened/refinalized notices. Multipart
HTML preserves safe B/I/U, with a complete plain-text alternative. Reminder days
are exactly two days before and the due date. Worker sends freshly reread content,
retains existing deduplication keys and logs entry/action IDs for future delivery
diagnostics. Eleven workflow/content tests and mocked SMTP MIME checks passed.

User instructed Audit-only credentials. Active sender, SMTP username and admin
reminder fallback are audit@agrinexus.ai, host mail.agrinexus.ai, port465 SSL/TLS.
The Agrinexus Server chat verified the existing mailbox but twice confirmed that
it has no mailbox password or private credential handoff. Removed the previous
sender password from active app.env; AUDIT_SMTP_PASSWORD is empty. DELIVERY IS
DISABLED pending the user's Audit mailbox credential. Do not restore/use the old
sender or hosting portal credentials. No test email or SMTP login for this new
mailbox has been performed. Once the password is supplied privately, verify TLS
authentication, install only in server app.env, restart audit-web.service and
verify a controlled test delivery before claiming mail is working.

Deployed notifications.mjs and send_mail.py, source-only package SHA256
a5c0a40c6a2b325b43f106e8301bf04a5d6ee3a626cd35f4016e8a6ed0686188.
Private source/environment backup: /home/deploy_audit/backups/before-email-update-20261018.
Audit health and installed hashes passed; records, users and settings unchanged.

## 19 October 2026 — Audit mailbox enabled

The user supplied the existing Audit mailbox credential. Verified TLS SMTP
authentication before installing it only in the server's mode0600 app.env, then
restarted audit-web.service. SMTP username/from and admin reminder fallback remain
audit@agrinexus.ai. The previous missing-password delivery block is resolved.
No mailbox credential is stored in Git or this handover.

One clearly labelled synthetic test was sent from Audit to its own mailbox.
Read-only IMAP verification located that exact Message-ID in INBOX, confirmed the
sender/recipient, plain+HTML alternatives and company/finding/recommendation/due
date content. The live worker reported configured=true, a successful run and no
lastError. Public HTTPS health passed. No audit record was created by this test.

A server-only review found all 14 entries for report year2026 were ORE drafts;
there were no prior2026 alert deliveries. The user approved draft-preview tests,
then explicitly limited recipients to creators only. Assigned users must not be
emailed for that test batch and entries must remain drafts. The one-off server
script has a separate private receipt ledger to avoid duplicates on retry; it
does not reset the production alert ledger or activate draft notifications.
Completed the creator-only batch: 14 SMTP-accepted previews, zero failures/skips,
zero assignee recipients, and byte-for-byte unchanged entries. Receipt ledger is
/home/deploy_audit/backups/creator-draft-preview-20261019.json. SMTP acceptance is
verified; the creator's inbox was not accessed. Test subjects begin TEST ONLY.

All future outgoing emails now end with: "Do not reply to this email. This is a
system-generated email." The shared SMTP helper appends the notice to plain text
and HTML, including manual previews. Mocked SMTP checks verified both alternatives.
Deployed send_mail.py atomically after baseline and package checksum verification;
backup /home/deploy_audit/backups/before-email-footer-20261019/send_mail.py.
Health passed. No restart was needed because each send launches the helper afresh.
No existing emails were resent for this footer-only change.

## 19 October 2026 — reminder and due-date subjects

Verified the live schedule sends reminders exactly two calendar days before the
deadline and on its due date in the item's timezone. Both go to the active
assigned respondent and creator, deduplicating identical addresses. Draft and
closed items/actions remain excluded. Subjects now start REMINDER and DUE TODAY
respectively, followed by company and report year. Both contain the same complete
audit details; only their timing heading differs. Sender remains audit@agrinexus.ai.

All 11 notification/workflow tests passed, including exact recipients, subjects,
matching plain/HTML content, timezone boundaries and persisted deduplication.
Deployed only notifications.mjs and restarted Audit; local service health passed.
Source backup: /home/deploy_audit/backups/before-reminder-subject-20261019.
Installed SHA256: d992f171ee0fff21d395f5ffe41ac46708225dea5f65ea5c8e5f12298c12034a.
No records or delivery ledger were reset, and no manual resend was performed.

## 19 October 2026 — company assignee refresh

Investigated missing ORE recommendation choices for Milo. Read-only live checks
confirmed Milo is active with all-company and recommendation permissions, and 21
ORE-eligible respondents exist (including all-company users). Frontend and shared
permission-module hashes matched Git. No directory data or access was changed.
The page previously retained its sign-in directory for its entire lifetime.
Company changes now fetch current assignment choices; Recommendations includes a
Refresh assignees button and eligible-company count. Refresh preserves typed
recommendation text and valid selections. Network failure retains the prior list
and displays an error. The original user-side empty dropdown was not reproduced
in Milo's live browser; this update addresses the stale-page path found in code.

Four focused tests passed. Browser verification with an isolated synthetic creator
confirmed company filtering, newly added-user refresh, email autofill, preservation
of typed text/selection, and clearing cross-company assignments on company switch.
Only app.js deployed, backup /home/deploy_audit/backups/before-assignee-refresh-20261019.
No restart or data migration required; app.js is served afresh on each request.

Recommendation field alignment: reserve two label lines for the four desktop
assignment controls, keeping inputs/selects at 44px and the same top position.
Stacked mobile labels retain natural height. Verified in the synthetic creator UI
with the email label wrapping. CSS-only deployment backed up under
/home/deploy_audit/backups/before-recommendation-alignment-20261019.

## 23 October 2026 — responsible owner email alerts

The entry form keeps Responsible owner as a manually typed name. A separate
company-directory Owner email selector replaces Target closure date in the same
compact three-column row. Email selection never overwrites the typed name.
Legacy stored closure dates remain preserved when drafts are edited; recommendation
due dates continue to control notifications. Existing records are not backfilled.

Optional ownerEmail persists through drafts/finalization and appears in View &
Report and alert content. Finalization validates the selected email against active
company/all-company directory users, independently of the typed owner name. It
adds no login or response permissions. Company changes clear an ineligible email.

The owner receives each recommendation's finalization, REMINDER (two days before)
and DUE TODAY alerts, including different assignees and deadlines within one item.
Reopened/refinalized lifecycle notices also include the owner. Reminder/due alerts
retain assignee and creator recipients; identical addresses are deduplicated per
recommendation. Delivery rechecks owner activity/company access. Existing ledger
keys, SMTP configuration and footer remain unchanged.

19 focused tests passed, including multiple recommendations with different due
dates and recipients, directory scope, incomplete drafts and recipient deduplication.
Synthetic browser verified independent name/email persistence on save/reopen.
Deployed five source files with original standalone import/store transforms,
baseline/hash checks and Audit-only restart. Both public health endpoints passed.
Source backup: /home/deploy_audit/backups/before-owner-email-20261023.
No live entries, user directory, settings or delivery ledger were edited; no manual
emails were sent. Only future normal workflow alerts use the selected owner email.

Report search now applies only on Search button click or Enter. Typed text is
kept separately from the applied query, so typing no longer refreshes results or
changes pagination/download filters. Empty submitted search restores all results;
company changes clear both values. Synthetic browser verified unchanged results
while typing, button submission and Enter/clear behavior. Syntax/diff checks passed.
Deployed app.js/styles.css with baseline checks and backup at
/home/deploy_audit/backups/before-search-button-20261023; public health passed.

## 24 October 2026 — current-year default

Data Entry and View & Report initialize to the browser's current calendar year
(2026 now), rather than hardcoded 2025. The current year remains selectable even
when company setup lists only historical years; manual year selections and saved
draft years are preserved. Checked 2026/2027 rollover, old-year availability,
syntax and preservation of parallel startup. Built with the standard release
tool and deployed only app.js to Malaysia 76.13.218.53 after baseline/hash checks.
Backup: /home/deploy_audit/backups/before-current-year-20261024/app.js.
Public health passed. No restart, initialization or record changes.

## 24 October 2026 — email review links

New alert links carry company/year/item and, for individual recommendation alerts,
action ID. Login preserves the internal /app destination, including failed login
retry, and rejects external redirect destinations. The app opens View & Report
filtered to that exact item and scrolls/focuses its recommendation. Show all
findings returns to normal browsing. Company/year changes and submitted search
exit the item filter. Existing company access and assigned-response permissions
remain enforced; the link itself grants no access. Deleted/unavailable items
show an empty-item notice. Previously delivered generic links cannot identify
an item and remain unchanged; no resend was performed.

15 focused tests passed, including exact SQL item filtering within company scope,
URL encoding, safe redirects, existing owner/assignee alerts and deduplication.
Synthetic browser verified login-to-item routing, assigned-user response controls
and denial of response controls to another user. No test emails or live record
writes. Deployed six source files to Malaysia with baseline/hash verification,
backup /home/deploy_audit/backups/before-review-link-20261024, Audit-only restart,
and successful health checks on both public domains.

Draft report cards now have an accessible trash icon immediately beside Edit.
Both deletion entry points use the same confirmation/request/error handler and
existing server authorization/concurrency checks. Only creator/admin-editable
drafts expose the icon; finalized/imported records remain locked. Deleting an
email-linked draft exits its exact-item filter. Synthetic browser checked icon
placement; 11 draft/workflow/photo tests and syntax checks passed. Deployed only
app.js to Malaysia, backup before-draft-delete-icon-20261024, health200. No live
records deleted and no service restart required.

### 24 October 2026 — deadline-controlled status
- Draft-only delete icon remains enforced by UI and server permissions.
- Webapp-created finalized recommendations stay Open through their own due date and become Closed afterward in the entry timezone (Nigeria fallback). Overall finding closes when all recommendation dates have passed. Missing dates keep Open; imported PDF findings and drafts are untouched. Extending deadlines reopens the affected status.
- Status is normalized on web/mobile saves, startup and each minute through the existing write queue, before reminder processing. Assignee status is now read-only. Deadline closure is administrative, not verification of completed corrective work.
- 14 deadline/deletion/photo/email/owner tests passed. Deployed only app.js, server.mjs and new deadline-status.mjs to Malaysia Audit. Health OK; server-only check of 86 records found zero deadline mismatches and preserved all content apart from intended status/updatedAt fields.
- Private server backup: /home/deploy_audit/backups/before-deadline-status-20261024. No live records copied locally.

### 25 October 2026 — bullet lists
- Added compact Bullet list toggle beside Underline in Audit text editors. Native list editing supports Enter for the next item and toggling off. Stored plain text includes bullet characters, so existing report/PDF/email output retains lists without schema changes; reopening reconstructs editable lists while preserving B/I/U ranges.
- Four text-format/bullet tests passed; synthetic browser verified creation, saved bullet text and reopening. Screenshot: local artifacts/bullet-list-20261025.png. Only app.js deployed to Malaysia; health OK. Backup: /home/deploy_audit/backups/before-bullet-list-20261025/app.js. No live record changes.

### 25 October 2026 — two responsible owners
- Owner 1 and optional Owner 2 each have independently typed names and company-scoped directory email selections. Responsive paired rows; both appear in View & Report. Legacy owner/ownerEmail retained, optional owner2/owner2Email added to normalization and draft edit permissions.
- Both active eligible owner emails receive each recommendation's assignment, two-day reminder, due-day and reopen/refinalize alerts. Recipient deduplication and existing ledger keys preserved. Email body includes second owner when present.
- 14 relevant tests passed, including two-owner save/normalization, all alert types, company validation and deduplication. Local synthetic browser save verified; no live test emails or record edits. Deployed five code files to Malaysia, health and file comparison passed. Server code backup: /home/deploy_audit/backups/before-two-owners-20261025. Shared module changes are additive; FM2 was not deployed or restarted.

### 25 October 2026 — owner field alignment
- Owner group explicitly spans the full form width. Three equal columns place Owner 1 name, email and Reference on the same first row; Owner 2 sits below. Single-column layout on small screens. Verified equal input widths and identical top coordinates in local browser. Deployed app.js/styles.css only; Audit health OK. Backup: before-owner-alignment-20261025.

### 10 November 2026 — draft department report preview (not deployed)
- Local changes let Draft status download a separate draft PDF using current final-report renderer, grouping all departments and marking every page DRAFT / FOR REVIEW ONLY. Final downloads continue to exclude drafts and preserve imported original PDFs.
- User requested all departments, not an individual department filter. OBAN 2026 sample generated read-only on Malaysia using isolated /home/deploy_audit/draft-sample-render-20261110.py; no production code deployed or records modified. Initial full-resolution image render failed; draft mode now resizes photos to max 1800px without cropping and JPEG quality 85 to control memory.
- Sample: output/pdf/OBAN-2026-draft-by-department-sample.pdf outside source checkout. 16 draft findings, four departments (Accounts 2, HRA 6, Nursery 1, Plantation 7), 16 recommendation headings, all 255 evidence images, 277 pages / 86,373,007 bytes. Only requested finished PDF retrieved, not live JSON/photos/snapshots. Reviewed rendered cover, findings and evidence page. Two renderer tests pass; JS syntax/diff checks pass. Await user review before publishing.

### 11 November 2026 — draft report publication
- Published approved draft export from the Draft status filter. All departments grouped with clickable TOC, fresh pages per finding, DRAFT cover/header/footer and Agrinexus logo. Explicit Image references match side-by-side finding/photo table rows. Unreferenced evidence uses six-photo pages. PDF limit raised to 160 MiB / 180 seconds, browser timeout 210 seconds.
- Renderer tests and JS syntax checks passed. Malaysia deployed app.js, server.mjs and render_source_report.py only. Health and release comparison passed. Backup /home/deploy_audit/backups/before-draft-report-20261111/code.tgz. Current sample 147 pages. Final downloads retain prior rendering branch. No record changes or test emails.

### 19 November 2026 — assigned issue visibility and downloads
- Respondent-only/view-only accounts now see finalized issues assigned by recommendation email or Owner 1/Owner 2 email, within their permitted companies. Admin/create/recommend roles retain company-wide oversight. Drafts are hidden from assigned-only accounts.
- SQLite filtering applies before pagination, search, exact-item links, card/department aggregates and year counts. Query cache includes the server-derived assignment scope; request parameters cannot override it.
- Evidence URLs, existing-record write/sync lookups and reused image references enforce the same visibility. Assigned-only PDF exports render only permitted issues as a new PDF; full source-report downloads and original-PDF merging are blocked for these accounts.
- 19 focused synthetic tests passed (HTTP authorization, PDF renderer payload, cache isolation, query/workflow/mobile). Actual synthetic imported finding rendered to a standalone PDF using production Python libraries without reading live records.
- Built using standard release tooling; deployed only server.mjs, query-store.mjs, query_index.py and new issue-access.mjs to Malaysia Audit. Baseline hashes matched; backup /home/deploy_audit/backups/before-assigned-access-20261119/code.tgz. Audit-only restart; deployed hashes match release. No live record edits or test emails; shared FM2 modules unchanged.
- Loopback and https://audit.agrinexus.ai/healthz returned 200. Legacy https://audit.digitalpalm.ai/healthz returned 410 during verification; routing left unchanged.

### 19 November 2026 — respondent image comments
- Each respondent upload/camera preview now has a numbered Image comment / label textarea (up to 2,000 characters). Comments stay attached to their images when other images are added or removed and use existing response-image description storage, saved display and PDF captions.
- Five synthetic access/evidence tests passed, including uploaded comment persistence and PDF payload. Chrome verified comment entry, add/remove preservation, renumbering and safe text rendering.
- Standard release built; deployed app.js only with baseline/hash verification and backup /home/deploy_audit/backups/before-respondent-image-labels-20261119/app.js. Main public health200. No restart, live record writes or FM2 changes.

### 19 November 2026 — respondent drafts and editing until due date
- Assigned respondents can Save draft, resume after reload, and Submit response. Draft text, formatted text, photos and image labels persist in private per-user JSON files under data/response-drafts, outside finalized records and report/PDF generation. Drafts do not change action status or trigger email. Draft keys include project, finding, recommendation and user; only the current assigned respondent's own draft is returned to that user.
- Edit response reopens an existing own response, including saved images/labels, with the option to save the edit privately or submit a replacement without appending duplicate responses. New submissions use the existing reply validation and image persistence. Draft saves and submissions check current assignment, ownership, entry revision and draft version. The recommendation due date is inclusive in the finding's timezone; changes lock afterward until an administrator extends it. Drafts are retained, not automatically submitted at expiry.
- Shared FM2/store/workflow modules unchanged; standalone response-drafts.mjs owns the new operations. Standard release builder includes and rewrites its shared imports. Parallel startup reads preserved.
- 23 focused synthetic tests passed, including due-date timezone boundary, stale windows, private persistence, existing-image ownership, no draft content in PDF payload and existing response replacement. Full Chrome localhost flow passed save/reload draft with photo/label, submit, edit, resave/reload and replace without duplication or page errors.
- Deployed only app.js, server.mjs and response-drafts.mjs to Malaysia Audit with baseline and deployed hash verification. Backup /home/deploy_audit/backups/before-response-drafts-20261119/code.tgz; Audit-only restart. Loopback and audit.agrinexus.ai health200; deployed module synthetic smoke passed. No live test records, emails or FM2 operations.

### 19 November 2026 — explicit response deadline verification
- Expanded tests passed: draft reload and submitted-response edits; removal of original evidence plus two replacement photos/labels; controls hidden after expiry; direct draft, submit, legacy reply and mobile-sync requests denied403 without record changes.
- Draft/save and submit tested at the final millisecond of the due date and at midnight afterward in Asia/Kuala_Lumpur and Africa/Lagos, including text changes, photo removal/replacement and label edits. Eight focused tests plus full Chrome flow passed. All fixtures synthetic/local; no production data read or modified.
- Production app.js/server.mjs/response-drafts.mjs hashes still match the tested release and public health returned200. No application changes or redeployment required.

### 19 November 2026 — Milo-only action reopening and permanent history
- Only the existing active sign-in username milo receives the standalone reopenActions capability. Closed corrective actions expose Reopen / reassign action to Milo. A reason, valid active company-scoped respondent (same or different person), new due date today or later, and current issue revision are required. Other accounts, including administrators, cannot use this operation; legacy update/refinalization/sync routes cannot implicitly reopen a closed action without the dedicated operation/history.
- Reopening sets the action and finding back to Open through the new deadline and preserves all prior replies, photos and labels. Normal assignment/deadline notifications apply. No live action was reopened or reassigned in testing.
- Action reopenHistory records server-owned event ID, actor/time/reason and previous/new status, owner/email and due date. Future automatic deadline closures append system events. History appears under Status and assignment history and in PDF follow-up sections. Shared audit-store normalization additively preserves the optional history field; no existing schema properties change. Caller-provided histories are stripped/preserved from existing records. FM2 was not deployed or restarted.
- Automatic statuses remain Open through the due date, Closed afterward, in the finding timezone. The existing startup/minute worker persists closure. Tracked actions on imported findings now follow the same rule; untracked imported narratives and finding drafts remain untouched. Historical closure events are not fabricated for actions already closed before this update.
- 33 focused tests passed across reopening/history, deadlines, drafts, evidence, workflow/mobile, source reports and HTTP access, plus full synthetic Chrome flow for same-person reopening and reassignment, preserving old responses/photos and showing history. PDF synthetic render confirms actor/reason/previous assignee. Server-only verification found all 7 overdue actions Closed, no mismatches; authenticated Milo capability=true. Dry-run normalization would change zero records, and records remained byte-identical after deployment.
- Standard code-only release built. Malaysia Audit deployment: app.js, server.mjs, deadline-status.mjs, action-reopen.mjs, audit/audit-store.mjs, render_source_report.py. Initial release artifacts/milo-reopen-history-20261119; final server/guard built in artifacts/milo-reopen-history-final-20261119. Baseline and deployed hashes match; Audit-only restart; public health200. Backup /home/deploy_audit/backups/before-milo-reopen-history-20261119 contains code.tgz and a private server-only entry backup; final guard has pre-legacy-guard.tgz. No data relayed to Mac and no live test emails/record writes.

### 19 November 2026 — explicit Milo reopening preservation verification
- Twelve focused tests plus expanded Chrome localhost flow passed. Milo reopened with the same respondent and then a different respondent. Assigned user, another user and administrator reopening requests returned403; admin UI omitted the reopen form, and alternate assignment editing also returned403. Denied operations left the synthetic JSON byte-identical.
- Reopened responses compared deeply equal to pre-reopening responses (including IDs, text, photo URLs and labels); actual stored photo SHA256 values were identical before/after both reopenings. Earlier history entries stayed deeply equal while new closure/reopening entries appended, and history remained visible after reload. Old assignee lost issue-list access following reassignment.
- Synthetic fixtures only; no application changes or production record mutations were needed.

### 27 November 2026 — annual draft and finalised report format
- View & Report: select company and report year, then Annual report PDF → Draft or Finalised and download. Both modes use the same detailed linked contents with page ranges, department bubble chart and two-column photos below observations. Draft/final marking and eligible records remain mode-specific. Reports are generated on demand for the selected year; no scheduled automation was added.
- Chart counts numbered points within Observations / Findings, including restarted lists, rather than saved sections, recommendations or image references. Unnumbered sections are explicitly excluded. Each point inherits its section priority; labels show total and High counts. Bubble bounds and collisions are checked. Company/year and assignee visibility filtering remain enforced.
- Imported finalised records are regenerated into the annual layout while retaining imported narrative/tables, responses, labelled photos and history. Archived original source PDFs remain unchanged and accessible through the existing source-report route; formatted exports no longer promise original PDF byte identity.
- Validation: 8 annual Python tests, 2 existing draft tests, 9 focused Node tests and real Chrome localhost annual download checks passed. Draft/final exports verified for 2026 and 2027, assigned visibility, invalid mode/year, mobile controls and preserving unsaved response text when changing PDF mode. Synthetic imported-source preservation and chart pagination/bounds tested.
- Malaysia Audit code-only deployment updated app.js, server.mjs and render_source_report.py; Audit-only restart and public health200. Backup: /home/deploy_audit/backups/before-annual-report-20261127/code.tgz. Final selector fix backup: before-selector-preservation-app.js in that directory. No FM2 deployment, live record edits or test emails.
- Authenticated live ORE 2026 draft export verified: 204 pages, 41 sections, 225 numbered points (196 High / 28 Medium / 1 Low), 10 departments, 375 photos, 52 correct TOC links. One unnumbered section excluded from chart. Full text preservation checked server-side; local caption/bounds scan found no orphan captions or overflowing images, and representative pages visually reviewed. Local finished PDF remains outside Git at output/pdf/ORE-2026-draft-annual-report.pdf.
- Deployed SHA256: app.js d3b4714d55026de41308bcb463623aea4838ae72f27091c2b8dc1beb1f483951; server.mjs 5001f4878155d9ccf3ba237d438365af0409903d022308fe9307755aa8c2f6a8; render_source_report.py 7b06d057273174f1ca0a77f40e255e8189d8e6977fd0abd756dc7c08897347ef.

### 30 November 2026 — report chart, contents and single-photo layout
- Draft and finalised annual PDFs now keep every department on one landscape chart page. Removed the ten-department pagination limit; adaptive spacing retains bubble bounds/collision checks and High counts.
- Contents now contain one numbered Department - Audit area row per group, with dotted leaders, accurate page ranges and clickable destinations. Sections are sorted by department/area so grouped ranges stay contiguous. Individual finding titles remain in the report body/PDF bookmarks, not the printed contents. Redundant department prefixes in area labels are removed.
- A lone evidence/response image, including the final image of an odd-numbered grid, is centred with its caption. Pairs remain side by side.
- Eleven annual Python tests, two existing draft tests and real Chrome draft/final download tests for 2026/2027 passed. Full current ORE 2026 draft verified server-side: 214 pages, 42 sections, 211 numbered points, 11 departments, 376 photos, zero missing source text lines, one chart page and 39 contents links. Rendered contents/chart/single-image pages visually checked. Current counts reflect updated live report content, not the 27 November snapshot.
- Built artifacts/report-layout-20261130 code-only release; deployed only render_source_report.py to Malaysia Audit after baseline hash check. Backup /home/deploy_audit/backups/before-report-layout-20261130/render_source_report.py. Deployed SHA256 62d7a80bc0cb1efc3c7dc713a469629d51248937ce905b888b7d8b0ca8961a85. No restart needed: the server launches a fresh renderer per PDF request. Loopback/public health200. No live records, credentials or FM2 files changed.

### 30 November 2026 — photo/caption centre alignment correction
- ReportLab table cells used their default LEFT alignment for image flowables despite image.hAlign=CENTER. Added explicit cell ALIGN=CENTER, aligning photos and centred captions for single images, paired images, odd final images and respondent photos in both export modes.
- Twelve annual report tests passed. New rendered-PDF coordinate regression checks portrait images in groups of one, two and three and verifies photo/caption centres agree within 0.2pt. Synthetic PDF visually reviewed.
- Built artifacts/photo-centres-20261130; deployed renderer only after baseline/hash verification. Backup /home/deploy_audit/backups/before-photo-centres-20261130/render_source_report.py; deployed SHA256 5f384c1db96d1db35027cbf83b4937b0cf4aa1227b8d5545fb6aa389cb3e9ab3. Loopback health200, no restart or record changes. Existing downloaded PDFs require a fresh download to receive the correction.

### 30 November 2026 — reusable annual report cover
- All company/year annual draft and finalised exports now share the reference cover: top-left Agrinexus logo, top-right mode badge, gold Internal Audit Report heading, large company title, gold-edged green diagonal and selected year. Draft uses a red badge and review-only wording; final uses a green Final badge and finalised wording. Configured preparer/confidentiality and optional location/period/final issue-date details remain dynamic. Cover omits the interior header/footer and printed page number; contents/body numbering and links remain correct.
- Thirteen annual Python tests, two existing draft tests and real Chrome draft/final downloads for 2026/2027 passed. Covers for two years/modes checked for company/year and mode isolation; draft/final cover PDFs rendered and visually reviewed. Existing centred photos, grouped contents and single-page chart retained.
- Built artifacts/report-cover-20261130 and deployed renderer only with baseline verification. Backup /home/deploy_audit/backups/before-report-cover-20261130/render_source_report.py; deployed SHA256 07bfac64b0e937dfdf587be98adc81c6d79f406fd32d4cb79117c74ffb032825. Loopback health200; no restart, live data or FM2 changes. Existing PDFs must be downloaded again to receive the new cover.

### 9 December 2026 — OBAN draft download size and progress feedback
- Reproduced OBAN 2026 draft failure: renderer produced a valid 222,514,803-byte PDF, exceeding renderPdf's existing 160MiB stdout limit and causing the generic web service error. Report contains 65 draft sections, 762 referenced photos, 418 numbered points and 16 departments. No records or source uploads changed.
- Export-only JPEG optimisation: max1200px, quality78, and binary JPEG streams (ReportLab useA85=0) remove ASCII85 overhead. Original uploaded photos/data remain unchanged. Staged compressed report151,526,344bytes; same386pages and identical extracted text on every page. Existing cover, grouped contents, centred captions/photos and one-page chart retained. ZIP was considered but unnecessary for this report.
- Existing indeterminate preparation/byte-download progress is now prominent in a bordered panel with explicit preparation, downloading and completion stages. Preparation remains indeterminate with elapsed seconds; download percentage uses actual received bytes/Content-Length. Errors hide the panel and retain their message.
- Fourteen annual Python tests and two draft tests passed, including source-byte preservation, bounded resolution and absence of ASCII85 image streams. Real Chrome draft/final download tests for2026/2027 passed with assertions that preparation feedback is visible/indeterminate and completion reaches100%; invalid requests and assigned-only scope remain verified. Synthetic PDF visually reviewed. Production image QA stayed server-side after auto-review rejected copying sensitive report pages to Mac; no rejected transfer was retried.
- Code-only release artifacts/oban-pdf-progress-20261209. Deployed only renderer/app.js/styles.css to Malaysia Audit after baseline checks; backup /home/deploy_audit/backups/before-oban-pdf-progress-20261209. No restart required, loopback health200; no FM2 changes. SHA256 renderer ee7988d9ac1985a728d5500a13ab6ed56fdf1693caaec2d4d4470c8aa631658e; app.js 1b2fc35ed0cd238c7eb957ad3a2394014ce72b06d9b3b9ccc5f98adcf3126414; styles.css dec3e68ee0d97dcca03ef5ba28d57c3041603626d852c77cd36a4318bdcd7078.
- Server-only authenticated live web API OBAN draft download succeeded200 application/pdf, 152,959,988bytes,27.949seconds; SHA256 7dcc40aa0fe8af982130c42995bbd3c399b2e037f5e64db2d6c8f9715103ed5a. Finished verification PDF remains private on server; credentials never printed. All386pages/text compared unchanged against the uncompressed rendering. Existing160MiB limit remains; further report growth may require a streaming/file export design rather than raising in-memory limits.

### 11 December 2026 — department view and clearing search highlights
- Added View by department dropdown (All departments by default). Department travels in listing requests and frontend cache/race keys; existing indexed SQL filters combine exact department, search, status, company/year and assigned-only visibility before pagination/summary aggregation. Department choices derive from accessible records in the selected company/year, remain stable across searches/empty results/status filters, and reset when company/year changes. Changing department resets to page1 and exits linked-item mode. Annual PDFs remain company/year exports.
- Emptying the search input (typing/deletion or native search clear) immediately clears the committed query and DOM highlights, reloads the unsearched listing in the selected department, and resets pagination. Nonempty edits still use explicit Search submission.
- Synthetic Chrome integration passed department selection, search/pagination, summary scope, both clear paths removing highlights, empty results retaining choices, year reset, mobile viewport, and assigned-only department options. Indexed query + assigned access tests passed (3 tests), including department/search intersection and scoped options. Mobile screenshot visually reviewed. Tests use isolated synthetic data, no production writes/emails.
- Built artifacts/department-filter-20261211. Malaysia Audit deployment only app.js/styles.css/query_index.py, baseline hashes verified, backup /home/deploy_audit/backups/before-department-filter-20261211/code.tgz; Audit-only restart clears existing listing caches. No index schema migration or FM2 changes. Public health200; authenticated read-only OBAN live check verified16department choices, department/search intersection, scoped summary and new frontend.
- Deployed SHA256 app.js 6f06442a44b0019d367b180583afa99e9d7fdc22ded43c2519938ecad3cd8f6e; styles.css ff70a1c68948594a457ce4384f2d5ad8be4aa03eb3847b0789591cb21492d961; query_index.py 1e80746862a640dfb80aa42dba6fdf0bab04e6a88b9a712a444dff14759bcbd2.

### 11 December 2026 — remove inferred observation subheading
- Removed the generated section_title paragraph between finding number/priority and company in draft/final annual PDFs. Full observations and their user-authored formatting remain intact in Observations / Findings; department/area contents and PDF bookmark metadata remain unchanged.
- Fifteen annual Python tests and two existing draft tests passed. New regression verifies the first observation appears exactly once and never before the observation section in both modes. Synthetic finding page rendered and visually checked.
- Built artifacts/remove-finding-title-20261211; deployed renderer only after baseline/hash checks. Backup /home/deploy_audit/backups/before-remove-finding-title-20261211/render_source_report.py. SHA256 8e5349875fab73edb4545a5dd39b89189a20f42799753c034dbf5c0187e27a4f. Audit-only restart clears cached PDFs; no live record or FM2 changes.

### 11 December 2026 — repeat issues section and report download button alignment
- Annual draft/final company/year PDFs include Repeat issues immediately after the department risk chart. Extracts full numbered observation blocks containing the whole phrase repeat issue/repeat issues (case-insensitive, flexible whitespace), grouped by department; does not scan recommendations, impacts or responses. Original observations remain intact in detailed findings. Text-only summary omits separate location/area fields, image references and evidence images; original wording and repeat markers remain. Repeated observations across separate records remain separate, with no inferred consolidation. No matches produces an explicit empty-section message.
- Department/Issues table supports long rows and multiple pages, with repeated table headers. Added linked contents entry and bookmark; subsequent section ranges/links/page numbers account for the inserted page count. Footer branding remains. Download icon now bottom-aligns with Annual report PDF selector using narrowly scoped CSS.
- Seventeen annual Python tests + two draft tests passed, including observation-only matching, mixed-case/plural markers, absent matches, excluded location/image refs, both modes, and long repeat-table pagination. Synthetic PDF rendered/visually reviewed. Chrome annual PDF tests passed for draft/final2026/2027 and assert selector/button bottoms align within2px. Existing assigned-only PDF scope verified.
- Full live ORE2026 draft download200:229pages,69,283,529bytes; Repeat issues14pages with84matched items across10departments. Server-side normalised text comparison verifies every matched item (excluding repeated page/table headers), omitted image references, correct placement and front-matter links. Full generated PDF stayed server-side until user explicitly requested/approved a local copy. SHA256 d679355d6343f085548d0f84ac7b3b6cfb9e89acbb1cbd230b3a985923bb8dda.
- Code-only release artifacts/repeat-issues-20261211. Renderer/styles only deployed to Malaysia Audit with baseline checks; backup /home/deploy_audit/backups/before-repeat-issues-20261211/code.tgz. User's preview-first message was honoured with a brief restore before they approved proceeding; final release reapplied. Audit-only restart clears cached PDFs; public health200. No record changes or FM2 operations. SHA256 renderer cf89e56174c9481b9044ff257a9129152e412d43d891644bc46fc72486ff61a2; styles.css 770a2231c8ade2429c9950a393fcf00979c5ed910134cb63b5f3e000cf21458c.

### 11 December 2026 — consolidated repeat issues in reference-style table
- Repeat summaries now combine recognised related topics within each department, producing short topic-level statements instead of repeating each marked observation in full. Only blocks explicitly marked repeat issue(s) enter consolidation; current observations are evaluated before previous-year explanations/management promises. Distinct concerns (e.g. loose vs overly tight mesh) stay separate. Department-specific topic rules cover the reference's recurring operational issues; unknown topics retain their heading and consolidate only on an exact normalised heading, avoiding speculative fuzzy merges. Original detailed findings remain unchanged.
- Plain black Department/Issues table, department name once, numbered lists per department, no per-item horizontal separators, no coloured shading, reference department order and left-aligned Repeat Issues by Department: title. Long tables safely paginate; repeated header remains. Section always starts on a new portrait page immediately after the risk chart; linked contents/bookmark preserved. Locations and evidence images remain omitted.
- Full live ORE2026 draft:217pages total;84marked observations consolidated to43items across10departments,2repeat pages instead of14. Repeat section begins page5. Server-only comparison verifies every generated summary, placement, excluded image references and contents targets. API200,69,257,293bytes,12.988seconds; PDF SHA25620811ee0d5a138a70a4feff9c6f58522d46ba8f3b2f8e445ca00c0e684fe6df6. Local finished copy requested/authorised by user: output/pdf/ORE-2026-draft-consolidated-repeat-issues.pdf.
- Nineteen annual Python tests and two existing draft tests passed. Tests cover within-department consolidation, distinct mesh risks, unknown headings, historical explanation exclusion, VOP shorthand, blank label cells, no-match handling, multi-page tables and both modes. Corrected table visually reviewed. Chrome annual draft/final2026/2027 downloads passed on bounded rerun; first inspection subprocess stalled and was terminated, then PDF inspection timeout was added to avoid indefinite test hangs.
- Code-only release artifacts/consolidated-repeats-20261211; renderer only deployed with baseline/code backup, Audit-only restart for cached PDFs. Backup /home/deploy_audit/backups/before-consolidated-repeats-20261211/render_source_report.py. Final SHA25605bcf3ccd21d6c6922e5f6159f1fd3c0f3e0d7edeb282b1994ea0451eb574ca9. Final minor rules fix does not change this ORE summary. No live records/FM2 edits. Reference's previously reviewed table layout/content used; original reference file no longer present at its Desktop path during this revision.

### 11 December 2026 — explicit finalised/all-company/all-year format verification
- Confirmed consolidated Repeat Issues uses the same unconditional annual-report path for draft and finalised exports; no company/year-specific switch. Live renderer SHA256 still matches05bcf3ccd21d6c6922e5f6159f1fd3c0f3e0d7edeb282b1994ea0451eb574ca9. No production code change or restart required.
- Added matrix regression for ORE, OBAN and a synthetic third company, years2025–2028, draft and Closed/finalised records (24 combinations). Verifies topic consolidation, distinct risks, a new page after the chart, contents entry, company/year metadata, excluded opposite-mode records and Final marking without Draft wording. All20annual tests passed. Shared renderer remains dynamic for any valid selected company/year, beyond the sampled test years.

### 14 December 2026 — explicit audit-area grouping in downloaded reports
- Annual PDFs sort department then audit area using natural numeric order (Area2 before Area10), with missing areas last. Add Department - Audit area heading at each group boundary and an explicit Audit area line on every finding. Only stored area values are used; observation-derived subtitles remain removed. Draft/final and all company/year exports use the shared renderer; contents ranges, consolidated repeats and photo layout retained.
- Twenty-one annual tests and two draft tests passed. Added both-mode regression verifying out-of-order areas2018/2019A/Area2/Area10 are sorted, grouped and labelled, including multiple findings within one area. Synthetic finding page visually reviewed.
- Built artifacts/audit-area-headings-20261214, deployed renderer only after baseline check with backup /home/deploy_audit/backups/before-audit-area-headings-20261214/render_source_report.py. Audit-only restart cleared cached PDFs; public health200. Deployed SHA2563d1d271fe4fe71821213bd401142991b95ba2a4807818f36523e7c1ceb49d935. No live record or FM2 changes.

### 14 December 2026 — all-company/year/mode audit-area sorting confirmation
- Verified live renderer SHA2563d1d271fe4fe71821213bd401142991b95ba2a4807818f36523e7c1ceb49d935 matches the shared audit-area sort/heading implementation. Applies unconditionally to annual draft/final exports for every valid selected company/year; no additional deployment or restart needed.
- Expanded sorting regression to24combinations: ORE, OBAN and synthetic third estate;2025–2028; draft and Closed/finalised. Verifies natural order, grouped headings, per-finding company/area labels, multiple findings in one area, missing areas last, and report-year metadata. All21annual tests passed. Dynamic renderer remains applicable beyond the sampled companies/years.

### 15 December 2026 — approved repeat-issue reference-column format published
- Replaced topic-based summaries with the approved exact-title grouping: only numbered observation blocks containing This is a repeat issue / This is a related repeat issue (case-insensitive, whitespace tolerant) qualify. Title is text before the first sentence-ending full stop after removing image references. Identical case/whitespace-normalised titles group within their department only. Each group retains every generated report issue/numbered-observation reference and occurrence count. Original detailed observations remain unchanged.
- Shared draft/final annual renderer now displays calculated matching-finding/grouped-title/department boxes, Department/No./Issue/Reference columns, merged department cells per page, numbering restarted per department, Calibri11, blue header repeated on every page, and complete non-splitting rows. Same report furniture; section begins on a new page after the risk chart; contents ranges/links update dynamically. Main export headings now say Draft issue N / Issue N, matching Reference column terminology; Finding M refers to the numbered point inside Observations / Findings. Applies to every selected company/year/mode and existing role/assigned scope.
- Private runtime Calibri.ttf/Calibrib.ttf installed from the already approved preview in /home/deploy_audit/data/fonts (600), not Git. Renderer resolves AUDIT_FONT_ROOT or sibling fonts directory to AUDIT_BRAND_ROOT; local Word fonts used for QA; Helvetica fallback if unavailable. Preserve these private runtime fonts on future deployments; no secrets, live records or standalone font binaries committed.
- Twenty annual Python tests + two existing draft tests passed. New regressions cover exact phrases, title grouping/counts, multiple references, cross-department separation, references staying on the same page as their issue title, repeated headers, empty results, audit-area ordering, and ORE/OBAN/third-company2025–2028 draft/final mode matrix. Synthetic Chrome draft/final downloads2026/2027 passed, including progress, mode isolation and assigned-only scope.
- Code-only release artifacts/reference-column-20261215; renderer only deployed with baseline verification and backup /home/deploy_audit/backups/before-reference-column-20261215/render_source_report.py. Audit-only restart clears cached PDFs; public health200. No findings/status changes or FM2 operations. SHA2564d7dcc66fb73c392ec81fcbad82f59e18752188aee47c00983dece6b6e6c1f0f.
- Full authenticated live OBAN2026 draft download200:379pages,151,528,402bytes,34.161seconds. SHA256043d8150ec1c32903743dd63e1ddca1d570f7be7c1992e4ed9aa2df5a5bbba44 matches approved preview byte-for-byte. Repeat tablepages5–9:100matching findings,91grouped titles,11departments. Server-only checks verify every title/reference, generated issue heading, intact rows and embedded Calibri.

### 23 December 2026 — finding title/type and repeat-issue data-entry fields
- Added optional Finding title, Finding type dropdown (Issues / Good point), Repeat issue dropdown (Yes / No), and What was raised last year textarea visible only for Yes. New forms default to Issue/No. Notes are hidden, not discarded, when switched to No. Changes do not rerender the form, preserving unsaved observations and metadata. Values survive other form rerenders, draft save/reload/edit and finalisation.
- Stored entry-level fields: findingTitle (string), findingType (Issue or Good point), repeatIssue (boolean), previousYearFinding (string). Draft field allowlist preserves partial updates; shared normalisation includes optional properties only when present, leaving legacy records unclassified rather than bulk backfilling. New-field types/enums/lengths validated server-side. Existing permissions/locks, recommendations, deadlines and notifications retained. Existing mobile edits preserve these optional fields; mobile metadata creation/normalisation verified. Shared modules reviewed for compatibility; FM2 not deployed.
- This is the data-entry stage only. No PDF renderer or downloaded-report layout changes. Existing multiline observations are not split into separate findings, and prior report classifications/counting remain as before pending the later layout work.
- Twenty-three focused Node tests passed (metadata, workflow, drafts/notifications and mobile sync) plus synthetic Chrome lifecycle test: create/save/reload/edit/finalise, Good point/Issue, Yes/No visibility, retaining notes while hidden, invalid API types and390px layout. Synthetic mobile form screenshot visually checked. Tests made no production record changes or live email deliveries.
- Code-only release artifacts/finding-metadata-20261223. Malaysia Audit deployment only app.js/styles.css/audit/audit-store.mjs/audit/audit-permissions.mjs, baseline/deployed hashes checked, backup /home/deploy_audit/backups/before-finding-metadata-20261223/code.tgz. Audit-only restart; public health200. Authenticated live asset and pure in-memory metadata smoke passed without persistence. Renderer SHA256 remains4d7dcc66fb73c392ec81fcbad82f59e18752188aee47c00983dece6b6e6c1f0f.
- Deployed SHA256 app.js bef0de3ddf5bddba2a183ad3cb2648cf01863576aaefff70b7ce48d52599fd2e; styles.css 0388dd9ea3769c20f1b06470979c2d6a654c6ec883df752c777de7be9c5dba10; audit-store.mjs a9adbd652093a1df9dafb64010385c3e2d7a6fc1c2ba1c8ebcdbf4aaa6574866; audit-permissions.mjs 5f86eec02b0f6df3d8a1a4a6a7c982da0dffb498007b1f391c8d0edec0c601e9.

### 23 December 2026 — approved new-field annual report layout
- Published the user-reviewed OBAN preview layout through `report_layout.py`, called by the shared annual renderer for draft/final exports of every company/year. Approved cover retained; department/audit-area contents with links/bookmarks; results summary; existing one-page numbered-point chart; repeat issues on new pages with audit areas and actual detail-page references; priority-ordered finding cards and Good points last within each area. Finding title/type/repeat/previous-year fields take precedence. Finalised covers/footers use Final markings and selected year.
- Legacy records are not modified or automatically classified. Missing finding types are disclosed in the summary; no good points are guessed. Existing titles/first sentences and explicit legacy repeat phrases provide fallbacks. Multi-point legacy entries stay together under a neutral title, preserving shared impacts/actions. Summary counts saved findings; retained risk chart separately labels numbered observation points. Hidden previous-year notes for Repeat=No are not printed.
- Original observations, impacts, recommendations, imported management responses/timelines/tables, assignees/deadlines/statuses, reopening history, response text/photos and captions retained. Evidence URL multiplicities are checked before export; photos/captions remain centred. Continuation headings and page references track actual flow. No live record, status, role or metadata backfill.
- Carlito regular/bold matches reviewed mockup, installed privately in `/home/deploy_audit/data/fonts` (not Git), with Helvetica fallback. Preserve these and existing Calibri fonts on later updates. Build-release includes the new module. Increased bounded renderer output allowance from160MiB to256MiB because the approved full OBAN preview is about163MiB; originals and reviewed image quality retained.
- Validation:25annual Python regressions +2draft regressions, all-good-point smoke, synthetic Chrome draft/final2026/2027 downloads, progress/mobile controls and respondent-only scope. Matrix covers ORE/OBAN/third company,2025–2028, both modes. New regressions cover explicit field precedence, hidden notes, exact-title grouping across areas/page references, long tables, continuations and legacy classification disclosure. Synthetic final finding page visually reviewed against approved preview.
- Code-only release `artifacts/report-layout-20261223`; deployed only renderer/new module/server to Malaysia Audit after baseline verification. Backup `/home/deploy_audit/backups/before-report-layout-20261223/code.tgz`; Audit-only restart, health200. Existing users/data/settings, parallel startup reads and FM2 remain unchanged. Deployed hashes:renderer f4f132c4b5c2fd8e293be4b63577cd4c04ace1274c8f145c403895cd6927ffc7;layout17fa2dc9792e548e824759e1ca89a7a08dd0c81323b835e6f3114a110766032e;release server ed1c6bf4d8f5eb094dbe993bb05a2b1810b32cef142fe594340e3ad4af612fc3.
- Full authenticated live OBAN2026 draft API verification:200application/pdf,171,153,348bytes,32.593seconds; SHA256868bc9cacbc960a0521660aff6a9fd351b1c4d87d2d2764c33a08df1e81370f4. Generated report stays in the private server preview folder; no raw production records/photos/credentials copied to Git or Mac.
