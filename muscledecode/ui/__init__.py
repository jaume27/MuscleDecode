"""Capa `ui` (R1, PySide6 + pyqtgraph). L'única capa que importa Qt (secció 7.1).

Aquest `__init__` no importa Qt: `ui.widgets.display` (càlculs de presentació en NumPy) es pot
provar sense PySide6. Els presenters no calculen res d'anàlisi; els càlculs llargs van a
`ui.workers` i tornen per senyals, de manera que el fil gràfic no es bloqueja mai.
"""
