---
inclusion: auto
---

# Cooley ARB — UI Style Guide

This steering document defines the visual language for all interfaces in this project. Every component, color, and typographic choice must follow these rules. The source of truth is the `intake_demo/` directory — specifically `cooley-style-guide_v1.html` and the three application pages.

---

## Design Tokens (CSS Custom Properties)

All colors, fonts, and geometry are defined as CSS custom properties on `:root`. Never hard-code hex values in component styles — always reference the token.

### Brand

| Token | Value | Usage |
|---|---|---|
| `--red` | `#C8102E` | Primary accent, nav border, buttons, eyebrows, active states |
| `--red-hover` | `#A80D24` | Hover state for all red interactive elements |
| `--red-light` | `#FEF2F4` | User chat bubble bg, tinted card backgrounds, active stat card |
| `--red-mid` | `#F0C0C8` | Border on red-tinted fills |

### Surfaces

| Token | Value | Usage |
|---|---|---|
| `--bg` | `#FFFFFF` | Page background, card background |
| `--bg2` | `#F6F6F6` | Panel headers, input default bg, section headers |
| `--bg3` | `#EBEBEB` | Wash — avatar bg, medium badge bg, progress track |

### Borders

| Token | Value | Usage |
|---|---|---|
| `--border` | `#DCDCDC` | Default borders on cards, inputs, dividers |
| `--border2` | `#C4C4C4` | Stronger dividers, hover borders, scrollbar thumb |

### Text

| Token | Value | Usage |
|---|---|---|
| `--text` | `#1C1C1C` | Primary text, headings, filled field values |
| `--text-dim` | `#5A5A5A` | Body copy, secondary info, table cells |
| `--muted` | `#9A9A9A` | Labels, placeholders, metadata, empty states |

### Semantic Colors

| Context | Text | Background | Border |
|---|---|---|---|
| Emergency | `#991B1B` | `#FEE2E2` | `#FCA5A5` |
| High / Warning | `#7A5C00` (`--yellow`) | `#FFFBEB` (`--yellow-bg`) | `#FCD34D` |
| Success / Low / Complete | `#1A6E34` (`--green`) | `#EBF5EE` (`--green-bg`) | `#86EFAC` |
| In Progress / Backlog | `#1E4D8C` (`--blue`) | `#EFF6FF` (`--blue-bg`) | `#BFDBFE` |
| In Triage | `#92400E` (`--orange`) | `#FFF7ED` (`--orange-bg`) | `#FED7AA` |

---

## Typography

Three typefaces, three strict roles. Never mix them.

| Typeface | Token | Role |
|---|---|---|
| Inter | `--font-sans` | All UI text: body, nav, labels, inputs, buttons, table cells |
| Georgia | `--font-serif` | Display headings and panel titles only — never body copy |
| Fira Code | `--font-mono` | IDs, timestamps, eyebrows, tags, hints, badges, keyboard shortcuts |

### Scale

| Element | Face | Size | Weight | Notes |
|---|---|---|---|---|
| Panel / page title | serif | 0.92–1.5rem | normal | Georgia, never bold in body |
| Section eyebrow | mono | 0.62–0.63rem | 600 | UPPERCASE, letter-spacing 0.1em, color `--red` |
| Nav title | sans | 0.80rem | 600 | |
| Nav subtitle | sans | 0.67rem | 400 | color `--muted` |
| Body primary | sans | 0.845rem | 400 | color `--text-dim`, line-height 1.65 |
| Body strong | sans | 0.845rem | 600 | color `--text` |
| Field label | sans | 0.58–0.68rem | 600 | UPPERCASE, letter-spacing 0.06–0.07em |
| Field value | sans | 0.78rem | 400 | |
| Badge text | mono | 0.62–0.65rem | 600 | |
| Request ID / metadata | mono | 0.60–0.72rem | 400 | color `--muted` |
| Hint text | mono | 0.63rem | 400 | color `--muted` |

Load fonts from Google Fonts:
```
Inter:wght@400;500;600;700
Fira Code:wght@400;500;600
```

---

## Geometry & Spacing

| Property | Value | Usage |
|---|---|---|
| `--radius` | `6px` | All cards, inputs, buttons, modals |
| Badge / pill radius | `3px` | Badges, tags, request IDs |
| Avatar radius | `4px` (small), `6px` (large) | Chat avatars |
| `--shadow-sm` | `0 2px 8px rgba(0,0,0,0.07)` | Nav, floating elements |
| `--shadow-md` | `0 4px 16px rgba(0,0,0,0.09)` | Card hover state |
| `--shadow-lg` | `0 8px 32px rgba(0,0,0,0.12)` | Modals and overlays |
| Nav height | `56px` | Fixed across all pages |
| Panel padding | `0.85–0.9rem × 1.35–1.5rem` | Section headers, chat input area |
| Card padding | `0.9–1.2rem` | Preview sections, priority cards |
| Input padding | `0.45–0.65rem × 0.7–0.9rem` | All text inputs and selects |
| Modal body padding | `1.5rem 1.75rem` | Reference form, detail modal |
| Dashboard max-width | `1380px` | Centered with `2rem` side padding |
| Chat panel split | `58% / 42%` | Chat panel vs preview panel |

---

## Signature Borders

These are non-negotiable brand elements:

| Element | Border | Notes |
|---|---|---|
| Nav bar | `border-bottom: 2px solid #C8102E` | Every page, no exceptions |
| Modals / overlays | `border-top: 3px solid #C8102E` | All modals, success overlays, API key overlay |
| Active preview section | `border-left: 3px solid #C8102E` | Section currently receiving data |
| Complete preview section | `border-left: 3px solid #1A6E34` | Section fully captured |
| Emergency priority card | `border-left: 3px solid #DC2626` | |
| High priority card | `border-left: 3px solid #CA8A04` | |
| Stat card top accent | `border-top: 3px solid [status-color]` | Color matches the status category |

---

## Components

### Navigation Bar
- Sticky, `top: 0`, `z-index: 100`
- White background, `2px solid #C8102E` bottom border
- Left: logo wordmark → 1px divider → title + subtitle
- Right: tags, sync status, action buttons
- Logo is inline SVG: Georgia bold, `#C8102E`, letter-spacing `-1.5px`

### Buttons (three variants only)

| Variant | Background | Color | Border | Hover |
|---|---|---|---|---|
| Primary | `--red` | `#FFF` | none | `--red-hover` bg |
| Ghost | transparent | `--red` | `1.5px solid --red` | red bg, white text |
| Secondary | `#FFF` | `--text-dim` | `1px solid --border` | darker border + text |

All buttons: `font-size: 0.78rem`, `font-weight: 600`, `border-radius: var(--radius)`, `padding: 0.48–0.52rem 1–1.1rem`, `transition: 0.15s ease`.

### Form Inputs
- Default: `border: 1.5px solid --border`, `background: --bg2`
- Focus: `border-color: --red`, `background: #FFF`
- Placeholder color: `--muted`
- Font: `--font-sans`, `0.82rem`
- Selects use a custom chevron SVG, `appearance: none`

### Badges & Pills
- All use `font-family: var(--font-mono)`, `font-weight: 600`, `font-size: 0.62–0.65rem`
- Padding: `0.1–0.12rem 0.45–0.5rem`, radius `3px`
- Status badges include a 5px dot (`border-radius: 50%`, `background: currentColor`)
- Colors are strictly semantic — never decorative

### Cards

**Stat cards:** White bg, `1px solid --border`, `border-top: 3px solid [status-color]`. Hover: `translateY(-1px)` + `--shadow-md`. Number is `1.5rem / 700`.

**Priority request cards:** White bg, `border-left: 3px solid [criticality-color]`. Hover: `translateY(-1px)` + shadow. Contains: ID (mono), title (0.88rem/600), description (0.78rem), team chip, footer with assignee + need date.

**Preview sections (chat page):** Three states:
- Empty: default border
- Active: `border-left: 3px solid --red`
- Complete: `border-left: 3px solid --green`, checkmark visible

### Chat Bubbles
- Bot: `bg: --bg2`, `border: 1px solid --border`, `border-radius: 2px 7px 7px 7px`
- User: `bg: --red-light`, `border: 1px solid --red-mid`, `border-radius: 7px 2px 7px 7px`
- Padding: `0.65rem 0.9rem`, max-width `78%`
- Bot avatar: `24×24px`, `4px radius`, `--red` bg, white mono text
- User avatar: `24×24px`, `4px radius`, `--bg3` bg, `--border2` border
- Entry animation: `opacity 0→1 + translateY(4px→0)`, `0.22s ease`
- Typing indicator: three 5px dots, `1.1s ease infinite`, `0.18s` stagger

### Modals & Overlays
- `border-top: 3px solid --red`
- Backdrop: `rgba(0,0,0,0.35–0.40)` + `backdrop-filter: blur(3–6px)`
- Shadow: `0 16px 48px rgba(0,0,0,0.14)`
- Entry: `translateY(12px→0) + opacity`, `0.20–0.22s ease`
- Dismiss via: close button, backdrop click, Escape key
- Action footer: `background: --bg2`, `border-top: 1px solid --border`

### Tables (Dashboard)
- `thead`: `background: --bg2`, mono font, `0.62rem`, uppercase, `--muted`
- `tbody tr:hover`: `background: --red-light`
- Sortable columns: click to toggle, active column gets `color: --red`
- Action buttons in last column: `background: --red-light`, `border: 1px solid --red-mid`, `color: --red`

### Toast Notifications
- White bg, `border-left: 3px solid --green`
- `border-radius: var(--radius)`, `--shadow-sm`
- Fixed bottom-right, fade in/out with `translateY`

### Progress Bar
- Track: `height: 2px`, `background: --bg3`, `border-radius: 2px`
- Fill: `background: --red`, `transition: width 0.55s ease`
- Percentage label: mono, `0.63rem`, `color: --red`

---

## Motion

All transitions use `ease` or `ease-out`. Never exceed `0.6s`. No bounce or spring physics.

| Element | Duration | Property |
|---|---|---|
| Button hover | 0.15s | background-color |
| Input focus | 0.20s | border-color, background |
| Card hover lift | 0.15s | transform, box-shadow |
| Message entry | 0.22s | opacity, translateY |
| Modal entry | 0.20–0.22s | opacity, translateY |
| Progress bar fill | 0.55s | width |
| Section border change | 0.30s | border-color, border-left-width |
| Field value filled | 0.30s | color, font-style |
| Status dot pulse | 2.5s infinite | opacity 1→0.3→1 |
| Typing dots | 1.1s infinite | opacity + translateY, 0.18s stagger |

---

## General Rules

1. Scrollbars: `width: 5px`, track `--bg2`, thumb `--border2`, `border-radius: 3px`
2. Links: `color: --red`, no underline by default, underline on hover
3. Code inline: `font-family: --font-mono`, `color: --red`, `background: --red-light`, `padding: 0.1em 0.35em`, `radius: 3px`
4. Section pattern: eyebrow (mono, red, uppercase) → title (serif) → subtitle (sans, muted)
5. Empty states: centered text, `color: --muted`, `0.82rem`
6. Filter bars: flex row, `gap: 0.6rem`, selects + search input + reset button + result count (mono, muted, right-aligned)
7. All pages use `-webkit-font-smoothing: antialiased`
8. Base font size: `14px`, line-height: `1.65`
