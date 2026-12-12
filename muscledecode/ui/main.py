"""Punt d'entrada: `python -m muscledecode.ui.main [CARPETA] [--demo] [--root ARREL] [--config FITXER] [--usuari ID]`.

Sense arguments s'obre la pantalla d'inici («Obrir carpeta del pacient…» o arrossegar-la).
`CARPETA` obre directament la carpeta d'un pacient (p. ex. arrossegant-la damunt de l'accés directe).
`--demo` llista estudis sintètics fets amb el fantoma de R3 en memòria: no cal cap fitxer.
`--demo-compartiments` afegeix una cuixa sintètica sense contorns experts (per provar «Segmentar cuixes»).
`--root` llista les carpetes d'estudi d'una carpeta de només lectura (amb pseudònims).
`--config FITXER` superposa una configuració local (fora del repositori) a la per defecte: per exemple,
la secció `musclemap` amb la ruta i el SHA-256 dels pesos.
`--usuari ID` identifica qui fa servir l'aplicació a l'auditoria (JO-7, PROVISIONAL fins RV5): un codi
curt, sense espais ni dades personals (p. ex. «dr.x»). No hi ha contrasenya: no és autenticació.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence


def build_refs(root: Optional[Path], demo: bool, compartiments: bool = False) -> list:
    from muscledecode.io import list_studies, synthetic_ref

    refs = [synthetic_ref(seed=s) for s in range(3)] if demo else []
    if compartiments:
        refs.append(synthetic_ref(seed=7, sense_contorns=True))
    if root is not None:
        refs += list_studies(root)
    return refs


def app_icon():
    """JO-17: icona de la finestra i de la barra de tasques, dibuixada en memòria (sense fitxers)."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap

    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    qp = QPainter(pm)
    qp.setRenderHint(QPainter.RenderHint.Antialiasing)
    qp.setBrush(QColor("#185FA5"))
    qp.setPen(Qt.PenStyle.NoPen)
    qp.drawRoundedRect(QRectF(2, 2, 60, 60), 12, 12)
    qp.setPen(QColor("white"))
    qp.setFont(QFont("Segoe UI", 22, QFont.Weight.Bold))
    qp.drawText(QRectF(0, 0, 64, 64), Qt.AlignmentFlag.AlignCenter, "MD")
    qp.end()
    return QIcon(pm)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="muscledecode", description="MuscleDecode (prototip)")
    ap.add_argument("carpeta", nargs="?", type=Path, help="carpeta d'un pacient amb fitxers DICOM (s'obre directament)")
    ap.add_argument("--root", type=Path, help="carpeta amb un estudi DICOM per subcarpeta (només lectura)")
    ap.add_argument("--demo", action="store_true", help="estudis sintètics en memòria (fantoma de R3)")
    ap.add_argument("--demo-compartiments", action="store_true", help="cuixa sintètica sense contorns experts")
    ap.add_argument("--usuari", help="codi de qui revisa, per a l'auditoria (provisional, RV5)")
    ap.add_argument("--config", type=Path, metavar="FITXER",
                    help="configuració local (YAML) que se superposa a la per defecte, p. ex. la secció musclemap")
    return ap


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    from muscledecode.app import ConfigError, Session, load_config, valida_usuari

    try:
        config = load_config(local=args.config)
    except ConfigError as e:
        ap.error(f"--config: {e}")
    session = Session()
    if args.usuari is not None:
        try:
            session.usuari = valida_usuari(args.usuari)
        except ValueError as e:
            ap.error(str(e))

    from PySide6.QtWidgets import QApplication
    import pyqtgraph as pg

    from muscledecode.ui.app_window import AppWindow
    from muscledecode.ui.theme import apply_dark_theme

    pg.setConfigOptions(imageAxisOrder="row-major", antialias=True)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    apply_dark_theme(app)
    app.setWindowIcon(app_icon())
    win = AppWindow(build_refs(args.root, args.demo, args.demo_compartiments), session=session, config=config, auto_analyze=True)
    win.show()
    if args.carpeta is not None:
        win.open_folder(args.carpeta)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
