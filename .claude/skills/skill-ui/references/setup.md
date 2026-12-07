# Starting a new project

What to do on day one so the new site looks like the rest of the mAIkers family rather than approximately like it.

Nothing here is tied to a framework. The design system is two stylesheets and two typefaces; it works in Next.js, Astro, Vite, Rails, plain HTML.

## 1. Load the two stylesheets, in this order

Copy this skill's folder into your project and keep its shape; these paths assume it sits at `skill-ui/`.

```html
<link rel="stylesheet" href="skill-ui/assets/fonts/fonts.css">
<link rel="stylesheet" href="skill-ui/references/tokens.css">
<link rel="stylesheet" href="skill-ui/references/starter.css">
<link rel="stylesheet" href="skill-ui/references/overrides.css">
<link rel="stylesheet" href="your-own.css">
```

If you flatten them somewhere else, fine — just flatten all three together, and remember `fonts.css` finds the `.woff2` files relative to itself, so it has to keep its own folder.

Order matters: `starter.css` is written entirely in `var(--token)`, so it needs `tokens.css` first, and `overrides.css` has to come after it to win. `overrides.css` is four rules the system needs that production's stylesheet does not have yet — read its header before you skip it. Your own stylesheet comes last and should be small — if it is growing, you are probably rebuilding something `starter.css` already has.

In a bundler, the same thing as imports:

```js
import "./skill-ui/assets/fonts/fonts.css";
import "./skill-ui/references/tokens.css";
import "./skill-ui/references/starter.css";
import "./skill-ui/references/overrides.css";
import "./your-own.css";
```

## 2. The fonts ship with this skill

Outfit for headings and key figures, Inter for everything else. Both variable, both SIL Open Font License 1.1, both in `assets/fonts/` — you do not have to fetch anything.

Load `fonts.css` **before** the other two stylesheets, as in step 1.

`fonts.css` declares all four faces (Outfit and Inter, latin and latin-ext) with the right `unicode-range` and `font-display: swap`. The paths inside it are relative, so the folder works wherever you put it — including over `file://`, which is what makes a single-file mockup render in the real typefaces.

```
assets/fonts/
  fonts.css
  outfit-latin-wght-normal.woff2        32 KB
  outfit-latin-ext-wght-normal.woff2    15 KB
  inter-latin-wght-normal.woff2         48 KB
  inter-latin-ext-wght-normal.woff2     85 KB
  OFL-Outfit.txt   OFL-Inter.txt
```

Keep the two `OFL-*.txt` files next to the fonts. The licence allows redistribution — that is why they can ship here at all — on condition that its text travels with them. The rest of this skill is MIT; the fonts are not.

**In a bundler you may prefer the npm packages instead.** Same files, same version, and they update with your lockfile:

```bash
npm install @fontsource-variable/outfit @fontsource-variable/inter
```

```js
import "@fontsource-variable/inter";
import "@fontsource-variable/outfit";
```

Either route is fine. Do not do both.

**Never link to `fonts.googleapis.com`.** Every request to it sends the visitor's IP to a third party, which is exactly what this system avoids. Audiences here are largely German and this is a documented position, not a preference.

If the fonts fail to load the page still works — `--display` and `--body` fall back to `system-ui` — but the headings lose the brand's voice. Outfit is geometric and wide; if a heading looks like your OS default, it did not load. Check that before you judge a layout.

Outfit has no italic cut. The one italic in the system, `.hero h1 em`, is synthesised by the browser — that is what the live site does too, not an oversight.

## 3. Page skeleton

```html
<body>
  <header class="top">
    <div class="wrap hdr">
      <a class="logo" href="/"><img src="/brand/logo-hell.png" alt="AI Impact Network"></a>
      <nav class="nav">
        <a class="nl" href="/events">Events</a>
        <a class="btn navy" href="/contact">Book a call</a>
      </nav>
    </div>
  </header>

  <main>
    <section class="band">
      <div class="wrap">
        <div class="sec-h">
          <div>
            <p class="eyebrow">For companies</p>
            <h2>Three ways your company benefits</h2>
          </div>
        </div>
        <div class="grid3">
          <!-- .feat cards -->
        </div>
      </div>
    </section>

    <section class="band soft">
      <div class="wrap"><!-- ... --></div>
    </section>
  </main>

  <footer><!-- ... --></footer>
</body>
```

Three habits carry most of the look:

- **Everything lives inside `.wrap`.** It centres at 1180px and handles the phone gutters.
- **Sections are `section.band`,** and they alternate with `section.band.soft`. Two of the same in a row read wrong. The footer is `band.soft`, so the last content section has to be white — count back from the footer.
- **`.sec-h` opens a section** — eyebrow, headline, optional action on the right.

## 4. Copy the brand assets

Take the four files from this skill's `assets/` and serve them at `/brand/`:

The markup in this skill writes `src="/brand/logo-hell.png"`, which needs a server root. A single-file mockup opened over `file://` has none — there, point at the files relatively (`src="assets/logo-hell.png"`, which is what `example.html` does) and switch to `/brand/` when the page gets a server.

| | |
|---|---|
| `logo-hell.png` | the default, on white and light backgrounds |
| `logo.png` | reversed, on navy or darker only |
| `mark.png` | the mark alone, for avatars and square crops |
| `icon.png` | favicon and app icon |

Do not redraw, recolour or regenerate them. See `logo-imagery.md`.

## 5. Check it before you build on it

Open `example.html` from this skill next to your page. Every component the system has is on it. If your buttons, cards or form fields look different from the ones there, something is wrong in your setup — usually the stylesheet order, or the fonts not loading.

## What you still have to decide

The design system gives you the vocabulary, not the page. It does not contain a hero, a footer, a pricing table or a nav for your site — those are yours to compose from `.wrap`, `.band`, `.sec-h`, the grids and the cards.

When you need something genuinely new, build it from the tokens and the existing measurements (12–14px radius on cards, 88px between sections, 1px `--line` borders, shadows only on hover) so it sits beside the rest instead of next to it.
