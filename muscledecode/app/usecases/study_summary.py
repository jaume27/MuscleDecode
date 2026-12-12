"""Resum de l'estudi per a la pantalla principal del metge (interfície simple, ronda 2).

Una sola vista de tot el que ja ha calculat l'anàlisi, sense càlculs nous de senyal:

- ``resum_estudi(session)``: una fila per múscul (via muscular) o per compartiment (via de
  compartiments), amb la dreta i l'esquerra: % de greix T1, grau Mercuri-equivalent, volum i la
  diferència D − E en punts percentuals. Una dada que falta porta el motiu.
- ``mapa_greix(session)``: volum ``(z, y, x)`` amb la probabilitat de greix (0–1) de cada vòxel de
  múscul (GMM de JA, ``ResultatGreixT1.prob_greix``) i ``NaN`` fora dels músculs: és el heatmap.
- ``perfil_greix(session)``: % de greix per tall, dreta i esquerra (de dalt a baix de l'estació).
- ``ValidateStudy``: el metge confirma que ha revisat l'estudi i s'accepten totes les propostes
  pendents amb el seu usuari (una entrada d'auditoria per decisió). Sense això no hi ha informe.

No importa Qt ni escriu res al disc.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np

from muscledecode.app.events import EventBus
from muscledecode.app.session import AuditEntry, Session, valida_usuari

LLINDAR_GREIX = 0.5          # vòxel «greix» al perfil: probabilitat GMM > 0,5


@dataclass(frozen=True)
class Costat:
    greix_pct: Optional[float] = None
    grau: Optional[int] = None
    volum_cm3: Optional[float] = None
    motiu: Optional[str] = None          # per què falta el % de greix (text curt)
    id_regio: Optional[str] = None
    motiu_grau: Optional[str] = None     # per què no hi ha grau


@dataclass(frozen=True)
class FilaEstudi:
    nom: str
    grup: str                            # compartiment anatòmic (anterior, medial, posterior…)
    d: Costat
    e: Costat
    trobat: bool = True                  # False: múscul esperat que el segmentador no ha trobat

    @property
    def diferencia_pp(self) -> Optional[float]:
        if self.d.greix_pct is None or self.e.greix_pct is None:
            return None
        return float(self.d.greix_pct - self.e.greix_pct)


@dataclass(frozen=True)
class ResumEstudi:
    ruta: Optional[str]                  # "muscular", "compartiments" o None
    files: tuple[FilaEstudi, ...] = ()
    pendents: int = 0
    avisos: tuple[str, ...] = field(default_factory=tuple)
    automatics: int = 0                  # músculs amb contorns d'un model preentrenat (MuscleMap): cal revisar-los

    @property
    def no_trobats(self) -> tuple[str, ...]:
        return tuple(f.nom for f in self.files if not f.trobat)

    @property
    def unilaterals(self) -> tuple[str, ...]:
        """Noms i costat absent, sense duplicar els músculs absents de tots dos costats."""
        return tuple(f"{f.nom} ({'D' if f.d.id_regio is None else 'E'})" for f in self.files
                     if f.trobat and (f.d.id_regio is None) != (f.e.id_regio is None))

    @property
    def bilaterals(self) -> int:
        return sum(f.trobat and f.d.id_regio is not None and f.e.id_regio is not None for f in self.files)

    @property
    def mitjana(self) -> tuple[Optional[float], Optional[float]]:
        out = []
        for side in ("d", "e"):
            vals = [getattr(f, side).greix_pct for f in self.files if getattr(f, side).greix_pct is not None]
            out.append(float(np.mean(vals)) if vals else None)
        return out[0], out[1]


NOMS = {
    "adductor_major": "Adductor major", "adductor_llarg": "Adductor llarg", "adductor_curt": "Adductor curt",
    "biceps_femoral_cap_llarg": "Bíceps femoral (cap llarg)", "biceps_femoral_cap_curt": "Bíceps femoral (cap curt)",
    "gracil": "Gràcil", "recte_femoral": "Recte femoral", "sartori": "Sartori", "semitendinos": "Semitendinós",
    "semimembranos": "Semimembranós", "vast_lateral": "Vast lateral", "vast_medial": "Vast medial",
    "vast_intermedi": "Vast intermedi", "compartiment_anterior": "Compartiment anterior",
    "compartiment_medial": "Compartiment medial", "compartiment_posterior": "Compartiment posterior",
}


def nom_muscul(muscul: str) -> str:
    return NOMS.get(muscul, muscul.replace("_", " ").capitalize())


def _val(m) -> Optional[float]:
    if m is None or getattr(getattr(m, "estat", None), "value", getattr(m, "estat", None)) != "avaluable":
        return None
    return None if m.valor is None else float(m.valor)


def _motiu(m) -> Optional[str]:
    if m is None:
        return "sense mesura"
    return getattr(m, "motiu", None) or getattr(getattr(m, "motiu_codi", None), "value", None) or "no avaluable"


def _costat_muscular(obs) -> Costat:
    if obs is None:
        return Costat(motiu="sense contorn")
    g = obs.mesures.get("fraccio_area_greix_t1")
    v = obs.mesures.get("volum")
    esc = (obs.escales or {}).get("mercuri_intern_0_5")
    grau = esc.valor if esc is not None and getattr(esc.estat, "value", esc.estat) == "avaluable" else None
    gp = _val(g)
    mg = None if grau is not None else (_motiu(esc) if esc is not None else "sense grau")
    return Costat(gp, grau, _val(v), None if gp is not None else _motiu(g), obs.muscle.id_regio, mg)


def musculs_cuixa_musclemap() -> tuple[str, ...]:
    """Músculs de cuixa que segmenta MuscleMap (taula de l'adaptador; no carrega torch)."""
    from muscledecode.processing.segmentation.musclemap import MUSCULS_MUSCLEMAP
    return tuple(dict.fromkeys(mus for (_a, est, mus) in MUSCULS_MUSCLEMAP.values() if est == "cuixa"))


def _ruta(s: Session) -> Optional[str]:
    if s.regions:
        return "muscular"
    if s.compartiments is not None:
        return "compartiments"
    return None


def resum_estudi(s: Session) -> ResumEstudi:
    ruta = _ruta(s)
    if ruta == "muscular":
        from muscledecode.app.usecases.apply_decision import pending_findings
        per_muscul: dict[tuple[str, str], dict[str, Any]] = {}
        for obs in s.regions.values():
            m = obs.muscle
            per_muscul.setdefault((m.estacio, m.muscul), {"grup": m.compartiment or ""})[m.lateralitat] = obs
        files = tuple(FilaEstudi(nom_muscul(mus), d["grup"], _costat_muscular(d.get("D")), _costat_muscular(d.get("E")))
                      for (_est, mus), d in sorted(per_muscul.items(), key=lambda kv: (kv[1]["grup"], kv[0][1])))
        # Músculs (dreta i esquerra junts, com les files de la taula) amb contorns d'un model preentrenat
        automatics = len({(getattr(m.muscle, "estacio", ""), getattr(m.muscle, "muscul", rid))
                          for rid, m in s.masks.items() if getattr(m, "font", None) == "preentrenat"})
        if automatics:
            # Músculs de cuixa que MuscleMap sap segmentar i no ha trobat (o s'han descartat): es diu a la taula
            trobats = {mus for (_est, mus) in per_muscul}
            falten = sorted((m for m in musculs_cuixa_musclemap() if m not in trobats), key=nom_muscul)
            absent = Costat(motiu="no trobat per MuscleMap")
            files += tuple(FilaEstudi(nom_muscul(m), "", absent, absent, trobat=False) for m in falten)
        return ResumEstudi(ruta, files, len(pending_findings(s)), automatics=automatics)
    if ruta == "compartiments":
        from muscledecode.app.usecases.segment_thighs import ReviewCompartments
        p = s.compartiments
        c2 = p.c2.c2 if p.c2 is not None else None
        files = []
        for comp in ("compartiment_anterior", "compartiment_medial", "compartiment_posterior"):
            costats = {}
            for lat in ("D", "E"):
                rid = f"cuixa.{comp}.{lat}"
                reg = None
                if c2 is not None:
                    try:
                        reg = c2.region(rid)
                    except KeyError:
                        reg = None
                if reg is None:
                    costats[lat] = Costat(motiu=p.c2_error and "mesura no calculada" or "sense contorn", id_regio=rid)
                    continue
                g, v = reg.mesures.get("greix_t1"), reg.mesures.get("volum_interval")
                gp = _val(g)
                costats[lat] = Costat(gp, None, _val(v), None if gp is not None else _motiu(g), rid,
                                      "els compartiments no tenen grau Mercuri")
            files.append(FilaEstudi(nom_muscul(comp), comp.replace("compartiment_", ""), costats["D"], costats["E"]))
        return ResumEstudi(ruta, tuple(files), len(ReviewCompartments(s).pending()), tuple(p.avisos))
    return ResumEstudi(None)


def volum_base(s: Session):
    """Volum de fons per a la imatge de l'estudi (la mateixa graella que els contorns)."""
    if _ruta(s) == "compartiments":
        return s.derived.get(s.compartiments.source)
    for key in ("fusio_T1", "n4_T1"):
        if key in s.derived:
            return s.derived[key]
    return None


def mascares_estudi(s: Session) -> dict[str, Any]:
    if _ruta(s) == "compartiments":
        return dict(s.compartiments.masks)
    return dict(s.masks)


def mapa_greix(s: Session) -> Optional[np.ndarray]:
    """Heatmap: probabilitat de greix (0–1) per vòxel de múscul; NaN fora. None si no n'hi ha."""
    base = volum_base(s)
    if _ruta(s) == "compartiments":
        mapes = getattr(s.compartiments, "mapes", None) or {}
    else:
        mapes = getattr(s, "mapes_greix", None) or {}
    if base is None or not mapes:
        return None
    out = np.full(base.data.shape, np.nan, dtype=np.float32)
    for rid, res in mapes.items():
        pg, ret = getattr(res, "prob_greix", None), getattr(res, "retall", None)
        if pg is None or ret is None:
            continue
        dst = out[ret]
        if dst.shape != pg.shape:
            continue
        ok = np.isfinite(pg)
        if _ruta(s) == "compartiments":
            # El mapa de previsualització es calcula a part de C2. Només mostra els
            # talls avaluables que reprodueixen la cobertura i la fracció publicades.
            c2 = s.compartiments.c2
            g = c2.greix.get(rid) if c2 is not None else None
            if g is None:
                continue
            for i, k in enumerate(range(*ret[0].indices(out.shape[0]))):
                pct = g.percentatge_per_tall.get(k)
                n = int(ok[i].sum())
                if (pct is None or not n or n != g.voxels_per_tall.get(k)
                        or not np.isclose(100 * np.count_nonzero(pg[i][ok[i]] > LLINDAR_GREIX) / n, pct)):
                    ok[i] = False
        dst[ok] = pg[ok]
    return out if np.isfinite(out).any() else None


def perfil_greix(s: Session) -> Optional[tuple[np.ndarray, np.ndarray, np.ndarray]]:
    """(talls, % greix dreta, % greix esquerra) per tall amb múscul. NaN on un costat no en té."""
    if _ruta(s) == "compartiments":
        p = s.compartiments
        if p.c2 is None:
            return None
        nz = p.masks[next(iter(p.masks))].data.shape[0]
        num, den = {"D": np.zeros(nz), "E": np.zeros(nz)}, {"D": np.zeros(nz), "E": np.zeros(nz)}
        for rid, g in p.c2.greix.items():
            lat = rid.rsplit(".", 1)[-1]
            for k, pct in g.percentatge_per_tall.items():
                n = g.voxels_per_tall.get(k, 0)
                if pct is not None and n:
                    num[lat][k] += pct * n
                    den[lat][k] += n
    else:
        heat = mapa_greix(s)
        if heat is None:
            return None
        nz = heat.shape[0]
        num, den = {"D": np.zeros(nz), "E": np.zeros(nz)}, {"D": np.zeros(nz), "E": np.zeros(nz)}
        for rid, m in s.masks.items():
            lat = rid.rsplit(".", 1)[-1]
            if lat not in num or np.shape(m.data) != heat.shape:
                continue
            mk = np.asarray(m.data, bool) & np.isfinite(heat)
            num[lat] += ((heat > LLINDAR_GREIX) & mk).sum(axis=(1, 2)) * 100.0
            den[lat] += mk.sum(axis=(1, 2))
    talls = np.flatnonzero((den["D"] > 0) | (den["E"] > 0))
    if not len(talls):
        return None
    with np.errstate(invalid="ignore", divide="ignore"):
        d = np.where(den["D"][talls] > 0, num["D"][talls] / den["D"][talls], np.nan)
        e = np.where(den["E"][talls] > 0, num["E"][talls] / den["E"][talls], np.nan)
    return talls, d, e


class ValidateStudy:
    """El metge confirma que ha revisat l'estudi: s'accepten totes les propostes pendents."""

    def __init__(self, session: Session, bus: Optional[EventBus] = None) -> None:
        self.session, self.bus = session, bus or EventBus()

    def execute(self, usuari: Optional[str] = None) -> int:
        s = self.session
        u = valida_usuari(usuari or s.usuari or "")
        s.usuari = u
        ruta = _ruta(s)
        n = 0
        if ruta == "muscular":
            from muscledecode.app.usecases.apply_decision import ApplyDecision, pending_findings
            from muscledecode.model.types import ReviewDecision
            ap = ApplyDecision(s, self.bus)
            for f in pending_findings(s):
                ap.execute(ReviewDecision(f.id, "acceptar"))
                n += 1
        elif ruta == "compartiments":
            from muscledecode.app.usecases.segment_thighs import ReviewCompartments
            rv = ReviewCompartments(s)
            pend = rv.pending()
            if pend:
                rv.decide(pend, "acceptada")
            n = len(pend)
        else:
            raise ValueError("no hi ha cap resultat per validar")
        s.audit.append(AuditEntry("validacio_estudi", f"{ruta} · {n} propostes acceptades", usuari=u))
        return n


__all__ = ["Costat", "FilaEstudi", "ResumEstudi", "ValidateStudy", "mapa_greix", "mascares_estudi",
           "nom_muscul", "perfil_greix", "resum_estudi", "volum_base"]
