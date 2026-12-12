# R2 · Intensitat relativa del T1, Ĩ (`r2/po3-intensitat-relativa`, PO-3)

> Rol **R2** (Pol). Secció **5.6** del document mestre [PS 2.6], contracte **H1** i tasca **PO-3** de `docs/tasques_equip.md`. Decisió **C5** i compliment de **C6** i **C12** de `docs/provisionals_i_compatibilitat.md`. Apilada sobre `r2/po2-referencies`.

## 1. Visió general i objectiu

El greix T1 de R3 (`fat_t1`) mesura sobre **Ĩ**, una imatge en què 0 és el fons i 1 el greix subcutani del mateix tall:

```text
Ĩ(x) = (I(x) − I_fons) / (I_greix_subcutani − I_fons)        per tall
```

Fins ara R3 feia servir una eina de proves amb les màscares de veritat del fantoma (`tools/synthetic/relativa.py`, P5). Aquesta és la versió de producció, que fa servir les referències de la segmentació (PO-2).

**Decisió C5 (I_fons):** mediana. En magnitud, el fons segueix una distribució Rayleigh/Rician asimètrica, i el ghosting hi afegeix cues llargues: la mediana és robusta a totes dues coses. És també el que fa `relativa.py`, que per tant no cal canviar. Per a I_greix, [PS] diu mediana.

## 2. Flux

```python
from muscledecode.processing.preproc import relative_intensity_t1, relative_intensity_t1_detallat

seg = segmentador.segment(t1_fusionat, context)          # porta "greix_subcutani" i "fons" (PO-2)
rel = relative_intensity_t1(t1_fusionat, seg.referencies)  # ImageVolume nou, float32, només lectura
rel, informe = relative_intensity_t1_detallat(t1_fusionat, seg.referencies)   # + motiu per tall
```

1. Es comprova l'entrada:
   - només T1 (`SEQUENCIA_NO_T1`);
   - mai amb NLM (`ENTRADA_AMB_NLM`, 5.5 i C6);
   - `fons` i `greix_subcutani` a la graella del volum (`REFERENCIA_ABSENT`, `REFERENCIA_INVALIDA`).
2. Per a cada tall: mediana del fons i del greix subcutani (només vòxels finits) i la fórmula de sobre.
3. **Talls sense Ĩ:** el tall queda tot NaN, amb el motiu a l'informe: `SENSE_FONS`, `SENSE_GREIX_SUBCUTANI` o `CONTRAST_INVALID` (I_greix ≤ I_fons).
4. **NaN conservats (C12):** fora del FOV i als buits, Ĩ és NaN, mai 0.
5. **Traçabilitat (C6):** a `transformacions` s'afegeix `t1_relatiu(fons=mediana, greix_subcutani=mediana, n4=si|no, nlm=no, talls_sense_referencia=[…])`. `n4=si` vol dir que l'entrada ja declarava una transformació `n4(…)`.

## 3. Arquitectura i fitxers

```text
muscledecode/processing/preproc/intensity.py   relative_intensity_t1, relative_intensity_t1_detallat, RelativeIntensityError
tests/unit/processing/test_preproc_intensity.py  11 tests
```

## 4. Exemple d'ús

```bash
python -m pytest tests/unit/processing/test_preproc_intensity.py -q
```

## 5. Limitacions i rendiment

- **Validació amb el fantoma:**
  - amb les referències de la veritat, Ĩ és idèntica a la de `relativa.py` (|Δ| ≤ 10⁻⁶);
  - amb les referències automàtiques (PO-2), l'error màxim dins dels músculs és de 0,004 amb biaix radial del 30 %. La **tolerància declarada** és de **0,01**;
  - amb la GMM original per múscul es conserva el límit de 0,005 punts percentuals de diferència en la fracció d'àrea de greix T1.
  - amb D1 (GMM conjunta ancorada amb variància comuna), la prova compara també els mapes binaris. Amb les llavors 0–7, forma 8 × 128 × 224 i sense biaix, van canviar 7 de 145.920 classificacions entre referències automàtiques i conegudes. La diferència màxima de fracció per regió va ser de 0,083 punts arrodonint a l'alça. Per a la regressió del fantoma (llavor 5) es limita el desacord al 0,1 % dels vòxels mesurats de cada regió. És una tolerància de prova sintètica, sense valor clínic.
- **Biaix en el pla:** la referència per tall corregeix el biaix en z, però no el del pla. Per això les mesures han d'anar amb N4 (PO-4).
- **Rendiment:** O(vòxels), un sol recorregut per tall; uns pocs mil·lisegons per a 8 × 128 × 224.
