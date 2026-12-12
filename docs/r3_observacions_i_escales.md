# R3 · Observacions per regió, Mercuri, asimetria i distribució (JA-2, JA-3, JA-4, JA-7)

> **Data:** 12/12/2026 · **Autor:** Jaume (R3), amb Claude · **Branques:** `r3/ja2-observacions` → `r3/ja4-asimetria` → `r3/ja7-distribucio` (apilades, en aquest ordre) i `r3/ja3-mercuri` (independent, des de `main`).
> Contractes: H2 i H3 de `docs/tasques_equip.md`. Tot en memòria, amb els tipus reals de `muscledecode.model`.

## 1. Què hi ha

| Fitxer | Què fa | Tasca |
|---|---|---|
| `processing/quantification/morphometry.py` | `volum` (cm3) i `csa_max` (cm2) per màscara | JA-2 |
| `processing/quantification/regions.py` | `observacions_regions` (H2) i `observa_regions` (amb detalls); `REFERENCIES` | JA-2 |
| `processing/quantification/asymmetry.py` | Bloc `contralateral`: `index_asimetria_volum` (%), `delta_greix_pp` (pp) | JA-4 |
| `processing/quantification/spatial.py` | Bloc `distribucio`: `greix_periferia`, `greix_intermedia`, `greix_centre` (%) i `radial_periferic_central` (pp) | JA-7 |
| `domain/grading/` | `escales_t1` (H2), `mercuri`, `Thresholds` (política D4 obligatòria), `REFERENCIES` | JA-3 |

`quantification/__init__.py` no s'ha tocat (és compartit amb Codex): s'importa des de cada mòdul.

## 2. Com s'integra (per al Joan, JO-1)

```python
import dataclasses
from muscledecode.processing.quantification.regions import observa_regions, REFERENCIES as REF_QUANT
from muscledecode.domain.grading import Thresholds, escales_t1, REFERENCIES as REF_GRADING

res = observa_regions(rel, masks, focus_min_mm2=..., landmarks=None, **opcions_gmm)   # o observacions_regions(...)
llindars = Thresholds.des_de_config(config.section("grading"))   # política D4 obligatòria
regions = [dataclasses.replace(o, escales=escales_t1(o.mesures, llindars)) for o in res.observacions.values()]
fp = build_fingerprint(study, series, session.fused["T1"], qc, regions, None, config.sha256, versions,
                       referencies={**REF_QUANT, **REF_GRADING})
```

- **`referencies` és obligatori.** Les mesures porten `criteri_ref` (`lawal_2021`, `li_2015`, `brogna_2020`) i el fingerprint falla en tancat si no les troba (hi ha un test que ho demostra).
- **Secció `grading` de `config/default.yaml`** (és del Joan): `politica_no_calibrat` (`"no_avaluable"` o `"rang"`, decisió D4), i opcionalment `tall_2_3_pct` (30) i `tall_3_4_pct` (60). Qualsevol altra clau dona error.
- **Regions sense evidència:** `res.sense_evidencia` (id → motiu) són les màscares buides. No surten al diccionari perquè el model exigeix una evidència visual. Cal mostrar-les com a limitació (vegeu C20 a la secció 4).
- **Mapes de greix per a les superposicions:** `res.greix[id].prob_greix` (retallat a `res.greix[id].retall`), en memòria.

## 3. Decisions i límits declarats

- **Mercuri (D4):** només el grau 3 (30–60 %) surt dels talls publicats. Fora d'aquest tram, segons la política: `no_avaluable` amb `LLINDAR_NO_CALIBRAT`, o rang `"0–2"` / `"4–5"`. Els límits 0/1, 1/2 i 4/5 necessiten les lectures del radiòleg (Q7). No es fan servir `n_focus` ni `focus_max_mm2`. Fischer no s'implementa (només se'n coneix el tall del 50 %).
- **Evidència visual [PROPOSTA]:** tall de l'àrea màxima (centroide de la màscara en aquell tall) i, si és diferent, el tall amb més fracció de greix.
- **Localització:** `tall_index`, `centroide_ras_mm` i, només amb landmarks (cuixa: cap femoral i interlínia del genoll; cama: plat tibial i mortalla del turmell), `z_normalitzat` i `nivell`. Ara mateix no es calculen landmarks (R2). El quadrant no té una referència definida i no s'inventa.
- **Volum:** vòxels × dx·dy·dz, on dz és la separació entre talls (Cavalieri). La normalització per la longitud de l'os queda pendent.
- **Asimetria:** valors amb signe D − E, iguals a les dues regions del parell. No es marca «rellevant»: no hi ha σ entre plecs, i el fingerprint ja aplica el criteri quan hi ha `incertesa`. `delta_grau` el detecta el fingerprint a partir de les `escales`.
- **Distribució:** EDT 2D per tall, regions u < 0,3 / 0,3–0,7 / ≥ 0,7 (paràmetres inicials de la secció 5.9), `banda_mm` = 0 per defecte i el mateix mapa de greix que `fat_t1`. Descriptor continu: no s'hi posa cap etiqueta («sandwich», «target»). Mínim de 10 vòxels per regió [PROPOSTA].
- **Efectes del QC (D5):** ni el truncament (volum) ni el gruix de tall > 6 mm (topografia) s'apliquen aquí. Els ha d'aplicar el fingerprint (JR-2).

## 4. Punts per a la guia de provisionals (proposta, pendent d'afegir-hi)

| ID | Entre | Problema | Proposta |
|---|---|---|---|
| C20 | R3 ↔ R4 ↔ R1 | Una regió amb la màscara buida no es pot construir: `RegionObservation` exigeix evidència visual | Acordar amb el Jordi com entra al fingerprint (p. ex. només a `no_avaluable[]`) i amb el Joan com es mostra |
| C21 | R3 ↔ R1 | `build_fingerprint` necessita `referencies` amb les cites de `criteri_ref` | El Joan passa `{**REF_QUANT, **REF_GRADING}` |
| C22 | R3 ↔ R1 | `Thresholds` necessita `politica_no_calibrat` (D4) | Secció `grading` a `config/default.yaml` quan l'equip decideixi D4 |
| C23 | R3 ↔ R4 | L'informe no té terme per a `csa_max`, `index_asimetria_volum`, `delta_greix_pp`, `greix_*` ni `radial_periferic_central`, i la unitat `cm2`/`pp` surt tal qual | El Jordi els afegeix a `phrasing.py` |

## 5. Proves

`tests/unit/quantification/test_morphometry.py`, `test_regions.py`, `test_asymmetry.py`, `test_spatial.py` i `tests/unit/grading/test_mercuri.py`. Només fantomes i casos fets a mà. Inclouen:
- un fingerprint vàlid amb les observacions reals;
- un fantoma amb vast lateral perifèric i central amb la mateixa fracció global, que l'índex radial distingeix pel signe;
- la diferència de greix D − E recuperada en un fantoma asimètric;
- Mercuri als límits (29, 30, 60 i 61 %) amb les dues polítiques;
- execució sense escriptures ni xarxa (audit hook).
