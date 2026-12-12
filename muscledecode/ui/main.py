"""Punt d'entrada: `python -m muscledecode.ui.main --demo` o `--root CARPETA`.

`--demo` llista estudis sintètics fets amb el fantoma de R3 en memòria: no cal cap fitxer.
`--root` llista les carpetes d'estudi d'una carpeta de només lectura (amb pseudònims).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence


def build_refs(root: Optional[Path], demo: bool) -> list:
    from muscledecode.io import list_studies, synthetic_ref

    refs = [synthetic_ref(seed=s) for s in range(3)] if demo else []
    if root is not None:
        refs += list_studies(root)
    return refs


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="muscledecode", description="MuscleDecode (prototip)")
    ap.add_argument("--root", type=Path, help="carpeta amb un estudi DICOM per subcarpeta (només lectura)")
    ap.add_argument("--demo", action="store_true", help="estudis sintètics en memòria (fantoma de R3)")
    args = ap.parse_args(argv)
    if args.root is None and not args.demo:
        ap.error("cal --demo o --root CARPETA")

    from PySide6.QtWidgets import QApplication
    import pyqtgraph as pg

    from muscledecode.ui.app_window import AppWindow

    pg.setConfigOptions(imageAxisOrder="row-major", antialias=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    win = AppWindow(build_refs(args.root, args.demo))
    win.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
