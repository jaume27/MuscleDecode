"""Crea una carpeta portable Win64 des d'un venv exclusiu de MuscleDecode.

Ús i requisits a docs/demo_windows.md. El model i la sortida queden fora de Git.
"""
from pathlib import Path
import argparse
import hashlib
import os
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MODEL = "contrast_agnostic_wholebody_model"
DIGESTS = {
    "pth": "45dfa2843d2e0b1fd842152d6a79bfd4bcb90899c076ceb6346c59da9a79a16c",
    "json": "82c74f854ab74d8770e6e2b9a240bd23ccc646a7b71b13e6cfd8f9919d2acb26",
}


def runtime(out):
    base = Path(sys.base_prefix)
    venv = Path(sys.prefix)
    if base == venv or os.name != "nt" or sys.version_info[:2] != (3, 11):
        raise SystemExit("Cal executar la preparació des del venv de Windows amb Python 3.11")
    out.mkdir()
    for name in ("python.exe", "pythonw.exe", "python3.dll", "python311.dll", "vcruntime140.dll",
                 "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(base / name, out)
    shutil.copytree(base / "DLLs", out / "DLLs")
    skip = shutil.ignore_patterns("site-packages", "__pycache__", "test", "tests", "idlelib", "tkinter",
                                  "ensurepip", "turtledemo", "*.pyc")
    shutil.copytree(base / "Lib", out / "Lib", ignore=skip)
    # Partim d'un entorn dedicat. Usem el manifest de les distribucions instal·lades,
    # sense incloure scripts del venv, fitxers personals, pip ni memòries cau.
    from importlib.metadata import distributions
    site = venv / "Lib" / "site-packages"
    versions = []
    for dist in distributions(path=[str(site)]):
        if dist.name.lower() == "pip":
            continue
        versions.append(f"{dist.name}=={dist.version}")
        for f in dist.files or []:
            if ".." in f.parts or f.is_absolute() or "__pycache__" in f.parts or f.suffix in {".pyc", ".pth"}:
                continue
            if f.name == "direct_url.json":
                continue
            src = site / f
            if src.is_file() and src.resolve().is_relative_to(site.resolve()):
                dst = out / "packages" / f
                dst.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(src, dst)
    (out / "versions.txt").write_text("\n".join(sorted(versions)), encoding="utf-8")
    (out / "python311._pth").write_text(".\nDLLs\nLib\npackages\n../app\nimport site\n", encoding="ascii")


def application(out, weights):
    out.mkdir()
    model = out / "model"
    model.mkdir()
    for ext, digest in DIGESTS.items():
        name = f"{MODEL}.{ext}"
        dest = model / name
        shutil.copyfile(weights / name, dest)
        with dest.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"SHA-256 incorrecte per a {name}")
    (out / "local.yaml").write_text(
        f"musclemap:\n  model: model/{MODEL}.pth\n  sha256: {DIGESTS['pth']}\n  dispositiu: cpu\n"
        'quantificacio:\n  focus_min_mm2: "pendent"\ninforme:\n  exportacio_autoritzada: false\n',
        encoding="utf-8")
    subprocess.run(["git", "checkout-index", "--prefix=" + out.as_posix() + "/", "--",
                    *subprocess.check_output(["git", "ls-files", "muscledecode", "config/default.yaml",
                                              "tools/r1_MuscleDecode.pyw"], cwd=REPO, text=True).splitlines()],
                   cwd=REPO, check=True)
    (out / "tools" / "r1_MuscleDecode.pyw").rename(out / "r1_MuscleDecode.pyw")
    (out / "tools").rmdir()
    shutil.copy2(HERE / "check.py", out)


def launchers(out):
    sys.path.insert(0, str(REPO))
    from PySide6.QtWidgets import QApplication
    from muscledecode.ui.theme import mark
    from PIL import Image
    from io import BytesIO
    from PySide6.QtCore import QBuffer, QIODevice
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication([])
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    mark(128, tile=True).save(buf, "PNG")
    icon = out / "app" / "MuscleDecode.ico"
    Image.open(BytesIO(bytes(buf.data()))).save(icon, sizes=[(i, i) for i in (16, 24, 32, 48, 64, 128, 256)])
    app.quit()
    compiler = Path(os.environ["WINDIR"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    for demo in (False, True):
        dest = out / ("MuscleDecode Demo.exe" if demo else "MuscleDecode.exe")
        subprocess.run([compiler, "/nologo", "/target:winexe", "/platform:x64", "/codepage:65001",
                        "/reference:System.Windows.Forms.dll", "/win32icon:" + str(icon), "/out:" + str(dest),
                        "/define:" + ("DEMO" if demo else "NORMAL"), HERE / "Start.cs"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--weights", type=Path, default=Path.home() / "MuscleMap")
    args = parser.parse_args()
    out = args.dest.resolve()
    if out.exists() or out.is_relative_to(REPO) or out.is_relative_to(Path(sys.prefix).resolve()):
        raise SystemExit("Tria una carpeta nova fora del repositori i del venv.")
    out.mkdir()
    application(out / "app", args.weights)
    launchers(out)
    print("Preparant Python i les dependències...", flush=True)
    runtime(out / "runtime")
    shutil.copy2(REPO / "docs/demo_windows.md", out / "GUIA.txt")
    subprocess.run([out / "MuscleDecode Demo.exe", "--check"], cwd=out, check=True, timeout=240)
    print("Paquet verificat:", out)


if __name__ == "__main__":
    main()
