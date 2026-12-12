"""Capa `ui` (R1, PySide6 + pyqtgraph). L'única capa que importa Qt (secció 7.1).

Aquest `__init__` no importa Qt: `ui.widgets.display` (càlculs de presentació en NumPy) es pot
provar sense PySide6. Els presenters no calculen res d'anàlisi; els càlculs llargs van a
`ui.workers` i tornen per senyals, de manera que el fil gràfic no es bloqueja mai.

Seguretat (regla «no s'escriu res al disc»): si `matplotlib` està instal·lat, `pyqtgraph`
l'importa en crear el menú de mapes de colors de l'histograma, i `matplotlib` crea la seva
carpeta de configuració i una memòria cau de fonts al disc (i, a Windows amb un HOME buit, fins
i tot falla). El projecte no fa servir `matplotlib`, així que el bloquegem abans que la UI
importi `pyqtgraph`: `pyqtgraph` el detecta com a absent (`find_spec` → `None`) i no el carrega.
Si algú l'ha importat abans, no el toquem.
"""
import sys as _sys

_sys.modules.setdefault("matplotlib", None)
