"""Build the Windows app and its zip: dist/Boletines-v<version>-windows.zip.

    uv run --group build python scripts/build_windows.py [--skip-tests]

Steps: run the tests, make the exe icon from the logo, run PyInstaller
(packaging/boletines.spec), add LEEME.txt, zip. Used locally and by
.github/workflows/release.yml.
"""

import argparse
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
BUILD = ROOT / "build"
APP = DIST / "Boletines"
SHIELD_WIDTH = 560  # the logo's shield (left part of logo.png) becomes the icon


def version() -> str:
    sys.path.insert(0, str(ROOT / "src"))
    from report_generator import __version__

    return __version__


def make_icon() -> None:
    logo = Image.open(ROOT / "src" / "report_generator" / "pdf" / "assets" / "logo.png")
    shield = logo.crop((0, 0, min(SHIELD_WIDTH, logo.width), logo.height))
    shield = shield.crop(shield.getbbox())
    side = max(shield.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(shield, ((side - shield.width) // 2, (side - shield.height) // 2))
    BUILD.mkdir(exist_ok=True)
    sizes = [(s, s) for s in (16, 24, 32, 48, 64, 128, 256)]
    square.save(BUILD / "boletines.ico", sizes=sizes)


def run(*cmd: str) -> None:
    print("$", " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--skip-tests", action="store_true")
    args = parser.parse_args()

    if not args.skip_tests:
        run(sys.executable, "-m", "pytest", "-q")
    make_icon()
    shutil.rmtree(APP, ignore_errors=True)
    run(
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", str(DIST), "--workpath", str(BUILD / "pyinstaller"),
        str(ROOT / "packaging" / "boletines.spec"),
    )  # fmt: skip
    shutil.copy(ROOT / "packaging" / "LEEME.txt", APP / "LEEME.txt")

    archive = DIST / f"Boletines-v{version()}-windows.zip"
    archive.unlink(missing_ok=True)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(APP.rglob("*")):
            zf.write(f, f.relative_to(DIST))  # top folder "Boletines\" inside the zip
    print(f"Built {archive} ({archive.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
