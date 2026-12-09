"""Compile the ACM-style report and package its editable Overleaf source."""
import argparse
from pathlib import Path
import shutil
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


SUBMISSION = Path(__file__).resolve().parents[1]
ASSETS = SUBMISSION.parent / "presentation" / "assets"
FIGURES = (
    "02-review-detail.png", "03-impact-detail.png",
    "hotel-answer-after.png", "trip-answer-still-listed.png",
)
TEMPLATE_FILES = ("acmart.cls", "ACM-Reference-Format.bst")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--template-zip", type=Path,
        help="Optional Overleaf export providing the exact ACM class and bibliography style.",
    )
    args = parser.parse_args()
    dist = SUBMISSION / "dist"
    dist.mkdir(exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="contextcompass-report-") as tmp:
        project = Path(tmp)
        sources = ["main.tex", "report-body.tex", "references.bib"]
        for name in sources:
            shutil.copyfile(SUBMISSION / "overleaf" / name, project / name)
        (project / "figures").mkdir()
        for name in FIGURES:
            target = f"figures/{name}"
            shutil.copyfile(ASSETS / name, project / target)
            sources.append(target)
        if args.template_zip:
            with ZipFile(args.template_zip) as template:
                for name in TEMPLATE_FILES:
                    (project / name).write_bytes(template.read(name))
                    sources.append(name)

        subprocess.run([
            "latexmk", "-pdf", "-halt-on-error", "-interaction=nonstopmode", "main.tex",
        ], cwd=project, check=True)
        shutil.copyfile(project / "main.pdf", dist / "ContextCompass_Research_Report.pdf")
        with ZipFile(dist / "ContextCompass_Overleaf_Project.zip", "w", ZIP_DEFLATED) as archive:
            for name in sources:
                archive.write(project / name, name)


if __name__ == "__main__":
    main()
