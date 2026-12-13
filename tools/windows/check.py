"""Prova d'arrencada del paquet sense xarxa, fitxers de pacient ni diàlegs."""
from pathlib import Path
import sys


def main():
    root = Path(__file__).resolve().parents[1]
    if not sys.flags.isolated or any(not Path(p).resolve().is_relative_to(root) for p in sys.path):
        return 2

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise RuntimeError("Cal executar la prova fora de línia")

    sys.addaudithook(offline)
    from PySide6.QtWidgets import QApplication
    from muscledecode.app import load_config
    from muscledecode.app.usecases.musclemap_route import estat_musclemap, segmentador_musclemap
    from muscledecode.ui.app_window import AppWindow
    from muscledecode.ui.main import build_refs
    from muscledecode.ui.theme import apply_dark_theme
    from muscledecode.ui.report_pdf import render_pdf
    import pyqtgraph as pg
    import nibabel  # noqa: F401 - necessari per a Orientation a MONAI

    config = load_config(local=Path("local.yaml"))
    if not estat_musclemap(config).disponible or config.section("informe")["exportacio_autoritzada"]:
        return 3
    app = QApplication([])
    apply_dark_theme(app)
    pg.setConfigOptions(imageAxisOrder="row-major")
    refs = build_refs(None, True, True)
    window = AppWindow(refs, config=config, auto_analyze=True)
    window.show()
    import time
    window._open_ref(refs[2])
    start = time.monotonic()
    while window.presenter.busy:
        app.processEvents()
        if time.monotonic() - start > 120:
            return 4
        time.sleep(0.01)
    ready = window.study.table.rowCount() and window.study.mode_heat.isEnabled()
    window.close()
    if not ready or not render_pdf("<p>Prova</p>").startswith(b"%PDF"):
        return 5
    segmentador_musclemap(config)
    return 0


if __name__ == "__main__":
    sys.exit(main())
