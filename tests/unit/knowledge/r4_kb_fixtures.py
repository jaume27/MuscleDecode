"""Fingerprints i bases de coneixement **fictícies** per als tests de ``domain.knowledge``.

Cap regla, pes ni freqüència d'aquest fitxer surt de la literatura: són perfils inventats per
provar el mecanisme (secció 9.4: «Motor 2 amb perfils ficticis»).
"""

from __future__ import annotations

from typing import Any, Optional


def grade(valor: Optional[int], origen: str = "motor1", codi: Optional[str] = None) -> dict[str, Any]:
    if valor is None:
        return {"escala": "mercuri_intern_0_5", "estat": "no_avaluable", "origen": origen,
                "motiu_codi": codi or "QC_ARTEFACTE", "motiu": "fictici"}
    return {"escala": "mercuri_intern_0_5", "estat": "avaluable", "origen": origen, "valor": valor}


def measure(valor: Optional[float], unitat: str = "fraccio", codi: Optional[str] = None) -> dict[str, Any]:
    if valor is None:
        return {"estat": "no_avaluable", "origen": "motor1", "motiu_codi": codi or "SEQUENCIA_ABSENT", "motiu": "fictici"}
    return {"estat": "avaluable", "origen": "motor1", "valor": valor, "unitat": unitat}


def region(rid: str, *, mercuri: Optional[int] = None, mesures: Optional[dict] = None,
           distribucio: Optional[dict] = None, confianca: Optional[float] = None, seg_estat: str = "ok",
           mercuri_codi: Optional[str] = None) -> dict[str, Any]:
    est, mus, lat = rid.split(".")
    r: dict[str, Any] = {"id_regio": rid, "estacio": est, "muscul": mus, "lateralitat": lat,
                         "mesures": mesures or {}, "escales": {}, "distribucio": distribucio or {},
                         "evidencia_visual": [{"tall_index": 1, "coordenada_ras_mm": [0.0, 0.0, 0.0]}]}
    if mercuri is not None or mercuri_codi is not None:
        r["escales"]["mercuri_intern_0_5"] = grade(mercuri, codi=mercuri_codi)
    if confianca is not None:
        r["segmentacio"] = {"estat": seg_estat, "confianca": confianca, "sequencia_base": "T1", "etiqueta_mascara": 1}
        r["evidencia_visual"][0]["etiqueta_mascara"] = 1
    return r


def fp(*regions: dict[str, Any]) -> dict[str, Any]:
    return {"regions": list(regions)}


def sartori_case() -> dict[str, Any]:
    """Cas de l'exemple il·lustratiu de [GA §8.4]: sartori afectat, gràcil preservat, patró radial.

    Tots dos costats iguals perquè la mitjana entre costats no canviï el resultat binari.
    """
    regs = []
    for lat in ("D", "E"):
        regs.append(region(f"cuixa.sartori.{lat}", mercuri=3,
                           distribucio={"radial_periferic_central": measure(0.8)}))
        regs.append(region(f"cuixa.gracil.{lat}", mercuri=0))
    return fp(*regs)


def feature(fid: str, hipotesi: str, muscul: str, metrica: str, op: str, valor: Any, *, grup: str = "g",
            ordinal: Optional[int] = None, D: Optional[float] = None, E: Optional[float] = 1.0,
            A: Optional[float] = 1.0, cohort: Optional[str] = None, status: str = "verificat",
            comparar_amb: Optional[str] = None) -> dict[str, Any]:
    cond: dict[str, Any] = {"muscul": muscul, "metrica": metrica, "op": op}
    if comparar_amb is not None:
        cond["comparar_amb"] = comparar_amb
    else:
        cond["valor"] = valor
    return {"id": fid, "hipotesi": hipotesi, "condicio": cond, "grup": grup, "ordinal": ordinal,
            "D": D, "E": E, "A": A, "font": "Perfil fictici", "cohort": cohort or f"cohort_{fid}",
            "evidence_status": status}


MISSING = "mesures.metrica_no_mesurada"  # «?» de la taula: el perfil no es pot avaluar en aquest cas


def sartori_records() -> list[dict[str, Any]]:
    """Perfils A, B, C de [GA §8.4] amb pesos 2, 2, 4 (ordinal 1, 1, 2; factors D = 0,5, 0,5, 1)."""
    S, G, R = "cuixa.sartori", "cuixa.gracil", "cuixa.sartori"
    rad = "distribucio.radial_periferic_central"
    m = "escales.mercuri_intern_0_5"
    return [
        # Perfil A: sartori +1, gràcil +1, radial −1
        feature("a_sartori", "A", S, m, ">=", 2, grup="selectivitat", ordinal=1, D=0.5),
        feature("a_gracil", "A", G, m, "<=", 1, grup="preservacio", ordinal=1, D=0.5),
        feature("a_radial", "A", R, rad, "<=", 0.3, grup="radial", ordinal=2, D=1.0),
        # Perfil B: sartori +1, gràcil ?, radial +1
        feature("b_sartori", "B", S, m, ">=", 2, grup="selectivitat", ordinal=1, D=0.5),
        feature("b_gracil", "B", G, MISSING, ">=", 1, grup="preservacio", ordinal=1, D=0.5),
        feature("b_radial", "B", R, rad, ">=", 0.7, grup="radial", ordinal=2, D=1.0),
        # Perfil C: sartori −1, gràcil +1, radial ?
        feature("c_sartori", "C", S, m, "<=", 1, grup="selectivitat", ordinal=1, D=0.5),
        feature("c_gracil", "C", G, m, "<=", 1, grup="preservacio", ordinal=1, D=0.5),
        feature("c_radial", "C", R, MISSING, ">=", 0.7, grup="radial", ordinal=2, D=1.0),
    ]
