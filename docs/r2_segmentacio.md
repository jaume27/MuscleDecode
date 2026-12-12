# R2 · Segmentació: contracte i importació de contorns experts (`r2/segmentation`)

> Rol **R2 · Preprocessament, QC i segmentació** (Pol). Secció **9.2** del document mestre i tasca 4 de **11.1** («un primer `Segmenter`, pot ser `ExpertImportSegmenter` amb les màscares del fantoma»).
> Només dades sintètiques (fantoma de R3). Res s'escriu al disc.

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
tests/unit/segmentation/test_expert_import.py        22 tests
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
- **No s'han fet:** `segmentation_confidence` (cal tenir mapes de probabilitat) i `normalized_z` (9.2 no en fixa la fórmula). Els landmarks són sempre `None`. `edit_contour`: vegeu PO-6.
- **Connexió a l'app:** `app/usecases/run_analysis.py` (R1) encara porta les anotacions del fantoma amb `mask_to_geometry`. Fer-ho amb `ExpertImportSegmenter` és un canvi a la carpeta de R1, i s'ha de parlar amb el Joan.
- **Rendiment:** 16 màscares i 5 referències a una graella de 6 × 128 × 224 en uns 8 ms.

## Bloquejos

| Què | Per què bloqueja | Què cal | Alternatives |
|---|---|---|---|
| Segmentador automàtic | No se sap quines eines i pesos es poden fer servir a l'hospital, ni si funcionen en memòria | Resposta a Q4 (mentors) | Pla B per compartiments (`CompartmentSegmenter`); segmentació assistida clàssica |
| Contorns experts reals | Sense contorns, la ruta A/C i el Dice no són possibles | Anotacions autoritzades dels mentors | Només fantomes |
| Format d'entrada de les anotacions reals | Aquí s'importen `MuscleMask`; el lector de fitxers d'anotacions (`sources.ExpertAnnotations`) és de R1 i no existeix | Acord R1–R2 sobre el format | — |
| Connexió a `RunAnalysis` | Carpeta de R1 | Parlar-ho amb el Joan | Deixar-ho com està (mateix resultat amb el fantoma) |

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
- **Proves:** 16 tests (`tests/unit/segmentation/test_edit_contour.py`).
