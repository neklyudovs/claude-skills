---
name: ios-html-presentation
description: Create or fix HTML presentations that work on iPhone and iPad, including iOS QuickLook (no JavaScript). Use when the user wants a presentation to work on iPhone, asks why navigation arrows don't work on iPhone, wants to share a presentation via iMessage or AirDrop, or creates a self-contained HTML slideshow. Always extends the frontend-slides skill with iOS-specific constraints.
version: 1.0.0
---

# iOS HTML Presentation

Create fully self-contained HTML presentations that work in **every iOS context**: Safari, Files app, iMessage attachments, AirDrop, and — most critically — **iOS QuickLook**, which runs **zero JavaScript**.

## Core Problem: iOS QuickLook Kills JavaScript

When an iPhone user opens an HTML file via iMessage, AirDrop, or the Files app, iOS opens it in **QuickLook** — not Safari. QuickLook is a document previewer that **does not execute JavaScript at all**.

This means:
- `onclick`, `addEventListener`, arrow button JS handlers → **dead on arrival**
- JS-based slide navigation → **never works in QuickLook**
- External image URLs (Unsplash, CDN) → **blocked** (no network in QuickLook)

**Solution: CSS-only radio button navigation + base64 embedded images.**

---

## Architecture: CSS-Only Radio Navigation

### DOM Structure (critical — order matters)

```html
<body>
  <!-- 1. Radio inputs FIRST — must be siblings of AND before #slides and .nav -->
  <input type="radio" id="s1" name="slide" checked>
  <input type="radio" id="s2" name="slide">
  <input type="radio" id="s3" name="slide">
  <!-- ... all N inputs ... -->

  <!-- 2. Slides container -->
  <div id="slides">
    <!-- SLIDE 1: cover -->
    <div class="slide slide-cover">...</div>
    <!-- SLIDE 2: ... -->
    <div class="slide">...</div>
    <!-- ... -->
  </div>

  <!-- 3. Nav AFTER slides -->
  <div class="nav">
    <div class="nav-inner">
      <!-- Prev labels (N-1 total, for slides 1..N-1) -->
      <label class="nav-btn nav-prev" for="s1">←</label>
      <!-- ... -->
      <label class="nav-btn nav-prev" for="sN-1">←</label>

      <div class="nav-dots"></div>
      <span class="nav-counter-wrap">
        <span class="cnt-1">1 / N</span>
        <span class="cnt-2">2 / N</span>
        <!-- ... -->
        <span class="cnt-N">N / N</span>
      </span>

      <!-- Next labels (N-1 total, for slides 2..N) -->
      <label class="nav-btn nav-next" for="s2">→</label>
      <!-- ... -->
      <label class="nav-btn nav-next" for="sN">→</label>
    </div>
  </div>
</body>
```

**Why order matters:** The CSS `~` general sibling combinator only matches elements that come AFTER the reference. Radio inputs must precede both `#slides` and `.nav` at the same DOM level.

### CSS Navigation Rules

```css
/* Hide all radio inputs */
input[name="slide"] { display: none; }

/* Hide all slides by default */
.slide { display: none; }

/* Show active slide */
#s1:checked ~ #slides .slide:nth-child(1) { display: flex; }
#s2:checked ~ #slides .slide:nth-child(2) { display: flex; }
/* ... repeat for all N slides ... */

/* Hide ALL nav buttons by default */
label.nav-btn { display: none; }

/* Show correct prev/next buttons per active slide */
/* Slide 1: only next to slide 2 */
#s1:checked ~ .nav .nav-next[for="s2"] { display: flex; }
/* Slide 2: prev to 1, next to 3 */
#s2:checked ~ .nav .nav-prev[for="s1"] { display: flex; }
#s2:checked ~ .nav .nav-next[for="s3"] { display: flex; }
/* ... repeat pattern for all slides ... */
/* Last slide: only prev */
#sN:checked ~ .nav .nav-prev[for="sN-1"] { display: flex; }

/* Counter */
.nav-counter-wrap span { display: none; }
#s1:checked ~ .nav .cnt-1 { display: inline; }
#s2:checked ~ .nav .cnt-2 { display: inline; }
/* ... */

/* "Watch from beginning" on last slide — label not button! */
/* <label class="final-cta" for="s1">Смотреть с начала</label> */
```

### Layout CSS (iPhone safe areas)

```css
.slides {
  position: fixed;
  top: 0; left: 0; right: 0;
  bottom: calc(60px + env(safe-area-inset-bottom, 0px));
  overflow: hidden;
}

.slide {
  display: none;
  position: absolute;
  top: 0; left: 0; right: 0; bottom: 0;
  align-items: center;
  justify-content: center;
}

.nav {
  position: fixed;
  bottom: 0; left: 0; right: 0;
  height: calc(60px + env(safe-area-inset-bottom, 0px));
  display: flex;
  align-items: center;
  justify-content: center;
  padding-bottom: env(safe-area-inset-bottom, 0px);
  background: rgba(10,10,15,0.85);
  z-index: 100;
}

/* Remove tap flash on labels */
label {
  -webkit-tap-highlight-color: transparent;
  cursor: pointer;
}
```

---

## Self-Contained Images: base64 Data URIs

External URLs (Unsplash, CDN, etc.) don't load in QuickLook. Embed all images as base64:

```html
<!-- In slide div style or CSS background -->
background: linear-gradient(...) url('data:image/jpeg;base64,/9j/4AAQ...') center/cover;
```

See the `presentation-images` skill for the full workflow: finding, verifying, and embedding images.

---

## Common Pitfalls

| Problem | Symptom | Fix |
|---------|---------|-----|
| JS navigation | Arrows dead on iPhone | Replace all `onclick`/JS with `<label for>` |
| External images | Blank slides on iPhone | Embed as base64 data URIs |
| `.active` CSS class | Slide 1 overlays slide 2 | Remove `.slide.active { display: flex }` + `active` class from HTML |
| `<button>` at end | "Watch again" doesn't work | Convert to `<label class="final-cta" for="s1">` |
| Radio inputs after slides | CSS sibling selector fails | Move all `<input type="radio">` to top of `<body>`, before `#slides` and `.nav` |
| No safe-area insets | Content under home indicator | Use `env(safe-area-inset-bottom, 0px)` in nav height and padding |

---

## Checklist Before Delivery

- [ ] Zero JavaScript in the file (or JS is 100% optional enhancement only)
- [ ] All `<input type="radio">` are at the top of `<body>`, before `#slides` and `.nav`
- [ ] Every interactive element is a `<label for="sN">`, not a `<button>` with JS
- [ ] All images embedded as `data:image/jpeg;base64,...` — no external URLs
- [ ] `env(safe-area-inset-bottom)` used in nav height and padding
- [ ] `-webkit-tap-highlight-color: transparent` on labels
- [ ] File opens and navigates correctly on desktop browser first
- [ ] File sent to iPhone via AirDrop/iMessage and tested in QuickLook

---

## Generating CSS Rules for N Slides (Python helper)

```python
N = 18  # number of slides

# Slide visibility rules
for i in range(1, N+1):
    print(f"#s{i}:checked ~ #slides .slide:nth-child({i}) {{ display: flex; }}")

# Nav button rules
for i in range(1, N+1):
    if i > 1:
        print(f"#s{i}:checked ~ .nav .nav-prev[for='s{i-1}'] {{ display: flex; }}")
    if i < N:
        print(f"#s{i}:checked ~ .nav .nav-next[for='s{i+1}'] {{ display: flex; }}")

# Counter rules
for i in range(1, N+1):
    print(f"#s{i}:checked ~ .nav .cnt-{i} {{ display: inline; }}")
```
