# ContextCompass — three-slide presentation

Revised for the December 2026 final submission. **Three slides, 2:45 target**, with a 15-second buffer under the three-minute limit. The 19-second demo plays during the approach section. The separate [submission walkthrough](../submission/README.md) runs three minutes.

The current design adapts SlidesCarnival's [Simple Minimalist Thesis Defense](https://www.slidescarnival.com/template/minimalist-thesis-defense/21360), available for Google Slides and PowerPoint. Slide 1 shows the original hotel advice. Slide 2's embedded clip and poster show the review workflow and both affected replies. Slide 3 shows the revised reply and the trip-length card still waiting for review. Template credit is retained in the speaker notes, file metadata, and [accompanying attribution and font licenses](template/README.md).

The repository versions the builder, script content, documentation, and curated synthetic capture media. Following the project's rule against committing build output, the generated PPTX/PDF/browser deck, notes export, previews, verification summaries, and ZIP remain local. **In a fresh checkout, run the rebuild command below before opening the generated files.**

## Open these files

- [Editable PowerPoint](ContextCompass_3min.pptx): three slides, speaker notes, embedded MP4, and slide timings of 40/70/55 seconds.
- [PDF fallback](ContextCompass_3min.pdf): three static pages with actual interface images. The recording cannot play inside the PDF.
- [Browser presentation](index.html): offline deck with a timer, automatic slide transitions, and a timed video cue. Open in Chrome; no application server or API credential is needed. Keep the adjacent `assets/` folder with it.
- [Speaker script and likely questions](speaker_notes.md): 321 spoken words, written around the travel example, plus separate Q&A preparation. The longer submission walkthrough has its own [voiceover script](../submission/voiceover.md).
- [19-second working demo](assets/contextcompass-demo.mp4): actual React/FastAPI interaction, using an isolated deterministic engine and synthetic travel messages.
- [Slide previews](previews/): PNGs for quick review.

## Rehearse and present

1. Open `index.html` in Chrome. Click **Fullscreen**, then **Start timed talk** when you begin speaking. The clock starts with your opening words.
2. Slide 1 runs from **0:00–0:40**. Slide 2 runs **0:40–1:50**. The silent demo starts automatically at **0:58**, around “In the demo…”. Slide 3 runs **1:50–2:45**.
3. Keep talking over the clip. Do not wait for it to finish before continuing. The deck stops advancing at 2:45, leaving the last slide visible for questions; it does not stop you speaking, so rehearse aloud once.

Space starts or pauses; arrows change slides manually and pause the clock; **R** resets; **N** toggles notes. Notes appear on the same screen, so keep them closed when projecting. Switching away from the browser tab pauses the timer. Use **Reset** for a clean rehearsal. Keep the PDF and standalone MP4 available as fallbacks.

The demo sits in a separate window frame with a title bar, border, and shadow in all three formats. The browser version has its own **Pause demo / Resume demo** button beside the play link. This pauses the clip while the talk timer continues. The toolbar's **Pause** stops both the clock and the clip. **Play demo / Replay demo** is always available on slide 2 and restarts the clip, including after you leave and return to the slide or finish the talk.

For PowerPoint, install the supplied [font files](assets/fonts/) if Archivo Black/Roboto are absent, enable **Use Timings** in Slide Show, and click the embedded video on slide 2 at “In the demo…”. Office-specific playback has not been tested on this machine because PowerPoint/Keynote is unavailable. The browser version is the tested playback route and loads its fonts locally. The PDF embeds its fonts. The PPTX contains all three slides, notes, an embedded MP4, and timing metadata. The PDF shows the two affected answers in a still image.

## What the presentation claims

The interface, structured LLM modules, deterministic mode, three fixed study conditions, and session logging are implemented. The clip shows the real deterministic interface and makes **no live provider request**. It demonstrates a proposed change, two affected answers, and one selective repair that preserves originals and leaves another answer available.

Slide 3 reports both the deterministic browser walkthrough and a recorded Claude component run. Across 28 **development** cases, the model found 14/14 labeled changes, raised no false flags among 14 non-change cases, matched 35/35 expected dependency links, and achieved extraction F1 0.80. These cases informed prompt tuning. See [evaluation evidence and limitations](evaluation_evidence.md).

The participant study remains planned. The [pilot preparation document](../docs/pilot_plan.md) supplies candidate reserved tasks, a manual counterbalanced assignment table, explicit completion timing, and draft scoring/effort questions. Independent adjudication, final task/protocol decisions, and participant data collection remain research work. This presentation does not claim that effort or accuracy has already improved.

## Rebuild the artifacts

Use separate tooling, keeping packages and temporary recordings outside the application repository:

```bash
python3 -m venv /tmp/contextcompass-presentation-venv
/tmp/contextcompass-presentation-venv/bin/python -m pip install -r presentation/requirements.txt
/tmp/contextcompass-presentation-venv/bin/python presentation/scripts/build_presentation.py
```

The builder uses the bundled, openly licensed fonts and native template motif. It rebuilds from the committed synthetic media without a backend connection or temporary raw capture. It emits the PPTX/PDF/browser deck/script from one layout. Application dependencies and architecture are unchanged.

To recapture the interface, start the normal frontend on port 5173 and an **isolated deterministic backend** in another terminal:

```bash
cd backend
CONTEXTCOMPASS_ENGINE=deterministic \
CONTEXTCOMPASS_DB_PATH=/tmp/contextcompass-presentation-demo.sqlite3 \
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8011
```

From the repository root:

```bash
npm install --prefix /tmp/contextcompass-presentation-browser --no-audit --no-fund playwright
/tmp/contextcompass-presentation-browser/node_modules/.bin/playwright install ffmpeg
PLAYWRIGHT_MODULE=/tmp/contextcompass-presentation-browser/node_modules/playwright \
node presentation/scripts/capture_demo.cjs
/tmp/contextcompass-presentation-venv/bin/python presentation/scripts/build_presentation.py
PLAYWRIGHT_MODULE=/tmp/contextcompass-presentation-browser/node_modules/playwright \
node presentation/scripts/verify_presentation.cjs
PLAYWRIGHT_MODULE=/tmp/contextcompass-presentation-browser/node_modules/playwright \
node presentation/scripts/verify_demo_controls.cjs
```

The capture uses installed Google Chrome (override `CHROME_PATH` if needed), forwards only the isolated browser context's API calls to port 8011, and creates a fresh synthetic session. It does not load the real `.env`, export participant data, or alter the existing backend conversation. The verification script loads the offline deck and runs a real-time 165-second rehearsal to check transitions, local images, MP4 playback, and the final stop. Small verification summaries contain no conversation exports or credentials.
