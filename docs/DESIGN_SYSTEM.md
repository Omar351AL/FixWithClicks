# Design system

Source: `apps/desktop/src/design-system/` (tokens in `tokens.css`, mapped to Tailwind utilities in `src/index.css`). Domain-specific presentation lives in `src/components/domain.tsx`.

## Direction

A purpose-built engineering workstation: graphite surfaces, thin lines, compact density, monospaced technical values, one restrained accent ("signal teal") for primary actions, focus and active navigation. No gradients, glass effects, glow, robot imagery or decorative sparkles. Model-generated content is explicitly labelled ("MODEL-GENERATED"), and simulated data always carries a SIMULATED tag.

## Colour tokens

| Token | Dark | Light | Use |
|---|---|---|---|
| `canvas` | #0e1013 | #f2f3f5 | App background |
| `surface` | #15181c | #ffffff | Panels, navigation |
| `raised` | #1b1f24 | #ffffff | Buttons, toasts |
| `inset` | #0a0c0e | #eceef1 | Inputs, instrument readouts |
| `hover` / `selected` | #22272d / #1d2a2b | #eef0f3 / #e2f2f0 | Interaction states |
| `line` / `line-strong` | #252a31 / #343b44 | #dde1e6 / #c6ccd3 | Borders |
| `text` / `text-2` / `text-3` | #e4e7eb / #a2a9b3 / #6d7681 | #14171b / #48515b / #78818b | Primary, secondary, muted text |
| `accent` | #36b3a8 | #1d857c | Primary action, focus ring, active nav |
| `ok` / `warn` / `danger` / `info` | green / amber / red / blue | darker variants | Status; each has a `-soft` background |
| `probe-red` / `probe-black` | #e0584f / #c8ccd2 | #c23a32 / #1f2328 | Probe colour convention |

Status meaning: `ok` completed/connected/de-energised; `warn` paused, simulated data, energised, unverified data; `danger` failed, rejected, confirmed fault; `info` waiting for the technician, manual entry; `accent` running/active.

## Typography

- UI: Inter Variable, 13 px base, 11 px (`text-2xs`) for labels, 15-18 px for headings. Section labels are uppercase with tracking.
- Technical values: JetBrains Mono Variable with tabular numerals (`font-mono tabular`) for readings, designators, pins, model ids, versions.

## Spacing, radii, elevation

- Tailwind 4 px scale; panels use 12 px padding, pages 20 px, gaps 12 px.
- Radii: 3 px (badges), 5 px (controls), 7 px (panels, dialogs). Kept deliberately small.
- Elevation: `shadow-1` (buttons), `shadow-2` (dialogs, toasts). Panels rely on borders, not shadows.

## Components

| Component | File | Notes |
|---|---|---|
| Button, IconButton | `Button.tsx` | Variants primary/secondary/ghost/danger; sizes sm/md; loading state; icon buttons require a label |
| Field, Input, Textarea, Select, Checkbox, SegmentedControl | `Form.tsx` | Field wires label, hint, error and `aria-invalid`/`aria-describedby` |
| Panel, PageHeader, KeyValueList | `Panel.tsx` | Panel = basic layout unit with compact uppercase header |
| Badge | `Badge.tsx` | Tones, optional status dot (pulsing for active states), mono variant |
| DataTable | `DataTable.tsx` | Sticky header, keyboard-activatable rows (Enter/Space), selection |
| Dialog | `Dialog.tsx` | Native `<dialog>`: focus trapping, Escape to close |
| Toaster / toast | `Toast.tsx` | Polite live region; errors use `role="alert"` |
| Tabs | `Tabs.tsx` | WAI-ARIA tabs with arrow/Home/End keys |
| EmptyState, ErrorState, LoadingState, Callout | `States.tsx` | Meaningful empty, error (with retry) and loading states |
| SessionStatusBadge, SourceTag, PowerIndicator, ProbeChip, OutcomeBadge, BrandMark | `components/domain.tsx` | Domain presentation |

## Interaction and accessibility

- Every control is reachable by keyboard; focus is shown with a 2 px accent ring (`:focus-visible`).
- Ctrl+Enter performs the primary action of the current technician instruction.
- Tables: Tab to a row, Enter/Space to open. Tabs: arrow keys. Dialogs: Escape closes.
- Colour is never the only signal: statuses include text; probes include "Red"/"Black" labels.
- `prefers-reduced-motion` disables animations.
- Layout uses logical properties (`ms-`, `me-`, `ps-`, `start-`, `end-`) so RTL (Arabic) mirrors correctly.
- Minimum window 1100x700; the workspace collapses to two columns below 1280 px.
