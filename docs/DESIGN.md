# MemoryMesh Design System — Direction A: Ledger

## 1. Concept
MemoryMesh is an auditable ledger of what an agent believes, when it believed it, and why a newer record superseded an older one. Every screen is structured like an archival accounting book: warm rag paper (`#E7EBE3`), crisp off-white folios (`#F3F5EF`), `1px` hairlines (`#B9C0B4`), and fountain-pen ink (`#1C2430`) where color is reserved strictly for status and interactive controls. Superseding a fact stamps the old entry in correction red (`SUPERSEDED`), quarantines are marked with yellow highlighter behind ink text, and decision reasons sit in the margin like an auditor's note.

---

## 2. Color Tokens (OKLCH)
All colors are defined as CSS custom properties in OKLCH in `frontend/src/index.css` and mapped into Tailwind v4 via `@theme inline` with the default Tailwind palette disabled (`--color-*: initial`).

| Token | Hex | OKLCH | Role |
|---|---|---|---|
| `--ground` | `#E7EBE3` | `oklch(93.48% 0.0115 128.6)` | Page background (rag paper) |
| `--surface` | `#F3F5EF` | `oklch(96.70% 0.0082 121.6)` | Elevated ledger sheet / inspector / table surface |
| `--rule` | `#B9C0B4` | `oklch(79.89% 0.0183 131.9)` | `1px` structural hairlines and column dividers |
| `--ink` | `#1C2430` | `oklch(25.82% 0.0255 258.3)` | Primary text and active borders |
| `--ink-2` | `#4A5563` | `oklch(44.53% 0.0270 254.5)` | Secondary labels, timestamps, metadata |
| `--status-current` | `#2A4BA0` | `oklch(43.86% 0.1435 265.0)` | Carbon blue — `CURRENT` claims and primary actions |
| `--status-historical` | `#8C928C` | `oklch(65.32% 0.0112 145.4)` | Faded pencil — `HISTORICAL` segment lines/borders |
| `--status-historical-ink` | `#5C635C` | `oklch(49.13% 0.0140 145.4)` | Struck-through historical text (`5.63:1` on surface) |
| `--status-rejected` | `#B8322A` | `oklch(52.22% 0.1721 28.1)` | Correction red — `REPLACED` / `REJECTED` / `SUPERSEDED` stamp |
| `--status-quarantined` | `#F0D24A` | `oklch(86.55% 0.1530 96.5)` | Highlighter yellow — background mark behind `--ink` text |
| `--status-scoped` | `#2F7F79` | `oklch(54.63% 0.0775 188.2)` | Pencil teal — `SCOPED` segment lines/borders |
| `--status-scoped-ink` | `#20635E` | `oklch(45.00% 0.0775 188.2)` | Accessible teal text (`>6.0:1` on surface and ground) |
| `--status-recheck` | `#2A4BA0` | `oklch(43.86% 0.1435 265.0)` | `NEEDS_RECHECK` — `--ink` text with carbon-blue left margin mark |

### WCAG 4.5:1 Contrast Verification
- `--ink` on `--surface`: `14.22:1` · on `--ground`: `12.94:1`
- `--ink-2` on `--surface`: `6.90:1` · on `--ground`: `6.28:1`
- `--status-current` on `--surface`: `7.32:1` · on `--ground`: `6.66:1`
- `--status-rejected` on `--surface`: `5.42:1` · on `--ground`: `4.93:1`
- `--ink` on `--status-quarantined`: `10.43:1`
- `--status-historical-ink` on `--surface`: `5.63:1`
- `--status-scoped-ink` on `--surface`: `6.65:1`

---

## 3. Typography & Modular Type Scale (Ratio 1.2)
Default Tailwind font sizes (`text-xs`..`text-4xl`) are disabled (`--text-*: initial`) and replaced by a 1.2 modular scale anchored at `1rem` (`16px`):

- **UI Chrome & Headings (`--font-sans`)**: `Schibsted Grotesk` (`@fontsource/schibsted-grotesk`)
- **Claim Text (`--font-serif`)**: `Source Serif 4` (`@fontsource/source-serif-4`) — facts read like ledger entries
- **IDs, Hashes, Timestamps, Table Numbers (`--font-mono`)**: `IBM Plex Mono` (`@fontsource/ibm-plex-mono`) with `font-variant-numeric: tabular-nums`

| Token | Size | Line Height | Usage |
|---|---|---|---|
| `--text-m-2` | `0.694rem` (`11.1px`) | `1.35` | Micro uppercase labels (`letter-spacing: 0.08em`), stamp text |
| `--text-m-1` | `0.833rem` (`13.3px`) | `1.45` | Table cells, metadata, inspector fields, timestamps |
| `--text-m0` | `1rem` (`16px`) | `1.55` | Body copy & claim text (`max-width: 65ch`) |
| `--text-m1` | `1.2rem` (`19.2px`) | `1.35` | Section headings, decision action labels |
| `--text-m2` | `1.44rem` (`23.0px`) | `1.25` | Page titles |
| `--text-m3` | `1.728rem` (`27.6px`) | `1.15` | Primary ruling headline / key metric figure |
| `--text-m4` | `2.074rem` (`33.2px`) | `1.1` | Large decision action wordmark |

---

## 4. Spacing, Grid & Shapes
- **Layout**: Asymmetric 12-column grid (`grid-cols-12`), top bar (`48px` height) with route tabs + `Cmd+K` / `Ctrl+K` Command Palette, no left icon sidebar.
- **Main Workspace**: 8-column primary canvas + 4-column right-side Inspector Panel (`1px` left rule), collapsible on smaller screens.
- **Grouping**: `1px` solid `--rule` hairlines and whitespace only. Zero `box-shadow`, zero `backdrop-blur`, zero gradients, max border-radius `2px` (`--radius: 2px`).
- **Paper Grain**: Optional inline SVG `feTurbulence` noise overlay at `3%` opacity (`pointer-events: none`) on `--ground` only.

---

## 5. Component Rules
1. **Belief Timeline (Default View)**: One horizontal lane per subject, time on X-axis, each claim a segment from `valid_from` to `valid_to` (`CURRENT` open-ended with arrow to `now`). `SCOPED` claims stack as sub-lanes labeled by scope. Conflicts draw a vertical connector between replaced and replacing segments; replaced segments carry the red `SUPERSEDED` rubber stamp. Secondary tab preserves the React Flow + dagre relations view restyled to Ledger tokens.
2. **Draggable Playhead Time Travel**: Playhead sits directly on the timeline axis. Everything right of the playhead is hatched/dimmed as `"not yet known"`, and the query box answers `as_of` the playhead timestamp.
3. **Decision Ruling**: Plain-language single sentence first, large action word (`REPLACE`, `COEXIST`, `QUARANTINE`, etc.), auditor's margin note for reason, and evidence beneath.
4. **Score Margin**: Zero-centered diverging bar with `replace_margin` and `reject_margin` thresholds from `/meta` marked on the axis.
5. **Decision Log**: Ruled docket table with fixed columns, tabular numerals, typographic action label (no pill), readable reason line, single-row filters, and row hover highlighting the segment on the timeline.
6. **Review Queue**: Split triage view — left list, right pane with Old vs New exhibits and word-level diff highlighting, scores, reason, keyboard shortcuts (`J`/`K` move, `A` approve new, `X`/`K` keep old, `C` coexist, `Z` undo), and post-resolution trust delta.
7. **Sources & Trust**: SVG Beta distribution PDF curve (`Beta(alpha, beta)`) with 90% credible interval shaded and prior marked.
8. **Confidence**: SVG exponential decay curve with half-life ticks and reconfirmation spike marks on the time axis.
9. **Benchmark**: Dot plots with 3-run min–max range per system on shared axes, small multiples per category, main/held-out hashes + caveat, and failing examples table with stale answers struck through.
10. **Playground**: Three side-by-side transcripts (`MemoryMesh`, `mem0 OSS`, `Plain Vector RAG`), with stale values struck through and annotated with the superseding fact.
11. **Editorial Home / Overview (`Cmd+K` or `/` toggle)**: Optional editorial split (left: one-sentence thesis; right: live timeline).

---

## 6. Motion Rules
- **Durations**: `120ms` to `220ms`, `cubic-bezier(0.22, 1, 0.36, 1)` (`ease-out`).
- **Purpose**: Cause-and-effect only — `180ms` `SUPERSEDED` rubber-stamp press (`scale(1.12) rotate(-4deg)` -> `scale(1) rotate(-2deg)`), claim segment closing/starting, playhead scrubbing.
- **No idle animation**: Zero pulsing dots, zero infinite shimmer/bounce.
- **Reduced Motion**: `@media (prefers-reduced-motion: reduce)` disables all transitions and keyframe animations.
