"""Instal·lació JR-15 des d'un directori amb wheels i les dues proves del paquet."""
from pathlib import Path
import os
import subprocess
import sys
import venv


def main():
    folder = Path(__file__).resolve().parent
    target = folder / "entorn"
    wheels = folder / "wheels"
    packages = list(wheels.glob("muscledecode-*.whl"))
    scripts = [folder / n for n in ("check_installed_package.py", "installed_smoke.py")]
    if len(packages) != 1 or not all(p.is_file() for p in scripts):
        raise SystemExit("Cal una roda de MuscleDecode i els dos scripts de prova")
    if target.exists():
        raise SystemExit("Ja existeix entorn. Tria una carpeta nova per a la instal·lació.")
    venv.create(target, with_pip=True)
    python = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    def run(*args):
        subprocess.run([python, "-I", "-B", *args], check=True, cwd=folder)

    run("-m", "pip", "--isolated", "install", "--no-index", "--only-binary=:all:",
        "--find-links", wheels, packages[0])
    run("-m", "pip", "--isolated", "check")
    run(scripts[0], "--require-installed")
    run(scripts[1])
    print("Prova sintètica superada")


if __name__ == "__main__":
    main()
