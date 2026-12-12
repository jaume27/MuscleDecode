"""Executar l'anàlisi (flux 10.2): la cadena sencera de la Ruta B, amb estat final (JO-1, JO-8).

Ordre dels passos:

1. ``fusio_<SEQ>``: fusió d'estacions per seqüència (R2).
2. ``segmentacio``: ``ExpertImportSegmenter`` amb els contorns de la sessió (R2). Va abans del QC
   perquè el QC fa servir les màscares (truncament) i les referències (talls oblics). Sense contorns
   experts i amb ``Session.font_contorns == "musclemap"``, els contorns surten de MuscleMap (PO-14).
3. ``qc``: control de qualitat i capacitats (R2).
4. ``n4``: correcció de biaix (R2, PO-4).
5. ``intensitat_relativa``: Ĩ (R2, contracte H1).
6. ``observacions``: mesures per múscul i costat (R3, contracte H2).
7. ``escales``: grau de Mercuri (R3, contracte H2).
8. ``fingerprint``: construcció i validació (R4, H3). Si la validació falla, no hi ha informe.
9. ``signes``: signes publicats sobre el fingerprint (R4).
10. ``troballes``: troballes «proposada» per a la revisió del metge (R4).

Una peça que encara no és a ``main`` deixa el seu pas, i els que en depenen, com a «pendent»
(``etapes.py``). Mai es mostra un resultat inventat.

Estat final (``Session.resultat`` i ``AnalysisFinished``):

- ``completa``: tots els passos fets.
- ``parcial``: cap error a la cadena T1, però algun pas pendent (o un error en una seqüència que
  no és T1, com una fusió de STIR).
- ``fallida``: un pas de la cadena ha fallat. Es diu quin i per què.
- ``no_avaluable``: l'estudi no permet la Ruta B (sense T1, error d'orientació, grau T1 no avaluable).

En cas de ``fallida`` o ``no_avaluable`` no es conserva cap troballa ni fingerprint: ni els d'aquesta
execució ni els d'una anterior.

S'executa fora del fil gràfic (``ui.workers``); escriu a la sessió i la ``ui`` la llegeix quan
rep ``AnalysisFinished``. No escriu res al disc.
"""
from __future__ import annotations

import dataclasses
import platform
from collections import defaultdict
from importlib import metadata
from typing import Any, Callable, Optional

import numpy as np

from muscledecode.app.config import Config, ConfigError, load_config
from muscledecode.app.events import AnalysisFinished, AnalysisProgress, EventBus
from muscledecode.app.session import AuditEntry, Session
from muscledecode.app.usecases.etapes import Etapes, etapes_de_main
from muscledecode.app.usecases.segment_thighs import SegmentThighs
from muscledecode.domain.grading import REFERENCIES as REF_GRADING, Thresholds
from muscledecode.domain.knowledge import evaluate_signs, load_default_rules
from muscledecode.domain.report import findings_from_fingerprint
from muscledecode.processing.fingerprint import attach_signs, build_fingerprint
from muscledecode.processing.preproc import StationFusionError, body_mask, fuse_stations
from muscledecode.processing.qc import run_qc
from muscledecode.processing.qc.report import DEFAULT_QC_PARAMS
from muscledecode.processing.quantification.regions import REFERENCIES as REF_QUANT
from muscledecode.processing.segmentation import SegmentationError

# Seqüències que es fusionen com a imatge ponderada o com a mapa (regla d'or, 5.3)
WEIGHTED = {"T1", "STIR", "DIXON_W", "DIXON_F", "DIXON_IP", "DIXON_OP"}
MAPS = {"DIXON_FF", "T2_MAP"}
CADENA = ("segmentacio", "qc", "n4", "intensitat_relativa", "observacions", "escales",
          "fingerprint", "signes", "troballes")
ESTATS_FINALS = ("completa", "parcial", "fallida", "no_avaluable")
FUSION_KEYS = {"z_tol_frac", "spacing_rel_tol", "orient_tol", "duplicate_overlap_frac",
               "motion_threshold_vox", "min_fit_voxels", "max_voxels"}
REFERENCIES_INTENSITAT = ("greix_subcutani", "fons")      # contracte H1
VERSIO_MUSCLEDECODE = "0.1.0"


class AnalysisError(RuntimeError):
    pass


class _Atura(Exception):
    """Atura la cadena amb un estat final (`fallida` o `no_avaluable`). Ús intern."""

    def __init__(self, estat: str, pas: str, motiu: str) -> None:
        super().__init__(f"{estat} a {pas}: {motiu}")
        self.estat, self.pas, self.motiu = estat, pas, motiu


def validated_sections(config: Config) -> tuple[dict, dict]:
    """Seccions `qc` i `fusio` de la configuració, amb claus comprovades (falla en tancat)."""
    qc, fus = config.section("qc"), config.section("fusio")
    unknown = (set(qc) - set(DEFAULT_QC_PARAMS)) | (set(fus) - FUSION_KEYS)
    especial = config.section("fusio_t1_anonimitzat")
    unknown |= set(especial) - {"z_tol_frac", "orient_tol"}
    for key, limit in (("z_tol_frac", 0.5), ("orient_tol", 0.02)):
        value = especial.get(key, 0)
        if type(value) not in (int, float) or not 0 <= value <= limit:
            raise ConfigError(f"fusio_t1_anonimitzat.{key} fora de rang [0, {limit}]")
    if unknown:
        raise ConfigError(f"claus de configuració desconegudes: {sorted(unknown)}")
    return qc, fus


def _versions() -> dict[str, str]:
    """Versions per al bloc `proveniencia` (14.1). Només llegeix metadades instal·lades."""
    out = {"muscledecode": VERSIO_MUSCLEDECODE, "python": platform.python_version()}
    for dist in ("numpy", "scipy", "scikit-image", "pydicom", "jsonschema"):
        try:
            out[dist] = metadata.version(dist)
        except metadata.PackageNotFoundError:
            out[dist] = "no instal·lat"
    return out


def _aplica_exclusions(rel, exclusions):
    """El GMM ignora els vòxels no finits. Es conserva la geometria i el contorn anatòmic."""
    if not exclusions:
        return rel
    data = rel.data.copy()
    for mask in exclusions.values():
        if mask.shape != data.shape or mask.dtype != np.bool_:
            raise ValueError("màscara d'exclusió de QC incompatible amb la graella T1")
        data[mask] = np.nan
    data.flags.writeable = False
    traca = [*rel.transformacions, f"exclusions_qc({', '.join(sorted(exclusions))})"]
    return dataclasses.replace(rel, data=data, transformacions=traca)


class RunAnalysis:
    def __init__(self, session: Session, bus: EventBus, config: Optional[Config] = None,
                 etapes: Optional[Etapes] = None) -> None:
        self.session, self.bus = session, bus
        self.config = config or load_config()
        self.etapes = etapes if etapes is not None else etapes_de_main()
        self._progress: Optional[Callable[[AnalysisProgress], None]] = None
        self._fets = 0
        self._total = 1

    # --- progrés ------------------------------------------------------------------------------

    def _step(self, pas: str, estat: str, detall: str = "") -> None:
        """Registra un pas. Els estats terminals (fet, pendent, error) fan avançar el percentatge."""
        if estat != "en_curs":
            self._fets += 1
            self.session.analisi.append({"pas": pas, "estat": estat, "detall": detall})
        ev = AnalysisProgress(pas=pas, percent=round(100.0 * self._fets / self._total, 1), estat=estat)
        if self._progress is not None:
            self._progress(ev)
        self.bus.publish(ev)

    def _tria_repetides(self) -> tuple[set[str], str]:
        """Prioritza la cobertura en pla. En empat preval el primer pseudònim de sèrie.
        Només es descarten repeticions directes d'una sèrie escollida. El visor les conserva.
        """
        s, excloses, detall = self.session, set(), []

        def cobertura(uid: str) -> float:
            v = s.volumes[uid]
            dx, dy = v.geometry.spacing_mm[0], v.geometry.spacing_mm[1]
            return float(v.data.shape[1] * dy * v.data.shape[2] * dx)

        repetides = defaultdict(set)
        for a, b in s.series_repetides:
            if a != b and a in s.volumes and b in s.volumes:
                repetides[a].add(b)
                repetides[b].add(a)
        for uid in sorted(repetides, key=lambda u: (-cobertura(u), u)):
            if uid in excloses:
                continue
            for fora in sorted(repetides[uid] - excloses):
                excloses.add(fora)
                motiu = "més cobertura en pla" if cobertura(uid) > cobertura(fora) else "empat de cobertura"
                detall.append(f"{fora} exclosa (repetida de {uid}, {motiu})")
        return excloses, "; ".join(detall)

    def _falla(self, pas: str, exc: BaseException) -> _Atura:
        codi = getattr(exc, "codi", None)
        motiu = f"{codi}: {exc}" if codi and not str(exc).startswith(str(codi)) else f"{type(exc).__name__}: {exc}"
        self._step(pas, "error", motiu)
        return _Atura("fallida", pas, motiu)

    # --- execució -----------------------------------------------------------------------------

    def execute(self, progress: Optional[Callable[[AnalysisProgress], None]] = None) -> None:
        s = self.session
        if not s.is_open:
            raise AnalysisError("no hi ha cap estudi obert")
        s.reset_analysis()
        self._progress = progress
        excloses, detall_rep = self._tria_repetides()
        by_seq: dict[str, list] = defaultdict(list)
        for uid, v in s.volumes.items():
            if uid not in excloses:
                by_seq[v.series.sequence.value].append(v)
        seqs = [q for q in sorted(by_seq) if q in WEIGHTED | MAPS]
        self._fets, self._total = 0, len(seqs) + len(CADENA) + (1 if excloses else 0)
        if excloses:
            self._step("series_repetides", "fet", detall_rep)

        try:
            try:
                qc_params, fus_params = validated_sections(self.config)
            except ConfigError as exc:
                raise self._falla("configuracio", exc)
            self._cadena(by_seq, seqs, qc_params, fus_params)
            pendents = [st["pas"] for st in s.analisi if st["estat"] != "fet"]
            estat, pas, motiu = ("completa", "", "") if not pendents else (
                "parcial", pendents[0], f"{len(pendents)} passos sense fer: {', '.join(pendents)}")
        except _Atura as a:
            estat, pas, motiu = a.estat, a.pas, a.motiu
            s.regions.clear()
            s.findings.clear()
            s.fingerprint = None

        s.resultat = {"estat": estat, "pas": pas, "motiu": motiu}
        # Una fusió amb estació desconeguda pot incloure pelvis i cama.
        # En aquest cas esperem que el revisor indiqui la cuixa sobre el volum fusionat.
        # Si no se sap quina part és cuixa, la proposa la localització automàtica (PO-13): és una proposta
        # que el metge veu i pot canviar marcant l'inici i el final de la cuixa.
        preview = SegmentThighs(s)
        if preview.available():
            if all(est == "cuixa" for est, _ in s.fused["T1"].estacions):
                interval = (0, s.fused["T1"].volume.data.shape[0] - 1)
            else:
                interval = self._interval_cuixa()
            if interval is not None:
                try:
                    preview.execute(*interval)
                except SegmentationError as exc:
                    s.analisi.append({"pas": "compartiments", "estat": "pendent", "detall": str(exc)})
        detall = f"config sha256={self.config.sha256[:12]} estat={estat}" + (f" pas={pas}" if pas else "")
        s.audit.append(AuditEntry("analisi", detall, usuari=s.usuari))
        self.bus.publish(AnalysisFinished(ok=estat in ("completa", "parcial"), estat=estat, pas=pas, motiu=motiu))

    def _interval_cuixa(self) -> Optional[tuple[int, int]]:
        """Proposta automàtica de l'interval de cuixa quan l'estació no és coneguda (PO-13)."""
        from muscledecode.processing.segmentation.localization import localitza_cuixa
        s = self.session
        vol = s.derived["n4_T1"] if "n4_T1" in s.derived else s.fused["T1"].volume
        try:
            loc = localitza_cuixa(vol)
        except Exception as exc:  # noqa: BLE001 - sense proposta, el metge marca la cuixa a mà
            s.analisi.append({"pas": "localitzacio_cuixa", "estat": "pendent", "detall": type(exc).__name__})
            return None
        if loc.interval is None:
            s.analisi.append({"pas": "localitzacio_cuixa", "estat": "pendent",
                              "detall": f"sense proposta ({loc.abstencio}): cal marcar la cuixa"})
            return None
        a, b = int(loc.interval[0]), int(loc.interval[1])
        s.analisi.append({"pas": "localitzacio_cuixa", "estat": "fet",
                          "detall": f"talls {a + 1}–{b + 1}, proposta automàtica que cal revisar"})
        s.audit.append(AuditEntry("localitzacio_cuixa", f"interval {a}–{b} proposat", usuari=s.usuari))
        return a, b

    def _cadena(self, by_seq: dict[str, list], seqs: list[str], qc_params: dict, fus_params: dict) -> None:
        s, et = self.session, self.etapes

        # 1 · fusió per seqüència. Una fusió fallida que no és T1 no atura la cadena.
        for seq in seqs:
            pas = f"fusio_{seq}"
            self._step(pas, "en_curs")
            try:
                uids = {v.series.series_uid for v in by_seq[seq]}
                avisos = [i for i in s.incidencies_lectura if i.abast in uids]
                reserva = {i.abast for i in avisos if i.codi == "SEQUENCIA_PER_DESCRIPCIO"}
                params = fus_params.copy()
                if seq == "T1" and reserva == uids:
                    params.update(self.config.section("fusio_t1_anonimitzat"))
                fv = fuse_stations(by_seq[seq], weighted=seq in WEIGHTED, **params)
            except StationFusionError as exc:
                if seq == "T1":
                    raise self._falla(pas, exc)
                self._step(pas, "error", f"{exc.codi}: {exc}")
                continue
            s.fused[seq] = fv
            s.derived[pas] = fv.volume
            detall = [f"{len(fv.estacions)} estacions, {fv.volume.data.shape[0]} talls"]
            if reserva:
                detall.append(f"T1 per descripció i contrast en {len(reserva)} estacions")
            if any(i.codi == "Z_ENCADENADA" for i in avisos):
                detall.append("Z_ENCADENADA (posició entre blocs estimada)")
            if params != fus_params:
                residu = max(map(abs, fv.residu_z_mm.values()), default=0.0)
                detall.append(f"toleràncies T1 ampliades, residu màxim en z {residu:.2f} mm")
            self._step(pas, "fet", ", ".join(detall))
        base = s.fused.get("T1")
        if base is None:
            raise _Atura("no_avaluable", "lectura", "l'estudi no té cap sèrie T1: la Ruta B (cuixa T1) no s'hi pot aplicar")

        # 2 · segmentació
        segmentat = self._segmentacio(base)

        # 3 · QC (amb les màscares i les referències de la segmentació, si n'hi ha)
        self._step("qc", "en_curs")
        try:
            actius = {v.series.series_uid: v for grup in by_seq.values() for v in grup}
            series = [serie for serie in s.study.series if serie.series_uid in actius]
            s.qc = run_qc(series, actius, base, s.masks if segmentat else None,
                          referencies=s.referencies or None, fused_ff=s.fused.get("DIXON_FF"), params=qc_params)
        except Exception as exc:  # noqa: BLE001 - qualsevol error del QC atura la cadena amb motiu
            raise self._falla("qc", exc)
        if s.qc.error_orientacio:
            self._step("qc", "error", "error d'orientació")
            raise _Atura("no_avaluable", "qc", "error d'orientació: el cas s'atura (qc.error_orientacio)")
        if not s.qc.capacitats.get("grau_t1", False):
            self._step("qc", "error", "capacitat grau_t1 = no")
            raise _Atura("no_avaluable", "qc", "el QC no permet graduar en T1 (capacitats.grau_t1 = no)")
        self._step("qc", "fet", f"{len(s.qc.incidencies)} incidències")

        # 4 · N4 (si no hi és, es mesura sobre el volum fusionat sense corregir i es diu)
        t1 = base.volume
        if et.n4_correct is None:
            self._step("n4", "pendent", "n4_correct encara no és a main (PO-4)")
        else:
            self._step("n4", "en_curs")
            try:
                t1 = et.n4_correct(base.volume, body_mask(base.volume), **self.config.section("n4"))
            except Exception as exc:  # noqa: BLE001
                raise self._falla("n4", exc)
            s.derived["n4_T1"] = t1
            self._step("n4", "fet")

        # 5 · Ĩ (H1)
        rel = None
        falten = [k for k in REFERENCIES_INTENSITAT if k not in s.referencies]
        if et.intensitat_relativa is None:
            self._step("intensitat_relativa", "pendent", "relative_intensity_t1 encara no és a main (H1, PO-3)")
        elif not segmentat:
            self._step("intensitat_relativa", "pendent", "cal la segmentació (referències de greix i fons)")
        elif falten:
            self._step("intensitat_relativa", "pendent", f"la segmentació no lliura {falten} (PO-2)")
        else:
            self._step("intensitat_relativa", "en_curs")
            try:
                rel = et.intensitat_relativa(t1, {k: s.referencies[k] for k in REFERENCIES_INTENSITAT})
            except Exception as exc:  # noqa: BLE001
                raise self._falla("intensitat_relativa", exc)
            s.derived["relativa_T1"] = rel
            self._step("intensitat_relativa", "fet", "sense N4" if et.n4_correct is None else "amb N4")

        # 6 · observacions per regió (H2)
        try:
            params = self.config.section("quantificacio_t1")
            params.update(self.config.section("quantificacio"))
            # Els fantomes fan servir el valor de demo (aïllat), encara que hi hagi el de Q2
            demo = s.sintetic and "focus_min_mm2" in self.config.section("demo")
            if demo:
                params.update(self.config.section("demo"))
        except ConfigError as exc:
            raise self._falla("observacions", exc)
        if et.observacions_regions is None:
            self._step("observacions", "pendent", "observacions_regions encara no és a main (H2, JA-2)")
        elif rel is None:
            self._step("observacions", "pendent", "cal la imatge relativa Ĩ (H1)")
        elif "focus_min_mm2" not in params:
            self._step("observacions", "pendent", "cal quantificacio.focus_min_mm2 a la configuració (Q2)")
        else:
            self._step("observacions", "en_curs")
            try:
                entrada = _aplica_exclusions(rel, s.qc.mascares_exclusio)
                per_id = self._observa(et, entrada, params)
            except Exception as exc:  # noqa: BLE001
                raise self._falla("observacions", exc)
            s.regions.update(per_id)
            detall = f"{len(per_id)} regions"
            if demo:
                detall += f" (fantoma, focus_min_mm2={params['focus_min_mm2']})"
            self._step("observacions", "fet", detall)

        # 7 · escales (H2). Sense graus, el fingerprint es fa igual amb les mesures.
        if not s.regions:
            self._step("escales", "pendent", "calen les regions mesurades (H2)")
        elif et.escales_t1 is None:
            self._step("escales", "pendent", "escales_t1 encara no és a main (H2, JA-3)")
        else:
            self._step("escales", "en_curs")
            try:
                llindars = Thresholds.des_de_config(self.config.section("grading"))
                for rid, obs in list(s.regions.items()):
                    s.regions[rid] = dataclasses.replace(obs, escales=dict(et.escales_t1(obs.mesures, llindars)))
            except Exception as exc:  # noqa: BLE001
                raise self._falla("escales", exc)
            self._step("escales", "fet", f"{len(s.regions)} regions processades")

        # 8–10 · fingerprint, signes i troballes (H3)
        self._final(base)

    def _observa(self, et, entrada, params) -> dict:
        """Observacions per regió. Amb la funció real de JA també es guarden els mapes de probabilitat de
        greix (heatmap de la interfície i de l'informe); una funció injectada als tests no en dona."""
        s = self.session
        try:
            from muscledecode.processing.quantification.regions import observa_regions, observacions_regions
        except ImportError:                                  # pragma: no cover
            observa_regions = observacions_regions = None
        if observa_regions is not None and et.observacions_regions is observacions_regions:
            res = observa_regions(entrada, dict(s.masks), **params)
            s.mapes_greix.update(res.greix)
            return dict(res.observacions)
        return dict(et.observacions_regions(entrada, dict(s.masks), **params))

    def _segmentacio(self, base: Any) -> bool:
        """Importa els contorns de la sessió a la graella del T1 fusionat. Retorna si s'ha fet."""
        s, seg = self.session, self.etapes.segmentador
        if seg is None:
            self._step("segmentacio", "pendent", "no hi ha cap segmentador disponible")
            return False
        context: dict[str, Any] = {"anotacions": dict(s.anotacions)}
        if s.referencies_expertes:
            context["referencies"] = dict(s.referencies_expertes)
            context["geometria_referencies"] = s.geometria_referencies
        self._step("segmentacio", "en_curs")
        try:
            res = seg.segment(base.volume, context)
        except SegmentationError as exc:
            if exc.codi == "SENSE_ANOTACIONS":
                if s.font_contorns == "musclemap":
                    return self._segmentacio_musclemap(base)
                self._step("segmentacio", "pendent", "sense contorns per múscul. Pla B de cuixa disponible al visor (PO-5)")
                return False
            raise self._falla("segmentacio", exc)
        except Exception as exc:  # noqa: BLE001
            raise self._falla("segmentacio", exc)
        s.masks.clear()
        s.masks.update(res.masks)
        s.referencies.update(res.referencies)
        refs = ", ".join(sorted(res.referencies)) or "cap"
        self._step("segmentacio", "fet", f"{len(res.masks)} màscares; referències: {refs}")
        return True

    def _segmentacio_musclemap(self, base: Any) -> bool:
        """PO-14: contorns per múscul de MuscleMap quan no n'hi ha d'experts. Si el model no es pot fer
        servir, el pas queda pendent amb el motiu (la resta de l'anàlisi continua com sense contorns)."""
        from muscledecode.app.usecases.musclemap_route import (MUSCULS_AVIS, parametres_musclemap,
                                                               segmentador_musclemap)
        s = self.session

        def progres(fets: int, total: int) -> None:
            ev = AnalysisProgress(pas="segmentacio",
                                  percent=round(100.0 * (self._fets + fets / max(total, 1)) / self._total, 1),
                                  estat=f"MuscleMap, tall {fets} de {total}")
            if self._progress is not None:
                self._progress(ev)
            self.bus.publish(ev)

        try:
            res = segmentador_musclemap(self.config).segment(base.volume, {"progres": progres})
            volum_min = float((parametres_musclemap(self.config) or {}).get("volum_min_mm3", 0.0))
        except SegmentationError as exc:
            self._step("segmentacio", "pendent", f"MuscleMap no disponible ({exc.codi}): {exc}")
            return False
        except Exception as exc:  # noqa: BLE001
            raise self._falla("segmentacio", exc)
        vox_mm3 = abs(float(np.linalg.det(np.asarray(base.volume.geometry.affine_ras, float)[:3, :3])))
        mides = {rid: int(np.count_nonzero(m.data)) * vox_mm3 for rid, m in res.masks.items()}
        trobades = {rid: m for rid, m in res.masks.items() if mides[rid] > 0 and mides[rid] >= volum_min}
        petites = sum(1 for rid, v in mides.items() if 0 < v < volum_min)
        extra = f"; {petites} descartades per mida (< {volum_min:g} mm³)" if petites else ""
        if not trobades:
            self._step("segmentacio", "pendent", f"MuscleMap no ha trobat cap múscul de cuixa en aquesta T1{extra}")
            return False
        s.masks.clear()
        s.masks.update(trobades)
        s.referencies.update(res.referencies)
        traca = "; ".join(res.traca)
        s.audit.append(AuditEntry("segmentacio_musclemap", f"{len(trobades)} màscares{extra} · {traca}",
                                  usuari=s.usuari))
        avis = (f"; ATENCIÓ: només {len(trobades)} músculs, comprova que la imatge sigui una cuixa en T1"
                if len(trobades) < MUSCULS_AVIS else "")
        self._step("segmentacio", "fet", f"MuscleMap: {len(trobades)} màscares de {len(res.masks)} músculs, "
                                         f"revisió requerida{extra}{avis}; referències: "
                                         f"{', '.join(sorted(res.referencies))}")
        return True

    def _final(self, base: Any) -> None:
        s = self.session
        if not s.regions:
            for pas in ("fingerprint", "signes", "troballes"):
                self._step(pas, "pendent", "calen les regions mesurades (H2)")
            return
        self._step("fingerprint", "en_curs")
        try:
            fp = build_fingerprint(s.study, list(s.study.series), base, s.qc, list(s.regions.values()), None,
                                   self.config.sha256, _versions(), referencies={**REF_QUANT, **REF_GRADING})
        except Exception as exc:  # noqa: BLE001 - inclou FingerprintValidationError: falla en tancat
            raise self._falla("fingerprint", exc)
        self._step("fingerprint", "fet", f"{len(fp.get('regions', []))} regions validades")

        self._step("signes", "en_curs")
        try:
            fp = attach_signs(fp, evaluate_signs(fp, load_default_rules()))
        except Exception as exc:  # noqa: BLE001
            raise self._falla("signes", exc)
        self._step("signes", "fet", f"{len(fp.get('signes', []))} signes avaluats")

        self._step("troballes", "en_curs")
        try:
            troballes = findings_from_fingerprint(fp)
        except Exception as exc:  # noqa: BLE001
            raise self._falla("troballes", exc)
        s.fingerprint = fp
        s.findings.update({f.id: f for f in troballes})
        self._step("troballes", "fet", f"{len(troballes)} troballes proposades")
