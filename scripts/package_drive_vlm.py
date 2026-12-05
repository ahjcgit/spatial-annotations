"""Build a standalone runner and frozen full and smoke plans from the lab archive."""

import argparse
import shutil
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from drive_vlm_matrix import plan


def package(out):
    scripts = Path(__file__).resolve().parent
    docs = scripts.parent / "experiments/drive-comparison"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, cases in (("plan", None), ("smoke-plan", ["scene04", "t01"])):
            plan(argparse.Namespace(out=root / name, seed=42, repeats=1, cases=cases))
        with ZipFile(root / "bundle.zip", "w", ZIP_DEFLATED) as z:
            for f in sorted(root.glob("*-plan/**/*")) + sorted(root.glob("plan/**/*")):
                if f.is_file():
                    z.write(f, f.relative_to(root))
            for name in (
                "drive_vlm_matrix.py",
                "drive_vlm_common.py",
                "drive_codex_vision.py",
                "drive_image_cli.py",
            ):
                z.write(scripts / name, name)
            z.write(docs / "PORTABLE.md", "README.md")
            z.write(scripts.parent / "LICENSE", "LICENSE")
            z.writestr("requirements.txt", "httpx==0.28.1\n")
        shutil.copyfile(root / "bundle.zip", out.with_suffix(".tmp"))
        out.with_suffix(".tmp").replace(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    package(parser.parse_args().out)
