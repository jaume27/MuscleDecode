# R2 · QC específic de compartiments (`r2/po12-qc-compartiments`, PO-12)

> Rol **R2** (Pol). Continua la PO-7. Treball amb Jaume (mesures, JA-13 i JA-15) i Jordi (efectes, JR-11).

## 1. Per què és un mòdul a part

La via muscular llegeix `QCReport.incidencies` amb la taula de `processing/fingerprint/qc_effects.py`, que és del Jordi. Un test seu exigeix que cada tipus d'incidència de `qc/report.py` hi tingui fila. Els compartiments són una branca de dades separada (pla de la segona ronda, 2.2). Per això el QC de compartiments viu a `processing/qc/compartments.py`, amb la seva pròpia matriu, i **no** afegeix tipus nous a la via muscular. JR-11 pot adoptar aquesta matriu o estendre la seva.

## 2. Ús

```python
from muscledecode.processing.qc import run_qc, qc_compartiments, efectes_compartiments, interval_continu

report = run_qc(series, vols, fused, masks=..., referencies=...)
qcc = qc_compartiments(report, series, vols, fused, masks=compartiments, referencies=res.referencies)
continu, motius = interval_continu(qcc, primer, ultim)            # p. ex. (False, ["BUIT_COBERTURA(10–12)"])
efectes = efectes_compartiments(qcc, "cuixa.compartiment_anterior.D", primer, ultim)
# {"volum_interval": {"efecte": "bloqueja", "incidencies": ["buit_cobertura"], "sense_regla": False}, ...}
```

## 3. Incidències i abast

`qc_compartiments` copia les incidències de `run_qc` (sense modificar l'informe) i hi afegeix:

| Tipus nou | Quan | Abast |
|---|---|---|
| `gruix_desconegut` | `gruix_tall_mm` absent, no finit o ≤ 0 | estació, amb els talls |
| `posicio_z_estimada` | Bloc amb `z_encadenada(...)` a `transformacions` (R1) | estació, amb els talls |
| `referencia_greix_absent` | Talls amb contorn sense `greix_subcutani` o sense `fons` | talls |

A `run_qc` (PO-12), `buit_cobertura` porta ara `rang_talls` (els talls sense cap dada del volum fusionat). Les incidències d'estació (`gruix_tall`, `z_reinicia`, `moviment_entre_estacions`, `biaix_n4`) porten el rang de talls de l'estació, i `buits_material` el seu tall. Un `gruix_tall_mm` no finit ja no habilita la topografia.

## 4. Matriu d'efectes per mesura (PROPOSTA)

Efectes, de més a menys greu: **bloqueja** (no es dona cap valor) · **parcial** (només els talls no afectats, amb la cobertura) · **revisar** (es dona el valor amb l'avís) · **cap**.

| Incidència | Abast | àrea per tall | àrea màx./mitjana | volum de l'interval | greix T1 | asimetria | topografia |
|---|---|---|---|---|---|---|---|
| `orientacio` | estudi | bloqueja | bloqueja | bloqueja | bloqueja | bloqueja | bloqueja |
| `buit_cobertura` | talls | cap | parcial | **bloqueja** | parcial | parcial | bloqueja |
| `posicio_z_estimada` | estació | cap | cap | **bloqueja** si l'interval travessa el bloc | cap | cap | bloqueja |
| `z_reinicia` | estació | cap | cap | bloqueja | cap | cap | bloqueja |
| `gruix_desconegut` | estació | cap | cap | cap (es fa amb el pas) | cap | cap | **bloqueja** |
| `gruix_tall` (> 6 mm) | estació | cap | cap | cap | cap | cap | bloqueja |
| `moviment_entre_estacions` | estació | revisar | revisar | revisar | revisar | revisar | revisar |
| `biaix_n4` | estació | cap | cap | cap | revisar | revisar | cap |
| `talls_oblics` | costat | revisar | revisar | cap | cap | revisar | revisar |
| `truncament` | regió | parcial | parcial | bloqueja | parcial | bloqueja | parcial |
| `mascara_buida` | regió | bloqueja | bloqueja | bloqueja | bloqueja | bloqueja | bloqueja |
| `buits_material` | talls | revisar | revisar | revisar | parcial | revisar | revisar |
| `referencia_greix_absent` | talls | **cap** | cap | cap | parcial | parcial | cap |
| `rang_fisic_ff`, `intercanvi_greix_aigua` | estudi | cap | cap | cap | cap | cap | cap |

- **Talls oblics:** el volum i la fracció de greix no canvien amb l'obliqüitat (es compten vòxels); l'àrea per tall sí, en 1/cos θ.
- **FF:** les dues incidències de FF afecten la PDFF, que no és una mesura de la via T1 per compartiments.
- **Incidència desconeguda:** `revisar` amb `sense_regla=True`.
- **Abast:** una incidència `regio` només afecta aquella regió, i una `costat` (`femur.D`) les regions d'aquell costat. Les de `talls` i `estacio` afecten si el seu rang toca l'interval, i les que no tenen rang afecten tot l'estudi.

## 5. Criteris d'acceptació

| Criteri | Prova (`tests/unit/processing/test_qc_po12.py`, 12 tests) |
|---|---|
| L'orientació invàlida bloqueja l'anàlisi | Afí singular: totes les mesures queden `bloqueja` |
| Un interval amb buits no es presenta com a continu | Buit als talls 10–12: `interval_continu(5, 15)` és fals, el volum queda bloquejat i un interval dins d'una sola estació queda net |
| Sense gruix vàlid es manté la limitació de topografia | `gruix_tall_mm` `None`/`NaN`: topografia bloquejada; àrea, volum i greix sense efecte |
| Una referència de greix invàlida no anul·la l'àrea | Tall sense `greix_subcutani`: greix T1 `parcial` i àrea `cap` |
| La z estimada no permet unir blocs | Interval que travessa el bloc: no continu i volum bloquejat; dins del bloc, net |

## 6. C13 amb només `DIXON_FF`

- `volum`, `grau_t1` i `grau_atrofia` són **fals**: un mapa FF no és una imatge ponderada.
- `topografia` pot ser certa, si el gruix és ≤ 6 mm i no hi ha buits.
- Queden **sense avaluar** (`no_avaluat`):
  - `regio_per_bloc` (D6);
  - `truncament` (no hi ha màscares a la graella T1);
  - `talls_oblics` (no hi ha fèmur);
  - `buits_material` (cal un volum T1 ponderat);
  - `ff_greix_subcutani` (cal la referència de greix subcutani d'una segmentació).
- El biaix N4 no s'hi aplica, perquè els mapes FF no es corregeixen amb N4 (`SEQUENCIES_SENSE_N4`).
- La via per compartiments (pla B) necessita T1 i, per tant, no s'hi pot fer servir.
