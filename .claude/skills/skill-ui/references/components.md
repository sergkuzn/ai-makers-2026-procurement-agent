# Components

The classes below are the shared contract. They work in any stack — Next.js, Astro, Rails, plain HTML — because they are just CSS. **Markup is given as HTML.** If your project already wraps these classes in components of its own, prefer those over hand-written markup.

Reuse before you write. Add new CSS only when nothing here fits.

`example.html` in this skill renders every component on one page. Open it when you want to see what something should look like.

---

## Buttons

Pill shape, 10×18px padding, 14px, weight 600. Four kinds, and the choice is about who the action is for:

| Class | Looks like | Use for |
|---|---|---|
| `.btn.navy` | Solid navy | The main action aimed at **companies** — "Book a call". Everywhere except the header |
| `.btn.pri` | Gradient | The main action aimed at the **community** — "Join the Community", ticket booking |
| `.btn.ghost` | White, grey border | The secondary action standing next to one of the above |
| `.btn` | White, grey border | Plain button; same as ghost |
| `.btn.danger` | Red fill, dark text | Destructive confirmation only |
| `.btn.sm` | Smaller, 6×12px | Inside table rows, dense toolbars and the header |
| `.btn.join` | Gradient, no border | **Header only.** Add it to `.btn.sm.pri`; it hides itself below 900px |

**At most one navy or gradient button per section.** If the section already has one, yours is a ghost.

```html
<div class="hstack">
  <a class="btn navy" href="/contact">Book a call →</a>
  <a class="btn ghost" href="/events">Next event</a>
</div>
```

Disabled comes from `[disabled]` or `aria-disabled="true"` — do not add a class. For an action that reads as a link, use `.linkbtn` (`.linkbtn.bad` for a destructive one).

---

## Pills

Small status and category labels. `.pill` is the base; a tone class colours it. **Fills are strong and carry dark text, never white.**

| Class | Meaning |
|---|---|
| `.p-ok` | Confirmed, published |
| `.p-warn` | Waitlist, pending |
| `.p-bad` | Cancelled, failed |
| `.p-cyan` | Informational highlight — "Invitation only" |
| `.p-grey` | Neutral — draft, archived |

```html
<span class="pill p-ok dot">Confirmed</span>
<span class="pill p-cyan">Invitation only</span>
```

Add `dot` for a state, leave it off for a category.

---

## Icons

Line icons on a 24px grid, 2px stroke, round caps, `currentColor`, `fill="none"`. **No filled, multicoloured or 3D icons.**

**The SVG must carry `width` and `height` attributes.** The stylesheet does not size icons — `viewBox` alone makes the icon expand to fill its container, which looks like a layout bug and is the most common mistake when building a page from these classes.

```html
<svg width="16" height="16" viewBox="0 0 24 24" fill="none"
     stroke="currentColor" stroke-width="2" stroke-linecap="round"
     stroke-linejoin="round" aria-hidden="true">
  <rect x="3" y="5" width="18" height="16" rx="2"/><path d="M16 3v4M8 3v4M3 11h18"/>
</svg>
```

| Context | Size |
|---|---|
| Inline with text, metadata rows | 16×16 |
| Inside a notice | 18×18 |
| Arrows in buttons and links | 14×14, stroke 2.5 |
| Inside a `.feat` icon tile | 26×26 |
| Inside an `.offer .row` icon tile | 22×22 (the tile itself is 44×44) |

Icons sit on an ice-blue tile with a 10px radius (`.feat .ic`, `.offer .row > .ic`).

`.feat .ic svg` is the **one** place the stylesheet sets a size for you. Write the attributes anyway: they are what the icon falls back to before the CSS arrives, and they travel with the SVG if it is ever moved out of the tile.

---

## Cards

| Class | What it is |
|---|---|
| `.feat` | Feature card — 1px border, 14px radius, 22px padding. Border turns blue and a shadow appears on hover |
| `.ecard` | Event card — image on top, body below, lifts 3px on hover |
| `.platform` | Large panel — 24px radius, soft navy shadow |
| `.panel` | Standard content panel; also wraps forms |

A card carries one idea. If you need a second heading inside one, it probably wants to be two cards.

```html
<article class="feat">
  <div class="ic"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="2" stroke-linecap="round" stroke-linejoin="round">…</svg></div>
  <h3>Find talent &amp; experts</h3>
  <p>Meet AI developers and data scientists at our meetups.</p>
</article>
```

### Event cards

`.ecard` has three parts and three helper classes that go with it: `.meta` for the detail rows, `.price` for a fee, `.datebox` for a standalone date badge.

```html
<a class="ecard" href="/events/agents-in-production">
  <div class="im" style="background-image:url(/img/event.webp)">
    <span class="pill p-ok dot">Published</span>
  </div>
  <div class="body">
    <h3>Agents in production</h3>
    <div class="meta">
      <div><svg width="16" height="16" …></svg> 14 Jan 2027, 18:30</div>
      <div><svg width="16" height="16" …></svg> Munich · Celonis</div>
    </div>
  </div>
  <div class="foot">
    <span class="price">€0 <small>Members</small></span>
    <span class="btn sm">Book ticket</span>
  </div>
</a>
```

`.meta` icons are 16×16 and pick up `--cyan`. `.price` is Outfit 18px with the qualifier in `<small>` underneath. `.datebox` is the 64×70 day/month badge used where there is no image to put a date on.

---

## Layout

| Class | Does |
|---|---|
| `.wrap` | Centres content at max 1180px and adds the safe-area gutters |
| `.narrow` | Caps the column at 760px. Note `.prose` inside it caps itself tighter, at 68ch |
| `section.band` | A page section: 88px vertical padding, 64px below 640px, bottom hairline |
| `section.band.soft` | The same on ice blue |
| `.sec-h` | Section header row — eyebrow, headline, optional action on the right |
| `.sec-h.center` | Centred variant |
| `.grid2` `.grid3` `.grid4` | Equal columns; collapse to 2 below 980px and to 1 below 620px |
| `.stack` / `.stack-lg` | Vertical flow, 14px / 28px gap |
| `.hstack` | Horizontal row, 10px gap, wraps, items centred |
| `.between` | Adds `justify-content: space-between` |

**Alternate `band` and `band.soft` down the page.** Two white sections in a row make the page feel flat; two ice-blue ones in a row make it feel grey.

**The footer is a `band.soft`**, so the last content section above it has to be white. Lay the page out counting back from the footer, not forward from the hero.

```html
<section class="band soft">
  <div class="wrap">
    <div class="sec-h">
      <div>
        <p class="eyebrow">For companies</p>
        <h2>Three ways your company benefits</h2>
      </div>
      <a class="btn ghost" href="/contact">Get in touch</a>
    </div>
    <div class="grid3"><!-- .feat cards --></div>
  </div>
</section>
```

---

## Header

```html
<header class="top">
  <div class="wrap hdr">
    <a class="logo" href="/"><img src="/brand/logo-hell.png" alt="AI Impact Network"></a>
    <nav class="nav">
      <a class="nl on" href="/events">Events</a>
      <a class="nl" href="/community">Community</a>
      <span class="lang"><a class="on" href="#" data-lang="de">DE</a><a href="#" data-lang="en">EN</a></span>
      <a class="btn sm ghost" href="/login">Log in</a>
      <a class="btn sm pri join" href="/events">Join Now</a>
    </nav>
  </div>
</header>
```

`header.top` is sticky with a blurred white background. The logo height is fixed at 42px and steps down to 36px and 30px on smaller screens — do not override it, and do not use `height: 100%` (Safari squashes the logo in the flex row).

**The header CTA is always `.btn.sm.pri.join`, whoever the page is for.** The navy-for-companies / gradient-for-community split above governs the page body; in the header the constraint is space, and it wins. So a page aimed at companies has a gradient button in the header and a navy one in the hero, for the same action. That is correct, not a slip.

`.sm` keeps it short and `.join` hides it below 900px, where the burger takes over — a full-size button here overflows a 375px screen sideways.

**Because `.join` hides itself, repeat that link inside `details.mnav`.** Otherwise your only conversion button disappears on a phone.

**Do not wrap a header button's label in a `<span>`.** Below 900px `starter.css` hides them — `.nav .btn.sm > span:not(.av) { display: none }`, which is there so an avatar button collapses to just the avatar. A bilingual label therefore goes directly on the `<a>` (`<a class="btn sm pri join" data-de="…" data-en="…">`), never in a child span. Wrap it and the button goes blank on every phone, silently.

**`details.mnav` has no JavaScript, so it does not close** on an outside click or on Escape. That is the trade for zero script; if it matters on your page, add the handler yourself.

**Below 900px the `.nl` links are hidden**, so the header needs `details.mnav` — a burger that opens the same links in a drop panel. It is CSS and `<details>`, no JavaScript. Without it your navigation simply disappears on a phone.

```html
<nav class="nav">
  <a class="nl on" href="/events">Events</a>
  <a class="nl" href="/community">Community</a>
  <span class="lang"><a class="on" href="#" data-lang="de">DE</a><a href="#" data-lang="en">EN</a></span>
  <a class="btn navy" href="/contact">Book a call</a>

  <details class="mnav">
    <summary aria-label="Menu"><span></span><span></span><span></span></summary>
    <div>
      <a href="/events">Events</a>
      <a href="/community">Community</a>
    </div>
  </details>
</nav>
```

`.mnav` is itself hidden above 900px, so the two sets of links never show at once. Keep them in step — a link added to `.nl` and forgotten in `.mnav` exists only on desktop.

---

## Footer

There is no dedicated footer class — a footer is a `band.soft` with the layout pieces inside it, so it inherits the page rhythm automatically.

```html
<footer class="band soft" style="border-bottom:0">
  <div class="wrap">
    <div class="grid4">
      <div class="stack">
        <img src="/brand/logo-hell.png" alt="AI Impact Network" style="height:30px">
        <p class="small mute">Munich's AI community.</p>
      </div>
      <div class="stack">
        <p class="eyebrow">Community</p>
        <a href="/events">Events</a>
        <a href="/speakers">Speakers</a>
      </div>
      <!-- … -->
    </div>
  </div>
</footer>
```

Use the light logo — the footer is ice blue, not navy. Set `border-bottom: 0` so the last band does not draw a hairline against the end of the page.

---

## Hero

```html
<section class="hero">
  <div class="photo"></div>
  <div class="wrap">
    <div class="txt">
      <p class="eyebrow">Munich's largest AI community</p>
      <h1>Munich's AI community. <em class="grad">For your company.</em></h1>
      <p class="lede">Find AI talent and make your company visible in the scene.</p>
      <div class="ctas">
        <a class="btn navy" href="/contact">Book a call →</a>
        <a class="btn ghost" href="/events">Next event</a>
      </div>
    </div>
  </div>
</section>
```

Text on white at the left, photo bleeding off the right edge behind a white-to-transparent scrim. Below 900px the photo moves above the text and becomes a 300px band.

**A hero without a photo needs one line of your own CSS.** `.hero .wrap` is a two-column grid sized for a photo (`minmax(0, 560px) 1fr`, `min-height: 560px`). Drop `.photo` and the second column stays — 620px of nothing at 1280px, under a forced 560px of height. Collapse it:

```css
/* in your stylesheet, not in starter.css */
.hero.solo .wrap { grid-template-columns: minmax(0, 760px); min-height: 0; }
```

```html
<section class="hero solo"> … </section>
```

`example.html` uses exactly this. It is an override rather than a class in `starter.css` because the stylesheet is a verbatim copy of production, and production has no photo-less hero yet.

**`.offer .th` is a photo slot.** It is a 220px column holding `background-image`. With no photo it collapses to an empty column, so either give it one, or fill it with a two-token gradient as `example.html` does — that is a placeholder standing in for an image, not the brand gradient, so rule 5 does not apply to it. Never put `var(--grad)` there.

**`.hero .photo` ships pointing at a photo that will not exist in your project.** Override that one `background-image` with your own, and read `logo-imagery.md` first — real event photos, no stock, nothing AI-generated posing as an event.

The `<em class="grad">` is the one gradient word. If your hero has it, every heading below is plain navy.

---

## Offer rows

A wide clickable row — icon tile, text, chevron, thumbnail. Use it where a grid of cards would be too heavy, such as a short list of things a visitor can do.

```html
<div class="offers">
  <a class="offer" href="/recruiting">
    <div class="row">
      <div class="ic"><svg width="22" height="22" …></svg></div>
      <div>
        <h3>Find talent &amp; experts</h3>
        <p>Meet AI developers and data scientists at our meetups.</p>
      </div>
      <svg width="18" height="18" …></svg>
    </div>
    <div class="th" style="background-image:url(/img/recruiting.webp)"></div>
  </a>
</div>
```

The thumbnail is hidden below 640px.

---

## Avatars

```html
<span class="av">LH</span>                                  <!-- initials -->
<span class="av round"><img src="…" alt=""></span>          <!-- a person -->
<span class="av logo-av"><img src="…" alt=""></span>        <!-- a company logo -->
```

36px, 10px radius by default. `round` for people in a social context. `logo-av` adds padding and switches to `object-fit: contain` so a logo is not cropped.

---

## Forms

| Class | Does |
|---|---|
| `.panel` | Wraps the form |
| `.field` | One field: label, control, optional `.hint` |
| `.inp` | Text input; `textarea` and `select` take it too |
| `.row` | Two fields side by side |
| `.check` | Checkbox with its label |
| `.radio-cards` / `.rc` | Radio options as selectable cards |
| `.switch` / `.toggle` | On/off switch with title and description |
| `.form-actions` | Button row at the end — right aligned, full width on mobile |
| `.fsec-h` | Panel header: title, description, optional action |

```html
<form class="panel stack">
  <div class="fsec-h">
    <div><h3>Your profile</h3><p>Other members can see this.</p></div>
  </div>

  <div class="row">
    <div class="field"><label for="fn">First name</label><input id="fn" class="inp"></div>
    <div class="field"><label for="ln">Last name</label><input id="ln" class="inp"></div>
  </div>

  <div class="field">
    <label for="em">Email</label>
    <input id="em" class="inp" type="email" placeholder="name@company.de">
    <p class="hint">We only use this for tickets and the newsletter.</p>
  </div>

  <label class="check"><input type="checkbox"> Show me in the member directory</label>

  <div class="form-actions">
    <span class="note">Saved automatically</span>
    <button class="btn ghost" type="button">Cancel</button>
    <button class="btn pri">Save</button>
  </div>
</form>
```

Every input needs a real `<label for>`. Placeholder text is not a label.

---

## Tables

Wrap every table in `.tbl-wrap` so it scrolls on a phone instead of breaking the layout. `td.r` and `th.r` right-align numeric columns, and numbers get `.num` for tabular figures.

```html
<div class="tbl-wrap">
  <table>
    <thead><tr><th>Event</th><th class="r">Tickets</th></tr></thead>
    <tbody>
      <tr><td>Agents in production</td><td class="r num">128</td></tr>
    </tbody>
  </table>
</div>
```

---

## Feedback

| Class | Use |
|---|---|
| `.notice` | Inline message with an icon. Add `info`, `ok` or `bad`; plain is a warning |
| `.empty` | Empty state |
| `.kpis` / `.kpi` | A row of headline figures |
| `.bar` | Capacity bar — `<div class="bar"><i style="width:72%"></i></div>` |
| `.tok` | Monospace token or code fragment |
| `details.box` | Collapsible section |

```html
<div class="notice bad" role="alert">
  <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
       stroke-width="2" stroke-linecap="round">…</svg>
  <div>The code has expired. Request a new one.</div>
</div>
```

`bad` gets `role="alert"`, the others `role="status"`.

An empty state is never just "No results". Say what is missing and offer the action that fixes it:

```html
<div class="empty">
  <p>No events published yet.</p>
  <a class="btn ghost" href="/events/new">Create an event</a>
</div>
```

---

## Images

Two rules, wherever an image appears:

- **Write a real `alt`.** If the image carries meaning, describe it; if it is decoration, it belongs in CSS as a `background-image`, not in an `<img>`.
- **`.gallery` figures get a navy-to-transparent scrim** behind the caption, so white text stays readable over any photo. That is in the stylesheet — do not add your own.

The skill ships no images except the four brand files in `assets/`. Where a component has an image slot and you have no image, see `.hero.solo` for the hero and the `.offer .th` note below for rows.

## Gallery and prose

`.gallery` is a mixed-size photo grid; the first figure spans two rows. Captions sit on a navy-to-transparent scrim so white text stays readable.

```html
<div class="gallery">
  <figure style="background-image:url(/img/meetup.webp)"><figcaption>Full house</figcaption></figure>
  …
</div>
```

Long-form text goes in `.prose` inside `.narrow`.

**`.prose` is `white-space: pre-line`, and that will bite you.** In the live app the text comes out of a database field, where the author's own line breaks have to survive — so the stylesheet preserves them. In hand-written HTML it means every source newline *and every indent* renders as a visible break: format your paragraphs normally and the page comes out ragged.

Two ways out, and the first is better:

```html
<!-- prose that is markup, not a text field -->
<div class="narrow prose html"> … </div>
```

`.prose.html` is in `references/overrides.css` and simply restores `white-space: normal`. The alternative — keeping each paragraph on one unbroken source line — works, but it makes the file unreadable and every later edit produces a useless diff.

Leave `.prose` alone, without `.html`, when the text really does come from a textarea.

---

## Measurements

The classes already implement these. They are here so you can tell whether something looks wrong, not so you can retype them.

| | |
|---|---|
| Content width | 1180px (`.wrap`), 760px (`.narrow`), 68ch = 644px (`.prose`) |
| Section spacing | 88px, 64px below 640px |
| Card radius | 12–14px |
| Large panel radius | 24px |
| Pill and button radius | 999px |
| Avatar radius | 10px or round |
| Icon tile radius | 10px |
| Card border | 1px `var(--line)` |
| Shadow | `var(--shadow)` at rest, `var(--shadow-lg)` lifted |

Shadows are navy-tinted, never black, and on feature cards they appear **only on hover** — at rest the card is held by its border.
