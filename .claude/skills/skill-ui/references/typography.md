# Typography

Two typefaces. **Outfit speaks up, Inter explains.**

Both are free under the SIL Open Font License, ship with this skill in `assets/fonts/`, and are loaded **locally** as variable fonts — never from a CDN. Never add a `<link>` to `fonts.googleapis.com`: this system makes no outside font requests, and that is a documented GDPR position, not a preference. `references/setup.md` has the install.

If the fonts are missing, `--display` and `--body` fall back to the system sans-serif and the page still works — but the headings lose the brand's voice, so check Outfit is loading before judging a layout.

## The two families

| | Outfit (`var(--display)`) | Inter (`var(--body)`) |
|---|---|---|
| Used for | Headings, key figures | Body text, buttons, labels, everything else |
| Weights | 700, 800 | 400, 500, 600 |
| Tracking | −0.02em (−0.025em in the hero) | normal |
| Line height | 1.1 for headings | 1.6 |

`h1`–`h4` already get `var(--display)`, the tracking and `text-wrap: balance` from the global stylesheet. You do not need to set them again.

## The scale

Every size below is already implemented by the class in the last column. **Use the class — do not set a size.** The exact declarations are in `references/starter.css`; if a number here ever disagrees with the stylesheet, the stylesheet is right.

| Role | Font | Size | Weight | Class |
|---|---|---|---|---|
| Hero headline | Outfit | 40–66px, fluid | 800 | `.hero h1` |
| Section headline | Outfit | 28–42px, fluid | 800 | `.sec-h h2` |
| Card title | Outfit | 17px | 700 | `.feat h3`, `.offer h3` |
| Key figure | Outfit | 26px and up, gradient | 800 | `.kpi b` |
| Eyebrow | Inter | 12px, uppercase, tracking 0.16em | 600 | `.eyebrow` |
| Lead paragraph | Inter | 17px, colour `--fg2` | 400 | `.hero .lede` |
| Body | Inter | 15px, line height 1.6 | 400 | `body` default |
| Small | Inter | 13px | 400 | `.small` |
| Tiny / caption | Inter | 12px | 400 | `.tiny` |

Numbers that sit in a column or update live get `.num`, which switches on tabular figures so they stop jittering.

## The hero pattern

The hero headline is one sentence in two halves: a plain statement, then the point, highlighted. The highlight is italic and carries the gradient.

```tsx
<h1>
  {L("Münchens KI-Community.", "Munich's AI community.")}{" "}
  <em className="grad">{L("Für dein Unternehmen.", "For your company.")}</em>
</h1>
```

`.hero h1 em` adds a little right padding so the italic does not clip. Italics appear **only** here — nowhere else in the interface.

**At most one headline per view carries a gradient word.** If the hero already has one, every heading below it is plain navy. Key figures and the primary button use the gradient too — those are separate uses and do not spend the headline's budget.

## Eyebrows

An eyebrow is the small uppercase label above a section headline. It is `--blue`, never `--teal`, and it is a label, not a sentence — two or three words, no full stop.

```tsx
<p className="eyebrow">{L("Für Unternehmen", "For companies")}</p>
<h2>{L("Drei Wege, wie dein Unternehmen profitiert", "Three ways your company benefits")}</h2>
```

## Long-form text

Prose pages — legal text, guides, event descriptions — go inside `.prose` within `.narrow`. **The measure that wins is `.prose`'s own `max-width: 68ch`** — 644px at Inter 15px, measured, not `.narrow`'s 760px, because `.prose` is defined later at the same specificity. `.narrow` still caps anything else in the column.

`.prose` also sets `white-space: pre-line`, which turns every newline in hand-written HTML into a visible break. Add `.html` (from `overrides.css`) when your prose is markup rather than a database field — `components.md` explains why. Body copy elsewhere should stay near 46–58 characters per line; `.hero .lede` does this with `max-width: 46ch`.

## Print

For anything that leaves the screen: headings from 24pt Outfit ExtraBold, body 9–11pt Inter Regular. Italics only for the one highlighted word in the hero.
