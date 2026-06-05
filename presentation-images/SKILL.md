---
name: presentation-images
description: Find, verify, and embed contextually correct images for HTML presentations. Use when adding images to slides, when images don't match slide content, when images need to work offline or on iPhone (base64 embedding), or when verifying that photos match the text and topic of each slide. Works alongside ios-html-presentation and frontend-slides skills.
version: 1.0.0
---

# Presentation Images

Workflow for finding contextually correct images, visually verifying they match slide content, and safely embedding them as base64 in HTML presentations.

## Phase 1: Find Images via Unsplash

### Never guess photo IDs

Unsplash photo IDs look like `1635772512104-98695c3a73f1`. Do not invent them — the photo will 404 or show an unrelated image.

### Finding real photo IDs

1. Navigate to `https://unsplash.com/s/photos/{keyword}` (use Chrome/browser tool)
2. Wait for the page to fully load
3. Extract real CDN URLs via JavaScript:
   ```javascript
   [...document.querySelectorAll('img')]
     .map(img => img.src.replace(/\?.*/,''))
     .filter(src => src.includes('images.unsplash.com/photo-'))
   ```
4. Click promising thumbnails to open the full photo page and confirm visual match
5. Extract the ID from the URL: `https://unsplash.com/photos/[slug]-{ID}`

### Unsplash CDN URL format

```
https://images.unsplash.com/photo-{ID}?w=900&q=80&fit=crop&auto=format
```

Use `w=900` for presentation slides (good quality, reasonable file size).

---

## Phase 2: Visual Verification — Match Photo to Slide Content

**Never skip this step.** A keyword match does not guarantee a visual match.

### Verification workflow

For each slide:
1. Read the slide's title, subtitle, and body text — understand what the slide is ABOUT
2. Open the candidate photo URL in the browser
3. Take a screenshot and examine: does this photo visually represent the slide topic?
4. Check for common mismatches:
   - "Mountain lake" query → dark forest photo (wrong)
   - "Thermal pools" query → mountain peaks (wrong)
   - "Jiuzhaigou" → generic Chinese landscape (too vague)

### What counts as a good match

| Slide topic | Good photo | Bad photo |
|-------------|-----------|-----------|
| Crystal turquoise lake | Turquoise water, sunny, platform visible | Dark forest, grey water |
| Terraced limestone pools | White/cream tiered pools with turquoise water | Mountain peaks |
| Giant Buddha statue | Actual large Buddhist statue | Temple exterior |
| Panda sanctuary | Panda eating bamboo | Generic forest |
| City night life | Urban lights, bridges, river at night | Daytime park |

### When to reject and search again

Reject if:
- The dominant color/mood doesn't match the slide feeling
- The subject is a category (e.g., "mountains") but slide is a specific place with distinct features
- The photo could belong to any of the slides (too generic)

---

## Phase 3: Download and Convert to base64

### Python download script

```python
import urllib.request, base64

def photo_to_data_uri(photo_id: str, width: int = 900) -> str:
    url = f"https://images.unsplash.com/photo-{photo_id}?w={width}&q=80&fit=crop&auto=format"
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    b64 = base64.b64encode(data).decode('ascii')
    return f"data:image/jpeg;base64,{b64}"
```

---

## Phase 4: Safe base64 Replacement in HTML

### The problem with naive replacement

A base64-encoded image is ~100KB–300KB of characters. Several failure modes:

1. **Searching wrong direction**: searching BEFORE a slide marker finds the tail of the previous slide's base64 data, then `str.replace()` corrupts that earlier slide
2. **`re.search` captures a fragment**: finds the first occurrence of the base64 pattern in the search window, which may be the end of an earlier block (a ~2KB tail fragment) — replacing it corrupts that earlier slide
3. **Forward replacement shifts positions**: after replacing slide 1's URI, slide 2's position has shifted — subsequent replacements hit wrong locations

### The correct algorithm

```python
import re

def rebuild_presentation_images(html_path: str, slide_photos: list[str]) -> None:
    """
    slide_photos: list of Unsplash photo IDs, index 0 = slide 1
    Requires: each slide has a <!-- SLIDE N --> comment in HTML
    """
    with open(html_path, 'r', encoding='utf-8') as f:
        html = f.read()

    # Step 1: Download all images and build data URIs
    data_uris = []
    for photo_id in slide_photos:
        url = f"https://images.unsplash.com/photo-{photo_id}?w=900&q=80&fit=crop&auto=format"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read()
        b64 = base64.b64encode(raw).decode('ascii')
        data_uris.append(f"data:image/jpeg;base64,{b64}")

    # Step 2: Collect replacements with ABSOLUTE positions
    replacements = []
    for slide_num, new_uri in enumerate(data_uris, start=1):
        # Anchor: find the slide marker
        marker = f'<!-- SLIDE {slide_num}'
        marker_pos = html.find(marker)
        if marker_pos == -1:
            raise ValueError(f"Marker not found: {marker}")

        # Search AFTER the marker (not before!)
        search_start = marker_pos
        # Use a generous window — base64 can appear far after the marker
        search_window = html[search_start : search_start + 4000]

        # Find start of data URI in window
        m_start = re.search(r'data:image/\w+;base64,', search_window)
        if not m_start:
            raise ValueError(f"No data URI found after slide {slide_num} marker")

        uri_abs_start = search_start + m_start.start()

        # Use re.match from the URI start to capture FULL base64 string
        # (re.search would only find first occurrence which may be a fragment)
        full_match = re.match(
            r"data:image/\w+;base64,([A-Za-z0-9+/=]+)",
            html[uri_abs_start:]
        )
        if not full_match:
            raise ValueError(f"Could not match full data URI for slide {slide_num}")

        uri_abs_end = uri_abs_start + full_match.end()
        replacements.append((uri_abs_start, uri_abs_end, new_uri))

    # Step 3: Apply in REVERSE ORDER to preserve absolute positions
    # Replacing slide 18 first doesn't shift the positions of slides 1-17
    replacements.sort(key=lambda x: x[0], reverse=True)
    for start, end, new_uri in replacements:
        html = html[:start] + new_uri + html[end:]

    with open(html_path, 'w', encoding='utf-8') as f:
        f.write(html)
```

### Key rules (never break these)

1. **Search AFTER `<!-- SLIDE N` marker**, never before
2. **Use `re.match` from URI start** to capture the full base64 block, not `re.search` (which finds first occurrence = possibly a fragment from prior slide)
3. **Collect all replacements first**, then apply them in **reverse position order** (last slide first)
4. **Use slice assignment** `html[:start] + new_uri + html[end:]`, never `html.replace(fragment, new_uri)`

---

## Phase 5: Verify Result

After rebuilding:

1. Check file size: should be approximately `(num_slides × avg_photo_size) + original_structure_size`
   - 18 slides × ~200KB/photo = ~3.6MB + structure ≈ 4MB total (reasonable)
   - If file is 10MB+ something went wrong (data got duplicated)
2. Open in browser — all slides should show images
3. Check for any remaining external URLs: `grep -o 'https://images.unsplash.com/[^"]*' file.html`
   - If any found, those slides still have external URLs — download and embed
4. Send to iPhone via AirDrop and open in QuickLook — all images must appear

---

## HTML Slide Marker Convention

Add `<!-- SLIDE N: description -->` comments before each slide div. The replacement script depends on these:

```html
<!-- SLIDE 1: cover -->
<div class="slide slide-cover" style="background: ... url('data:image/jpeg;base64,...') ...">

<!-- SLIDE 2: route overview -->
<div class="slide" style="background: ... url('data:image/jpeg;base64,...') ...">
```

---

## Checklist

- [ ] Each slide's photo ID obtained from real Unsplash search, not guessed
- [ ] Each photo visually verified via browser screenshot against slide text/topic
- [ ] All photos downloaded and converted to `data:image/jpeg;base64,...`
- [ ] `<!-- SLIDE N -->` markers present in HTML before each slide
- [ ] Replacement used reverse-order absolute-position slicing
- [ ] No external `images.unsplash.com` URLs remain in final file
- [ ] File size is reasonable (not 10x expected)
- [ ] All slides verified in desktop browser
- [ ] All slides verified on iPhone via QuickLook
