# skill-ui — UI for the mAIkers community

One interface across every site mAIkers Munich builds — AI Impact Network and the sites alongside it. Packaged as a coding skill so that whichever site and whichever team, the result is the same product rather than a near miss.

It is both documentation and the real stylesheets. `tokens.css` and `starter.css` are copied verbatim from the production stylesheet, so a new project starts from what actually ships.

**Open `example.html` first.** Every component in the system is on that one page.

## What is in here

```
SKILL.md                      the rules an agent reads first
example.html                  every component, rendered
verify.py                     maintainer tool: re-checks the copies
references/
  setup.md                    starting a new project
  tokens.css                  every token, its value and its purpose
  starter.css                 the component CSS, verbatim from production
  overrides.css               four rules production does not have yet — ours
  typography.md               Outfit and Inter, the scale, the hero pattern
  components.md               markup for every component
  logo-imagery.md             logo versions, clear space, minimum sizes, partner marks
  lang.js                     the DE/EN swap for a static page
assets/
  logo-hell.png               primary logo, light backgrounds
  logo.png                    reversed logo, navy only
  mark.png                    logo mark, avatars
  icon.png                    favicon and app icon
  fonts/                      Outfit and Inter as .woff2, plus fonts.css
    OFL-Outfit.txt            and the licence each one ships under
    OFL-Inter.txt
```

No framework, no build step, no dependency, no network at runtime. Two stylesheets and two fonts, all of it in the folder.

**Licensing:** the code and documentation here are MIT (see `LICENSE`). The two typefaces in `assets/fonts/` are **not** — they are SIL Open Font License 1.1, which permits this redistribution provided the licence text stays with them. Keep `OFL-Outfit.txt` and `OFL-Inter.txt` wherever the fonts go.

## Using it in a project

Copy this folder into the repository you are working in — keep its shape, the paths below assume it:

```html
<link rel="stylesheet" href="skill-ui/assets/fonts/fonts.css">
<link rel="stylesheet" href="skill-ui/references/tokens.css">
<link rel="stylesheet" href="skill-ui/references/starter.css">
<link rel="stylesheet" href="skill-ui/references/overrides.css">
<link rel="stylesheet" href="your-own.css">
```

Serve the four logo files in `assets/` at `/brand/`, or point at them relatively if you have no server root. Full instructions, including fonts without a bundler and the page skeleton, are in [`references/setup.md`](references/setup.md).

## Wiring it to a coding agent

### Claude Code

Per project:

```powershell
Copy-Item -Recurse . <your-repo>\.claude\skills\skill-ui
```

Available in every project:

```powershell
Copy-Item -Recurse . $HOME\.claude\skills\skill-ui
```

Claude Code loads it from the `name` and `description` in the SKILL.md frontmatter when the task is UI work. You can also invoke it directly with `/skill-ui`.

### Codex

Codex reads `AGENTS.md` from the repository root. Copy this folder in and point to it:

```powershell
Copy-Item -Recurse . <your-repo>\.agent\skill-ui
```

Then add to your repository's `AGENTS.md`:

```markdown
## UI work

Before writing or changing any page, component or stylesheet, read
`.agent/skill-ui/SKILL.md` and follow it. Styling is plain CSS with the
shared design tokens — no Tailwind, no utility classes.
```

This folder's own `AGENTS.md` does the same if you vendor it as a submodule.

## The rules in one screen

1. No Tailwind, no utility classes, no CSS-in-JS — plain CSS with tokens
2. Reuse a class from `starter.css` before writing a new rule
3. Colours come from `var(--token)`, never from a hex literal
4. Roughly 70% white and ice blue, 20% navy and ink, at most 10% accent
5. One headline per view carries a gradient word; one navy or gradient button per section
6. No pure black, no neon, no dark page background
7. `--teal` never carries text — use `--cyan` for accent text and links
8. "AI Impact Network" always written out in full
9. Every user-facing string exists in German and English
10. Inline SVGs carry `width` and `height` — the CSS does not size icons
11. Never remove a focus ring
12. Never invent a figure, price or date — those come from your content source