# PyInstaller spec for the Windows app: a folder with Boletines.exe + _internal\ (one-folder
# build: starts faster and trips antivirus less than one-file). Built by scripts/build_windows.py.
# The app finds its files next to its modules (Path(__file__)), so each folder is bundled at the
# same relative path; config.json goes to config\ (settings.py reads it from the bundle).
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent  # noqa: F821 (defined by PyInstaller)
PKG = ROOT / "src" / "report_generator"


def tree(src: Path, dest: str) -> list[tuple[str, str]]:
    """(file, folder) pairs for every file under src, skipping caches."""
    return [
        (str(f), str(Path(dest) / f.parent.relative_to(src)))
        for f in src.rglob("*")
        if f.is_file() and "__pycache__" not in f.parts
    ]


datas = [
    *tree(PKG / "web" / "templates", "report_generator/web/templates"),
    *tree(PKG / "web" / "static", "report_generator/web/static"),
    *tree(PKG / "pdf" / "assets", "report_generator/pdf/assets"),
    # Alembic reads env.py and the revision scripts as files at runtime.
    *tree(PKG / "db" / "migrations", "report_generator/db/migrations"),
    (str(ROOT / "config" / "config.json"), "config"),
]

hiddenimports = [
    *collect_submodules("uvicorn"),  # loops/protocols are chosen at runtime
    *collect_submodules("alembic", filter=lambda name: not name.startswith("alembic.testing")),
    "sqlalchemy.dialects.sqlite",
]

a = Analysis(  # noqa: F821
    [str(PKG / "__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["pytest", "pyright", "ruff", "pypdf", "tkinter"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Boletines",
    icon=str(ROOT / "build" / "boletines.ico"),  # made by build_windows.py from the logo
    console=True,  # the window shows the address; closing it stops the app
)
coll = COLLECT(exe, a.binaries, a.datas, name="Boletines")  # noqa: F821
