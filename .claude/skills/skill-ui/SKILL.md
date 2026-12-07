---
name: skill-ui
description: Build user interface in the mAIkers community design system — the shared look across AI Impact Network and every site alongside it. Use when writing or changing any page, component, stylesheet or interface copy that has to match the others: colours, typography, buttons, cards, pills, forms, tables, layout or logo usage. Ships the real tokens and component CSS, and rejects Tailwind, utility classes and ad-hoc styling.
---

# UI for the mAIkers community

One set of colours, type, components and wording for everything mAIkers Munich builds — AI Impact Network and every site alongside it. The sites carry different names and different content; the interface is the same.

## Scope

**In scope:** layout, colour, typography, components, logo usage, and the structural side of interface text — that every label exists in German and English, and that it sits in markup the language switch will not destroy.

**Out of scope:** data access, authentication, payments, mail, business logic. Also out of scope, deliberately: tone of voice, marketing copy, photography art direction and the community's own figures. Those are brand decisions that live with the content, not with the design system — this skill says how a `.kpi` looks, never what number belongs in it.

## Getting started

Start with `references/setup.md`. In short: load `references/tokens.css`, then `references/starter.css`, install Outfit and Inter locally, copy `assets/` to `/brand/`. You now have the real colours, type, buttons, cards, forms and layout. Build pages from those classes instead of inventing new ones.

Nothing here is tied to a framework — it is two stylesheets and two typefaces, so it works in Next.js, Astro, Vite, Rails or plain HTML.

If the project you are in already loads these tokens and classes from its own stylesheet, use what is there and do **not** paste `tokens.css` or `starter.css` in on top of it.

## Rules that are not negotiable

1. **No Tailwind, no utility classes, no CSS-in-JS.** No `class="flex gap-4 rounded-lg"`. The system is plain CSS with design tokens. If you catch yourself writing utilities, stop and find the existing class.

2. **Reuse before you write.** `starter.css` already has layout, buttons, pills, cards, panels, forms, tables, notices and grids. Search it before adding a rule. New CSS goes in your own stylesheet, loaded last, and should stay small.

3. **Colours come from tokens, never from literals.** Write `var(--navy)`, never the hex it resolves to. `references/tokens.css` has every token, its value and what it is for.

4. **Keep the 70 / 20 / 10 balance.** Roughly 70% white and ice blue, 20% navy and ink, at most 10% accent. The page should read calm and bright.

5. **At most one headline per view carries a gradient word**, and **at most one navy or gradient button per `section.band`** — everything else is ghost. The header sits outside that budget (its CTA is always `.btn.sm.pri.join`); a form's submit button inside a section spends that section's one. Key figures (`.kpi b`) and the primary button (`.btn.pri`) are the gradient's other two sanctioned uses and do not count against the headline budget. Outside those three places the gradient is not a surface treatment.

6. **No pure black (`#000`), no neon, no dark page background.** The dark look was retired on 19 Oct 2026. `color-scheme` is `light` and stays that way.

7. **`--teal` never carries text.** It is for graphics and the logo mark only — it fails contrast on white. For accent text and links use `--cyan`, which is dark enough. The two look alike in a swatch and are not interchangeable.

8. **The name is always "AI Impact Network", written out in full** — in German text too. "AIN" is an internal abbreviation and never appears in the interface. Never "AI-Impact-Network", "Ai Impact Network" or "KI Impact Network". This is the organisation behind the sites; an individual site may carry its own name as well, but the logo and this spelling do not change.

9. **Every user-facing string exists in German and English.** The mechanism is your project's choice; a single-language label is not. German is the default — English is reached through the `.lang` switch, never the other way round, and `<html lang>` follows. For a static page use `references/lang.js`, and mind the trap it documents: the pair goes on an element with **no element children**, or the swap wipes what is inside, the hero's `<em class="grad">` included.

10. **Icons carry `width` and `height` attributes.** Apart from `.feat .ic svg`, the stylesheet does not size them — `viewBox` alone makes an icon expand to fill its container. 16×16 inline, 14×14 for arrows, 18×18 in a notice, 22×22 in an offer-row tile, 26×26 in a card tile. `references/components.md` has the table.

11. **Never remove a focus ring.** `:focus-visible` is styled globally with `--cyan`. Keyboard users check in at events on a phone.

12. **Never invent a number.** This skill says how a `.kpi` looks, not what goes in it. Community figures, prices and dates come from your content source — if you do not have one, leave the slot out rather than filling it with something plausible.

## Before you write a component

- Is there a class in `starter.css` that already does this? → use it
- Does the project you are in already wrap that class in a component? → use that instead of raw markup
- Are both language strings written?
- Does the section already have a navy or gradient button? → yours is a ghost
- Is every colour a token?
- Does every inline SVG have `width` and `height`?

## Files

| File | Covers |
|---|---|
| `example.html` | **Open this first.** Every component you compose pages from, rendered |
| `references/setup.md` | Starting a new project: stylesheets, fonts, page skeleton |
| `references/tokens.css` | Every token, its value and what it is for |
| `references/starter.css` | The component CSS — layout, buttons, pills, cards, forms, tables |
| `references/overrides.css` | Four rules the system needs that production lacks. Load after `starter.css` |
| `references/typography.md` | Outfit and Inter, the type scale, the hero pattern |
| `references/components.md` | Markup for every component, and when to use which |
| `references/logo-imagery.md` | Logo versions, clear space, minimum sizes, partner marks |
| `references/lang.js` | The DE/EN swap for a static page — copy it, do not retype it |

Read the one you need; they are not meant to be loaded all at once.

## Assets

`assets/` holds the four official brand files. All are PNG with transparency. Serve them at `/brand/`.

| File | Size | Use |
|---|---|---|
| `logo-hell.png` | 1000×234 | Primary logo, on white and light backgrounds |
| `logo.png` | 1000×238 | Reversed logo, on navy or darker **only** |
| `mark.png` | 222×238 | Logo mark alone — avatars, profile pictures, square crops |
| `icon.png` | 64×68 | Favicon and app icon |

Never redraw the mark, never flatten its gradient to a solid colour, never recolour, distort, outline or shadow it. See `references/logo-imagery.md`.

`assets/fonts/` holds Outfit and Inter as variable `.woff2`, with `fonts.css` ready to link and the two OFL licence files. Load `fonts.css` before `tokens.css`; never link to `fonts.googleapis.com`.

## Where this comes from

`tokens.css`, `starter.css` and the four assets are copied verbatim from the production stylesheet of the live site — they are what ships, not an interpretation of it. `verify.py` re-checks that, and is for whoever maintains this skill; you do not need it to use the system.
