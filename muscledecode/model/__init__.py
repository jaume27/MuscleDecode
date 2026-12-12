"""Capa ``model``: contractes de dades de MuscleDecode (propietari R4, secció 8).

Importar ``muscledecode.model`` o ``muscledecode.model.types`` només necessita ``numpy``.
La validació del JSON (``muscledecode.model.validate``) necessita ``jsonschema`` i s'importa a part.
"""

from .types import *  # noqa: F401,F403
from .types import __all__ as _types_all

__all__ = list(_types_all)
