# R2 · Fusió d'estacions, pas de màscares i control de qualitat (`r2/fuse-qc`)

> Rol **R2 · Preprocessament, QC i segmentació** (Pol). Branca `r2/fuse-qc`, tasca 4 de «Primeres branques» de `MuscleDecode_Git_branques.md`.
> Referències: document mestre, seccions **5.3–5.6**, **5.8**, **9.2** (interfície, detall tècnic, proves), **10.2** (flux) i **13** (seguretat). Fantomes: `tools/synthetic` (R3).
> Només dades sintètiques. Cap funció escriu res al disc.

---

## 1. Visió general i objectiu

Les RM de cos sencer arriben en **estacions** (blocs de 36–51 talls axials, 1–4 per cas) que es solapen, deixen buits o no lliguen en intensitat, perquè cada estació té la seva bobina i el seu biaix. Aquest mòdul cobreix els passos 1 i 2 del Motor 1 (flux 10.2) i el pas de màscares entre geometries:

1. **`fuse_stations`**: uneix les estacions d'una mateixa seqüència en un únic volum sobre una graella comuna, sense inventar dades.
2. **`run_qc`**: avalua la qualitat i omple **`capacitats`**, el primer que llegeix el fingerprint (8.7) per decidir què es pot afirmar i què serà `no_avaluable`.
3. **`mask_to_geometry` / `resample_nearest`**: porten màscares i referències d'una graella a una altra amb el **veí més proper**. Les màscares viatgen cap al mapa, mai al revés (5.3).
4. **`body_mask`**: màscara de cos (Otsu + omplert de forats), per al QC i per a `n4_correct`.

**Integració** (capes, secció 7.1):

```text
io.read_study (R1) ──► preproc.fuse_stations (R2) ──► segmentation (R2) ──► masks, referencies
                                   │                                              │
                                   └──────────────► qc.run_qc (R2) ◄──────────────┘
                                                        │
                                                        └──► capacitats, incidències ──► fingerprint (R4)
tools/synthetic (R3) ──► fantomes amb veritat per a tots els tests de R2
```

- Rep `ImageVolume` originals de `io` (R1): ja ordenats, orientats a RAS+ i amb `data.flags.writeable = False`.
- `processing` no importa `io` ni `domain`, i no importa Qt. Ho orquestra `app` (R1).
- **No importa `muscledecode.model`**, que encara no és a `main`. Fa servir els camps de la secció 8 i construeix les sortides amb `dataclasses.replace` sobre les entrades, de manera que retorna el mateix tipus que rep.
- Els tests fan servir els tipus de `muscledecode.model.types` si existeixen i, si no, la còpia provisional de R3 (`tools/synthetic/_model_stub.py`). Hi ha **una sola còpia** del contracte provisional al repositori. Quan R4 publiqui `model`, no cal canviar res de R2.

---

## 2. Pipeline de processament d'imatge

### 2.1 Convenció de geometria (compartida amb R3, pendent de confirmar amb R4)

| Element | Convenció |
|---|---|
| `ImageVolume.data` | forma `(z, y, x)`, ja en unitats físiques (`io` hi ha aplicat RescaleSlope/Intercept) |
| `Geometry.affine_ras` | 4×4, vòxel `(i, j, k) = (x, y, z)` → mm RAS+. Columna 0 = eix x (eix 2 de l'array), 1 = y, 2 = z (tall) |
| `Geometry.spacing_mm` | `(sx, sy, sz)` en el mateix ordre (R3 fa servir la mateixa) |

Qualsevol orientació serveix: el fantoma de R3 és radiològic, amb els tres eixos negatius. Tota la lectura passa per `preproc/_geometry.py::frame_of`, que descompon l'afí en `R · diag(spacing)` i **falla en tancat** si l'afí no és finit, és singular, té cisallament o no coincideix amb `spacing_mm`. Si `spacing_mm` arriba en ordre `(z, y, x)`, l'error ho diu. En el marc de l'escàner (`u = Rᵀ·p`) els tres eixos són separables, i per això el remostreig en pla es fa amb dues passades 1D vectoritzades.

### 2.2 `fuse_stations` pas a pas

| # | Pas | Detall i justificació |
|---|---|---|
| 0 | **Validació (falla en tancat)** | Volum 3D no buit, numèric (no `bool` ni complex), sense `inf`, amb algun vòxel finit. Totes les estacions han de tenir la mateixa seqüència i la mateixa orientació, i el mateix espaiat en z (±1 %). Un mapa quantitatiu (`DIXON_FF`, `T2_MAP`) amb `weighted=True` es rebutja (regla d'or, 5.3). `z_reinicia=True` es rebutja: a col6 i sma la z crua no serveix, i l'encadenament és feina de `io` (9.1). Cada error és una `StationFusionError` amb `codi`. |
| 1 | **Tipus de dades** | Cada estació es copia a `float32` (`uint8`, `uint16`, `int16`, `float32/64`…). L'original no es toca. Els NaN d'entrada són «sense dada». |
| 2 | **Ordre** | Per la coordenada S (RAS z) del centre de cada bloc: **pelvis → peu**. Mai pel nom ni per l'ordre d'entrada. |
| 3 | **Graella en z** | S'ancora als talls de la primera estació, amb l'espaiat original. **No es remostreja en z**: cada estació va a l'índex sencer més proper. Un desplaçament ≤ `z_tol_frac · sz` (25 %) s'absorbeix i queda registrat a `residu_z_mm`. Un desplaçament més gran dona error `DESALINEACIO_Z`. |
| 4 | **Sèrie repetida** | Si dues estacions comparteixen més del 90 % dels talls de la més curta («tibia» i «tibia-2»), error `SERIE_REPETIDA`. |
| 5 | **Graella en pla** | Resolució de l'estació més fina. L'extensió és la unió dels FOV. Fora del FOV d'una estació hi ha NaN, i mai s'extrapola. |
| 6 | **Remostreig en pla** | Ponderades: **lineal** separable. Mapes: **veí més proper**, sense cap valor nou. Les posicions que cauen sobre un vòxel copien el valor exacte. |
| 7 | **Moviment** | Correlació de fase per tall al solapament (finestra de Hann, subpíxel 1/10) i mediana dels talls. Un desplaçament > 1 vòxel de la graella [PS] activa `moviment_entre_estacions`. **Es detecta, no es corregeix.** |
| 8 | **Ajust d'intensitat** (ponderades) | `acumulat ≈ a · estació + b` per mínims quadrats sobre els vòxels de cos comuns del solapament. Si hi ha massa pocs vòxels o surt `a ≤ 0`, no s'ajusta. L'estat queda a `ajust_intensitat`. |
| 9 | **Fusió** | Ponderades: **pesos lineals**. El pes és la distància en talls a la vora del FOV en z de l'estació, normalitzada per vòxel: amb 4 talls compartits, 1/5 · 2/5 · 3/5 · 4/5. Mapes: sense barreja, i mana l'estació més lluny de la vora del FOV [PS]. |
| 10 | **Buits** | Els talls sense cap estació queden **NaN**. `buits_mm` hi posa `(min, max)` de la coordenada S entre els centres dels talls que limiten el buit. Cap gradient no travessa el buit. |
| 11 | **Sortida** | `ImageVolume` amb `es_original=False`, traça a `transformacions`, `SeriesInfo` amb `series_uid="fusio(A+B…)"`. L'afí conserva l'orientació original: la lateralitat continua sortint de l'afí. |

**Espais de color i bits.** Les imatges de RM són de magnitud i d'un sol canal (12 bits útils): no hi ha RGB/BGR ni canal alfa. Una entrada `(z, y, x, 3)` es rebutja amb `DIMENSIONS`. Mai es converteix a 8 bits.

**N4 per estació.** [PS 2.2] demana N4 per estació abans de fusionar. L'ajust lineal corregeix el salt d'intensitat entre estacions, però no el biaix dins de cada bloc. Els tests ho comproven: amb una caiguda del 20 % dins de cada bloc, el pas entre talls queda uniforme (≤ 0,021) en lloc de saltar a 0,05 al solapament. `n4_correct` és la branca següent.

### 2.3 `resample_nearest` i `mask_to_geometry`

- Correspondència per **coordenades físiques**: vòxel de destí → mm RAS → vòxel d'origen arrodonit. Fora de l'origen, més de mig vòxel enllà de la vora, va `fill` (`False` per a màscares, `NaN` per a mapes).
- Mai es barregen valors: el resultat només conté valors de l'origen. Amb la mateixa graella es fa una còpia exacta.
- Tall a tall: memòria auxiliar O(ny·nx).
- `mask_to_geometry(mask, target, shape)` retorna una `MuscleMask` nova (de només lectura) amb `data` i `geometry` canviats, i conserva la resta de camps. **Desviació de la PROPOSTA** `mask_to_geometry(mask, target)`: cal `shape`, perquè `Geometry` no porta la mida de la graella.
- Usos: màscares de veritat de R3, o màscares d'una estació, cap al volum fusionat. La màscara de greix subcutani, de la graella T1 al mapa FF.

### 2.4 `body_mask`

Otsu sobre els valors finits originals → omplert de forats tall a tall (connectivitat en pla, una sola crida). Els NaN no són mai cos, i una imatge buida, constant o tota NaN dona una màscara buida. Les dues cuixes es conserven com a components separats. Sobre el fantoma de R3 amb soroll i biaix: Dice > 0,98 amb `referencies["cos"]`, i la cortical del fèmur queda dins.

### 2.5 `run_qc`: comprovacions

| Comprovació [PS 2.5] | Mètode | Efecte | Paràmetres |
|---|---|---|---|
| Orientació | `frame_of` sobre cada estació | `error_orientacio=True`, incidència `orientacio`, **totes les capacitats a `False`** | — |
| z reiniciada | `SeriesInfo.z_reinicia` | Incidència `z_reinicia` | — |
| Gruix de tall | `gruix_tall_mm > 6` | Incidència `gruix_tall`; `topografia=False` | [PS] 6 mm |
| Moviment entre estacions | `FusedVolume.moviment_detall` | Incidència `moviment_entre_estacions` | [PS] 1 vòxel |
| Buits de cobertura | `FusedVolume.buits_mm` | Incidència `buit_cobertura`; `topografia=False` | [PS] |
| Moviment / ghosting | Fons a la franja «fase» (sobre/sota el cos) ÷ fons a la franja «freqüència» (a banda i banda). Sense direcció de fase coneguda es pren la pitjor. | `puntuacio_estacio[uid]` 0–1 (ràtio 1 → 1; ≥ 2 → 0, lineal). Sense incidència: [PS] no hi fixa cap llindar. | Mètode [PS]; **mapatge i marge: PROPOSTA** |
| SNR | σ = mitjana del fons ÷ √(π/2) (Rayleigh); SNR = mediana del cos ÷ σ | `metriques[uid]` | Rayleigh. Sobre R3 amb σ = 20, l'estimació queda dins del ±10 %. |
| **Talls oblics** | Centroide en mm de l'os més gran per tall i costat (signe de RAS x). Eix = direcció principal (PCA) dels centroides. Angle amb la normal del tall. | > 15° → incidència `talls_oblics` per `femur.D`, `tibia.E`…; angles a `metriques["eix_os"]`. Menys de 3 talls → `no_avaluat`. | [PS] 15°; mínims 10 vòxels i 3 talls: PROPOSTA |
| Truncament | La màscara toca la vora de l'array o una zona NaN dins d'un tall amb dades (`en_pla`), o és al primer o darrer tall, toca un tall buit o el travessa (`en_z`) | Incidència `truncament`; `mascara_buida` si és buida. Les `no_identificable` se salten. Les màscares han de ser a la graella de `fused` (si no, `ValueError` que demana `mask_to_geometry`). | [PS]. Sobre R3 amb FOV estret, `en_pla` coincideix exactament amb `veritat["truncat"]`. |
| Rang físic del mapa FF | Fracció de valors fora de [0, 100] per estació `DIXON_FF` | `rang_fisic_ff`; `pdff=False` | [PS]; tolerància 0 |
| Mediana FF del greix subcutani | La màscara de `referencies` (graella de `fused`) es porta al mapa amb el veí més proper i s'erosiona en pla | Fora de [80, 100] → `rang_fisic_ff`; `pdff=False` (detecta un mapa en escala 0–1) | [PS]; **erosió d'1 vòxel: PROPOSTA (per analogia amb 5.8)** |
| Intercanvi greix–aigua | Clústers 3D de greix subcutani (erosionat) amb FF < 70 % | `intercanvi_greix_aigua` amb el rang de talls | Llindar [PS]; mida mínima 20 vòxels: PROPOSTA |

**Per què l'erosió del greix subcutani.** Amb un mapa FF de 2 mm i una màscara feta sobre el T1 d'1 mm, els vòxels de la vora barregen greix i fons. Surten valors < 70 % que es prendrien per un intercanvi greix–aigua. Hi ha un test que ho reprodueix sense erosió i comprova que amb erosió desapareix sense perdre l'intercanvi real.

**Capacitats** [PS 1.3]: `grau_t1` (hi ha T1) · `pdff` (hi ha `DIXON_FF` sense errors de rang ni de mediana) · `edema` (STIR o mapa T2) · `grau_atrofia` (sempre `False`: `SENSE_NORMA_REFERENCIA`, 5.10) · `volum` (T1 o Dixon en fase oposada o aigua, segons la taula de biomarcadors; un mapa FF no l'habilita, C13; la cobertura per múscul la marca `truncament`) · `topografia` (volum fusionat T1 o FF, totes les estacions ≤ 6 mm i sense buits) · `dti` (hi ha DTI).

Tot el que no s'ha pogut avaluar queda a `QCReport.no_avaluat` amb el motiu: un valor absent no és zero.

---

## 3. Arquitectura i fitxers

```text
muscledecode/processing/preproc/
  _geometry.py     frame_of, AxisFrame, GeometryError, seq_name, QUANTITATIVE_SEQUENCES
  stations.py      fuse_stations, FusedVolume, StationFusionError
  registration.py  resample_nearest, mask_to_geometry
  bias.py          body_mask
muscledecode/processing/qc/
  checks.py        background_stats, ghosting_score, nodata_maps, mask_truncation, bone_axis_angles,
                   ff_range, ff_subcutaneous_median, fat_water_swap_clusters (funcions pures)
  report.py        run_qc, QCReport, DEFAULT_QC_PARAMS
tests/unit/processing/
  r2_helpers.py                  estacions tallades d'un fantoma llarg de R3 (guany, biaix, moviment, FOV, soroll)
  test_preproc_stations.py       24 tests
  test_preproc_registration.py    4 tests
  test_preproc_body_mask.py       9 tests
  test_qc_report.py              20 tests
  test_r2_safety.py               1 test (procés net + audit hook: ni disc ni xarxa)
```

### 3.1 `fuse_stations(vols, weighted, *, …) -> FusedVolume`

| Paràmetre | Defecte | Rang recomanat | Origen |
|---|---|---|---|
| `weighted` | — | `True` T1/STIR/Dixon W-F-IP-OP · `False` FF/PDFF/T2 | [PS] |
| `z_tol_frac` | 0,25 | 0,1–0,4 | PROPOSTA |
| `spacing_rel_tol` | 0,01 | 0,005–0,02 | PROPOSTA |
| `orient_tol` | 1e-3 | 1e-4–1e-2 | PROPOSTA |
| `duplicate_overlap_frac` | 0,9 | 0,7–0,95 | PROPOSTA |
| `motion_threshold_vox` | 1,0 | — | [PS] |
| `min_fit_voxels` | 50 | ≥ 50 | PROPOSTA |
| `max_voxels` | 2·10⁸ (~800 MB en `float32`) | segons la RAM de l'entorn | PROPOSTA |

`FusedVolume`: els quatre camps de la PROPOSTA (`volume`, `estacions`, `buits_mm`, `moviment_entre_estacions`) i quatre ampliacions (`talls_per_estacio`, `residu_z_mm`, `ajust_intensitat`, `moviment_detall`). Codis d'error (interns de R2, no són codis `no_avaluable`): `LLISTA_BUIDA`, `DIMENSIONS`, `VALORS_NO_FINITS`, `GEOMETRIA`, `SEQUENCIA_MIXTA`, `MAPA_PONDERAT`, `Z_REINICIA`, `ORIENTACIO`, `ESPAIAT_Z`, `DESALINEACIO_Z`, `SERIE_REPETIDA`, `GRAELLA_MASSA_GRAN`.

### 3.2 `run_qc(series, vols, fused, masks=None, *, referencies=None, fused_ff=None, phase_axis=None, params=None) -> QCReport`

- `masks`: `MuscleMask` a la graella de `fused`.
- `referencies`: `SegmentationResult.referencies` a la graella de `fused` (o de `fused_ff` si `fused` és `None`). Fa servir `femur`, `tibia` i `greix_subcutani`.
- `fused_ff`: mapa FF fusionat amb `weighted=False`.
- `phase_axis`: `{series_uid: "y" | "x"}`, si `io` coneix `InPlanePhaseEncodingDirection`.
- `params`: substitueix valors de `DEFAULT_QC_PARAMS`. Els paràmetres efectius es copien a `QCReport.parametres`.

`QCReport`: els quatre camps de la PROPOSTA (`puntuacio_estacio` per `series_uid`, `incidencies` `{"tipus", "abast", "efecte", "detall"}`, `capacitats`, `error_orientacio`) i `metriques`, `no_avaluat` i `parametres`.

---

## 4. Exemple d'ús

```python
from muscledecode.processing.preproc import fuse_stations, mask_to_geometry, StationFusionError
from muscledecode.processing.qc import run_qc

# `study` i `vols` els lliura io.read_study (R1); `seg` el segmentador (R2)
t1 = [v for v in vols.values() if v.series.sequence.value == "T1"]
try:
    fused = fuse_stations(t1, weighted=True)
except StationFusionError as e:
    print(e.codi, e)                      # p. ex. Z_REINICIA → cal que io encadeni els blocs
    raise

g, shape = fused.volume.geometry, fused.volume.data.shape
masks = {k: mask_to_geometry(m, g, shape) for k, m in seg.masks.items()}
qc = run_qc(study.series, vols, fused, masks, referencies=seg.referencies)
print(qc.capacitats)                      # {'grau_t1': True, 'pdff': False, ..., 'topografia': False}
for inc in qc.incidencies:
    print(inc["tipus"], inc["abast"], inc["efecte"])
```

Amb el fantoma de R3:

```python
from tools.synthetic import make_phantom
img, masks, veritat = make_phantom(seed=0, shape=(6, 128, 224), permetre_truncament=False)
fused = fuse_stations([img], weighted=True)
qc = run_qc([img.series], {img.series.series_uid: img}, fused, masks,
            referencies={"femur": veritat["referencies"]["femur"]})
```

Tests (des de l'arrel del repositori; calen `numpy`, `scipy`, `scikit-image` i `pytest`):

```bash
python -m pytest tests -q
```

---

## 5. Limitacions conegudes i consideracions de rendiment

### Limitacions

- **Moviment detectat però no corregit.** [PS] demana registre rígid amb ANTsPy (informació mútua). La correlació de fase en pla no estima ni rotació ni desplaçament en z. Per seguretat, no s'aplica: es marca i s'han de revisar els contorns al solapament.
- **Sense remostreig en z.** Talls desalineats més de `z_tol_frac` o amb un espaiat diferent → error. Interpolar entre talls de 8,4 mm inventaria anatomia.
- **Totes les estacions amb la mateixa orientació.** No es reorienta: ho fa `io`.
- **`z_reinicia` es rebutja** fins que `io` (R1) encadeni els blocs.
- **NaN com a «sense dada»** al volum fusionat: els consumidors han de fer servir funcions `nan*` o màscares de cobertura.
- **Ghosting:** el mapatge 0–1 i el marge són PROPOSTA. Si el cos omple el FOV, l'estació no es puntua.
- **SNR:** Rayleigh suposa una bobina única sense acceleració paral·lela.
- **Talls oblics:** l'eix es fa amb un centroide per tall (8,4 mm entre talls), i cal que la segmentació lliuri `femur`/`tibia`. La **reformatació** perpendicular a l'os no està implementada: només es marca.
- **PO-7** (vegeu la secció de sota): ara es fan el biaix N4 > 30 % i els buits de material. La regió anatòmica per bloc i la reformatació per talls oblics (P10) queden **declarades com a limitació (D6)**.
- **Intercanvi greix–aigua:** es marca la zona. Quins músculs queden «afectats» no està definit.

### Rendiment (mesurat, només CPU, macOS, Python 3.12, NumPy 2.5)

- Fusió en O(N_sortida + Σ N_estació). Remostreig separable vectoritzat, sense bucles per píxel. La correlació de fase només recorre el solapament. Memòria: acumulador + suma de pesos (2 × la sortida en `float32`) i una estació cada vegada; `max_voxels` ho limita.
- `mask_to_geometry`: tall a tall, O(volum de destí). Amb la mateixa graella fa una còpia directa.
- QC: les màscares de no-dades es calculen un sol cop per volum, i el truncament treballa dins de la caixa de cada màscara.
- 4 estacions × 45 talls × 294 × 448 a 0,67 mm (fantoma de R3) → sortida 165 × 294 × 448: **fusió 0,7 s · 16 màscares a la graella 0,04 s · QC amb truncament 1,1 s**.

---

## Bloquejos i informació pendent

| Què no s'ha implementat | Per què | Què cal | Alternativa provisional |
|---|---|---|---|
| Registre rígid del solapament (ANTsPy, MI) | ANTsPy no està autoritzat a l'entorn offline (⚠ PENDENT 15.1-5) | Confirmar la instal·lació a l'hospital | Detecció per correlació de fase + incidència |
| Reformatació perpendicular a l'os | Depèn de remostrejar en 3D, que amb 8,4 mm entre talls no és fiable sense criteri | Criteri acordat (o descartar-ho) | Es marca `talls_oblics` |
| Buits de material | [PS] no defineix el llindar de «senyal nul» ni la mida mínima. La cortical i l'aire també tenen senyal nul. | Llindar i mida mínima (mm²) | `no_avaluat` |
| Biaix N4 > 30 % | Depèn de `n4_correct`, i «30 %» no té definició operativa | Definició de la mètrica | Branca següent (`r2/n4-…`) |
| Regió anatòmica per bloc | Cap mètode definit | Criteri (landmarks de la segmentació gruixuda?) | `no_avaluat` |
| Direcció de fase per al ghosting | `SeriesInfo` no porta `InPlanePhaseEncodingDirection` | R1/R4: afegir-la a `SeriesInfo` | Pitjor direcció |
| Convenció d'eixos de l'afí | La secció 8.2 no la fixa (R2 i R3 fan servir la mateixa) | Confirmació de R4 a `model/types.py` | Convenció de 2.1, aïllada a `_geometry.py` |
| Tipus de `model` | `r4/model-types` no és a `main` | Que R4 el publiqui | Còpia provisional de R3 (`_model_stub.py`) |

## PO-7 · QC pendent: C13, biaix N4, buits de material i limitacions declarades (`r2/po7-qc`)

Apilada sobre `r2/po4-n4`. Paràmetres nous a `DEFAULT_QC_PARAMS_EXTRA`. No són a `DEFAULT_QC_PARAMS` perquè `config/default.yaml` (fitxer del Joan) n'ha de tenir exactament les claus; s'hi afegiran en una PR al Joan. Mentrestant, `run_qc(..., params=…)` els accepta.

| Comprovació | Mètode | Paràmetres | Efecte |
|---|---|---|---|
| **C13 · `volum`** | Només T1, `DIXON_OP` o `DIXON_W` («T1 o Dixon (fase oposada / aigua)», taula de biomarcadors) | — | Un mapa FF, o Dixon en fase, ja no habiliten el volum |
| **Biaix N4** | `run_qc(..., camps_biaix={uid: camp})`, amb els camps de `n4_bias_field`. Mètrica: `p99/p1 − 1` del camp dins el cos | `biaix_n4_max = 0.30` [PS 5.4]; mètrica PROPOSTA | Incidència `biaix_n4` (indicador de qualitat). Sense camps: `no_avaluat` |
| **Buits de material** | Al volum fusionat T1: vòxels dins el cos, fora de l'os (`femur`/`tibia` dilatats 1 vòxel) i amb senyal ≤ p99 del fons; clústers 2D per tall amb àrea mínima | `buits_percentil_fons = 99` i `buits_area_min_mm2 = 100` (PROPOSTA) | Incidència `buits_material` (tall, àrea, centre RAS) i `QCReport.mascares_exclusio["buits_material"]`. Sense os de referència: `no_avaluat`, perquè la cortical és fosca i donaria falsos positius |
| Regió anatòmica per bloc | — | — | **Limitació declarada (D6):** cap font en dona el mètode; cal landmarks (PO-5, Q4) |
| Reformatació per talls oblics (P10) | — | — | **Limitació declarada (D6):** amb 8,4 mm entre talls no és fiable; es continua marcant `talls_oblics` |

- **Àrea mínima de 100 mm²:** deixa fora els buits de flux vascular (l'artèria femoral fa menys de 50 mm²) i els tendons. Una fixació ortopèdica sol fer centímetres.
- **Qui fa servir `mascares_exclusio`:** treure aquests vòxels de les mesures és feina de la quantificació (R3) o del fingerprint (R4, D5).
- **Proves** (`tests/unit/processing/test_qc_po7.py`, 15 tests):
  - C13 per seqüència;
  - estació amb biaix z del 60 % → incidència, i l'altra estació neta no;
  - camps absents o mal formats;
  - buit de 8 px de radi dins un múscul → detectat i exclòs ≥ 90 %;
  - cortical fosca com en un T1 real → cap fals positiu (si es treu l'exclusió de l'os, el test falla);
  - buit petit com un vas → no es marca;
  - sense os de referència → no avaluat.
