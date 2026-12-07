# Logo and imagery

## The name

Always **AI Impact Network**, written out in full — in German text too. "AIN" is an internal abbreviation and never appears in the interface.

| | |
|---|---|
| ✅ | AI Impact Network |
| ❌ | AI-Impact-Network |
| ❌ | Ai Impact Network |
| ❌ | KI Impact Network |

The full lock-up reads "AI Impact Network | by mAIkers Munich". A site may add its own name after that in the `<title>`, but never in place of it.

### mAIkers

The company behind the sites. The **AI** inside the name is always picked out — that is the whole point of the wordmark.

In the logo artwork it is done with colour: all caps, with `AI` in `--teal` and the rest in ink. Plain text cannot carry that, so in writing the emphasis moves to the case: **mAIkers**.

| | |
|---|---|
| ✅ | mAIkers · mAIkers Munich · mAIkers GmbH |
| ❌ | Maikers · MAIKERS · MaiKers · maikers |

Never retype the wordmark to reproduce the colour — use the PNG.

**The live sites are not consistent yet.** Strings already shipped read `MAIKERS`, `MAIkers Consulting` and `simplymaikers.com`. Use `mAIkers` in anything new; rewriting what is already live is a content decision, not a UI one, and this skill does not make it.

## Four versions, one logo

| File | Public path | Size | Use |
|---|---|---|---|
| `logo-hell.png` | `/brand/logo-hell.png` | 1000×234 | **Primary.** White and light backgrounds |
| `logo.png` | `/brand/logo.png` | 1000×238 | **Reversed.** Navy or darker backgrounds only |
| `mark.png` | `/brand/mark.png` | 222×238 | The mark alone — avatars, profile pictures, square crops |
| `icon.png` | `/brand/icon.png` | 64×68 | Favicon and app icon |

All four are PNG with transparency. Copies live in this skill's `assets/`, for mock-ups, emails and slides built outside the app. Inside the app, reference the public path.

`logo-hell` is the default. Reach for the reversed version only when the logo genuinely sits on navy or darker — a mid grey is not dark enough and the white lettering will mush.

## Clear space

Keep free space on all sides at least as tall as the small circle on the right of the logo mark. Nothing crosses into it — no text, no border, no photo edge.

## Minimum sizes

The header already implements these:

| Context | Height | Breakpoint |
|---|---|---|
| Desktop | 42px | default |
| Tablet | 36px | ≤ 900px |
| Mobile | 30px | ≤ 400px — the digital minimum |
| Print | 12mm | — |

```css
.logo img { height: 42px; width: auto; max-width: none; display: block; object-fit: contain; }
```

The fixed height is deliberate. `height: 100%` makes Safari squash the logo inside the flex row.

## Never

- Distort or stretch it — the aspect ratio is fixed
- Recolour it, or replace the mark's gradient with a flat colour
- Redraw the mark
- Add a shadow, outline or glow
- Place it on a busy photo. If it must sit on an image, put it on a solid navy bar first.

## Partner and sponsor logos

Partner logos appear in their **original or dark version**, at the same visual size, never tinted with the brand gradient and never placed on it. Label the block "Hosts & partners". The `.sponsors` / `.sp` classes handle the sizing.

Third-party marks are not part of this skill's assets. Get them from the partner. With no logo to hand, a text wordmark inside `.sp` is the documented fallback — `example.html` shows it.
