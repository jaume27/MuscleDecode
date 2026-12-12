"""JR-13. Informe C3 de compartiments revisats, sense barrejar rutes musculars o expertes."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256

from jinja2 import Environment, StrictUndefined

from muscledecode.domain.review.compartments import CompartmentReview, revision
from muscledecode.domain.review.versioning import canonical_json
from muscledecode.model.compartment_qc import Assessment

from .builder import ReportNotReadyError
from .templates_io import read_template


def _version(review):
    data = [review.pseudonym, review.revision, [(k, r.versio, r.estat, r.moment, r.usuari)
            for k, r in sorted(review.machine.records.items())], len(review.machine.audit)]
    return sha256(canonical_json(data).encode()).hexdigest()


@dataclass(frozen=True)
class CompartmentReport:
    text: str
    html: str
    version: str
    partial: bool

    def current(self, review: CompartmentReview, data: Assessment) -> bool:
        return (not review.blocking() and review.revision == revision(data) == revision(review.data)
                and self.version == _version(review))


def _slices(indices):
    return ", ".join(str(i + 1) for i in indices) or "cap"


def build_compartment_report(review: CompartmentReview, data: Assessment) -> CompartmentReport:
    if revision(data) != review.revision or revision(review.data) != review.revision:
        raise ReportNotReadyError("resultats desactualitzats, cal conciliar la revisió")
    if review.blocking():
        raise ReportNotReadyError("decisions pendents, dependents o desactualitzades")
    result = data.result
    prov = result.proveniencia
    partial = len(result.regions) != 6 or not data.items or bool(data.no_avaluat)
    rows = []
    records = review.machine.records
    for item in data.items:
        record = records[item.key]
        accepted = record.estat == "acceptada"
        if not accepted or item.efectes or item.talls_valids != item.talls_seleccionats:
            partial = True
        # C2 compta des de zero. Tots els índexs de l'informe segueixen el visor.
        if not accepted:
            value = record.decision.motiu or record.estat
        elif item.unitat == "tall":
            value = f"tall {int(item.valor) + 1}"
        else:
            value = f"{str(item.valor).replace('.', ',')} {item.unitat}"
        coverage = f"{len(item.talls_valids)}/{len(item.talls_seleccionats)}"
        rows.append(f"{item.key} · {value} · {record.estat} ({record.usuari}) · {item.metode} · "
                    f"cobertura {coverage} · talls vàlids {_slices(item.talls_valids)}")
        if item.motiu:
            rows.append(f"Motiu · {item.motiu}")
        for e in item.efectes:
            i = e.incident
            position = f" · tall {i.tall + 1}" if i.tall is not None else ""
            if len(e.talls) > 1:
                position = f" · talls {_slices(e.talls)}"
            note = " · sense regla" if e.sense_regla else ""
            rows.append(f"QC · {i.abast}{position} · {i.tipus} · {e.efecte}{note} · {i.motiu}")
    sources = []
    for r in result.regions:
        sources.append(f"{r.id_regio} · contorns v{r.versio_contorns} · talls {_slices(r.talls_seleccionats)}")
        for key, m in r.mesures.items():
            for kind, indices in m.cobertura.to_dict().items():
                if indices:
                    partial = True
                    sources.append(f"{key} · {kind} · talls {_slices(indices)}")
    if not any(r.estat == "acceptada" for r in records.values()):
        rows.append("Sense mesures acceptades. No es pot inferir normalitat.")
        partial = True
    sections = [
        ("Estudi", [review.pseudonym, f"Volum · {prov.font_volum or 'sense font'}",
                    f"Esquema provisional C2 {result.versio_esquema}",
                    "Revisió completada · " + ("resultat parcial" if partial else "resultat complet")]),
        ("Interval i omissions", sources),
        ("Mesures calculades per compartiment", rows),
        ("Correccions", [f"{k} · {user} · versió {v[:12]}" for k, user, v in review.corrections] or ["Cap"]),
        ("Limitacions", [*prov.avisos, *data.no_avaluat,
                         "Els compartiments no equivalen a músculs individuals ni a graus experts."]),
    ]

    def render(name, html):
        template = read_template(name)
        if not template:
            raise ReportNotReadyError("falta la plantilla d'informe de compartiments")
        env = Environment(autoescape=html, undefined=StrictUndefined)
        return env.from_string(template).render(sections=sections)

    return CompartmentReport(render("compartiments.j2", False), render("compartiments.html.j2", True),
                             _version(review), partial)
