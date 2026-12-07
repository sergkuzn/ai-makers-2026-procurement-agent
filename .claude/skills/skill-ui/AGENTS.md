# UI for the mAIkers community

Read [`SKILL.md`](SKILL.md) before writing or changing any page, component, stylesheet or interface string, then open the file you need:

| File | Covers |
|---|---|
| [`example.html`](example.html) | Every component you compose pages from, rendered — look here first |
| [`references/setup.md`](references/setup.md) | Starting a new project: stylesheets, fonts, page skeleton |
| [`references/tokens.css`](references/tokens.css) | Every token, its value and what it is for |
| [`references/starter.css`](references/starter.css) | The component CSS — layout, buttons, cards, forms, tables |
| [`references/overrides.css`](references/overrides.css) | Four rules production lacks — load after `starter.css` |
| [`references/typography.md`](references/typography.md) | Outfit and Inter, the type scale, the hero pattern |
| [`references/components.md`](references/components.md) | Markup for every component, and when to use which |
| [`references/logo-imagery.md`](references/logo-imagery.md) | Logo versions, clear space, minimum sizes, partner marks |
| [`references/lang.js`](references/lang.js) | The DE/EN swap for a static page — copy it, do not retype it |

The mistakes that matter most:

- **No Tailwind, no utility classes.** Plain CSS with the design tokens. Reuse a class from `starter.css` before writing a rule.
- **Every user-facing string exists in German and English.** Never ship a single-language label.
- **Inline SVGs need `width` and `height` attributes.** The stylesheet does not size icons, so `viewBox` alone makes them fill their container.

UI only. Data access, authentication, payments and business logic are out of scope.
