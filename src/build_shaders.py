import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHADERS_DIR = ROOT / "src/core/qml/Yasb/Widgets/MediaV2/shaders"


def find_qsb() -> Path:
    configured = os.environ.get("QSB")
    if configured:
        candidate = Path(configured)
        if candidate.is_file():
            return candidate
    for name in ("qsb", "pyside6-qsb"):
        found = shutil.which(name)
        if found is not None:
            return Path(found)
    uvx = shutil.which("uvx")
    if uvx is not None:
        probe = subprocess.run(
            [
                uvx,
                "--python",
                "3.13",
                "--from",
                "PySide6-Addons",
                "--with",
                "PySide6-Essentials",
                "python",
                "-c",
                "import os, PySide6; print(os.path.join(os.path.dirname(PySide6.__file__), 'qsb.exe'))",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            candidate = Path(probe.stdout.strip().splitlines()[-1])
            if candidate.is_file():
                return candidate
    raise RuntimeError("Qt Shader Baker (qsb) not found; set QSB or install PySide6-Addons/PySide6-Essentials")


def compile_shader(qsb: Path, source: Path) -> Path:
    target = source.parent / f"{source.name}.qsb"
    result = subprocess.run(
        [str(qsb), "--qt6", "-o", str(target), str(source)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.stdout or result.stderr:
        print((result.stdout + result.stderr).strip())
    result.check_returncode()
    return target


def build(directory: Path = SHADERS_DIR) -> list[Path]:
    sources = sorted(directory.glob("*.frag"))
    if not sources:
        return []
    qsb = find_qsb()
    return [compile_shader(qsb, source) for source in sources]


def check(directory: Path = SHADERS_DIR) -> list[Path]:
    sources = sorted(directory.glob("*.frag"))
    missing: list[Path] = []
    targets: list[Path] = []
    for source in sources:
        target = source.parent / f"{source.name}.qsb"
        if not target.is_file() or target.stat().st_size == 0:
            missing.append(target)
        else:
            targets.append(target)
    if missing:
        names = ", ".join(str(path.relative_to(ROOT)) for path in missing)
        raise FileNotFoundError(f"Missing compiled shader(s): {names}")
    return targets


def ensure_built(directory: Path = SHADERS_DIR) -> list[Path]:
    try:
        return check(directory)
    except FileNotFoundError:
        return build(directory)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    parser = argparse.ArgumentParser(description="Compile Media V2 Qt 6 fragment shaders")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    outputs = check() if args.check else build()
    for path in outputs:
        print(path)
