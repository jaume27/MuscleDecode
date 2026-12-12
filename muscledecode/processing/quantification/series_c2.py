"""JA-16 · Sèries de C2 per al visor, amb índexs absoluts des de zero."""
from __future__ import annotations

from dataclasses import dataclass

from .resultat_c2 import ResultatC2


@dataclass(frozen=True)
class PuntTall:
    tall: int
    valor: float | None
    motiu: str | None


@dataclass(frozen=True)
class SerieTall:
    id_regio: str
    versio_contorns: int
    costat: str
    mesura: str
    unitat: str
    punts: tuple[PuntTall, ...]
    unions_estimades: tuple[int, ...]

    @property
    def trams(self) -> tuple[tuple[PuntTall, ...], ...]:
        """Cada tram es dibuixa per separat. Un tram d'un sol punt es conserva."""
        trams: list[list[PuntTall]] = []
        for p in self.punts:
            if p.valor is None:
                continue
            if not trams or p.tall != trams[-1][-1].tall + 1 or p.tall in self.unions_estimades:
                trams.append([])
            trams[-1].append(p)
        return tuple(tuple(t) for t in trams)


def series_per_tall(resultat: ResultatC2) -> dict[str, dict[str, SerieTall]]:
    """Dues sèries per regió, incloses les absents. No interpola, suavitza ni omple buits."""
    out = {}
    for regio in resultat.c2.regions:
        rid = regio.id_regio
        morfo = resultat.morfometria.get(rid)
        greix = resultat.greix.get(rid)
        unions = tuple(morfo.volum.parametres["unions_estimades"]) if morfo else ()
        area = tuple(PuntTall(a.tall, a.valor, a.motiu) for a in regio.arees_per_tall)
        if greix is None:
            fat = tuple(PuntTall(k, None, "SENSE_CONTORN") for k in regio.talls_seleccionats)
        else:
            fat = tuple(PuntTall(k, greix.percentatge_per_tall[k], greix.omissions.get(k))
                        for k in regio.talls_seleccionats)
        out[rid] = {
            nom: SerieTall(rid, regio.versio_contorns, rid[-1], nom, unitat, punts, unions)
            for nom, unitat, punts in (("area", "mm2", area), ("greix_t1", "%", fat))
        }
    return out
