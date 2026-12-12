"""Codis `no_avaluable` PROVISIONALS de la quantificació (PROPOSTA, decisió de l'equip 12/12/2026).

La secció 8.1 del document mestre només té 5 dels 12 codis de l'esquema de [PS]; l'esquema
(`esquema_sortida_musculdecode.schema.json`) encara no el tenim. Aquests codis cobreixen els
casos de `fat_t1` que no encaixen en cap dels 5 coneguts.

⚠ Quan el Pol passi l'esquema: substituir cada codi pel que correspongui de l'esquema
(o afegir-lo a l'esquema amb acord de l'equip) i esborrar aquest fitxer. Un validador
jsonschema estricte rebutjarà aquests valors: és intencionat, perquè no passin desapercebuts.
"""
from __future__ import annotations

from enum import Enum


class CodiProvisional(str, Enum):
    MASCARA_NO_IDENTIFICABLE = "MASCARA_NO_IDENTIFICABLE"   # MuscleMask.estat == "no_identificable"
    MASCARA_INSUFICIENT = "MASCARA_INSUFICIENT"             # buida o < min_voxels vòxels
    VALORS_NO_FINITS = "VALORS_NO_FINITS"                   # < min_voxels vòxels amb Ĩ finita
    DISTRIBUCIO_UNIMODAL = "DISTRIBUCIO_UNIMODAL"           # la GMM no troba dues classes (BIC)

    @property
    def provisional(self) -> bool:
        return True
