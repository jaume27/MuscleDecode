# Decisions de R4 (contractes, fingerprint, Motor 2, revisió i informe)

> Propietari: R4 (Jordi). Cada decisió es marca com a **[FONT]** (surt del document mestre o de [PS]/[GA]),
> **[PROPOSTA]** (decisió de disseny de R4 que l'equip pot canviar) o **[PENDENT]** (depèn d'un fitxer o
> d'una resposta que encara no tenim; marcat al codi amb `# TODO(pendent)`).
> Referències de secció: `MuscleDecode_Document_mestre_equip.md` v1.0.

## Fase 1 · `r4/model` (`muscledecode/model/`)

### Abast i dependències

| # | Decisió | Tipus |
|---|---|---|
| M1 | `model` no importa cap paquet del projecte ni Qt. Només stdlib i `numpy` (§7.1). | [FONT] |
| M2 | Excepció: `validate.py` importa `jsonschema` (§14.2). `import muscledecode.model.types` no el necessita, i un test ho comprova amb `jsonschema` bloquejat. | [PROPOSTA] |
| M3 | Python ≥ 3.10 (`dataclasses.KW_ONLY`). L'entorn local és 3.12.10. | [PROPOSTA] |
| M4 | L'esquema es llegeix amb `importlib.resources` i viu en memòria (`lru_cache`). Cap escriptura al disc: un test amb `sys.addaudithook` en un subprocés ho comprova. | [FONT §13] |

### Tipus (`types.py`)

| # | Decisió | Tipus |
|---|---|---|
| T1 | Tipus, noms i camps de la §8 (classes en anglès, claus JSON en català). | [FONT §8] |
| T2 | **Convenció d'eixos:** `data` és `(z, y, x)`, l'afí rep el vòxel `(i, j, k) = (x, y, z)` i `spacing_mm` és `(dx, dy, dz)`. És la que ja fan servir R2 (`preproc/_geometry.py`) i R3 (`tools/synthetic`). | [PROPOSTA acordada] |
| T3 | `Geometry` només valida l'estructura (afí 4×4 finit, 3 espaiats > 0). La coherència fina afí/espaiat és de `processing` (`frame_of` de R2). | [PROPOSTA] |
| T4 | **D2:** `Mesura.origen` i `ValorEscala.origen` ∈ {`motor1`, `expert`}, paraula clau **obligatòria** (`origen="motor1"`). | [PROPOSTA aprovada] |
| T5 | **D3:** `RegionObservation.escales` només admet graus del Motor 1 i `escales_expert`, només graus experts. Un grau expert no pot tenir `derivat_de` ni `origen_llindars`. Mai es barregen ni se substitueixen (§8.8). | [PROPOSTA aprovada] |
| T6 | **D4:** `RegionObservation.segmentacio` és `Optional[MuscleMask]`. Sense màscara (Ruta C), cap mesura pot tenir `origen="motor1"` i `escales` ha de ser buit. `evidencia_visual` continua sent obligatòria. | [PROPOSTA aprovada] |
| T7 | `EvidenciaVisual.etiqueta_mascara` és `Optional[int]`: `None` només a la Ruta C. Si hi ha màscara, l'etiqueta ha de coincidir amb la de la màscara. | [PROPOSTA] |
| T8 | Mesura o grau `no_avaluable` amb `valor` (fins i tot 0) → error: un valor absent no és zero. `NaN`, `inf` i `bool` no són valors vàlids. | [FONT §8.8] |
| T9 | `ValorEscala` aplica les mateixes regles d'estat que `Mesura` (la §8 només les posava a `Mesura`). | [PROPOSTA] |
| T10 | Un avaluable no pot portar `motiu_codi` ni `motiu` (estat inequívoc). | [PROPOSTA] |
| T11 | `SignResult` afegeix `motiu_codi` i `motiu` perquè un signe `no_avaluable` (p. ex. `LLINDAR_NO_CALIBRAT`) porti codi i motiu. | [PROPOSTA] |
| T12 | `DiseaseScore`: `S is None` ⇔ `abstencio`, abstenció amb motiu, `S` ∈ [0, 100] i `cobertura` ∈ [0, 1]. | [FONT §6.4] |
| T13 | `Finding` sense `camps_suport` → error (una troballa sense ancoratge no es pot redactar). | [FONT §9.4] |
| T14 | `ReviewDecision`: `corregir` exigeix `correccio` i `no_avaluable` exigeix `motiu`. | [PROPOSTA] |
| T15 | `to_dict()` deterministes (claus ordenades, sense `None` ni col·leccions buides). Les màscares mai surten al JSON: només el resum `segmentacio`. | [PROPOSTA] |
| T16 | `MotiuNoAvaluable` només té els 5 codis coneguts. Els altres 7 no s'inventen, i un codi desconegut fa fallar la validació. | [PENDENT §8.1] |
| T17 | `SeriesInfo` no porta la direcció de fase que demana R2: és un canvi de contracte que cal acordar entre els quatre. | [PENDENT] |

### Etiquetes (`labels.py`)

| # | Decisió | Tipus |
|---|---|---|
| L1 | Taula única de 33 identificadors de la §8.3. Són 5 confirmats per [PS] i 28 [PROPOSTA]. | [FONT §8.3] |
| L2 | [PS] declara 34 etiquetes i la taula en té 33 (el peu, `intrinseca_peu`, en pot ser una o dues). Es resoldrà amb l'esquema de pol. | [PENDENT] |
| L3 | `validate_fingerprint` rebutja un múscul que no sigui a la taula (falla en tancat). El constructor `MuscleId` només comprova el format `snake_case`. | [PROPOSTA] |

### Esquema i validació (`schema/fingerprint.schema.json`, `validate.py`)

| # | Decisió | Tipus |
|---|---|---|
| V1 | JSON Schema draft 2020-12, provisional (`x-provisional: true`, `x-versio: 0.1.0`). Se substitueix sencer per l'esquema de pol quan arribi. | [PENDENT §2.1] |
| V2 | Blocs obligatoris: `estudi`, `proveniencia`, `adquisicio`, `qc`, `capacitats`, `regions` (≥ 1), `agregats`, `signes`, `troballes_atipiques`, `no_avaluable`, `referencies`. | [FONT §8.7] |
| V3 | `estudi` amb `additionalProperties: false` perquè no s'hi pugui colar cap identificador. | [PROPOSTA §13] |
| V4 | `evidencia_visual` amb `additionalProperties: false`: no hi cap `fitxer` ni `tipus` (tot és en memòria). | [FONT §8.7, ⚠ PENDENT mentor] |
| V5 | `capacitats` = els 7 booleans de [PS 1.3], els mateixos que el `QCReport` de R2. | [FONT] |
| V6 | Regles creuades: `id_regio` coherent i únic, músculs coneguts, evidència coherent, Ruta C només expert, graus separats, cap `NaN`/`inf`, tot `no_avaluable` llistat a `no_avaluable[]` amb el mateix codi, tot `criteri_ref` resolt a `referencies[]`. | [FONT §8.8 + PROPOSTA] |
| V7 | `capacitats.pdff = false` prohibeix una `mesures.pdff` avaluable del Motor 1. Les altres capacitats no tenen correspondència definida amb claus de mesura. | [PROPOSTA] |
| V8 | Camins canònics: `regions[<id_regio>].<bloc>.<clau>`, `agregats[<id>].mesures.<clau>` i `signes[<signe>]`. Els fan servir el builder, el validador i l'informe. | [PROPOSTA] |
| V9 | Format provisional d'`agregats[]`: `{id, nivell: compartiment|estacio|global, membres, mesures}`. El de `troballes_atipiques[]`: `{tipus, id_regio?, descripcio, camps_suport ≥ 1}`. | [PENDENT esquema de pol] |
| V10 | `FingerprintValidationError(ValueError)` retorna **tots** els errors junts (esquema i regles creuades) i no modifica l'entrada. | [PROPOSTA] |

## Compatibilitat i integració amb els companys

Estat de les branques el 12/12/2026: `origin/r2/fuse-qc` (Pol), `origin/r3/synthetic-phantom` (Jaume). No hi ha cap branca de R1.

| Company | Què fa servir | Impacte de `r4/model` |
|---|---|---|
| R3 · `tools/synthetic` | `_model_stub.py` amb `Geometry`, `ImageVolume`, `MuscleId`, `MuscleMask`, `SequenceClass` i `SeriesInfo`. Amb `muscledecode.model.types` disponible, l'importa sol. | **Compatible.** Els 211 tests de R3 passen amb els tipus reals (prova feta en una còpia temporal fora del repo). Quan es fusioni, cal esborrar `_model_stub.py` i actualitzar el comentari que diu `r4/model-types`: la branca es diu `r4/model`. |
| R2 · `preproc`, `qc` | No importa `model`: té dobles propis (`r2_doubles.py`) i treballa per duck typing amb `dataclasses.replace`. | **Compatible.** En substituir els dobles, cal omplir tots els camps de la §8: `Geometry` no té valors per defecte, `MuscleId` té `compartiment` i `MuscleMask` té 10 camps. La convenció d'eixos és la seva. |
| R3 · `quantification`, `grading` (futur) | `Mesura`, `ValorEscala` | **Canvi:** `origen="motor1"` és obligatori, en paraula clau. La veritat del fantoma dona `fraccio_area_greix` entre 0 i 1, i el JSON vol `fraccio_area_greix_t1` en `%`. |
| R1 · `io.sources.ExpertAnnotations` (futur) | `Mesura`/`ValorEscala` amb `origen="expert"`, `RegionObservation(segmentacio=None)` | Ruta C admesa: graus experts a `escales_expert` i evidència amb tall i coordenada. |
| Tots | `__init__.py` | `muscledecode/__init__.py` és buit i idèntic al de `r2/fuse-qc` (mateix blob): no farà conflicte. |

Fitxers compartits que R4 **no** toca:
- No hi ha `pyproject.toml`, `requirements.txt` ni `config/default.yaml` a cap branca.
- Els `.gitignore` de r2 i r3 són diferents (r3 hi afegeix `.pytest_cache/`), i hi haurà conflicte quan es fusionin.
- Proposta: un `pyproject.toml` amb `package-data` per a `*.schema.json` (si no, l'esquema no s'instal·la amb el paquet) i `addopts = "-p no:cacheprovider"`.

Com executar els tests sense escriure caches:

```bash
python -B -m pytest -q -p no:cacheprovider tests/unit/model
```
