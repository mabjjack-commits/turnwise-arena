"""Build a deterministic, dependency-free Python zip application."""

from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parent


def pack():
    destination = ROOT / "dist" / "turnwise.pyz"
    destination.parent.mkdir(exist_ok=True)
    sources = sorted((ROOT / "turnwise_arena").glob("*.py"))
    with ZipFile(destination, "w") as archive:
        for path in sources + [ROOT / "LICENSE"]:
            name = path.relative_to(ROOT).as_posix()
            archive.writestr(ZipInfo(name), path.read_bytes())
        archive.writestr(ZipInfo("__main__.py"), (ROOT / "turnwise_arena/__main__.py").read_bytes())
    print(destination)


if __name__ == "__main__":
    pack()
