# R2 · Segmentació: contracte i importació de contorns experts (`r2/segmentation`)

> Rol **R2 · Preprocessament, QC i segmentació** (Pol). Secció **9.2** del document mestre i tasca 4 de **11.1** («un primer `Segmenter`, pot ser `ExpertImportSegmenter` amb les màscares del fantoma»).
> Només dades sintètiques (fantoma de R3). Res s'escriu al disc.

## 0. Referències automàtiques (PO-2)

Tot segmentador lliura `referencies["greix_subcutani"]` i `["fons"]` (H1 de `docs/tasques_equip.md`), que necessita Ĩ (5.6). Si el segmentador no les porta, les calcula `referencies_automatiques(vol, masks)` (`segmentation/references.py`):

| Referència | Mètode | Paràmetres |
|---|---|---|
| `cos` | `body_mask`: Otsu + omplert de forats per tall (5.4) | — |
| `fons` | Fora del cos dilatat; només vòxels finits | `marge_cos_px = 3` (PROPOSTA, el mateix que el QC) |
| `greix_subcutani` | Per tall i per cuixa: dins el cos, **fora de l'envolupant convexa de les màscares musculars** i per sobre de l'Otsu del cos del tall; erosió en pla | `erosio_greix_px = 1` (PROPOSTA, analogia amb 5.8), `min_voxels_tall = 20` (PROPOSTA) |

- **Talls sense màscares musculars:** no tenen envolupant, i la referència hi queda buida (Ĩ hi serà NaN). Mai s'inventa.
- **Traçabilitat:** `SegmentationResult.origen_referencies` diu de cada referència si és `"context"` (lliurada) o `"automatica"`.
- **Validació amb el fantoma**, sense biaix i amb biaix lineal i radial del 30 %:
  - ≥ 99 % dels vòxels trobats són greix pur (sense l'erosió, en surt un 97 %: el volum parcial de la pell);
  - es cobreix ≥ 80 % del greix subcutani estricte;
  - la mediana per tall coincideix amb la de la veritat dins de l'1 %;
  - el fons és fons en ≥ 99 % dels vòxels.
- **Limitació:** al fantoma, el greix intermuscular té el mateix senyal que el subcutani i no hi ha fàscia. La part que queda fora de l'envolupant també es compta. Per a Ĩ no hi ha diferència (és el mateix teixit), però en imatges reals cal comprovar-ho.

## 1. Visió general i objectiu

La segmentació produeix **una màscara per múscul i costat** a la graella del volum. Totes les mesures (greix T1, PDFF) es fan dins d'aquestes màscares. Aquesta branca afegeix:

- **El contracte de 9.2:**
  - `SegmentationResult` (`masks`, `referencies`, `landmarks`);
  - el protocol `Segmenter.segment(vol, context)`;
  - `SegmentationError` amb codis estables.
- **`Landmarks`** (`processing/preproc/landmarks.py`): el contenidor de 9.2, de moment sempre buit (`None`).
- **`ExpertImportSegmenter`:** no segmenta res. Porta al volum els contorns que ja ha dibuixat un expert (rutes A i C, o el fantoma a les proves) i comprova que es poden fer servir. Amb ell, la cadena QC → quantificació → fingerprint pot funcionar sense esperar el segmentador automàtic.

## 2. Flux

```python
from muscledecode.processing.segmentation import ExpertImportSegmenter

seg = ExpertImportSegmenter().segment(fused.volume, {
    "anotacions": anotacions,                  # {id_regio: MuscleMask}, font="expert", qualsevol geometria
    "referencies": refs,                       # opcional: {"femur": bool (z, y, x), ...}
    "geometria_referencies": geometria_refs,   # obligatòria si hi ha referències
})
qc = run_qc(series, vols, fused, seg.masks, referencies=seg.referencies)
```

1. **Validació de cada anotació:**
   - ha de ser una `MuscleMask` 3D;
   - la clau ha de ser `muscle.id_regio`;
   - `font="expert"`;
   - `etiqueta_mascara` única.
2. **Lateralitat des de l'afí:** si hi ha els dos costats d'un múscul, el centre de `.D` ha de tenir una x RAS+ més gran (dreta del pacient) que el de `.E`. Si no, el cas s'atura amb `LATERALITAT_INCOHERENT`; les etiquetes mai s'intercanvien en silenci.
3. **Pas a la graella del volum** amb `mask_to_geometry` (veí més proper, per coordenades físiques). Les referències fan el mateix camí amb `resample_nearest`. El resultat és de només lectura.
4. **Landmarks:** `Landmarks()`, amb tots els camps a `None`.

| Codi | Quan |
|---|---|
| `SENSE_ANOTACIONS` | No hi ha contorns per importar |
| `MASCARA_INVALIDA` | No és una `MuscleMask` o no és 3D |
| `CLAU_INCOHERENT` | La clau no és l'`id_regio` de la màscara |
| `FONT_NO_EXPERTA` | `font` diferent d'`"expert"` (model, assistit, corregit pel metge) |
| `ETIQUETA_DUPLICADA` | Dues màscares amb la mateixa `etiqueta_mascara` |
| `LATERALITAT_INCOHERENT` | `.D` no és a la dreta de `.E` segons l'afí |
| `REFERENCIA_INVALIDA` | Referències sense `geometria_referencies` o no 3D |
| `VOLUM_INVALID` | El volum no és 3D |

## 3. Arquitectura i fitxers

```text
muscledecode/processing/preproc/landmarks.py        Landmarks (9.2), sense càlcul
muscledecode/processing/segmentation/
  base.py             SegmentationResult, Segmenter (Protocol), SegmentationError
  expert_import.py    ExpertImportSegmenter
tests/unit/segmentation/test_expert_import.py        23 tests
tests/unit/segmentation/test_references.py           12 tests (PO-2)
muscledecode/processing/segmentation/references.py   referencies_automatiques (PO-2)
tests/unit/processing/test_r2_safety.py              + la segmentació sota l'audit hook
tests/unit/processing/r2_helpers.py                  sense tornada a la còpia provisional dels tipus (P1)
```

La segmentació importa només `muscledecode.model` i `processing.preproc`: ni `io`, ni `app`, ni `ui`, ni `tools` (hi ha un test que ho comprova). Els tipus vénen directament de `muscledecode.model.types`, sense `try/except`. Si hi falta un nom, ha de fallar fort (punt C1).

## 4. Exemple d'ús

```bash
python -m pytest tests/unit/segmentation tests/unit/processing -q
```

```python
from tools.synthetic import make_phantom
from muscledecode.processing.segmentation import ExpertImportSegmenter

img, masks, veritat = make_phantom(seed=0, shape=(6, 128, 224))
r = ExpertImportSegmenter().segment(img, {"anotacions": masks, "referencies": veritat["referencies"],
                                          "geometria_referencies": img.geometry})
print(len(r.masks), sorted(r.referencies))   # 16 ['cos', 'femur', 'fons', 'greix_intermuscular', 'greix_subcutani']
```

## 5. Limitacions i rendiment

- **No hi ha segmentació automàtica.** Amb casos reals, aquest segmentador només serveix si un expert ha dibuixat els contorns abans; avui no n'hi ha cap (secció de dades del document mestre). `PretrainedSegmenter`, `AssistedSegmenter` i `CompartmentSegmenter` depenen de la pregunta **Q4** (ANTsPy offline, pesos de TotalSegmentator o MuscleMap).
- **Màscara fora del volum:** si un contorn cau fora de la cobertura del volum, es lliura buit i amb el seu `estat`. No es descarta, i la quantificació el marca com a no avaluable (`MASCARA_INSUFICIENT`).
- **Solapaments:** no es comprova si dos contorns experts se solapen. El pas pel veí més proper no en crea cap de nou (hi ha un test que ho comprova).
- **Confiança:** `segmentation_confidence` necessita mapes de probabilitat (PO-5). Queda pendent `normalized_z` (9.2 no en fixa la fórmula). Els landmarks són sempre `None`. `edit_contour`: vegeu PO-6.
- **Connexió a l'app:** `app/usecases/run_analysis.py` (R1) encara porta les anotacions del fantoma amb `mask_to_geometry`. Fer-ho amb `ExpertImportSegmenter` és un canvi a la carpeta de R1, i s'ha de parlar amb el Joan.
- **Rendiment:** 16 màscares i 5 referències a una graella de 6 × 128 × 224 en uns 8 ms.

## Bloquejos

| Què | Per què bloqueja | Què cal | Alternatives |
|---|---|---|---|
| Segmentador automàtic | No se sap quines eines i pesos es poden fer servir a l'hospital, ni si funcionen en memòria | Resposta a Q4 (mentors) | Pla B per compartiments (`CompartmentSegmenter`); segmentació assistida clàssica |
| Contorns experts reals | Sense contorns, la ruta A/C i el Dice no són possibles | Anotacions autoritzades dels mentors | Només fantomes |
| Format d'entrada de les anotacions reals | Aquí s'importen `MuscleMask`; el lector de fitxers d'anotacions (`sources.ExpertAnnotations`) és de R1 i no existeix | Acord R1–R2 sobre el format | — |
| Connexió a `RunAnalysis` | Carpeta de R1 | Parlar-ho amb el Joan | Deixar-ho com està (mateix resultat amb el fantoma) |

## PO-5 · Pla B per compartiments i confiança (`r2/po5-compartiments`)

El segmentador només admet T1. Qualsevol altra seqüència retorna l'error `SEQUENCIA_NO_T1` abans de calcular les màscares.

Apilada sobre `r2/po2-referencies`. Segons la PO-8 (`docs/r2_viabilitat_segmentacio.md`), la ruta A (models preentrenats) està bloquejada per Q4. Mentrestant, el segmentador automàtic disponible és el **pla B** del document mestre (9.2 [RD]).

### `CompartmentSegmenter` (`segmentation/compartments.py`)

Cuixa T1, per tall i per cuixa, tot en memòria i sense dependències noves:

1. **Cuixes:** els dos components més grans de `body_mask`. La lateralitat es treu sempre de l'afí, i un test ho comprova amb columnes invertides.
2. **Fèmur:** medul·la brillant tancada, que no toca la pell, amb una cortical fosca al voltant; després es dilata la gruixària de la cortical. Dice amb la veritat: ≥ 0,97.
3. **Envolupant muscular:** la cuixa sense el greix subcutani. El gruix del subcutani es mesura en 180 raigs des del fèmur (el tram brillant que comença a la pell) i se'n pren el **quantil 25 en una finestra circular de ≈ 120°**. A això s'hi afegeix l'envolupant convexa del teixit fosc (components ≥ 50 mm²). Un múscul greixós **no** s'esborra (9.2).
4. **Sectors** al voltant del fèmur, amb l'angle mesurat des de l'eix anterior cap a medial: anterior [−105°, 90°), medial [90°, 160°) i posterior la resta. Les fronteres segueixen aproximadament els septes, que surten de la línia aspra.

Sortida: 6 `MuscleMask` (`cuixa.compartiment_{anterior,medial,posterior}.{D,E}`) amb `font="compartiments"`, `confianca=None` i **sempre `revisio_requerida=True`**. Referències: `femur` més les automàtiques de la PO-2. Els talls que no s'han pogut segmentar es llisten a `SegmentationResult.talls_sense_segmentacio` amb el motiu (`SENSE_COS`, `UNA_SOLA_CUIXA`, `SENSE_FEMUR`, `SENSE_ENVOLUPANT`, `CUIXA_SENSE_CONTRAST`). El detall per regió i costat és a `omissions` (PO-9). Errors: `VOLUM_INVALID`, `ESTACIO_NO_SUPORTADA` (només cuixa) i `SENSE_COMPARTIMENTS`.

Tots els paràmetres de `DEFAULT_COMPARTMENT_PARAMS` són **PROPOSTA**.

**Resultats al fantoma** (seed 7, 6 × 128 × 224):

| Mètrica | Valor |
|---|---|
| Fracció de cada múscul dins el seu compartiment i costat (pitjor múscul) | 0,92 (també amb el vast lateral i l'adductor major al 90 % de greix) |
| Greix subcutani de veritat dins els compartiments | 0 % |
| Dice per compartiment (contra la unió dels músculs del compartiment) | 0,47–0,59 |
| Dice del fèmur | 0,97–0,98 |

El Dice és baix **perquè l'envolupant inclou el greix intermuscular**. Al fantoma aquest greix fa uns 8 mm entre els músculs i la fàscia, i no hi ha fàscia visible que el separi del múscul greixós. Per això la fracció de greix per compartiment queda per sobre de la d'un múscul i **no es pot comparar** amb la fracció per múscul.

Proves de mutació:
- sense l'envolupant convexa, 2 tests fallen;
- amb un quantil alt en lloc del 25, 3 tests fallen (els músculs greixosos perden cobertura).

### `segmentation_confidence` (`segmentation/confidence.py`)

`segmentation_confidence(prob_maps, mask, plausibilitat) -> (confianca, dice_plecs)`, tal com fixa 9.2:

- **Probabilitat mitjana** dins la màscara, sobre tots els plecs. El mirall D/E, amb l'etiqueta intercanviada, és un plec més.
- **Dice entre plecs:** mitjana dels parells, binaritzats a 0,5 (PROPOSTA).
- **Plausibilitat:** `plausibilitat_mascara` en calcula la connectivitat (fracció al component 3D més gran) i la ràtio D/E (volum menor / volum major), totes dues PROPOSTA. El volum relatiu a la longitud de l'os queda a `None`, perquè no hi ha cap rang de referència i no s'inventa.
- **Combinació: el mínim** (PROPOSTA; cap font no en fixa els pesos). `requereix_revisio(c)` és `c is None or c < 0,7` (9.2).

El pla B no produeix mapes de probabilitat, així que les seves màscares tenen `confianca=None`. La funció queda a punt per a la ruta A.

### Pendents i bloquejos

- **Identificadors:** `compartiment_*` no són a `model/labels.py`. `validate_fingerprint` (`is_known_muscle`) rebutjaria aquestes regions. Cal una PR al propietari de `model/` per afegir-los, o decidir que el pla B només alimenta la revisió i no el fingerprint.
- **Cas real:** segmentar la cuixa T1 d'un cas real s'ha de fer dins l'entorn autoritzat (EQ-5 i JO-3), no aquí.
- **Ruta A:** pendent de Q4. Cal passar la llista de comprovació de la PO-8 abans d'integrar MuscleMap o qualsevol model preentrenat.

## PO-6 · Corregir un contorn (`r2/po6-editar-contorn`)

Flux 10.4: `SliceViewer` → `ReviewPresenter.editContour()` → `EditContour` (R1) → **`segmentation.edit_contour` (R2)** → quantificació (R3) → … La funció és a `muscledecode/processing/segmentation/edit.py`.

```python
from muscledecode.processing.segmentation import edit_contour, apply_contour_correction

nova = edit_contour(mask, tall_index, poligon_px)            # poligon_px: (n, 2) en (fila, columna) de data[tall_index]
nova = apply_contour_correction(mask, {3: p3, 4: p4})        # «polígon per tall» (ReviewDecision.correccio), tot o res
```

- **Sempre una màscara nova:** l'original no es toca, perquè la revisió i l'auditoria guarden totes dues. Porta `font="corregit_metge"`, `confianca=None`, `dice_plecs=None` i `revisio_requerida=False`, i conserva el múscul, l'etiqueta, la geometria i la seqüència base.
- **El tall es substitueix** pel polígon omplert, amb la vora inclosa. Els vèrtexs poden ser fraccionaris. Un polígon buit (`(0, 2)`) esborra el múscul d'aquell tall. Si la màscara queda buida del tot, passa a `estat="no_identificable"`.
- **Coordenades:** els vèrtexs són índexs de l'array (`fila`, `columna`). Convertir clics de pantalla a índexs (inversions radiològiques del visor) és feina de la UI.
- **Errors** (`ContourEditError.codi`): `POLIGON_INVALID` (menys de 3 vèrtexs, forma incorrecta o no finits), `POLIGON_FORA_DEL_TALL`, `POLIGON_BUIT` (vèrtexs alineats), `TALL_FORA_DE_RANG`, `MASCARA_INVALIDA` i `CORRECCIO_BUIDA`.
- **Sense control de solapaments:** si el polígon trepitja un altre múscul, és decisió del metge.
- **Proves:** casos de correcció i rebuig de polígons mal formats (`tests/unit/segmentation/test_edit_contour.py`).

## PO-9 · Cobertura i referències per regió (`r2/po9-cobertura`, contracte C1)

### Què lliura ara `SegmentationResult`

| Camp | Contingut |
|---|---|
| `masks` | Una `MuscleMask` per regió, a la graella `geometry` |
| `referencies` + `origen_referencies` | `cos`, `fons`, `greix_subcutani` i `femur` (pla B), a la **mateixa graella**, amb l'origen `automatica` o `context` |
| `geometry` | Graella de les màscares i de les referències (nou) |
| `interval` | `(primer, últim)` inclusiu en índexs del volum de treball complet, si el resultat ve d'un retall (nou) |
| `omissions` | `{id_regio: {tall: motiu}}`: regions i talls **no avaluats**. Una regió avaluada amb àrea 0 és un zero mesurat i no hi surt (nou) |
| `omissions_costat(lat)` | Talls on cap regió d'aquell costat no s'ha avaluat |
| `talls_sense_segmentacio` | Es manté igual: resum per tall amb els codis que ja coneix la UI |

### Motius per costat (pla B)

| Codi | Quan |
|---|---|
| `SENSE_COS` | Al tall no hi ha cap cuixa |
| `COSTAT_ABSENT` | Només es veu una cuixa i s'ha atribuït a l'altre costat |
| `LATERALITAT_INCERTA` | Una sola cuixa (o les dues unides en un sol component) i no se'n pot atribuir el costat. No s'endevina |
| `CUIXA_SENSE_CONTRAST` | La classe minoritària d'Otsu fa < 1 % de la cuixa (no hi ha greix i múscul) |
| `SENSE_FEMUR` | No s'ha trobat la medul·la tancada amb cortical fosca |
| `SENSE_ENVOLUPANT` | Massa pocs raigs vàlids per delimitar el greix subcutani |

**Atribució d'una cuixa sola.** Es compara amb la posició de les cuixes als talls del mateix volum on se'n veuen dues (la mediana de cada costat). Es dona el costat si la cuixa és a menys d'un terç de la separació entre les dues referències i la seva àrea no supera 1,5 vegades la d'una cuixa. Si cap tall té dues cuixes, o la cuixa és més gran (possiblement les dues juntes), es declara `LATERALITAT_INCERTA`. Els dos llindars són PROPOSTA. El costat **no** es dedueix del signe de x: un pacient descentrat donaria un costat equivocat.

### Retall i reinserció (`segmentation/interval.py`)

```python
crop = retalla_interval(vol, primer, ultim)            # vista de només lectura; l'afí es desplaça al llarg de z
res  = CompartmentSegmenter().segment(crop, {})
full = reinsereix_resultat(res, vol, primer)           # màscares, referències i omissions a la graella completa
```

- El vòxel `(i, j, k)` del retall i el `(i, j, k + primer)` del volum complet són el mateix punt RAS.
- Fora de l'interval, les màscares i les referències són `False` (no calculat, que no vol dir absent).
- Errors: `INTERVAL_INVALID`, i `GEOMETRIA_INCOMPATIBLE` si l'afí del resultat no correspon a l'origen indicat.

### Proves (`tests/unit/segmentation/test_cobertura_po9.py`, 10 tests)

- Sense la cuixa dreta als talls 1–2: la dreta té `COSTAT_ABSENT` i l'esquerra conserva els contorns (≤ 1 % de vòxels diferents).
- Sense la dreta en 5 de 6 talls: es continua atribuint pel tall que té les dues cuixes.
- Sense la dreta en tots els talls: `LATERALITAT_INCERTA`.
- Cuixes unides per un pont: `LATERALITAT_INCERTA`.
- Motius diferents per costat en un mateix tall.
- Retall 2–4: l'afí, les màscares i les referències coincideixen amb la segmentació del volum sencer, i les omissions queden desplaçades.

### Integració pendent (fitxers d'altres rols; no els he tocat)

- **Joan · `app/usecases/segment_thighs.py`:** substituir el retall i la reinserció manuals per `retalla_interval` i `reinsereix_resultat`. Així `ThighPreview` conserva `referencies`, `geometry`, `interval` i `omissions` (avui les perd).
- **Joan · `ui/presenters/review.py`:** afegir els textos de `COSTAT_ABSENT` («només es veu l'altra cuixa») i `LATERALITAT_INCERTA` («no es pot atribuir el costat»), i mostrar les omissions per costat.
- **Jaume:** les referències arriben a la graella del volum complet amb `geometry` i `origen_referencies`, a punt per a `relative_intensity_t1_detallat` (JA-13).

## PO-11 · Correcció segura i regeneració de referències (`r2/po11-correccio`)

Apilada sobre `r2/po9-cobertura`. Protocol per a JO-11 (editor del visor) i JO-12 (recàlcul):

```python
from muscledecode.processing.segmentation import aplica_correccio

c = aplica_correccio(res, vol, "cuixa.compartiment_anterior.D", {tall: poligon_fila_columna})
if c.acceptada:
    res = c.resultat            # versió nova (c.versio); l'original no es toca
    recalcula(c.dependencies)   # {"area": …, "asimetria": …, "greix_t1": …, "talls_referencies": …}
else:
    mostra(c.motiu, c.solapaments)   # "SOLAPAMENT" i {id_regio: vòxels}: res no ha canviat
```

| Situació | Resultat |
|---|---|
| Polígon vàlid sense solapament | `acceptada=True`, `versio + 1`, màscara amb `font="corregit_metge"` i omissions de la regió eliminades als talls corregits |
| Solapament amb una altra regió | `acceptada=False`, `motiu="SOLAPAMENT"`, `solapaments` per regió. Retorna el **mateix** resultat: ni versió ni referències canvien |
| Polígon en forma de 8 | `ContourEditError("POLIGON_AUTOINTERSECAT")` |
| Vèrtexs fora de la imatge, < 3 vèrtexs, no finits | Codis de la PO-6 (`POLIGON_FORA_DEL_TALL`, `POLIGON_INVALID`) |
| Tall fora de `res.interval` | `TALL_FORA_INTERVAL`: cap contorn fora de l'interval (C1) |
| Volum d'una altra graella | `GEOMETRIA_INCOMPATIBLE` |
| Esborrar tots els talls | Màscara `no_identificable` (acceptada, versió nova) |

**Referències.** Als talls corregits es recalcula `greix_subcutani`, que depèn de l'envolupant dels músculs, si és d'origen `automatica`. Les del context, i `cos`, `fons` i `femur`, es conserven tal com eren (el mateix objecte). Fora de l'interval continuen sense calcular.

**Dependències:**
- `area`: la regió.
- `asimetria`: la regió i la seva parella D/E.
- `greix_t1`: totes les regions amb contorn als talls on ha canviat `greix_subcutani`, perquè la seva intensitat relativa en depèn. Si no ha canviat, només la regió.
- `talls_referencies`: els talls on ha canviat `greix_subcutani`.

**Proves:** 11 tests (`tests/unit/segmentation/test_correccio_po11.py`). Si es treu la regeneració de referències, el test corresponent falla.

**Integració pendent (Joan):** cridar `aplica_correccio` des de l'editor (JO-11). Conservar `c.resultat` i la seva `versio` a la sessió, i passar `c.dependencies` al recàlcul (JO-12, C4).
