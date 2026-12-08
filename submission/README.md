# ContextCompass final submission

| Item | Submission file |
| --- | --- |
| Three-minute system video | `dist/ContextCompass_System_Walkthrough.mp4` and [timed voiceover script](voiceover.md) |
| Source code and architecture README | [priyanshij20/contextcompass](https://github.com/priyanshij20/contextcompass) |
| Revised slides | `dist/ContextCompass_Revised_Slides.pptx` |
| Research report | `dist/ContextCompass_Research_Report.pdf` |

The video shows a fictional travel conversation in the running React/FastAPI prototype. It follows the budget from its source turn to a proposed change, shows two affected answers, and repairs the hotel recommendation while preserving the originals. The MP4 has no audio track. Record your narration over it using the [timed script](voiceover.md) and submit the narrated export. The [report source](report.html) describes that walkthrough and the recorded [Claude component benchmark](../presentation/evaluation_evidence.md). The [formative study](../docs/pilot_plan.md) is proposed.

The presentation still has three slides and a 2:45 target. It includes an embedded 19-second clip and a static screenshot in the PDF export. Use the separate three-minute MP4 for the system-video submission. The source repository is private, so reviewers need GitHub access to open the link.

## Rebuild the local files

The project keeps generated exports in the ignored `dist/` directory. Run the following from the repository root after installing the [presentation tooling](../presentation/README.md):

```sh
mkdir -p submission/dist
/tmp/contextcompass-presentation-venv/bin/python presentation/scripts/build_presentation.py
cp presentation/ContextCompass_3min.pptx submission/dist/ContextCompass_Revised_Slides.pptx
cp presentation/ContextCompass_3min.pdf submission/dist/ContextCompass_Revised_Slides.pdf
```

Open `submission/report.html` in Chrome and use **Print → Save as PDF** with Letter paper, no margins or browser headers, and background graphics enabled. Keep the report source inside the repository so its two interface crops load.

To rebuild the walkthrough, start Vite at `http://127.0.0.1:5183` and run Uvicorn at `http://127.0.0.1:8013` with `CONTEXTCOMPASS_ENGINE=deterministic` and a temporary `CONTEXTCOMPASS_DB_PATH`. The capture script uses a new synthetic session. With the same Playwright setup used by the [presentation capture](../presentation/README.md), run:

```sh
PLAYWRIGHT_MODULE=/tmp/contextcompass-presentation-browser/node_modules/playwright \
  node submission/scripts/capture_demo.cjs
/tmp/contextcompass-presentation-venv/bin/python submission/scripts/build_video.py
```

The slide and report illustrations are crops from the actual deterministic prototype. The old hotel reply is visible at about 0:58, the two affected answers at 1:56, and the revised reply with the remaining card at 2:41.
