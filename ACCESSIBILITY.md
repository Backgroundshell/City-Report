# Accessibility acceptance

Automated desktop Edge checks cover resident/administrator dashboards across
320, 390, 768 and 1440 CSS pixels, Polish/English/Ukrainian, and light/dark/system
appearance: 72 combinations. System mode is also exercised with a dark operating
system preference. Checks include page overflow, control names, keyboard focus,
focus outlines, theme palette contrast and control target size.

Normal-text palette pairs must reach 4.5:1. Authored controls must provide at least
24-by-24 CSS-pixel targets; a checkbox's associated visible label can provide the
equivalent target. Inline prose links and browser-native controls require the
documented WCAG exceptions rather than a blanket size assertion. Mobile buttons
use 44-pixel minimum height. Legacy panels, navigation, badges and conversation
bubbles now follow the selected palette instead of fixed light backgrounds.

The existing locale, account, conversation, attachment, camera and route suites
remain required. The dashboard matrix supplements those suites; it is not a
claim of full WCAG conformance or a substitute for workflow acceptance.

## Human and device acceptance still required

| Check | Required evidence | Status |
| --- | --- | --- |
| Screen reader | NVDA/VoiceOver narration, field errors, live statuses, dialog announcements | Pending |
| Keyboard-only workflows | Login/verification/settings, report submission, replies, evidence, dialogs and return focus | Pending manual pass; automated focus/navigation checks are separate |
| Android Chrome camera | Real device, rear camera, permissions, rotation, gallery fallback and stream release | Pending |
| iOS Safari camera | Real device, orientation, permission cancellation and gallery fallback | Pending |
| Contrast exceptions and imagery | Inspect content over media, maps, custom category colors and disabled controls | Pending manual pass |

Use synthetic accounts and files. Retain private screenshots/traces and record
browser/OS/device versions, source revision, language/theme and exact steps.
Report independently reproducible defects in scoped issues without credentials
or personal data. Simulated mobile viewports never count as physical-device tests.

Criteria: [WCAG contrast minimum](https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html),
[focus visible](https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html),
and [target size minimum](https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html).
