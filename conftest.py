"""Configuració de pytest a l'arrel del repo.

Existeix perquè `pytest` sol (sense `python -m`) trobi els paquets `muscledecode` i `tools`:
pytest posa la carpeta d'aquest fitxer al `sys.path` (guia A1). Quan el Jordi afegeixi el
`pyproject.toml` amb `pythonpath = ["."]`, aquest fitxer es pot esborrar.
"""
