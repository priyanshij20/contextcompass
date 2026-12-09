# ContextCompass final submission

| Item | Submission file |
| --- | --- |
| Three-minute system video | `dist/ContextCompass_System_Walkthrough.mp4` and [timed voiceover script](voiceover.md) |
| Source code and architecture README | [priyanshij20/contextcompass](https://github.com/priyanshij20/contextcompass) |
| Revised slides | `dist/ContextCompass_Revised_Slides.pptx` with a playable clip on slide 2 |
| Research report | `dist/ContextCompass_Research_Report.pdf` and `dist/ContextCompass_Overleaf_Project.zip` |

The video shows a fictional travel conversation in the running React/FastAPI prototype. It follows the budget from its source turn to a proposed change, shows two affected answers, and repairs the hotel recommendation while preserving the originals. The MP4 has no audio track. Record your narration over it using the [timed script](voiceover.md) and submit the narrated export. The [LaTeX report](overleaf/report-body.tex) describes that walkthrough and the recorded [Claude component benchmark](../presentation/evaluation_evidence.md). The [formative study](../docs/pilot_plan.md) is proposed.

The presentation has three slides and a 2:45 target. Open the PPTX in desktop PowerPoint and click the video on slide 2 in Slide Show. The 19-second MP4 is embedded in the PPTX and is also available as `dist/ContextCompass_Slide_Demo.mp4` for standalone playback. The slide PDF shows a still. Use the separate three-minute MP4 for the system-video submission. Reviewers need GitHub access to the private source repository.

## Rebuild the local files

The project keeps generated exports in the ignored `dist/` directory. Run the following from the repository root after installing the [presentation tooling](../presentation/README.md):

```sh
mkdir -p submission/dist
/tmp/contextcompass-presentation-venv/bin/python presentation/scripts/build_presentation.py
cp presentation/ContextCompass_3min.pptx submission/dist/ContextCompass_Revised_Slides.pptx
cp presentation/ContextCompass_3min.pdf submission/dist/ContextCompass_Revised_Slides.pdf
cp presentation/assets/contextcompass-demo-powerpoint.mp4 submission/dist/ContextCompass_Slide_Demo.mp4
```

Run `python3 submission/scripts/build_report.py` with `latexmk` and the ACM `acmart` package installed. Pass `--template-zip PATH` to use the class and bibliography style from the original Overleaf template export. The script compiles the report and creates an import ZIP with LaTeX, references, and figures. In Overleaf, use **New project → Existing project (.zip)**. Edit `report-body.tex` for the main text and `main.tex` for the title and abstract.

To rebuild the walkthrough, start Vite at `http://127.0.0.1:5183` and run Uvicorn at `http://127.0.0.1:8013` with `CONTEXTCOMPASS_ENGINE=deterministic` and a temporary `CONTEXTCOMPASS_DB_PATH`. The capture script uses a new synthetic session. With the same Playwright setup used by the [presentation capture](../presentation/README.md), run:

```sh
PLAYWRIGHT_MODULE=/tmp/contextcompass-presentation-browser/node_modules/playwright \
  node submission/scripts/capture_demo.cjs
/tmp/contextcompass-presentation-venv/bin/python submission/scripts/build_video.py
```

The slide and report illustrations are crops from the actual deterministic prototype. The old hotel reply is visible at about 0:58, the two affected answers at 1:56, and the revised reply with the remaining card at 2:41.
