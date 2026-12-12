# R2 · Fusió d'estacions i control de qualitat (`r2/fuse-qc`)

> Rol **R2 · Preprocessament, QC i segmentació** (Pol). Branca `r2/fuse-qc`, tasca 4 de «Primeres branques» de `MuscleDecode_Git_branques.md`.
> Referències: document mestre, seccions **5.3–5.6**, **9.2** (interfície, detall tècnic, proves), **10.2** (flux) i **13** (seguretat).
> Només dades sintètiques. Cap funció escriu res al disc.

---

## 1. Visió general i objectiu

Les RM de cos sencer arriben en **estacions** (blocs de 36–51 talls axials, 1–4 per cas) que es solapen, deixen buits o no lliguen en intensitat, perquè cada estació té la seva bobina i el seu biaix. Aquest mòdul resol dos passos del Motor 1 (flux 10.2, passos 1 i 2):

1. **`fuse_stations`**: uneix les estacions d'una mateixa seqüència en un únic volum sobre una graella comuna, sense inventar dades. Els solapaments es barregen (imatges ponderades) o es trien (mapes quantitatius), i els buits queden marcats com a buits.
2. **`run_qc`**: avalua la qualitat i omple **`capacitats`**, el primer que llegeix el fingerprint (8.7) per decidir què es pot afirmar i què serà `no_avaluable`.
3. **`body_mask`**: màscara de cos (Otsu + omplert de forats). La fa servir el QC per mesurar el fons, i la farà servir `n4_correct` a la branca següent.

**Integració** (capes, secció 7.1):

```text
io.read_study (R1) ──► preproc.fuse_stations (R2) ──► qc.run_qc (R2) ──► capacitats ──► fingerprint (R4)
                                  │                                 ▲
                                  └──► segmentation (R2) ── masks ──┘ (truncament, greix subcutani)
```

- Rep `ImageVolume` originals de `io` (R1): ja ordenats, orientats a RAS+ i amb `data.flags.writeable = False`.
- `processing` no importa `io` ni `domain`, i no importa Qt. Ho orquestra `app` (R1).
- **No importa `muscledecode.model`**, que encara no és a `main`. Fa servir els camps de la PROPOSTA de la secció 8 i construeix les sortides amb `dataclasses.replace` sobre les entrades, de manera que retorna el mateix tipus que rep. Quan R4 publiqui `model`, el codi no ha de canviar. Només s'han de substituir els dobles de prova de `tests/unit/processing/r2_doubles.py`.

---

## 2. Pipeline de processament d'imatge

### 2.1 Convenció de geometria (PROPOSTA R2: cal confirmar-la amb R4)

| Element | Convenció |
|---|---|
| `ImageVolume.data` | forma `(z, y, x)`, ja en unitats físiques (`io` hi ha aplicat RescaleSlope/Intercept) |
| `Geometry.affine_ras` | 4×4, vòxel `(i, j, k) = (x, y, z)` → mm RAS+. Columna 0 = eix x (eix 2 de l'array), columna 1 = y, columna 2 = z (tall) |
| `Geometry.spacing_mm` | `(sx, sy, sz)` en el mateix ordre |

Tota la lectura passa per `preproc/_geometry.py::frame_of`, que descompon l'afí en `R · diag(spacing)` i **falla en tancat** si l'afí no és finit, és singular, té cisallament o no coincideix amb `spacing_mm`. Si `spacing_mm` arriba en ordre `(z, y, x)`, l'error ho diu. Si l'equip fixa una altra convenció, només cal canviar aquest fitxer.

En el marc de l'escàner (`u = Rᵀ·p`) els tres eixos són separables: `u = Rᵀ·origen + spacing·(x, y, z)`. Per això el remostreig en pla es pot fer amb dues passades 1D vectoritzades, sense `map_coordinates` vòxel a vòxel.

### 2.2 `fuse_stations` pas a pas

| # | Pas | Detall i justificació |
|---|---|---|
| 0 | **Validació (falla en tancat)** | Volum 3D no buit, numèric (no `bool` ni complex), sense `inf`, amb algun vòxel finit. Totes les estacions han de tenir la mateixa seqüència i la mateixa orientació (`R`), i el mateix espaiat en z (±1 %). Un mapa quantitatiu (`DIXON_FF`, `T2_MAP`) amb `weighted=True` es rebutja (regla d'or, 5.3). Una estació amb `z_reinicia=True` es rebutja: a col6 i sma la z crua no serveix, i l'encadenament per continuïtat anatòmica és feina de `io` (9.1). Cada error és una `StationFusionError` amb `codi`. |
| 1 | **Tipus de dades** | Cada estació es copia a `float32`, i l'original no es toca mai. Accepta `uint8`, `uint16`, `int16` i `float32/64`. Els NaN d'entrada es consideren «sense dada». |
| 2 | **Ordre** | Per la coordenada S (RAS z) del centre de cada bloc, de més superior a més inferior: **pelvis → peu**. Mai pel nom del fitxer ni per l'ordre d'entrada. En cas d'empat mana l'ordre d'entrada. |
| 3 | **Graella en z** | S'ancora als talls de la primera estació, amb l'espaiat original. **No es remostreja en z**: cada estació es col·loca a l'índex sencer més proper. Si un desplaçament queda dins de `z_tol_frac · sz` (per defecte 25 %), s'absorbeix i queda registrat a `residu_z_mm`. Si el supera, error `DESALINEACIO_Z`. |
| 4 | **Sèrie repetida** | Si dues estacions comparteixen més del 90 % dels talls de la més curta (p. ex. «tibia» i «tibia-2»), error `SERIE_REPETIDA`: cal triar-ne una (secció 4). |
| 5 | **Graella en pla** | Resolució de l'estació més fina (`min sx`, `min sy`). L'extensió és la unió dels FOV. Fora del FOV d'una estació, el seu valor és NaN, i mai s'extrapola. |
| 6 | **Remostreig en pla** | Ponderades: **lineal** separable. Mapes: **veí més proper**, perquè cap valor de FF s'interpola (5.3). Les posicions que cauen sobre un vòxel copien el valor exacte. |
| 7 | **Moviment** | Al solapament es fa una correlació de fase (`skimage.registration.phase_cross_correlation`, finestra de Hann, subpíxel 1/10) per a cada tall entre el volum ja acumulat i la nova estació, i es pren la mediana. Un desplaçament > `motion_threshold_vox` (1 vòxel de la graella comuna, [PS]) activa `moviment_entre_estacions`. **Es detecta, no es corregeix** (vegeu 5). |
| 8 | **Ajust d'intensitat** (només ponderades) | Al solapament: `acumulat ≈ a · estació + b` per mínims quadrats, sobre els vòxels de cos de totes dues (Otsu a cadascuna). Si hi ha menys de `min_fit_voxels` vòxels o surt `a ≤ 0`, no s'ajusta, i queda registrat a `ajust_intensitat[uid]["estat"]`. Sense solapament tampoc s'ajusta. |
| 9 | **Fusió** | Ponderades: **pesos lineals**. El pes de cada estació en un tall és la seva distància, en talls, a la vora del seu FOV en z, `w = min(k+1, nz−k)`, i es normalitza per vòxel. En un solapament de n talls surt una rampa `(n−j)/(n+1)`. Amb 4 talls compartits, els pesos de l'estació inferior són 0,8 · 0,6 · 0,4 · 0,2. Mapes: **sense barreja**. A cada vòxel mana l'estació més lluny de la vora del FOV ([PS]). |
| 10 | **Buits** | Els talls de la graella sense cap estació queden **NaN**. `buits_mm` hi posa `(min, max)` de la coordenada S entre els centres dels talls adquirits que limiten el buit. Com que són NaN, cap gradient no travessa el buit. |
| 11 | **Sortida** | `ImageVolume` amb `es_original=False`, una entrada a `transformacions` (graella, interpolació, z sense remostreig) i les transformacions prèvies de cada estació. `SeriesInfo` amb `series_uid="fusio(A+B…)"`, `n_talls`, `separacio_talls_mm` i `z_reinicia=False`. L'afí conserva l'orientació original, i per tant la lateralitat continua sortint de l'afí. |

**Espais de color i profunditat de bits.** Les imatges de RM són de magnitud i d'un sol canal (12 bits útils a les dades de desenvolupament). Aquí no hi ha RGB/BGR ni canal alfa: una entrada amb més dimensions (p. ex. `(z, y, x, 3)`) es rebutja amb `DIMENSIONS`. Mai es converteix a 8 bits.

**N4 per estació.** [PS 2.2] demana N4 per estació abans de fusionar. `fuse_stations` no el crida: si l'`app` li passa estacions ja corregides, les transformacions prèvies queden traçades. `n4_correct` és la branca següent.

### 2.3 `body_mask`

1. Llindar d'**Otsu** sobre els valors finits originals, sense convertir a 8 bits.
2. **Omplert de forats tall a tall** (`binary_fill_holes` amb connectivitat només en pla, en una sola crida vectoritzada): la cortical del fèmur, que té senyal ~0, queda dins del cos.
3. NaN → mai cos. Imatge buida, constant o tota NaN → màscara buida.
4. **No** es queda amb el component més gran: les dues cames són components separats.

### 2.4 `run_qc`: comprovacions

| Comprovació [PS 2.5] | Mètode implementat | Efecte | Origen dels paràmetres |
|---|---|---|---|
| Orientació | `frame_of` sobre cada estació | `error_orientacio=True`, incidència `orientacio` i **totes les capacitats a `False`** (s'atura el cas) | — |
| z reiniciada | `SeriesInfo.z_reinicia` | Incidència `z_reinicia` | — |
| Gruix de tall | `gruix_tall_mm > 6` | Incidència `gruix_tall`; `topografia=False` | [PS] 6 mm |
| Moviment entre estacions | `FusedVolume.moviment_detall` | Incidència `moviment_entre_estacions` | [PS] 1 vòxel |
| Buits de cobertura | `FusedVolume.buits_mm` | Incidència `buit_cobertura`; `topografia=False` | [PS] |
| Moviment / ghosting | Fons a la franja «fase» (sobre/sota el cos, mateixes x) ÷ fons a la franja «freqüència» (a banda i banda, mateixes y), fora del cos dilatat `marge_cos_px`. Si no se sap la direcció de fase, es pren la pitjor (`max(r, 1/r)`). | `puntuacio_estacio[uid]` de 0 a 1: ràtio 1 → 1,0; ràtio ≥ `ghost_ratio_saturacio` → 0,0, lineal entremig. Sense incidència: [PS] no fixa cap llindar. | Mètode: [PS]. **Mapatge a 0–1 i marge: PROPOSTA** |
| SNR | σ = mitjana del fons ÷ √(π/2), perquè el fons Rician sense senyal és Rayleigh [RD]. SNR = mediana del cos ÷ σ. | `metriques[uid]` (`sigma_soroll`, `snr`) | Fórmula estàndard de Rayleigh |
| Truncament | La màscara del múscul toca la vora de l'array o una zona NaN en pla (`en_pla`), o és al primer o darrer tall o al costat d'un tall buit (`en_z`) | Incidència `truncament` («cobertura parcial»); `mascara_buida` si la màscara és buida. Les `no_identificable` se salten. | [PS] |
| Rang físic del mapa FF | Fracció de valors fora de [0, 100] a cada estació `DIXON_FF` | Incidència `rang_fisic_ff`; `pdff=False` | [PS]; tolerància 0 (literal) |
| Mediana FF del greix subcutani | Mediana dins de `referencies["greix_subcutani"]` sobre `fused_ff` | Fora de [80, 100] → `rang_fisic_ff`; `pdff=False` (detecta, p. ex., un mapa en escala 0–1) | [PS] |
| Intercanvi greix–aigua | Clústers 3D (connectivitat 6) de greix subcutani amb FF < 70 % | Incidència `intercanvi_greix_aigua` amb el rang de talls | Llindar: [PS]. **Mida mínima del clúster (20 vòxels): PROPOSTA** |

**Capacitats** [PS 1.3]:

| Clau | Regla |
|---|---|
| `grau_t1` | Hi ha una sèrie T1 |
| `pdff` | Hi ha `DIXON_FF` i cap error de rang ni de mediana |
| `edema` | Hi ha STIR o mapa T2 |
| `grau_atrofia` | Sempre `False`: no hi ha volum esperat pediàtric (`SENSE_NORMA_REFERENCIA`, 5.10) |
| `volum` | Hi ha T1 o alguna Dixon. La cobertura per múscul la marca la incidència `truncament`. |
| `topografia` | Volum fusionat T1 o FF amb **totes** les estacions de gruix ≤ 6 mm i **sense buits** |
| `dti` | Hi ha DTI |

Tot el que no s'ha pogut avaluar queda a `QCReport.no_avaluat` amb el motiu: un valor absent no és zero.

---

## 3. Arquitectura i fitxers

```text
muscledecode/processing/preproc/
  _geometry.py   frame_of, AxisFrame, GeometryError, seq_name, QUANTITATIVE_SEQUENCES
  stations.py    fuse_stations, FusedVolume, StationFusionError
  bias.py        body_mask
muscledecode/processing/qc/
  checks.py      background_stats, ghosting_score, mask_truncation, ff_range,
                 ff_subcutaneous_median, fat_water_swap_clusters (funcions pures)
  report.py      run_qc, QCReport, DEFAULT_QC_PARAMS
tests/unit/processing/
  r2_doubles.py                 dobles dels tipus de la secció 8 + fantoma analític de cuixa
  test_preproc_stations.py      22 tests
  test_preproc_body_mask.py      8 tests
  test_qc_report.py             14 tests
.gitignore                      el de MuscleDecode_Git_branques.md (no hi havia res a main)
```

`muscledecode/__init__.py` i `muscledecode/processing/__init__.py` són buits, només perquè el paquet es pugui importar. L'esquelet oficial és del commit de R4.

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

`FusedVolume` té els quatre camps de la PROPOSTA (`volume`, `estacions`, `buits_mm`, `moviment_entre_estacions`) i quatre **ampliacions** amb valor per defecte: `talls_per_estacio`, `residu_z_mm`, `ajust_intensitat` i `moviment_detall`.

Codis de `StationFusionError.codi` (interns de R2, **no** són codis `no_avaluable` del JSON): `LLISTA_BUIDA`, `DIMENSIONS`, `VALORS_NO_FINITS`, `GEOMETRIA`, `SEQUENCIA_MIXTA`, `MAPA_PONDERAT`, `Z_REINICIA`, `ORIENTACIO`, `ESPAIAT_Z`, `DESALINEACIO_Z`, `SERIE_REPETIDA`, `GRAELLA_MASSA_GRAN`.

### 3.2 `run_qc(series, vols, fused, masks=None, *, referencies=None, fused_ff=None, phase_axis=None, params=None) -> QCReport`

Els quatre primers arguments són els de la PROPOSTA. Els opcionals amb nom són ampliacions:
- `referencies["greix_subcutani"]`: màscara de la segmentació, en la geometria de `fused_ff`.
- `fused_ff`: mapa FF fusionat amb `weighted=False`.
- `phase_axis`: `{series_uid: "y" | "x"}`, si `io` coneix la direcció de fase (`InPlanePhaseEncodingDirection`). `SeriesInfo` encara no la porta.
- `params`: substitueix valors de `DEFAULT_QC_PARAMS`. Els paràmetres efectius es copien a `QCReport.parametres` (traçabilitat i hash a `config/`).

`QCReport` té els quatre camps de la PROPOSTA (`puntuacio_estacio` per `series_uid`, `incidencies` `{"tipus", "abast", "efecte", "detall"}`, `capacitats`, `error_orientacio`) i tres ampliacions: `metriques`, `no_avaluat` i `parametres`.

---

## 4. Exemple d'ús

```python
from muscledecode.processing.preproc import fuse_stations, StationFusionError
from muscledecode.processing.qc import run_qc

# `study` i `vols` els lliura io.read_study (R1); aquí, per seqüència:
t1 = [v for v in vols.values() if v.series.sequence.value == "T1"]
try:
    fused = fuse_stations(t1, weighted=True)
except StationFusionError as e:
    print(e.codi, e)          # p. ex. Z_REINICIA → cal que io encadeni els blocs
    raise

qc = run_qc(study.series, vols, fused)
print(qc.capacitats)          # {'grau_t1': True, 'pdff': False, ..., 'topografia': False}
for inc in qc.incidencies:
    print(inc["tipus"], inc["abast"], inc["efecte"])
```

Tests (des de l'arrel del repositori; calen `numpy`, `scipy`, `scikit-image` i `pytest`):

```bash
python -m pytest tests/unit/processing -q
```

---

## 5. Limitacions conegudes i consideracions de rendiment

### Limitacions

- **Moviment detectat però no corregit.** [PS] demana registre rígid del solapament amb ANTsPy (informació mútua). Aquí només es fa una correlació de fase en pla: no estima rotació ni desplaçament en z, i la intensitat diferent entre estacions la pot confondre. Per seguretat, el desplaçament no s'aplica. Es marca i s'han de revisar els contorns al solapament.
- **Sense remostreig en z.** Si els talls de dues estacions estan desplaçats més de `z_tol_frac` de l'espaiat, la fusió falla (`DESALINEACIO_Z`). Amb 8,4 mm entre talls, interpolar en z inventaria anatomia, i cap font en defineix el criteri. Passa el mateix si l'espaiat difereix entre estacions (`ESPAIAT_Z`).
- **Totes les estacions amb la mateixa orientació.** No es reorienta (`ORIENTACIO`). Això ho fa `io`, que lliura RAS+.
- **`z_reinicia` es rebutja.** Es necessita que `io` (R1) encadeni els blocs i en corregeixi la geometria.
- **NaN com a «sense dada».** El volum fusionat té NaN fora dels FOV i als buits. Qui el consumeixi (segmentació, quantificació) ha de fer servir funcions `nan*` o màscares de cobertura.
- **Ghosting:** el mapatge de la ràtio a 0–1 (`ghost_ratio_saturacio=2`) i el marge de 3 px no surten de cap font: són una PROPOSTA pendent de calibrar. Si el cos omple el FOV, no hi ha fons i l'estació no es puntua (`no_avaluat`).
- **SNR:** l'estimador de Rayleigh suposa una bobina única sense acceleració paral·lela. Amb SENSE/GRAPPA o combinació multicanal el fons és chi no central i σ queda esbiaixada.
- **Comprovacions de [PS 2.5] no implementades** (sempre llistades a `no_avaluat`): talls oblics, buits de material, biaix N4 > 30 % i regió anatòmica per bloc (vegeu «Bloquejos»).
- **Intercanvi greix–aigua:** es marca la zona (talls i vòxels). Quins músculs queden «afectats» no està definit.
- Fantoma propi als tests (`r2_doubles.py`), no el de R3 (`tools/synthetic`), que encara no existeix.

### Rendiment (mesurat)

- Fusió en O(N_sortida + Σ N_estació). Remostreig separable vectoritzat (`np.take` + pesos), sense bucles per píxel. El bucle de correlació de fase només recorre els talls del solapament.
- Memòria: l'acumulador i la suma de pesos (2 × la sortida en `float32`) més una estació remostrejada cada vegada. No es construeixen totes les estacions a mida completa alhora. `max_voxels` ho limita.
- 4 estacions × 45 talls × 294 × 448 a 0,67 mm → sortida 165 × 294 × 448: **fusió 0,7 s, QC 0,9 s**, només CPU (macOS, Python 3.12, NumPy 2.5).
- Una prova amb `sys.addaudithook` sobre fusió + QC no detecta cap `open` en escriptura ni cap `mkdir`/`rename`/`remove`. El test oficial de no escriptura és de R1 (`tests/security/`).

---

## Bloquejos i informació pendent

| Què no s'ha implementat | Per què | Què cal | Alternativa provisional |
|---|---|---|---|
| Registre rígid del solapament (ANTsPy, MI) | ANTsPy no està autoritzat a l'entorn offline (⚠ PENDENT 15.1-5) i és una dependència pesada | Confirmar que ANTsPy es pot instal·lar a l'hospital | Detecció per correlació de fase + incidència (fet) |
| Talls oblics (> 15°) | Cal l'eix del fèmur/tíbia, que surt de la segmentació (no existeix) | `SegmentationResult.referencies["femur"/"tibia"]` | Cap. Queda a `no_avaluat`. |
| Buits de material | [PS] no defineix el llindar de «senyal nul» ni la mida mínima. La cortical i l'aire de la pelvis també tenen senyal nul. | Llindar i mida mínima (mm²) acordats | Cap. Queda a `no_avaluat`. |
| Biaix N4 > 30 % | Depèn de `n4_correct`. «30 %» no té definició operativa (max/min? desviació respecte de 1?). | Definició de la mètrica | Branca següent |
| Regió anatòmica per bloc | Cap mètode definit | Criteri (landmarks de la segmentació gruixuda?) | Cap |
| Direcció de fase per al ghosting | `SeriesInfo` no porta `InPlanePhaseEncodingDirection` | R1/R4: afegir-la a `SeriesInfo` | Es mesura en la pitjor direcció |
| Convenció d'eixos de l'afí | La secció 8.2 no fixa quina columna correspon a quin eix de `(z, y, x)` | Confirmació de R4 a `model/types.py` | Convenció de 2.1, aïllada a `_geometry.py` |
| Tipus de `model` | A `main` no hi ha el commit de `r4/model-types` | Que R4 el publiqui | Dobles de prova als tests |
