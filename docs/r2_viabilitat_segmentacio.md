# R2 · Viabilitat de la segmentació (`r2/po8-viabilitat`, PO-8)

> Rol **R2** (Pol). Tasca **PO-8** de `docs/tasques_equip.md`, que alimenta la **PO-5** i la pregunta **Q4**.
> Consulta web feta el 12/12/2026. Tot el que diu «a verificar» **no** s'ha pogut confirmar a les fonts, i no s'ha d'entendre com un fet.

## 1. Visió general i objectiu

Abans d'escriure la segmentació automàtica de la cuixa (PO-5) cal saber quines eines es poden fer servir a l'hospital. Les restriccions del projecte són:

- **Sense xarxa:** l'entorn de l'hospital és offline.
- **Res al disc:** cap dada derivada d'imatges (sense temporals, caches ni logs).
- **Cap pes entrenat amb casos** al repositori ni conservat (document mestre, 9.2 i taula de decisions).
- **Domini pediàtric i patològic:** músculs substituïts per greix. Cal validar-ho, no donar-ho per fet.
- **Python a l'hospital desconegut** (Q3).

## 2. Candidats (què diuen les fonts)

| Eina | Què ofereix per a la cuixa | Llicència | Offline | Escriptures al disc | Riscos |
|---|---|---|---|---|---|
| **TotalSegmentator MRI** (`total_mr`) | Tasca oberta amb unes 56 classes en RM. Que hi hagi músculs de la cuixa un per un és **a verificar** a la llista de classes de la versió instal·lada | `total_mr` oberta. El múscul esquelètic és a `tissue_types_mr`, amb llicència (gratuïta per a ús no comercial) | Sí: pesos predescarregats amb `totalseg_download_weights` (es desen a `~/.totalsegmentator`, o a `TOTALSEG_HOME_DIR`) | L'API Python accepta un `Nifti1Image` en memòria. Si l'nnU-Net de dins escriu temporals és **a verificar** | Classes probablement massa gruixudes per a 13 músculs; domini adult |
| **MuscleMap** | Model de cos sencer i model regional de cuixa (`-r thigh`) amb etiquetes D/E per múscul (vasts, recte femoral, adductors, isquiotibials) | Extensió de 3D Slicer amb llicència MIT. La llicència del paquet Python i dels pesos (Zenodo) és **a verificar** | Funciona en local i no envia dades al núvol un cop instal·lat | Treballa amb fitxers (CLI i Slicer). Execució en memòria **a verificar** | Validació pediàtrica i en músculs molt greixosos desconeguda; 1–20 min per estudi en CPU (dada de l'autor) |
| **Dafne** | Models de cuixa i de cama (V-Net modificada) | Codi obert | **No** tal com està: l'aplicació baixa els models del servidor i fa aprenentatge federat | Aplicació d'escriptori | Incompatible amb l'entorn offline sense un mode desconnectat. Una tesi hi troba millor Dice i HD amb xarxes entrenades localment |
| **nnU-Net v2 afinat** | Segmentació fina per estació | Codi obert | Sí | Treballa amb fitxers | Entrenar-lo amb casos xoca amb «no conservar pesos entrenats amb casos» (⚠ PENDENT) |
| **Pla B clàssic per compartiments** | Anterior, medial i posterior a partir del cos, el fèmur i la geometria | Codi propi | Sí | No (tot en memòria) | Les fronteres entre compartiments són aproximades: sempre `revisio_requerida` |
| **Importació de contorns experts** | El que dibuixin els mentors | — | Sí | No | Cal que hi hagi contorns autoritzats (Q9) |

## 3. Proves fetes

- **Contorns experts:** `ExpertImportSegmenter` funciona amb el fantoma. Té 23 tests: lateralitat des de l'afí, pas de graella, font experta i referències automàtiques (PO-2). Si a l'hospital hi ha contorns, la cadena QC → Ĩ → greix T1 ja pot funcionar.
- **Eines preentrenades:** **no s'han instal·lat ni executat aquí.** Caldria baixar PyTorch i els pesos, i això s'ha de fer amb permís i al mateix entorn on s'executaran (Q3, Q4). El que s'ha de mesurar és a la secció 5.

## 4. Decisió per a la PO-5

1. **Ara (sense resposta a Q4):** fer el **pla B per compartiments** com a segmentador automàtic de referència, sense dependències noves, i la infraestructura comuna:
   - confiança (`segmentation_confidence`) i `revisio_requerida`;
   - Dice sobre fantomes;
   - referències obligatòries (`greix_subcutani`, `fons`).

   Totes les màscares del pla B porten `revisio_requerida=True`.
2. **Candidat principal de la ruta A:** **MuscleMap** (etiquetes per múscul de la cuixa i execució local). Abans d'integrar-lo cal la llista de comprovació de la secció 5.
3. **TotalSegmentator MRI:** com a font de referències gruixudes (ossos, landmarks) si la tasca oberta les té. No serveix per al múscul a múscul.
4. **Dafne:** descartada per a l'entorn de l'hospital mentre no tingui un mode offline sense servidor.
5. **Si només hi ha graus (no contorns):** activar la JO-6 (ruta C). **Si no hi ha cap entrada útil:** el Motor 1 no segmenta casos reals, i es declara com a limitació.

## 5. Llista de comprovació abans d'integrar una eina preentrenada (per a Q4)

| # | Comprovació | Com |
|---|---|---|
| 1 | Llicència dels **pesos** (no només del codi) compatible amb l'ús | Fitxer LICENSE i registre de Zenodo |
| 2 | Funciona sense xarxa | Instal·lar en un entorn net desconnectat (EQ-7) |
| 3 | No escriu dades derivades al disc | Executar-la sota el test d'audit hook de `tests/security/`. Si treballa amb fitxers, cal un mode en memòria o un sistema de fitxers en RAM autoritzat |
| 4 | Memòria i temps a l'ordinador de l'hospital | Mesurar-ho amb una sèrie sintètica de mida real (45 × 294 × 448) |
| 5 | Etiquetes que encaixin amb `model/labels.py` | Taula d'equivalència revisada per R4 |
| 6 | Qualitat en el nostre domini | Dice/HD95 per múscul sobre casos autoritzats dins l'entorn (EQ-5), mai pujats |

## Fonts consultades

- TotalSegmentator MRI: [arXiv 2405.19492](https://arxiv.org/abs/2405.19492) · [CHANGELOG (API amb Nifti1Image)](https://www.github.com/wasserth/TotalSegmentator/blob/master/CHANGELOG.md) · [documentació (tasques, llicències, pesos offline)](https://docsearch.algolia.com/mcp/docs/repo/wasserth/totalsegmentator)
- MuscleMap: [web del projecte](https://musclemap.github.io/MuscleMap) · [segmentació i models regionals](https://musclemap.github.io/MuscleMap/muscle-segmentation) · [etiquetes](https://musclemap.github.io/MuscleMap/muscle-anatomy) · [article a PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC11595196) · [extensió de Slicer (MIT, local, temps en CPU)](https://discourse.slicer.org/t/new-extension-musclemap-automated-whole-body-muscle-segmentation/47364)
- Dafne: [arXiv 2302.06352](https://arxiv.org/abs/2302.06352) · [PyPI](https://pypi.org/project/dafne/1.8a4) · [tesi PoliTo (comparació amb xarxes locals)](https://webthesis.biblio.polito.it/34933/1/tesi.pdf)

## 6. PO-14 · Via per múscul individual (`r2/po14-via-muscular`)

**Estat:** Q3 i Q4 continuen obertes i no hi ha cap pes aprovat, de manera que **no s'ha integrat cap model**. La via muscular de la primera versió continua sent la **importació experta** (`ExpertImportSegmenter`, ruta A amb contorns), i la ruta C (graus) per a la resta.

Preparat perquè integrar un model autoritzat sigui injectar-hi la inferència:

| Peça | Què fa |
|---|---|
| `LabelMapSegmenter(inferencia, taula_etiquetes, metadades)` | Crida una funció d'inferència **local** (`data_zyx, geometry → mapa d'etiquetes`) i en fa `MuscleMask` amb `font="preentrenat"`, `revisio_requerida=True` i `confianca=None` |
| Metadades obligatòries | `nom`, `versio`, `llicencia` i `hash_pesos`. Es desen a `SegmentationResult.traca` |
| Taula d'etiquetes | Només músculs de `model/labels.py`. **Rebutja `compartiment_*`**: no es dedueixen músculs individuals dels sectors |
| Lateralitat | Per a cada parell D/E, la D ha de quedar a x RAS més gran. Si no, `LATERALITAT_INCONSISTENT` (model en convenció radiològica o taula girada) |
| `compara_mascares(predites, referencia)` | Dice, HD95 en mm (amb l'espaiat real), desplaçament del centre i intercanvis de lateralitat, contra contorns experts |

**Proves** (`tests/unit/segmentation/test_via_muscular_po14.py`, 10 tests):
- inferència amb un model fals amb la xarxa bloquejada (`socket` prohibit);
- taula girada detectada per l'afí;
- contracte de metadades i etiquetes;
- sortida mal formada;
- comparació amb desplaçament i intercanvi;
- la importació experta rebutja les màscares de compartiments (`FONT_NO_EXPERTA`).

**Quan hi hagi un model autoritzat** (llista de la secció 5):
1. Escriure la funció d'inferència local i la taula d'etiquetes, revisada amb Jordi.
2. Executar-la sota les proves de `tests/security`, sense xarxa ni escriptures.
3. Mesurar memòria i temps amb una sèrie sintètica de mida real.
4. Comparar amb contorns experts autoritzats dins l'entorn amb `compara_mascares`.
