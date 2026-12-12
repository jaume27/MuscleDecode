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
- **No s'han fet:** `segmentation_confidence` (cal tenir mapes de probabilitat), `edit_contour` i `normalized_z` (9.2 no en fixa la fórmula). Els landmarks són sempre `None`.
- **Connexió a l'app:** `app/usecases/run_analysis.py` (R1) encara porta les anotacions del fantoma amb `mask_to_geometry`. Fer-ho amb `ExpertImportSegmenter` és un canvi a la carpeta de R1, i s'ha de parlar amb el Joan.
- **Rendiment:** 16 màscares i 5 referències a una graella de 6 × 128 × 224 en uns 8 ms.

## Bloquejos

| Què | Per què bloqueja | Què cal | Alternatives |
|---|---|---|---|
| Segmentador automàtic | No se sap quines eines i pesos es poden fer servir a l'hospital, ni si funcionen en memòria | Resposta a Q4 (mentors) | Pla B per compartiments (`CompartmentSegmenter`); segmentació assistida clàssica |
| Contorns experts reals | Sense contorns, la ruta A/C i el Dice no són possibles | Anotacions autoritzades dels mentors | Només fantomes |
| Format d'entrada de les anotacions reals | Aquí s'importen `MuscleMask`; el lector de fitxers d'anotacions (`sources.ExpertAnnotations`) és de R1 i no existeix | Acord R1–R2 sobre el format | — |
| Connexió a `RunAnalysis` | Carpeta de R1 | Parlar-ho amb el Joan | Deixar-ho com està (mateix resultat amb el fantoma) |
