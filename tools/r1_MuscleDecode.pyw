"""JO-17 · Iniciador de Windows sense consola: doble clic (s'obre amb ``pyw.exe``).

- Troba el codi a partir d'on és aquest fitxer, no del directori de treball: funciona des d'una
  carpeta amb espais i accents i sense dependre de carpetes temporals ni de rutes de desenvolupament.
- Sense arguments mostra la pantalla d'inici (triar o arrossegar la carpeta del pacient). Amb
  ``--demo`` obre els estudis sintètics. Si hi arrossegues una carpeta a sobre, s'obre directament.
- Si falla abans d'obrir la finestra (p. ex. falta PySide6), ho explica en un diàleg, sense rutes ni
  noms de fitxer del cas.
- No fa servir la xarxa ni escriu res al disc.
"""
import sys
from pathlib import Path

ARREL = Path(__file__).resolve().parent.parent
if str(ARREL) not in sys.path:
    sys.path.insert(0, str(ARREL))


def missatge_error(exc: BaseException) -> str:
    nom = type(exc).__name__
    if isinstance(exc, ImportError):
        mod = getattr(exc, "name", None) or "un paquet"
        return (f"MuscleDecode no s'ha pogut obrir: falta el paquet «{mod}».\n\n"
                "Instal·la les dependències una vegada amb:\n  py -m pip install -r requirements.txt")
    return f"MuscleDecode no s'ha pogut obrir.\n\n{nom}: {exc}"


def _mostra(text: str) -> None:
    try:
        from PySide6.QtWidgets import QApplication, QMessageBox
        app = QApplication.instance() or QApplication(sys.argv[:1])  # noqa: F841
        QMessageBox.critical(None, "MuscleDecode", text)
    except Exception:
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "MuscleDecode", 0x10)
        except Exception:
            sys.stderr.write(text + "\n")


def run(argv=None) -> int:
    try:
        from muscledecode.ui.main import main
        return int(main(argv) or 0)
    except SystemExit as e:                     # argparse: arguments no vàlids
        return int(e.code or 0)
    except Exception as e:
        _mostra(missatge_error(e))
        return 1


if __name__ == "__main__":
    sys.exit(run(sys.argv[1:]))
