# tools/synthetic — fantomes de cuixa en T1 (R3 · Jaume)

Generador de dades **sintètiques amb veritat coneguda** per provar tot el pipeline fora de l'hospital. És també l'única font d'imatges per al README, el pitch i les PR (cap imatge real al repositori).

No llegeix ni escriu cap fitxer: tot és en memòria.

## Ús

```python
from tools.synthetic import make_phantom, default_thigh_muscles

# Fantoma per defecte: dues cuixes, 8 músculs per costat, biaix lineal i soroll Rician
img, mascares, veritat = make_phantom(seed=0, biaix={"amplitud": 0.3, "tipus": "lineal"})

img.data.shape                                       # (z, y, x) = (8, 128, 224), float32, només lectura
mascares["cuixa.vast_lateral.D"].data                # màscara bool (z, y, x)
veritat["fraccio_area_greix"]["cuixa.vast_lateral.D"]  # 0.45 (veritat)
veritat["referencies"]["greix_subcutani"]            # per normalitzar (secció 5.6)

# Músculs a mida: patró, fracció, asimetria, gradient proximal–distal
m = default_thigh_muscles(
    fraccions={"vast_lateral": (0.4, "periferic"), "recte_femoral": (0.3, "central")},
    per_costat={"E": {"adductor_major": (0.15, "homogeni")}},
)
img, mascares, veritat = make_phantom(seed=1, muscles=m)
```

## Què hi ha al fantoma

| Element | Detall |
|---|---|
| Teixits | fons, greix subcutani (6 mm), greix intermuscular, fèmur (cortical + medul·la grassa) |
| Músculs | recte femoral, vast lateral, vast medial, sartori, gràcil, adductor major, semitendinós, bíceps femoral cap llarg (×2 costats) |
| Patrons de greix | `homogeni`, `periferic`, `central`, `estriat`, `focal` |
| Gradient | `PhantomMuscle.pendent_z`: fracció que canvia de proximal a distal |
| Extensió en z | `PhantomMuscle.talls = (k0, k1)` o `default_thigh_muscles(talls=(k0, k1))`: el múscul només és als talls k0 ≤ k < k1 (v0.3). Per defecte ocupa tots els talls i, per tant, toca el primer i el darrer (el QC de R2 ho marca com a truncament en z) |
| Volum parcial | supermostreig en pla (×4) i mitjana per blocs |
| Biaix | multiplicatiu, `lineal` o `radial`, amplitud configurable |
| Soroll | Rician (per defecte) o gaussià |

Intensitats relatives: fons 0 · múscul 0,30 · greix 1,0 · cortical 0,05 (× `escala` = 1000). Són **valors proposats per a proves**, no d'un protocol real.

## Geometria (important)

- `data` és (z, y, x). L'afí transforma [i=columna, j=fila, k=tall, 1] a mm **RAS+** (+x = dreta del pacient).
- Orientació radiològica: columna 0 = dreta del pacient, fila 0 = anterior, tall 0 = proximal.
- `Geometry.spacing_mm` = (dx, dy, dz), en l'ordre de les columnes de l'afí.
- La lateralitat es treu de l'afí (hi ha un test que ho comprova).

## Paràmetres de `make_phantom`

| Paràmetre | Per defecte | Què fa |
|---|---|---|
| `seed` | 0 | Llavor: mateixa llavor i paràmetres → mateix fantoma |
| `shape` | (8, 128, 224) | (nz, ny, nx). Les dues cuixes necessiten ~200 × 84 mm |
| `spacing_mm` | (8.4, 1.0, 1.0) | (dz, dy, dx); píxel quadrat obligatori |
| `muscles` | `default_thigh_muscles()` | Llista de `PhantomMuscle` |
| `biaix` | None | `{"amplitud": ≥0, "tipus": "lineal" \| "radial"}` |
| `sigma_soroll` | 0.02 | Relativa a la intensitat del greix (1,0) |
| `rician` | True | False → soroll gaussià additiu |
| `volum_parcial` | True | Supermostreig en pla i mitjana per blocs |
| `supermostreig` | 4 | Factor de supermostreig |
| `escala` | 1000 | Factor final d'intensitat |
| `intensitat_intermuscular` | 1,0 (greix) | Posar `I_MUSCUL` elimina el volum parcial amb greix a la vora |
| `permetre_truncament` | False | True → les cuixes es poden tallar pel FOV (per provar el QC) |

Les entrades invàlides donen `ValueError` amb un missatge clar (no s'ignoren en silenci).

## Veritat retornada

| Clau | Contingut |
|---|---|
| `fraccio_area_greix` | Fracció d'àrea de greix exacta (alta resolució) per múscul |
| `fraccio_mascara` | La mateixa fracció vista des de la màscara de baixa resolució |
| `fraccio_per_tall` | Fracció per tall (canvia si hi ha `pendent_z`; NaN als talls on el múscul no hi és) |
| `mapa_greix` | Fracció de greix per vòxel, volum parcial inclòs, 0 fora del múscul |
| `senyal_ideal` | Imatge sense biaix ni soroll |
| `biaix` | Camp multiplicatiu aplicat |
| `referencies` | `fons` i `greix_subcutani` (estrictes, sense volum parcial), `greix_intermuscular`, `femur`, `cos` |
| `truncat` | Si cada múscul toca la vora del FOV en pla |
| `truncat_z` | Si cada múscul és al primer o al darrer tall |
| `talls` | (k0, k1) efectiu de cada múscul |
| `patro`, `pendent_z`, `centre_ras_mm`, `etiquetes` | Configuració de cada múscul |
| `sigma_soroll`, `intensitats`, `parametres`, `versio` | Paràmetres efectius |

Tots els arrays retornats (imatge, màscares i veritat) són de **només lectura**.

## Limitacions

- Disposició esquemàtica, no anatòmica. Els músculs no s'estrenyen al llarg de z (només apareixen o desapareixen amb `talls`).
- L'espai entre músculs és greix: la vora dels músculs té volum parcial amb greix (efecte real que infla l'índex perifèric; útil per provar la banda *b* de la secció 5.9).
- Per a les màscares de veritat es fa servir `font="expert"` (el contracte no té cap valor «sintètic»).

## Model compartit i generador de la demo

El generador resideix a `muscledecode/io/sources/phantom.py` perquè la demo funcioni sense instal·lar `tools`. Les proves i els scripts mantenen l'accés des de `tools.synthetic`. Tots fan servir els tipus de `muscledecode.model.types`.

La referència independent `relativa_des_de_veritat` calcula les medianes del fons i del greix subcutani a partir dels vòxels finits de cada tall. Si manca alguna de les dues referències o el contrast és nul o negatiu, tot el tall queda a `NaN`. En els altres talls només els vòxels no finits queden a `NaN`.

## Proves

```bash
python -m pytest tests/unit/synthetic -q        # ~210 tests, ~15 s
```

| Fitxer | Què comprova |
|---|---|
| `test_phantom.py` | Format, tipus, metadades, determinisme, immutabilitat |
| `test_geometry.py` | Afí, orientació radiològica, lateralitat, posició física, mides de píxel, mides parells/senars |
| `test_truth.py` | Fraccions exactes per a cada patró i fracció, per tall, gradients, retall a 0–1, asimetries |
| `test_patterns.py` | Perifèric/central (bandes EDT), periodicitat de l'estriat, focal = un sol focus, homogeni dispers |
| `test_signal.py` | Barreja múscul–greix, volum parcial, biaix lineal/radial, estadística Rician i gaussiana, escala |
| `test_validation.py` | Tots els errors d'entrada, FOV petit, truncament |
| `test_extensio_z.py` | Músculs que comencen i acaben dins del volum (`talls`), truncament en z |
| `test_safety_and_properties.py` | No escriu al disc ni obre xarxa (audit hook en un procés net); 15 configuracions aleatòries |

Dependències: `numpy`, `scipy`, `pytest`.
