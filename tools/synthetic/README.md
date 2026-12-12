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
| Volum parcial | supermostreig en pla (×4) i mitjana per blocs |
| Biaix | multiplicatiu, `lineal` o `radial`, amplitud configurable |
| Soroll | Rician (per defecte) o gaussià |

Intensitats relatives: fons 0 · múscul 0,30 · greix 1,0 · cortical 0,05 (× `escala` = 1000). Són **valors proposats per a proves**, no d'un protocol real.

## Geometria (important)

- `data` és (z, y, x). L'afí transforma [i=columna, j=fila, k=tall, 1] a mm **RAS+** (+x = dreta del pacient).
- Orientació radiològica: columna 0 = dreta del pacient, fila 0 = anterior, tall 0 = proximal.
- `Geometry.spacing_mm` = (dx, dy, dz), l'ordre de l'afí. ⚠ El contracte no ho fixa: pendent d'acordar amb Jordi (R4).
- La lateralitat es treu de l'afí (hi ha un test que ho comprova).

## Veritat retornada

`fraccio_area_greix`, `fraccio_per_tall`, `patro`, `mapa_greix` (fracció de greix per vòxel amb volum parcial), `referencies` (fons i greix subcutani **sense** volum parcial; greix intermuscular, fèmur, cos), `biaix`, `sigma_soroll`, `intensitats`, `parametres`.

## Limitacions

- Disposició esquemàtica, no anatòmica. Els músculs no s'estrenyen al llarg de z.
- L'espai entre músculs és greix: la vora dels músculs té volum parcial amb greix (efecte real que infla l'índex perifèric; útil per provar la banda *b* de la secció 5.9).
- Per a les màscares de veritat es fa servir `font="expert"` (el contracte no té cap valor «sintètic»).

## Contracte provisional

Mentre `r4/model-types` no sigui a `main`, s'importa `_model_stub.py` (còpia de la secció 8). Quan existeixi `muscledecode.model.types`, s'usa automàticament: llavors cal **esborrar `_model_stub.py`**.

## Proves

```bash
python -m pytest tests/unit/synthetic -q
```

Dependències: `numpy`, `scipy`, `pytest`.
