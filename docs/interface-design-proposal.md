# Interface refinement proposal

Status: approved, implemented and verified, 2026-12-19.
Implementation evidence: [UI refinement](evidence/ui-refinement.md).

## Review basis and protected scope

Reviewed the current React components and styles, then rendered the live-mode frontend
with synthetic bridge state. Main viewport: 1320 × 900; execution viewport: 560 × 680,
matching current native defaults. Inspected activity, expanded activity, preferences,
result and clarification screens. Preserved before/final screenshots and verification records are in
`lab/results/2026-12-19_ui-refinement/`. This is a browser rendering review, not a new native window test.

Keep the existing brand: Bloom mark/wordmark, dark palette, sage/lilac accents, current
font family and icon set. The pie's geometry, positioning, interaction, animation and
configuration are outside the redesign. Keep the established capture → cursor status →
question/approval/result window flow, cancellation and Activity recovery.

## Findings

1. The activity page combines a manual-action/result workspace, a large promotional hero,
   a three-part session overview, history, an explanatory sidebar and a slogan footer.
   With one short saved result, history begins below the initial 900-pixel viewport.
   Information is ordered by accumulated components rather than the main task.
2. Repeated abstract copy includes “A little closer to your next action”, “A little less
   friction”, “Small steps. Clear intentions”, and “A few thoughtful defaults”. These
   compete with useful labels and make a desktop tool resemble a presentation page.
3. Many borders, rounded containers, badges, uppercase tracked labels and green treatments
   have similar prominence. Local status and explanations are repeated across regions.
   Several metadata labels are 8–10 px, including useful history information.
4. The standalone result repeats an assistant label, action name, saved-execution label,
   source label, “Your result” heading and model line before the actual content. An inner
   rounded panel repeats the native window boundary. The clarification view adds another
   framed panel and a large textarea even for a language choice.
5. History emphasizes engine identifiers such as context-rules-v1 instead of recognizable
   source titles. Result access requires expanding an entry before opening its window.
   Preferences already have a useful row-based structure; their oversized introduction
   adds little value.

These are design observations, not proof that a particular visual pattern was AI-generated.

## Proposed changes

### Main window: activity first

- Keep the existing sidebar navigation. Replace the promotional header with a compact
  Activity heading, Capture context action and existing shortcut hint.
- Put searchable/filterable history immediately below it. Group entries by date; show
  action, available source title/app, time and outcome. Never invent missing source metadata.
- Let a history entry open its saved execution directly. Keep IDs, timing breakdowns,
  model/engine details and the current technical JSON accessible in a secondary details area.
- Put manual text/document input and the full action catalog behind a clear secondary
  control. Preserve these capabilities without presenting eight equal-weight buttons at rest.
- Remove the hero/orbital illustration, permanent how-it-works sidebar, promotional footer
  and three-part session overview from the daily view. Keep useful help information in an
  optional help disclosure and technical information in details/preferences.
- Show local connection status once in the shell, with clear failure feedback when needed.
  A connected bridge must not be labelled as a verified ready model.

### Execution windows: content first

- Use one action title and a compact source line. Keep source text expandable. Put model
  and other execution metadata in details; retain existing source-excerpt labels where
  needed to describe what the output actually is.
- Remove the redundant “Your result” title and outer inset card. Use one readable content
  area, followed by a consistent action bar for Copy, Save and secondary Edit/Other actions.
- For short clarification choices, prioritize the existing option buttons and a compact
  custom-answer field. Large text areas remain appropriate for actual context/draft input.
- Approval uses one review/edit area with clear Save/Cancel wording appropriate to the
  action. Keep destination, reason for approval, expiry and rejection behavior discoverable
  and readable; do not hide information required for an informed decision.
- Quiz choices remain full-text rows with a clear selected state and correction. Avoid
  decorative score widgets or new gamification.

### Preferences and visual consistency

- Keep the current settings rows and controls. Use the straightforward title Preferences,
  shorter descriptions and compact section spacing.
- Keep the current font family. Suggested scale: 14–15 px controls/body, 12–13 px useful
  metadata, 24–28 px page titles. No 8-pixel text for information needed to use the app.
- Keep palette values. Reduce incidental accent use; emphasize the primary action, selected
  navigation and interaction states. Use existing neutral colors for secondary content.
- Prefer section separators and alignment to enclosing every region in a rounded card.
  Retain distinct containers where they communicate an actual interactive group.
- Apply a consistent spacing scale and fewer radius variants. Preserve keyboard focus,
  readable state labels, reduced-motion behavior and small-window layouts.

## Proposed implementation order

1. Main activity hierarchy and plain functional copy; history remains visible without
   scrolling past promotional content.
2. Execution result, clarification and approval layouts, with particular care at 560 × 680
   and the supported minimum window size.
3. Preferences and consistent typography, spacing, controls and empty/error states.

Implement within D's existing React components and scoped CSS. Do not modify global styles
that would change the pie or shared palette tokens. Existing APIs and core contracts suffice;
no component framework, backend feature or new dependency is needed.

Acceptance checks: saved results reopen from Activity; source,
editing, copy/save, approval, expiry, errors, retry and cancellation stay available; main and
execution screens remain usable at native minimum sizes; sage/lilac and reduced motion work;
the pie's appearance and behavior remain unchanged. Run frontend/Python checks and relevant
UI tests. Do not overlap native compilation and real inference on this machine.
