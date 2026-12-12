# MuscleDecode — Provisionals, coses a arreglar i compatibilitat

> **Data:** 12/12/2026, després de fusionar `r3/fat-t1`. **Autor:** Jaume (R3), amb Claude.
> **Per a qui:** els quatre membres de l'equip i els seus assistents d'IA.
> **Complementa:** `MuscleDecode_Document_mestre_equip.md` (contractes i fórmules) i `MuscleDecode_Git_branques.md` (flux de Git).
>
> **Si ets un assistent d'IA:** abans de tocar un fitxer que surt en aquest document, llegeix-ne la fila. No treguis cap element provisional sense fer el que diu la columna «Com es treu». Si resols alguna cosa, actualitza aquest document en la mateixa PR.

Identificadors: **P** = provisional, **A** = a arreglar, **C** = compatibilitat entre peces, **V** = valor sense font, **D** = decisió pendent de l'equip, **Q** = pregunta pendent a fora de l'equip.

---

## 0. Estat del repositori

### 0.1 Què hi ha a `main`

| Peça | Carpeta | Autor | Estat |
|---|---|---|---|
| Fantoma sintètic de cuixa T1 (v0.3) | `tools/synthetic/` | R3 · Jaume | Fet. Músculs amb extensió en z, veritat completa |
| Ĩ dels fantomes (només per a proves) | `tools/synthetic/relativa.py` | R3 | Provisional (P5) |
| Comparació de mètodes de greix T1 | `tools/synthetic/comparacio_greix_t1.py` | R3 | Fet (només imprimeix agregats) |
| Fusió d'estacions, màscara de cos | `muscledecode/processing/preproc/` | R2 · Pol | Fet, sense registre rígid ni N4 |
| Pas de màscares entre graelles (veí més proper) | `preproc/registration.py` | R2 | Fet |
| Control de qualitat (QC) | `muscledecode/processing/qc/` | R2 | Fet en part: 3 comprovacions no implementades |
| Greix en T1 (GMM + comparadors) | `muscledecode/processing/quantification/` | R3 | Fet, amb provisionals (P2–P4) |
| Documentació R2 | `docs/r2_fusio_estacions_qc.md` | R2 | Fet (vegeu A7) |

### 0.2 Què NO hi ha encara

| Peça | Rol | Per què importa |
|---|---|---|
| Tipus de `model` (`muscledecode/model/types.py`) | R4 · Jordi | Tothom treballa amb una còpia provisional (P1) |
| `pyproject.toml`, dependències, GitHub Action | R4 · Jordi | Sense això, `pytest` sol no funciona (A1) |
| Lectura DICOM (`io.read_study`) | R1 · Joan | Sense això no es pot provar res amb dades reals |
| `app`, `ui`, `tests/security/` | R1 · Joan | Sense app no hi ha prototip; sense test de seguretat, la regla 5 del flux de Git no es compleix |
| N4, Ĩ, segmentació | R2 · Pol | Ĩ és l'entrada del greix T1 de R3 |
| Escales (Mercuri…), distribució, volum, asimetria | R3 · Jaume | Següents tasques de R3 |
| Fingerprint, Motor 2, revisió, informe | R4 · Jordi | Final de la cadena |

### 0.3 Tests

- **442 tests** (fantoma 226, R2 58, quantificació 158), tots en verd a Linux amb Python 3.10, NumPy 2.2.6, SciPy 1.15.3 i scikit-image 0.25.2. Inclou 3 tests d'integració R2 + R3.
- S'han d'executar amb **`python -m pytest`** des de l'arrel del repo. Amb `pytest` sol fallen (A1).
- Sense scikit-learn, 2 tests se salten (comparació de la GMM pròpia amb scikit-learn).

---

## 1. Coses provisionals (P)

Coses que funcionen però que s'han de substituir quan arribi una peça o una informació.

| ID | Què | On | Per què és provisional | Qui ho resol | Com es treu | Risc si s'oblida |
|---|---|---|---|---|---|---|
| **P1** | Còpia dels tipus de `model` (seccions 8.1–8.4: `Geometry`, `SeriesInfo`, `ImageVolume`, `MuscleId`, `MuscleMask`, `Estat`, `MotiuNoAvaluable`, `Mesura`) | `tools/synthetic/_model_stub.py` | `r4/model-types` no existeix | Jordi crea `model`; Jaume i Pol netegen | 1) El Jordi publica `muscledecode/model/types.py` amb **els mateixos noms de camps** (o avisa). 2) S'esborra `_model_stub.py`. 3) Es treuen els `try/except ImportError` de `tools/synthetic/phantom.py`, `quantification/_types.py`, `tests/unit/processing/r2_helpers.py` i `tests/unit/quantification/r3_quant_helpers.py`. | **Alt.** Vegeu C1: si el `model` real no té algun nom, el `try/except` torna en silenci al stub i es barregen dos jocs de tipus |
| **P2** | El codi de producció importa de `tools/` | `muscledecode/processing/quantification/_types.py` | Conseqüència de P1 | Jaume | Quan es tregui P1, deixar només `from muscledecode.model.types import …`. El test `test_codi_de_produccio_no_importa_eines_de_proves_excepte_el_stub_provisional` s'ha d'endurir (cap import de `tools.`) | Mitjà: viola les regles de capes (7.1) i `tools/` no hauria d'anar a l'hospital |
| **P3** | 4 codis `no_avaluable` inventats: `MASCARA_NO_IDENTIFICABLE`, `MASCARA_INSUFICIENT`, `VALORS_NO_FINITS`, `DISTRIBUCIO_UNIMODAL` | `quantification/_codis.py` | L'esquema JSON de [PS] (12 codis) no el tenim; la secció 8.1 només en té 5 | Pol passa l'esquema; Jaume substitueix | Mapar cada codi a un de l'esquema, o afegir-lo a l'esquema amb acord de l'equip. Esborrar `_codis.py`. Actualitzar `test_codis_provisionals_son_strings_estables` | **Alt:** un validador jsonschema estricte rebutjarà el fingerprint (és intencionat, perquè no passi desapercebut) |
| **P4** | Definició de focus: components connexos 2D per tall, connectivitat 8, `n_focus` = total de tots els talls, `focus_max_mm2` = el més gran | `quantification/fat_t1.py` (`_focus`) | [PS] només dona els noms `n_focus` i `focus_max_mm2` en un exemple | Pol confirma la definició de [PS] | Canviar `_focus` i el text de `params_focus["definicio"]`. Ajustar `test_focus_*` | Mitjà: el valor canvia molt segons la definició |
| **P5** | Ĩ calculada amb les màscares de veritat del fantoma; I_fons = mediana del fons del tall | `tools/synthetic/relativa.py` | La normalització de producció (5.6) és de R2 i encara no existeix | Pol fa `relative_intensity_t1` | Quan existeixi, els tests de R3 la poden fer servir amb les referències de la segmentació. `relativa.py` es pot quedar com a eina de proves | Baix (només afecta proves). Vegeu C5 sobre mitjana/mediana del fons |
| **P6** | `ResultatGreixT1` en lloc de `dict[str, Mesura]` | `quantification/fat_t1.py` | Calia retornar el mapa de probabilitat (en memòria), el retall i la fracció per tall | Jordi (fingerprint) | O s'accepta `ResultatGreixT1` (les mesures són a `.mesures`), o es canvia la proposta de 9.3. Decidir-ho abans d'escriure `build_fingerprint` | Mitjà: el fingerprint espera un `dict` |
| **P7** | Configuració per defecte de la GMM = lectura literal de [PS] (per múscul, sense ancoratge, variàncies lliures) | `quantification/fat_t1.py` | Als fantomes és la pitjor opció (fins a 20 punts d'error). Vegeu D1 | Equip | Canviar els valors per defecte de `fat_t1` i `fat_t1_tots` quan es decideixi D1 | **Alt** si algú crida `fat_t1` sense opcions |
| **P8** | Màscares sintètiques amb `font="expert"` | `tools/synthetic/phantom.py` | `FontMascara` no té cap valor «sintètic» | Jordi (contracte) | Si s'afegeix `"sintetic"` a `FontMascara`, canviar-ho al fantoma | Baix, però l'informe podria dir «contorn expert» d'un fantoma |
| **P9** | Registre rígid entre estacions: només es detecta el moviment (correlació de fase), no es corregeix | `preproc/stations.py`, `preproc/registration.py` | ANTsPy no està autoritzat a l'entorn offline (Q4) | Pol, quan hi hagi resposta | Implementar `register_rigid` | Mitjà: contorns desplaçats al solapament (QC ho marca) |
| **P10** | Reformatació perpendicular a l'os no implementada; els talls oblics només es marquen | `qc/report.py` | Amb 8,4 mm entre talls no és fiable sense criteri | Pol + equip (D6) | Implementar-la o descartar-la explícitament | Mitjà: àrees sobreestimades en contractures |
| **P11** | 3 comprovacions de QC no fetes: buits de material, biaix N4 > 30 %, regió anatòmica per bloc | `qc/report.py` (`_NOT_IMPLEMENTED`) | Llindars o mètode no definits a cap font | Pol (V2, D6) | Implementar-les quan hi hagi definició; ara surten a `no_avaluat` | Baix: queden declarades |
| **P12** | Volums amb `z_reinicia` (col6, sma) rebutjats per la fusió (`Z_REINICIA`) | `preproc/stations.py` | Ho ha de resoldre `io` (R1) encadenant els blocs | Joan | Quan `io` encadeni els blocs i posi `z_reinicia=False`, la fusió els accepta sense canvis | **Alt per a dades reals:** 2 casos de desenvolupament no es poden fusionar |
| **P13** | Ghosting mesurat a la pitjor direcció | `qc/report.py` | `SeriesInfo` no porta la direcció de codificació de fase (C7) | Joan + Jordi | Afegir el camp a `SeriesInfo` i passar `phase_axis` | Baix |

---

## 2. Coses a arreglar (A)

Coses que falten o que estan malament, encara que ara no fallin.

| ID | Problema | Efecte | Qui | Com s'arregla |
|---|---|---|---|---|
| **A1** | No hi ha `pyproject.toml` | `pytest` sol no troba `tools` ni `muscledecode`. Només funciona `python -m pytest` des de l'arrel. La GitHub Action fallaria | Jordi (esquelet) | `pyproject.toml` amb `[tool.pytest.ini_options]` `pythonpath = ["."]` i `testpaths = ["tests"]`, i el paquet declarat |
| **A2** | No hi ha llista de dependències | Cadascú instal·la a mà; versions diferents de les de l'hospital | Jordi | Dependències mínimes avui: `numpy`, `scipy`, `scikit-image` (R2: Otsu, finestres, correlació de fase; R3: Otsu). Per als tests: `pytest`; opcional `scikit-learn`. Fixar versions quan se sàpiga quin Python hi ha a l'hospital (Q3) |
| **A3** | No hi ha GitHub Action | La regla 5 del flux de Git («tests a cada PR») no es compleix | Jordi | Workflow amb `python -m pytest` sobre Linux i, si pot ser, Windows (en Jaume treballa a Windows) |
| **A4** | No hi ha `tests/security/` ni hook de pre-commit | Seguretat: cap test global de «no s'escriu res» ni bloqueig de `.dcm`/`.nii*` | Joan | Test de no escriptura de tota la cadena (com els de `test_r2_safety.py` i `test_fat_t1_seguretat.py`, però per a l'app) i hook de pre-commit (vegeu `MuscleDecode_Git_branques.md`) |
| **A5** | El primer commit de `main` no va ser l'esquelet del Jordi | El document de branques diu que l'esquelet havia d'anar primer; ara cada branca crea els seus `__init__.py` | Jordi | Quan pugi l'esquelet, fer `git pull` abans; `muscledecode/__init__.py` i `muscledecode/processing/__init__.py` ja existeixen (buits) i **no s'han de tornar a crear** (conflicte add/add) |
| **A6** | La còpia del document mestre al projecte de Claude està desactualitzada | Hi surten els rols «per assignar» i no hi ha els noms | Jaume | Tornar a pujar el document mestre (l'última pujada va fallar per mida) |
| **A7** | `docs/r2_fusio_estacions_qc.md` diu que R2 està apilada sobre `r3/synthetic-phantom`, que «encara no és a `main`» | Informació obsoleta | Pol | Treure la línia |
| **A8** | El `README.md` de l'arrel està en anglès i és d'una sola línia | La resta de documentació és en català; no explica com executar res | Equip | Decidir idioma; afegir instal·lació i `python -m pytest` |
| **A9** | El document de branques diu `git pull --rebase`; a la pràctica s'ha fet `merge` | Inconsistència | Jaume | Afegir-hi que, si la branca ja és a GitHub, es fa `git merge origin/main` (sense `push --force`) |
| **A10** | Les branques ja fusionades queden a GitHub (`r2/fuse-qc`) | Soroll | Cadascú | «Delete branch» a la PR i `git fetch --prune` |

---

## 3. Problemes de compatibilitat entre peces (C)

| ID | Entre | Problema | Proposta |
|---|---|---|---|
| **C1** | Tothom ↔ `model` (R4) | Els `try/except ImportError` canvien **tot** el joc de tipus al stub si falta **un sol** nom a `muscledecode.model.types`. Llavors uns mòduls fan servir els tipus reals i altres el stub. Com que `Estat` i `SequenceClass` són `str, Enum`, `==` encara funciona però `is` falla: `m.estat is Estat.AVALUABLE` donaria `False` al fingerprint | Quan arribi `model`: **treure els `try/except` el mateix dia** (P1), perquè qualsevol desajust falli fort. Fins llavors, el codi nou compara amb `==` o amb `.value` |
| **C2** | R2 ↔ R4 | `mask_to_geometry(mask, target, shape)` necessita `shape` perquè `Geometry` no porta la mida de la graella | Decidir si `Geometry` porta `shape` (canvi de contracte, PR `r4/model-…` revisada pels quatre) o si s'accepta la signatura del Pol |
| **C3** | R2 ↔ R4 | `FusedVolume` i `QCReport` tenen camps extra respecte de la proposta 9.2 (`talls_per_estacio`, `residu_z_mm`, `ajust_intensitat`, `moviment_detall`; `metriques`, `no_avaluat`, `parametres`) | Acceptar-los (tenen valor per defecte i són traçabilitat) i reflectir-los al document mestre |
| **C4** | R3 ↔ R4 | `fat_t1` retorna `ResultatGreixT1` (P6) | Vegeu P6 |
| **C5** | R2 ↔ R3 | Ĩ: la secció 5.6 diu mediana del greix subcutani, però no diu si I_fons és mitjana o mediana. L'eina de proves de R3 fa servir la mediana | El Pol decideix a `relative_intensity_t1` i ho declara; R3 hi alinea `relativa.py` |
| **C6** | R2 ↔ R3 | `fat_t1` espera Ĩ calculada **amb N4 i sense NLM** (5.5). R2 ha de produir les dues versions (amb NLM per a la xarxa, sense per a les mesures) i traçar-les a `ImageVolume.transformacions` | Pol: que `transformacions` digui explícitament si hi ha NLM; R3 pot rebutjar una entrada amb NLM |
| **C7** | R1 ↔ R2 ↔ R4 | `SeriesInfo` no té la direcció de codificació de fase (P13) | Afegir-la al contracte i que `io` l'ompli (`InPlanePhaseEncodingDirection`) |
| **C8** | R1 ↔ R2 | El QC fa servir `SeriesInfo.gruix_tall_mm` per decidir topografia (> 6 mm). A les dades de desenvolupament només hem vist l'**espaiat** de 8,4 mm; `SliceThickness` no està comprovat | `io` ha d'omplir `gruix_tall_mm` des de `SliceThickness` i `separacio_talls_mm` des de la distància entre posicions. **Mai** copiar l'un a l'altre |
| **C9** | R2 ↔ R3 ↔ app | Ningú aplica els efectes del QC a les mesures. Ex.: `truncament` (volum no avaluable), `talls_oblics` (àrees no fiables), `capacitats["grau_t1"] = False` (`SEQUENCIA_ABSENT`). `fat_t1` no llegeix el QC | Definir qui ho fa: proposta, l'orquestració (`app`, R1) o el fingerprint (R4) amb una taula «incidència → mesures afectades → codi». R3 no ho ha de fer dins de `fat_t1` |
| **C10** | R2 ↔ R3 | El QC marca truncament en z si un múscul toca el primer o el darrer tall. Amb el fantoma per defecte passa sempre | Als tests d'integració, fer servir `default_thigh_muscles(talls=(1, nz − 1))` (fantoma v0.3) |
| **C11** | R2 ↔ R3 | Les màscares han de ser a la graella de Ĩ/volum fusionat. `fat_t1` i el QC comproven el mateix (forma igual i afí amb `atol = 1e-4`) | Compatible. Passar sempre per `mask_to_geometry` abans |
| **C12** | R2 ↔ R3 | El volum fusionat té `NaN` als buits i fora del FOV. `fat_t1` exclou els vòxels no finits i els compta (`n_voxels_exclosos_no_finits`) | Compatible. Ĩ ha de conservar els `NaN` (no posar-hi 0) |
| **C13** | R2 | `capacitats["volum"]` és `True` també si només hi ha `DIXON_FF` (un mapa, no una imatge ponderada) | Pol: revisar si és intencionat |
| **C14** | Convenció de geometria | `ImageVolume.data` = (z, y, x); afí sobre (i, j, k) = (x, y, z); `spacing_mm` = (dx, dy, dz). El Pol i el Jaume la fan servir igual i és aïllada a `preproc/_geometry.py` | Jordi: fixar-la a `model/types.py` (docstring + test). La secció 8.2 no la fixa |
| **C15** | Windows ↔ Linux | Tots els tests s'han passat a Linux. El Jaume treballa a Windows (finals de línia CRLF, camins) | Passar `python -m pytest` a Windows abans de cada PR; afegir Windows a la GitHub Action (A3) |

---

## 4. Valors sense font (V)

Números que són al codi però que **no surten de cap document**. Tots estan marcats com a PROPOSTA o són obligatoris sense valor per defecte. No es poden presentar com a validats.

| ID | Valor | On | Nota |
|---|---|---|---|
| **V1** | Intensitats del fantoma: fons 0, múscul 0,30, greix 1,0, cortical 0,05; estries de 6 mm a 30°; gra de 1 mm | `tools/synthetic/phantom.py` | Només per a proves. **El fantoma només té dues intensitats pures**: els errors de la taula de R3 no es poden extrapolar a imatges reals |
| **V2** | QC: clúster mínim d'intercanvi de 20 vòxels; saturació de ghosting 2,0; marge de cos 3 px; os mínim 10 vòxels i 3 talls; erosió del greix subcutani d'1 vòxel | `qc/report.py` (`DEFAULT_QC_PARAMS`) | Marcats PROPOSTA pel Pol |
| **V3** | Mapatge lineal del ghosting a 0–1 | `qc/checks.py` | PROPOSTA |
| **V4** | Mínim de 10 vòxels per mesurar un múscul | `quantification/fat_t1.py` | Surt de la secció 9.3 (Otto 2020 per a PDFF); aplicar-lo a T1 és decisió nostra |
| **V5** | `nbins = 256` per a Otsu | `quantification/fat_t1.py` | Valor per defecte de scikit-image |
| **V6** | Detalls de la GMM: inicialització per quantils, variància mínima (10⁻³ · rang)², tolerància 10⁻⁸ | `quantification/gmm1d.py` | Detalls d'implementació declarats |
| **V7** | `focus_min_mm2`, T del llindar, radi i C de MidGrey | `quantification/fat_t1.py` | **Obligatoris i sense valor per defecte.** Els de la taula de comparació (T = 0,65; r = 15 mm; C = 0) són valors de prova |

---

## 5. Decisions pendents de l'equip (D)

| ID | Decisió | Opcions | Recomanació (amb el que sabem) | Qui |
|---|---|---|---|---|
| **D1** | Configuració per defecte de la GMM de greix T1 | Literal [PS] (per múscul, lliure) · conjunt + greix ancorat a Ĩ = 1 + variància comuna · altres | **Conjunt + ancorat + variància comuna**: < 1 punt d'error mitjà als fantomes i no inventa greix als músculs sans. És una desviació de la lectura literal de [PS] i cal validar-la amb dades reals | Equip (proposa Jaume) |
| **D2** | `focus_min_mm2` | Cap valor al document | Esperar la definició de [PS] (P4) | Pol + equip |
| **D3** | Erosió de la màscara per a T1 | Cap · 1 vòxel (com la PDFF, 5.8) | Als fantomes, una màscara 1 px massa gran cap al greix intermuscular afegeix ~17 punts. Cal decidir-ho amb la segmentació real a la mà | Equip (Pol + Jaume) |
| **D4** | Com es marquen els límits 0/1 i 4/5 de Mercuri mentre no estiguin calibrats | `LLINDAR_NO_CALIBRAT` · rang «0–1» com proposava [RD] | — (bloqueja `domain/grading`) | Equip |
| **D5** | Qui aplica els efectes del QC a les mesures (C9) | `app` · fingerprint | Una taula única «incidència → mesures → codi», al fingerprint (R4) | Joan + Jordi |
| **D6** | Reformatació per talls oblics i comprovacions de QC sense definició (P10, P11) | Implementar amb criteri propi · descartar i declarar-ho | Declarar-ho com a limitació si no hi ha criteri abans de la fita P2 | Pol + equip |
| **D7** | Idioma del codi i de la documentació | Català · anglès | Mantenir el català (tota la documentació ja ho és), excepte el README públic si cal | Equip |

---

## 6. Preguntes pendents a fora de l'equip (Q)

Les de la secció 15.1 del document mestre continuen obertes. Les que afecten directament el codi que ja tenim:

| ID | A qui | Pregunta | Afecta |
|---|---|---|---|
| **Q1** | Pol (autor de [PS]) | Fitxers de [PS 4.4]: esquema JSON (12 codis, 34 etiquetes), exemple sintètic, YAML de regles | P3, fingerprint |
| **Q2** | Pol | Definició de `n_focus` i `focus_max_mm2` | P4, D2 |
| **Q3** | Mentors | Quin Python i quins paquets hi ha (o es poden instal·lar) a l'ordinador de l'hospital? scikit-image? scikit-learn? | A2 |
| **Q4** | Mentors | Es pot fer servir ANTsPy offline? I pesos preentrenats (TotalSegmentator, MuscleMap)? | P9, segmentació |
| **Q5** | Mentors | Es poden tenir màscares, superposicions i JSON intermedis en memòria i desar només l'informe final? (Confirmat: l'informe final es pot desar a l'ordinador de l'hospital; no es pot penjar a cap servidor) | Disseny de l'app |
| **Q6** | Vall d'Hebron | Gruix de tall real (`SliceThickness`) i seqüències del cas reservat | C8, capacitats |
| **Q7** | Vall d'Hebron | Lectures de Mercuri del radiòleg per calibrar 0/1 i 4/5; versió de l'escala | D4 |
| **Q8** | Mentors | Com es comuniquen les incidències d'anonimització (Other Patient IDs a ryr1, tk2 i tpm3; noms de metges; dates; pes i alçada) | Seguretat |

---

## 7. Llista per persona

### Jordi (R4) — el més urgent: bloqueja la integració de tothom

- [ ] `muscledecode/model/types.py` amb els noms del stub (P1). Fixar-hi la convenció de geometria (C14).
- [ ] Decidir `shape` a `Geometry` (C2), `"sintetic"` a `FontMascara` (P8) i la direcció de fase a `SeriesInfo` (C7).
- [ ] `pyproject.toml` amb `pythonpath = ["."]` (A1), dependències (A2), GitHub Action Linux + Windows (A3).
- [ ] **No** tornar a crear `muscledecode/__init__.py` ni `muscledecode/processing/__init__.py` (A5).
- [ ] Decidir com rep el fingerprint `ResultatGreixT1` (P6, C4).

### Joan (R1)

- [ ] `io.read_study` en memòria, amb `gruix_tall_mm` des de `SliceThickness` (C8) i blocs encadenats quan la z es reinicia (P12).
- [ ] `tests/security/` i hook de pre-commit (A4).
- [ ] Esquelet d'`app` i `ui`. Proposta per a D5.

### Pol (R2)

- [ ] Passar l'esquema JSON i la definició de focus (Q1, Q2).
- [ ] `n4_correct` i `relative_intensity_t1` (P5, C5, C6). Conservar els `NaN` (C12).
- [ ] Un primer segmentador (`ExpertImportSegmenter`) que importi les màscares del fantoma: amb això ja es pot fer la cadena sencera sobre sintètics.
- [ ] Revisar `capacitats["volum"]` (C13) i treure la línia obsoleta del document (A7).

### Jaume (R3)

- [ ] Proposar D1 a l'equip i, quan es decideixi, canviar els valors per defecte (P7).
- [ ] Substituir els codis provisionals quan arribi l'esquema (P3) i la definició de focus (P4).
- [ ] Quan arribi `model`: treure el stub i els `try/except` (P1, P2).
- [ ] Següent: `domain/grading` (Mercuri; bloquejat per D4), distribució espacial, volum i asimetria.
- [ ] Tornar a pujar el document mestre al projecte (A6) i actualitzar el document de branques (A9).

---

## 8. Com es manté aquest document

- Va a `docs/provisionals_i_compatibilitat.md` i al projecte de Claude.
- Quan una PR resol un element, **la mateixa PR** el marca com a resolt (~~ratllat~~ i data) o l'esborra.
- Elements nous: el següent número lliure de cada lletra. No es reutilitzen números.
