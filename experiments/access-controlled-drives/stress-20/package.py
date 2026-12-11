"""Bundle raw traces and input pixels, and index the frozen evidence for offline analysis."""

import hashlib
import zipfile

from study import EXPECTED_CALLS, EXPECTED_PAIRS, HERE, ROOT, prepare, sha


def pack():
    cases, inputs = prepare()
    with zipfile.ZipFile(
        HERE / "stimuli.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=6
    ) as z:
        photos = {k: imgs[-1] for (k, _), (_, imgs) in inputs.items()}
        for k, raw in sorted(photos.items()):
            assert sha(raw) == cases[k]["photo_sha256"]
            z.writestr("photos/" + k + ".jpg", raw)
        sheets = next(
            imgs[:-1] for (k, a), (_, imgs) in inputs.items() if a == "all-views"
        )
        for name, raw in zip(("front", "angled", "back"), sheets, strict=True):
            z.writestr("sheets/" + name + ".jpg", raw)
        refs = (
            ROOT
            / "experiments/context-labels/viewpoint-study/2026-12-03-four-drives/evaluation/refs"
        )
        for f in sorted(refs.glob("*.jpg")):
            z.write(f, "enrollment/" + f.name)
    for folder, expected in [("events", EXPECTED_CALLS), ("views", EXPECTED_PAIRS)]:
        files = sorted((HERE / folder).glob("*/*/*.json"))
        assert len(files) == expected
        with zipfile.ZipFile(
            HERE / (folder + ".zip"), "w", zipfile.ZIP_DEFLATED, compresslevel=6
        ) as z:
            for f in files:
                z.write(f, f.relative_to(HERE))
        with zipfile.ZipFile(HERE / (folder + ".zip")) as z:
            assert z.testzip() is None
    with (HERE / "SHA256SUMS").open("w") as f:
        for p in sorted(HERE.iterdir()):
            if p.is_file() and p.name not in ("SHA256SUMS", ".gitignore"):
                with p.open("rb") as inp:
                    digest = hashlib.file_digest(inp, "sha256").hexdigest()
                f.write(f"{digest}  {p.name}\n")


if __name__ == "__main__":
    pack()
