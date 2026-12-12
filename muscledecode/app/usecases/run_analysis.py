"""Executar l'anàlisi (flux 10.2) amb les peces que ja existeixen; la resta es declara pendent.

Passos actuals: fusió d'estacions per seqüència (R2) → màscares a la graella fusionada (R2) →
QC (R2). N4, segmentació, quantificació i fingerprint encara no són a `main`: surten com a
passos «pendent» al progrés i a `Session.analisi`, mai com a resultats inventats.

S'executa fora del fil gràfic (`ui.workers`); escriu a la sessió i només la `ui` la llegeix
quan rep `AnalysisFinished`.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Callable, Optional

from muscledecode.app.config import Config, ConfigError, load_config
from muscledecode.app.events import AnalysisFinished, AnalysisProgress, EventBus
from muscledecode.app.session import AuditEntry, Session
from muscledecode.processing.preproc import StationFusionError, fuse_stations, mask_to_geometry
from muscledecode.processing.qc import run_qc
from muscledecode.processing.qc.report import DEFAULT_QC_PARAMS

# Seqüències que es fusionen com a imatge ponderada o com a mapa (regla d'or, 5.3)
WEIGHTED = {"T1", "STIR", "DIXON_W", "DIXON_F", "DIXON_IP", "DIXON_OP"}
MAPS = {"DIXON_FF", "T2_MAP"}
PENDING_STEPS = ("n4", "segmentacio", "quantificacio", "fingerprint")
FUSION_KEYS = {"z_tol_frac", "spacing_rel_tol", "orient_tol", "duplicate_overlap_frac",
               "motion_threshold_vox", "min_fit_voxels", "max_voxels"}


class AnalysisError(RuntimeError):
    pass


def validated_sections(config: Config) -> tuple[dict, dict]:
    """Seccions `qc` i `fusio` de la configuració, amb claus comprovades (falla en tancat)."""
    qc, fus = config.section("qc"), config.section("fusio")
    unknown = (set(qc) - set(DEFAULT_QC_PARAMS)) | (set(fus) - FUSION_KEYS)
    if unknown:
        raise ConfigError(f"claus de configuració desconegudes: {sorted(unknown)}")
    return qc, fus


class RunAnalysis:
    def __init__(self, session: Session, bus: EventBus, config: Optional[Config] = None) -> None:
        self.session, self.bus = session, bus
        self.config = config or load_config()

    def _step(self, progress, pas: str, percent: float, estat: str, detall: str = "") -> None:
        self.session.analisi.append({"pas": pas, "estat": estat, "detall": detall})
        ev = AnalysisProgress(pas=pas, percent=percent, estat=estat)
        if progress is not None:
            progress(ev)
        self.bus.publish(ev)

    def execute(self, progress: Optional[Callable[[AnalysisProgress], None]] = None) -> None:
        s = self.session
        if not s.is_open:
            raise AnalysisError("no hi ha cap estudi obert")
        qc_params, fus_params = validated_sections(self.config)
        s.analisi.clear()
        s.fused.clear()
        s.derived.clear()
        s.qc = None

        by_seq: dict[str, list] = defaultdict(list)
        for v in s.volumes.values():
            by_seq[v.series.sequence.value].append(v)
        todo = [q for q in sorted(by_seq) if q in WEIGHTED | MAPS]
        for n, seq in enumerate(todo):
            pas = f"fusio_{seq}"
            self._step(progress, pas, 60.0 * n / max(len(todo), 1), "en_curs")
            try:
                fv = fuse_stations(by_seq[seq], weighted=seq in WEIGHTED, **fus_params)
            except StationFusionError as exc:
                self._step(progress, pas, 60.0 * (n + 1) / len(todo), "error", f"{exc.codi}: {exc}")
                continue
            s.fused[seq] = fv
            s.derived[pas] = fv.volume
            self._step(progress, pas, 60.0 * (n + 1) / len(todo), "fet",
                       f"{len(fv.estacions)} estacions, {fv.volume.data.shape[0]} talls")

        base = s.fused.get("T1")
        if base is not None and s.masks:
            g, shape = base.volume.geometry, base.volume.data.shape
            for k in list(s.masks):
                s.masks[k] = mask_to_geometry(s.masks[k], g, shape)
            self._step(progress, "mascares_a_graella", 65.0, "fet", f"{len(s.masks)} màscares")

        self._step(progress, "qc", 70.0, "en_curs")
        if base is None and s.fused.get("DIXON_FF") is None:
            self._step(progress, "qc", 80.0, "error", "cap volum fusionat de T1 ni de mapa FF")
        else:
            s.qc = run_qc(s.study.series, s.volumes, base, s.masks if base is not None else None,
                          fused_ff=s.fused.get("DIXON_FF"), params=qc_params)
            self._step(progress, "qc", 80.0, "fet", f"{len(s.qc.incidencies)} incidències")

        for n, pas in enumerate(PENDING_STEPS):
            self._step(progress, pas, 80.0 + 20.0 * (n + 1) / len(PENDING_STEPS), "pendent",
                       "encara no és a main")
        ok = s.qc is not None
        s.audit.append(AuditEntry("analisi", f"config sha256={self.config.sha256[:12]} ok={ok}"))
        self.bus.publish(AnalysisFinished(ok=ok))
