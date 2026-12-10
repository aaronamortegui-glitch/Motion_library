# Reference match: Pop palette grid: personal-care brand sizzle (lilac base, five brights, oversized lowercase wordmark)

Energy 3–4 (medium to dynamic) · tones: playful, bold, friendly, modern, colorful · avoid: glitch, shake, retro, cinematic, luxury, blur-heavy, Jello, Rubber Band, anticipation

## Presets that fit (35)
Bounce In Up, Card Expand, Card Shrink, Chars Pop, Chars Rise, Coast Rise, Color Wipe, Count Up, Drop Bounce, Fade Up, Flip In, Flip In X, Heart Beat, Iris Reveal, Jack In The Box, Line Draw, Nudge Grow, Organic Draw, Organic Stroke, Pulse, Ramp Spin, Roll In, Rotate Settle, Scale Pop, Scramble, Shake, Slide Land, Snap Scale, Spin Pop, Squash Warp, Stretch Slide, Turntable, Wiggle Rotate, Wipe Reveal, Wordmark Reveal

Default curve for this feel: **Nudge**.

## Observed moves → how to build them
| Move | Status | Preset | Curve | Duration | Notes |
|---|---|---|---|---|---|
| giant crop of the wordmark pans sideways across the letters while plate and letter colours strobe through the palette every 5 frames, then the camera pulls out to the whole wordmark on the base colour | adapt (5.6) | Wordmark Reveal | Surge | Stage | mirror horizontal, duration ×1.36 |
| a single word shown far too big to fit pans across the frame, then snaps out to its normal size (the word 'reads' after it has been felt) | match (6.3) | Wordmark Reveal | Surge | Sweep | mirror horizontal |
| the full-frame colour plate with the logo shrinks into a rounded card, which becomes the first tile of a grid | match (9.0) | Card Expand | Land | Arrive | duration ×1.07 |
| bento grid assembles: tiles (colour blocks, product boxes, portraits, short lines) pop in one by one around the first card | match (7.7) | Scale Pop | Land | Blink | duration ×1.25 |
| while the grid holds, tiles swap their content by hard cuts on the beat (another portrait, another box colour) | adapt (5.0) | Snap Scale | Nudge | Arrive | duration ×0.86 |
| one tile grows back to fill the frame and becomes the next shot (card to frame) | match (9.0) | Card Expand | Surge | Arrive | duration ×1.07 |
| headline told one word per cut, each word centred on a new flat palette colour, 15 frames per word | adapt (5.0) | Snap Scale | Nudge | Arrive | duration ×1.07 |
| a word holds still in the centre while the footage behind it cuts every 3-6 frames (portraits, hair flips) | adapt (4.5) | Shake | Nudge | Stage | duration ×1.64 |
| masonry wall of cards scrolls in columns, neighbouring columns in opposite directions, constant speed | adapt (5.5) | Float | Flat | Stage | duration ×2.73 |
| a diagonal repeat of one product drifts across a flat colour (pattern wallpaper) | adapt (5.5) | Float | Flat | Stage | duration ×2.73 |
| product drops in from above with a small overshoot, then becomes two, then three copies on the beat | adapt (5.5) | Slide Land | Pop | Glide |  |
| the background cuts through palette colours (about 10 frames each) while the product in front holds still | adapt (5.0) | Card Expand | Nudge | Glide | duration ×1.1 |
| packaging box turns slowly on its vertical axis on white (turntable) | match (7.0) | Turntable | Cruise | Stage | duration ×1.82 |
| a long pack slides diagonally through frame while turning | adapt (4.0) | Card Expand | Cruise | Stage | duration ×1.09 |
| tagline fades in left to right in the wordmark's rounded face, light tint on the colour plate | match (6.2) | Chars Rise | Land | Sweep | duration ×0.86 |
| lineup of colourways slides sideways, each product over the wordmark set in its own palette colour | adapt (4.0) | Card Expand | Surge | Arrive | duration ×0.86 |
| end card: white wordmark centred on the base colour, holds still for 3 s | adapt (5.0) | Rotate Settle | Nudge | Stage | duration ×2.73 |

## Curves
| Observed | Bezier | Closest token | Distance |
|---|---|---|---|
| tile snap | [0.16, 1, 0.3, 1] | Land | 0.11 |
| macro swing | [0.7, 0, 0.3, 1] | Surge | 0.00 |
| drop nudge | [0.34, 1.4, 0.64, 1] | Pop | 0.05 |

## Gaps to create
- moves: 0
- curves: 0
- techniques: 0
- new tones: —

## Proposed style
```json
{
 "name": "Pop palette grid: personal-care brand sizzle (lilac base, five brights, oversized lowercase wordmark)",
 "slug": "pop-palette-grid",
 "energy": "dynamic",
 "desc": "From reference: Pop palette grid: personal-care brand sizzle (lilac base, five brights, oversized lowercase wordmark)",
 "stagger": 3,
 "curve": "Nudge",
 "roles": {
  "title": {
   "text": "Chars Pop"
  },
  "subtitle": {
   "text": "Chars Pop"
  },
  "body": {
   "text": "Chars Pop"
  },
  "shape": {
   "motion": "Card Expand"
  },
  "media": {
   "motion": "Card Expand"
  },
  "logo": {
   "motion": "Scale Pop"
  }
 }
}
```

Next steps: CONTRIBUTING.md §8 (create the gaps, tag them, render the samples, add the style).
