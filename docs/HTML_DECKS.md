# Instructions for Claude: animated HTML decks from a PPT, PDF or images

Paste everything below the line into Claude Code, then fill in the three source lines.

---

You are turning existing material into ONE self-contained, animated HTML presentation in the Motion DNA deck
style. The source deck is the master: you restyle and animate it, you do not rewrite it.

**Sources**
- Content: `<Google Slides link / .pptx / PDF>`
- Original media: `<folder with the MP4s, renders and full-size images>`
- Style reference: `<previous HTML deck, brand tokens or fonts>`

**Content rules**
1. Keep the exact text, order and number of slides of the source. Compare every slide word for word before you
   finish. If something in the source looks wrong (a typo), keep it and tell me; do not fix it silently.
2. Add nothing that is not in the source: no explanatory captions, no "how to read this slide" lines, no footer
   guidelines. Only the page number (bottom right) and the section navigation (top).
3. Keep inputs and outputs on separate slides: a slide about inputs never shows results.
4. End with the agency closing slide from the source (thank you, wordmark, socials).
5. Fonts and colours come from the style tokens. Show a client logo only where the source shows it.

**Media rules**
6. Never use the deck's GIFs or slide thumbnails for motion. Find the original MP4 for each one (compare frames
   to match them) and encode VP9 WebM at its own resolution:
   `ffmpeg -i in.mp4 -c:v libvpx-vp9 -b:v 0 -crf 26 -row-mt 1 -pix_fmt yuv420p -an out.webm`
   (films with sound: `-c:a libopus -b:a 96k`). Images: JPEG q90, up to 1600 px.
7. If you have to pull images out of Google Slides in the browser, read them from the page; never type any
   personal or company data into a site, and stop and ask if a page requests it.

**Build**
8. A 1920x1080 stage scaled to the window, one slide per screen (scroll-snap), arrow keys, F for full screen.
   Keep the HTML as a source template plus a build script, so each change is a rebuild.
9. Motion DNA curves and durations on every reveal: words rise inside masks, images wipe in, cards pop, diagram
   lines draw; slides replay when you come back; only the visible slide's videos play.
10. Give word masks room (about `.25em` top, `.32em` bottom, `.35em` sides, matched by negative margins) so
    descenders, italics and commas are never cut, and start hidden words far enough down (`translateY(150%)`)
    that they do not peek in.
11. Rebuild diagrams as SVG and make them the biggest thing on their slide; put each list under the box it
    belongs to.
12. Deliver ONE file: every asset inlined once as base64 (identical files shared by hash) and set by a small
    loader script. Size does not matter for local use.

**Before you hand it over**
13. Open it in a browser and look at every slide: nothing cut, overlapping or under the page number; videos
    sharp in full screen; text identical to the source.
14. Report the file path, its size, and anything you could not verify.
15. Client media stays out of git (a git-ignored `media/<case>/` folder). Do not commit unless I ask.
