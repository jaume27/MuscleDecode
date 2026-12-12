"""Ruta C (JO-6): fingerprint i troballes a partir de graus experts, sense el Motor 1.

    graus experts (io.sources.expert_annotations) → regions de la Ruta C → build_fingerprint_expert (R4)
    → signes (R4) → troballes «proposada» (R4) → revisió del metge

Fa servir el mateix estat final que `RunAnalysis` (JO-8): `session.resultat` i `AnalysisFinished`.

- `completa`: totes les files s'han acceptat.
- `parcial`: alguna fila s'ha rebutjat (el motiu de cada una és a `session.analisi` i el número de fila a l'auditoria).
- `no_avaluable`: cap fila vàlida.
- `fallida`: el fingerprint no passa la validació (falla en tancat: no hi ha troballes).

Cada grau és traçable a la seva fila d'origen i al tall i punt que va donar l'expert.
No escriu res al disc.
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional

from muscledecode.app.config import Config, load_config
from muscledecode.app.events import AnalysisFinished, AnalysisProgress, EventBus
from muscledecode.app.session import AuditEntry, Session
from muscledecode.app.usecases.run_analysis import AnalysisError, _versions
from muscledecode.domain.knowledge import evaluate_signs, load_default_rules
from muscledecode.domain.report import findings_from_fingerprint
from muscledecode.io.sources.expert_annotations import AnotacionsExpertes, llegeix_fitxer_graus, regions_expertes
from muscledecode.processing.fingerprint import attach_signs, build_fingerprint_expert

PASSOS_RUTA_C = ("anotacions", "fingerprint", "signes", "troballes")


class AnalyzeExpertAnnotations:
    def __init__(self, session: Session, bus: EventBus, config: Optional[Config] = None) -> None:
        self.session, self.bus = session, bus
        self.config = config or load_config()

    def _step(self, pas: str, estat: str, detall: str = "", percent: float = 0.0) -> None:
        self.session.analisi.append({"pas": pas, "estat": estat, "detall": detall})
        self.bus.publish(AnalysisProgress(pas=pas, percent=percent, estat=estat))

    def _acaba(self, estat: str, pas: str, motiu: str) -> None:
        s = self.session
        if estat in ("fallida", "no_avaluable"):
            s.regions.clear()
            s.findings.clear()
            s.fingerprint = None
        s.resultat = {"estat": estat, "pas": pas, "motiu": motiu}
        s.audit.append(AuditEntry("ruta_c", f"config sha256={self.config.sha256[:12]} estat={estat}", usuari=s.usuari))
        self.bus.publish(AnalysisFinished(ok=estat in ("completa", "parcial"), estat=estat, pas=pas, motiu=motiu))

    def execute_file(self, path: Path) -> None:
        if not self.session.is_open:
            raise AnalysisError("no hi ha cap estudi obert")
        try:
            anotacions = llegeix_fitxer_graus(path)
        except (OSError, ValueError, csv.Error) as exc:
            self.session.reset_analysis()
            motiu = f"No s'ha pogut llegir el CSV de graus ({type(exc).__name__})"
            self._step("anotacions", "error", motiu)
            self._acaba("fallida", "anotacions", motiu)
            return
        self.execute(anotacions)

    def execute(self, anotacions: AnotacionsExpertes) -> None:
        s = self.session
        if not s.is_open:
            raise AnalysisError("no hi ha cap estudi obert")
        s.reset_analysis()

        for grau in anotacions.graus:
            detall = f"fila {grau.fila}: {grau.id_regio} ({grau.escala})"
            s.audit.append(AuditEntry("grau_expert", detall, usuari=s.usuari))
        for r in anotacions.rebutjades:
            s.audit.append(AuditEntry("grau_rebutjat", f"fila {r.fila}", usuari=s.usuari))
            self._step("anotacions", "error", f"fila {r.fila}: {r.motiu}")
        if not anotacions.graus:
            self._acaba("no_avaluable", "anotacions", "cap grau expert vàlid")
            return
        regions = regions_expertes(anotacions.graus)
        self._step("anotacions", "fet", f"{len(anotacions.graus)} graus de {len(regions)} regions", 25.0)

        try:
            fp = build_fingerprint_expert(s.study, regions, self.config.sha256, _versions(),
                                          series=list(s.study.series))
            self._step("fingerprint", "fet", f"{len(fp.get('regions', []))} regions validades", 50.0)
            fp = attach_signs(fp, evaluate_signs(fp, load_default_rules()))
            self._step("signes", "fet", f"{len(fp.get('signes', []))} signes avaluats", 75.0)
            troballes = findings_from_fingerprint(fp)
        except Exception as exc:  # noqa: BLE001 - inclou la validació del fingerprint: falla en tancat
            pas = next((p for p in PASSOS_RUTA_C[1:] if p not in {st["pas"] for st in s.analisi}), "troballes")
            motiu = f"{type(exc).__name__}: {exc}"
            self._step(pas, "error", motiu)
            self._acaba("fallida", pas, motiu)
            return
        s.regions.update({r.id_regio: r for r in regions})
        s.fingerprint = fp
        s.findings.update({f.id: f for f in troballes})
        self._step("troballes", "fet", f"{len(troballes)} troballes proposades", 100.0)
        if anotacions.rebutjades:
            self._acaba("parcial", "anotacions", f"{len(anotacions.rebutjades)} files rebutjades")
        else:
            self._acaba("completa", "", "")
