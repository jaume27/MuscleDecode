# R2 · Localització de la cuixa (`r2/po13-localitzacio`, PO-13)

> Rol **R2** (Pol). Va apilada sobre `r2/po10-validacio`. Estudia `regio_per_bloc`, que el QC declara sense avaluar (D6).

## 1. Què fa

`localitza_cuixa(vol)` classifica **cada tall** del volum de treball i proposa l'interval inclusiu de cuixa. És una **proposta**: la selecció manual (JO-10) continua disponible sempre, el resultat porta `revisio_requerida=True` i `confianca=None`, perquè sense calibratge no hi ha cap confiança numèrica.

```python
loc = localitza_cuixa(vol)       # LocalitzacioCuixa(interval=(3, 8) | None, abstencio=None | codi, per_tall=(...), indicadors={...})
compara_amb_manual(loc, 3, 8)    # {"fals_positius": [...], "omissions": [...], "abstencio": ...}
```

## 2. Referències anatòmiques (tots els llindars són PROPOSTA)

| Etiqueta del tall | Criteri |
|---|---|
| `cuixa` | Dues extremitats (≥ 800 mm²), cadascuna amb **un sol** os prop del centre (excentricitat ≤ 0,35 del radi equivalent) |
| `cama` | Dues extremitats amb ≥ 2 ossos (tíbia i peroné) o amb l'os excèntric (tíbia anteromedial) |
| `pelvis` | Un sol component que travessa la línia mitjana i fa ≥ 1,8 vegades l'àrea mediana d'una extremitat |
| `una_extremitat` | Un sol component sense els trets de la pelvis |
| `indeterminat` | La resta (genoll, os no visible, tall sense múscul…) |

**Os:** medul·la brillant tancada, que no toca la pell, arrodonida (eix menor / eix major ≥ 0,5), amb un anell **més fosc que el múscul** (< 0,6 vegades la mediana del teixit fosc). La cortical és un buit de senyal. Sense aquesta condició, les illes de greix intermuscular envoltades de múscul es prenien per ossos i tota la cuixa sortia com a `cama`. Si es treu la condició, el test del fantoma falla.

**Proposta:** el tram més llarg de talls `cuixa`. Un tall `indeterminat` aïllat entre dos de cuixa no el talla.

**Abstencions:**

| Codi | Quan |
|---|---|
| `SENSE_CUIXA` | Cap tall de cuixa (només pelvis o només cama) |
| `UNA_SOLA_EXTREMITAT` | Més de la meitat dels talls amb cos tenen una sola extremitat |
| `EVIDENCIA_INSUFICIENT` | Tram de menys de 3 talls |
| `AMBIGU` | Dos trams de llargada semblant (diferència ≤ 1 tall) |

## 3. Comparació amb límits manuals (falsos positius i omissions)

Volums sintètics de `tests/unit/segmentation/r2_estacions_sintetiques.py` (dibuix esquemàtic, no anatòmic) i fantoma de `tools.synthetic`:

| Cas | Límits manuals | Proposta | Falsos positius | Omissions |
|---|---|---|---|---|
| Pelvis 3 + cuixa 6 + cama 4, σ = 20 (llavors 0 i 1) | 3–8 | 3–8 | — | — |
| Pelvis 3 + cuixa 6 + cama 4, σ = 60 | 3–8 | 3–8 | — | — |
| Fantoma de cuixa amb els talls 0 i 7 sense músculs | 0–7 | 1–6 | — | 0, 7 |
| Només cama | — | abstenció `SENSE_CUIXA` | — | — |
| Només pelvis | — | abstenció `SENSE_CUIXA` | — | — |
| Una sola cuixa | 0–5 | abstenció `UNA_SOLA_EXTREMITAT` | — | tots |
| Cuixa de 2 talls | 3–4 | abstenció `EVIDENCIA_INSUFICIENT` | — | tots |
| Dos trams de cuixa de 3 talls | — | abstenció `AMBIGU` | — | — |

- **Omissions 0 i 7 del fantoma:** són talls de greix i fèmur sense cap múscul. El teixit fosc és només la cortical, de manera que l'anell no és més fosc que «el múscul» i el tall queda `indeterminat`. És conservador: aquests talls no tenen res a mesurar.
- **Per a una sola extremitat:** la segmentació per compartiments sí que pot treballar-hi si la lateralitat es pot atribuir (PO-9), però la localització automàtica s'absté.

## 4. Limitacions

- Els volums de pelvis i cama són **dibuixos esquemàtics**. Sense estudis reals autoritzats no hi ha cap xifra de falsos positius en dades reals. Cal registrar-los a EQ-10, comparant amb la selecció manual del metge.
- El genoll, el maluc i el terç distal (on el fèmur s'eixampla en còndils) poden quedar `indeterminat`. Es veuran com a omissions als extrems.
- `run_qc` continua declarant `regio_per_bloc` com a no avaluat. Integrar aquesta proposta al QC, o a JO-10 com a valor inicial de la selecció, és una decisió d'equip (Joan i Jordi).

## 5. PO-15 · Cama i pelvis: suport per estació (`r2/po15-estacions`)

Va apilada sobre aquesta branca. La cuixa encara no està validada amb dades reals, de manera que **no s'ha afegit cap segmentador automàtic de cama ni de pelvis**. El que hi ha és:

| Estació | Contorns experts | Pla B automàtic | `suport_estacio(est).motiu` |
|---|---|---|---|
| `cuixa` | sí | `CompartmentSegmenter` (6 regions) | — |
| `cama` | sí (músculs de `labels.py`) | no | `SENSE_SUPORT_AUTOMATIC`: compartiments de cama sense etiquetes ni casos de prova acordats |
| `pelvis` | sí | no | `SENSE_SUPORT_AUTOMATIC`: sense criteri de compartiments ni casos de prova |
| `peu` | sí (etiqueta provisional) | no | `SENSE_SUPORT_AUTOMATIC`: etiquetes provisionals |
| desconeguda | no | no | `ESTACIO_DESCONEGUDA`: cal seleccionar la cuixa manualment |

**El segmentador de cuixa rebutja entrades incompatibles:**
- Si l'estació declarada no és cuixa: `ESTACIO_NO_SUPORTADA` (ja existia).
- Talls de **cama** o de **pelvis** dins l'interval, segons la classificació per tall de la PO-13: s'ometen amb `ESTACIO_INCOMPATIBLE`, encara que l'estació digui cuixa. El metge els pot dibuixar.

**Refinament de la PO-13 fet aquí:**
- Un sol component amb un os arrodonit a cada costat de la línia mitjana (cuixes unides o caps femorals) és `indeterminat`, no `pelvis`.
- La forma de la medul·la es mesura amb la raó d'eixos (eix menor / eix major ≥ 0,5), més fiable que la circularitat calculada amb els píxels de vora.

**Per afegir una estació** (amb Jordi):
1. Etiquetes de regions a `model/labels.py`.
2. Referències pròpies: tíbia i peroné a la cama; ili i caps femorals a la pelvis.
3. Casos de prova sintètics propis.
4. Un segmentador que rebutgi les altres estacions.

**Proves:** `tests/unit/segmentation/test_estacions_po15.py` (5 tests).
