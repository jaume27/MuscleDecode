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

**Estat inicial:** Q3 i Q4 obertes i cap pes aprovat (vegeu la secció 7 per a la resposta de treball i MuscleMap). La via muscular de la primera versió continua sent la **importació experta** (`ExpertImportSegmenter`, ruta A amb contorns), i la ruta C (graus) per a la resta.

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

## 7. Resposta de treball a Q3 i Q4 i integració de MuscleMap (`r2/po14-musclemap`)

Els mentors encara no han respost Q3 i Q4. Per poder avançar, l'equip pren aquestes respostes **de treball** (PROPOSTA). Si la resposta oficial és una altra, es revisen.

| Pregunta | Resposta de treball | Per què |
|---|---|---|
| **Q3** · Python i paquets a l'hospital | Windows, **Python 3.12**, **només CPU** (sense GPU), ≥ 16 GB de RAM. Les dependències de `requirements.txt` hi són. `torch` (versió CPU) i `monai` s'instal·len **sense connexió** a partir de paquets aprovats, com a dependències **opcionals** | És la plataforma on ja provem l'aplicació (A2). Suposar que no hi ha GPU és el cas més restrictiu: si n'hi ha, només va més de pressa |
| **Q4** · ANTsPy sense connexió | **No cal.** La N4 pròpia (PO-4) ja cobreix el biaix, i el registre rígid (P9) es pot fer amb scikit-image o scipy | Evita una dependència pesada i amb binaris propis |
| **Q4** · Pesos preentrenats | **MuscleMap**, model de cos sencer (versió 1.4 a Zenodo, codi MuscleMap 2.0). Llicència **MIT**. Els informàtics instal·len els pesos a l'ordinador de l'hospital per un canal autoritzat i n'anoten el SHA-256. **No es descarreguen mai en execució** | Etiqueta un a un els **13 músculs de cuixa** de `labels.py` i 10 dels 12 de cama, per costat, a més del fèmur, la tíbia, el peroné i la ròtula. Accepta T1. Llicència permissiva |

**Per què no TotalSegmentator:**
- Per a les tasques de RM no hem pogut confirmar que etiqueti els músculs individuals de la cuixa.
- Algunes tasques necessiten llicència.
- Depèn de nnU-Net, que treballa amb fitxers.

**Integració** (`muscledecode/processing/segmentation/musclemap.py`):
- `crea_segmentador_musclemap(model_pth, estacions=("cuixa",), hash_esperat=...)` llegeix `<model>.pth` i `<model>.json` locals. Si falten, `MODEL_NO_DISPONIBLE`.
- Calcula el SHA-256 dels pesos. Si no coincideix amb l'esperat, `HASH_PESOS`.
- Valida el JSON (`CONFIG_MODEL`) i en contrasta les etiquetes amb la taula documentada de MuscleMap.
- Retorna un `LabelMapSegmenter`.
- **En memòria:** no fa servir `mm_segment`, que llegeix i escriu NIfTI al disc. Reprodueix la mateixa cadena amb transformacions MONAI sobre un `MetaTensor`:
  1. orientació RAS;
  2. remostreig a `pix_dim` (bilineal);
  3. normalització d'intensitat (`NormalizeIntensity` amb `nonzero`);
  4. retall al primer pla amb marge de 20;
  5. farciment fins a 256×256;
  6. `UNet` amb inferència tall a tall (`SliceInferer` gaussià, solapament 0,9);
  7. inversa sobre els logits, argmax i correspondència de cada classe amb el seu valor d'etiqueta;
  8. component connex més gran per etiqueta.
- Les estructures del model fora de les estacions demanades (tronc, pelvis…) passen a fons, i la traça en diu quantes.
- El **fèmur** del model torna com a referència (`origen_referencies["femur"] = "model"`). El pla B el pot fer servir com a referència externa (PO-10).
- **Lateralitat:** valors acabats en 1 = esquerra, en 2 = dreta. Es comprova contra l'afí (`LATERALITAT_INCONSISTENT`).

**Proves** (`tests/unit/segmentation/test_musclemap_po14.py`, 14 tests; les 2 que necessiten torch i monai s'ometen si no hi són):
- taules d'etiquetes de cuixa i de cama;
- etiquetes canviades rebutjades;
- JSON invàlid;
- fitxers absents, hash erroni i dependència absent;
- mapa d'etiquetes amb els valors de MuscleMap construït a partir del fantoma: màscares idèntiques, fèmur, estructures ignorades i costats girats detectats;
- **de punta a punta** amb una UNet petita aleatòria (pesos `.pth` sintètics al directori temporal de la prova i xarxa bloquejada);
- **geometria de la inversa:** una xarxa falsa marca el teixit brillant d'una sola cuixa, també amb l'eix x invertit a l'afí, i el resultat ha de caure sobre el mateix teixit a la graella original (≥ 97 % dins d'una vora de 2 mm). Si es treu l'orientació de la inversa, la prova falla.

**Executat** amb torch 2.15.0 (CPU), monai 1.6.2 i NumPy 2.5.5, sense canviar cap altra dependència del projecte. Un volum de 6 × 128 × 224 triga uns 3 s amb solapament 0,25 i la xarxa petita. El temps amb els pesos reals i el solapament 0,9 de MuscleMap s'ha de mesurar a l'entorn autoritzat.

**Correcció trobada en executar-ho:** la normalització d'intensitat de MONAI no és invertible i `Compose.inverse` falla en arribar-hi (`Invertd`, a MuscleMap, se la salta). Ara s'inverteixen només les transformacions espacials (orientació, remostreig, retall i farciment), amb les mateixes instàncies.

**Pendent:**
1. **Jordi:** fitxer de dependències opcionals amb `torch` (CPU) i `monai` (≥ 1.4, compatible amb NumPy 2). Sense instal·lar el paquet `scripts` de MuscleMap, que fixa numpy 1.24 i porta la interfície gràfica.
2. **Joan:** clau de configuració amb la ruta del `.pth` i el SHA-256 autoritzat, i opció a la UI per triar MuscleMap quan hi sigui (`SegmentThighs`).
3. **Dins l'entorn autoritzat:**
   - instal·lar els pesos, anotar-ne el hash;
   - mesurar memòria i temps a la CPU amb un volum de mida real;
   - comparar amb contorns experts (`compara_mascares`);
   - registrar-ho a l'EQ-10.
4. **Ruta C:** es manté. MuscleMap no està entrenat en pacients pediàtrics ni en músculs molt infiltrats, i cada màscara porta `revisio_requerida=True`.

### 7.1 A la interfície (`r2/musclemap-ui`)

Feta amb el vistiplau de Joan, propietari d'`app/`, `ui/` i `config/`.

- **Configuració:** secció `musclemap` de `config/default.yaml` (`model`, `sha256`, `dispositiu`, `solapament`). Per defecte, `model: null`: MuscleMap està desactivat i el botó no surt.
- **Botó «Segmentar músculs (MuscleMap)»:**
  - Surt si MuscleMap està configurat i l'estudi no porta contorns experts.
  - Està actiu si hi ha els fitxers del model, `torch` i `monai`. Si no, el text d'ajuda en diu el motiu.
  - Torna a fer l'anàlisi amb `Session.font_contorns = "musclemap"`. **Analitzar** torna a la font experta.
- **Anàlisi:** sense contorns experts i amb MuscleMap demanat, el pas `segmentacio` fa servir MuscleMap sobre la T1 fusionada.
  - Es conserven només els músculs trobats.
  - Si el model no es pot fer servir, el pas queda pendent amb el codi (`MODEL_NO_DISPONIBLE`, `HASH_PESOS`, `DEPENDENCIA_ABSENT`…) i es proposa el pla B com sempre.
  - El model es carrega una vegada i es reutilitza.
  - L'auditoria registra el model, la versió, la llicència i el hash.
- **Traçabilitat:** cada regió de l'empremta porta `segmentacio.font = "preentrenat"` i `revisio_requerida = true`. La llista de músculs es titula «Músculs · MuscleMap (cal revisar-los)».
- **Proves:**
  - `tests/unit/app/test_app_musclemap.py`: configuració, disponibilitat, anàlisi completa amb un segmentador fals, sense model i tancar l'estudi.
  - `tests/unit/ui/test_ui_musclemap.py`: el botó surt o no segons la configuració i els contorns; el clic, el títol i el retorn a **Analitzar**.

### 7.2 Prova amb els pesos reals i configuració local

- **Pesos:** MuscleMap de cos sencer 1.4 (Zenodo 10.5281/zenodo.21929873, MIT). Són un `.pth` de 104.884.148 octets i un `.json`; les MD5 coincideixen amb les de Zenodo. Es guarden **fora del repositori** i no van mai a Git.
- **El `.json` real passa `carrega_config`:**
  - UNet 2D amb canals 64–1024, `LeakyReLU`, normalització d'instància, 114 sortides;
  - `roi_size` 256 × 256 i `pix_dim` [1, 1, −1];
  - 113 etiquetes: 26 músculs de cuixa, fèmur i ròtula com a referències, i la resta s'ignora.
  - La versió es llegeix de `model.version`.
- **Configuració local:** `python -m muscledecode.ui.main --config FITXER`. El fitxer porta només les seccions que canvien, que se superposen clau a clau a `config/default.yaml`. Una secció desconeguda és un error, i el SHA-256 de proveniència cobreix tots dos fitxers.
- **Execució real** (CPU, estudi sintètic `sintetic_07`, 14 talls de 128 × 224):
  - l'anàlisi sencera triga 9,8 s i arriba a `completa`;
  - l'auditoria registra model, versió 1.4, llicència MIT i hash;
  - sobre el fantoma, que és un dibuix esquemàtic i no una cuixa real, MuscleMap gairebé no hi reconeix res: una sola màscara de 3 vòxels.
- **Pendent:**
  - **Qualitat:** només es pot valorar amb imatges reals, dins l'entorn autoritzat.
  - **Mida mínima de màscara:** falta decidir si cal fixar-ne una abans de mesurar.

### 7.3 Temps, memòria i progrés amb imatges grans

En una imatge real, el botó semblava no fer res durant minuts, i el procés va arribar a uns 8 GB. **Causes:**
- **Memòria:** es guardaven els logits de tot el volum: 114 canals en float32.
- **Temps:** el solapament de 0,9 de MuscleMap obliga a passar la xarxa unes 25 vegades per cada tall de 448 × 448.
- **Avís:** la interfície només ho indicava a la barra d'estat.

**Canvis:**

| Canvi | Efecte mesurat (sintètic, pesos reals de MuscleMap) |
|---|---|
| Inferència per blocs de `talls_per_bloc` talls amb `argmax` a cada bloc, i inversa del mapa d'etiquetes al veí més proper (com `Invertd(nearest_interp=True)`) | 16 talls de 256 × 384: 10,1 s i +0,7 GB, abans 15,8 s i +1,6 GB. 4 talls de 448 × 448 a 0,8 mm: +1,0 GB, abans +3,3 GB |
| `dispositiu: auto` (CUDA o Apple MPS si n'hi ha; si no, CPU) | 4 talls de 448 × 448: MPS 10,5 s, CPU 32,1 s. Mateix mapa d'etiquetes, però aquí el model hi veu només fons: no és prova que MPS i CPU coincideixin a les vores |
| `solapament` per defecte 0,5 (PROPOSTA, valor habitual de nnU-Net) en lloc de 0,9 | Unes 6 vegades menys passades per tall |
| Progrés per talls: «segmentacio: MuscleMap, tall k de n» a la barra d'estat i de progrés; el botó diu «MuscleMap treballant…» | — |
| `volum_min_mm3` (PROPOSTA 1000 mm³): les màscares més petites no compten com a múscul | El detall del pas diu quantes se n'han descartat |
| Avís si es troben menys de 6 músculs (`MUSCULS_AVIS`, PROPOSTA): missatge clar i la pestanya «Anàlisi» al davant | — |

**Diferència amb MuscleMap en invertir les etiquetes:**
- MuscleMap inverteix els logits amb interpolació lineal i després fa l'argmax. Aquí s'inverteix directament el mapa d'etiquetes amb el veí més proper.
- Si no cal remostrejar (espaiat d'1 mm), el resultat és **idèntic**.
- Amb una xarxa falsa de quatre classes per bandes d'intensitat, que és un cas amb moltes vores:
  - a 0,8 mm coincideix el 99,5 % dels vòxels (98,5 % del primer pla);
  - a 0,6 mm, el 98,4 % (96,2 % del primer pla).
- Les diferències són només a les vores.

**Pendent per a l'EQ-10:** mesurar amb contorns experts l'efecte del solapament (0,5 contra 0,9) i de la inversa al veí més proper.
