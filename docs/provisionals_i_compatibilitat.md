# MuscleDecode — Provisionals, coses a arreglar i compatibilitat

> **Data:** 12/12/2026, després de fusionar `r3/fat-t1` (PR #3). **Revisió 2** (12/12/2026, branca `r3/revisio`): revisió de tot el codi. **Revisió 3** (12/12/2026, mateixa branca): errors dels tests a Windows i prova de fusió amb `r4/integracio` del Jordi. **Revisió 4** (12/12/2026, branca `r3/fix-windows-2`): errors de Windows després de fusionar R4 a `main` (C19). **Revisió 5** (12/12/2026, mateixa branca): decisió D8 aplicada i darrers errors de Windows. Elements resolts ratllats; registre de canvis a la secció 9. **Autor:** Jaume (R3), amb Claude.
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
| Punt únic dels tipus provisionals | `tools/synthetic/tipus.py` | R3 | Provisional (P1). Falla fort si el `model` real no té algun nom (C1) |
| `conftest.py` a l'arrel | `conftest.py` | R3 | Provisional (A1): fa que `pytest` sol funcioni des de l'arrel |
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

- **462 tests** (fantoma 234, R2 58, quantificació 170), tots en verd a Linux amb Python 3.10, NumPy 2.2.6, SciPy 1.15.3 i scikit-image 0.25.2. Inclou 3 tests d'integració R2 + R3.
- S'executen des de l'arrel del repo amb `python -m pytest` o, des de la revisió 2, també amb `pytest` sol (A1). Des d'una altra carpeta encara fallen fins que hi hagi `pyproject.toml`.
- Revisió 2: també passen amb versions antigues (Python 3.10, NumPy 1.26, SciPy 1.11, scikit-image 0.22) i amb els avisos tractats com a errors (`-W error`).
- Sense scikit-learn, 2 tests se salten (comparació de la GMM pròpia amb scikit-learn).

---

## 1. Coses provisionals (P)

Coses que funcionen però que s'han de substituir quan arribi una peça o una informació.

| ID | Què | On | Per què és provisional | Qui ho resol | Com es treu | Risc si s'oblida |
|---|---|---|---|---|---|---|
| **P1** | Còpia dels tipus de `model` (seccions 8.1–8.4: `Geometry`, `SeriesInfo`, `ImageVolume`, `MuscleId`, `MuscleMask`, `Estat`, `MotiuNoAvaluable`, `Mesura`) | `tools/synthetic/_model_stub.py`, servida per `tools/synthetic/tipus.py` (punt únic) | `r4/model-types` no existeix | Jordi crea `model`; Jaume i Pol netegen | 1) El Jordi publica `muscledecode/model/types.py` amb **els noms de `tipus.NOMS`** (o avisa). `tipus.py` l'agafa sol; si hi falta algun nom, `ImportError` amb la llista. 2) Tothom importa directament de `muscledecode.model.types`: `tools/synthetic/phantom.py`, `quantification/_types.py`, `tests/unit/processing/r2_helpers.py`, `tests/unit/quantification/r3_quant_helpers.py`. 3) S'esborren `tipus.py`, `_model_stub.py` i `tests/unit/synthetic/test_tipus.py`. | Mitjà (abans alt; vegeu C1, ja resolt) |
| **P2** | El codi de producció importa de `tools/` (`tools.synthetic.tipus`) | `muscledecode/processing/quantification/_types.py` | Conseqüència de P1 | Jaume | Quan es tregui P1, deixar només `from muscledecode.model.types import …`. El test `test_codi_de_produccio_no_importa_eines_de_proves_excepte_els_tipus_provisionals` s'ha d'endurir (cap import de `tools.`) | Mitjà: viola les regles de capes (7.1) i `tools/` no hauria d'anar a l'hospital |
| **P3** | 4 codis `no_avaluable` inventats: `MASCARA_NO_IDENTIFICABLE`, `MASCARA_INSUFICIENT`, `VALORS_NO_FINITS`, `DISTRIBUCIO_UNIMODAL`. **Rev. 5 (D8):** ara són a `MotiuNoAvaluable` i a l'esquema, marcats a `MOTIUS_PROVISIONALS`; `_codis.py` esborrat | `muscledecode/model/types.py`, `model/schema/fingerprint.schema.json` | L'esquema JSON de [PS] (12 codis) no el tenim; la secció 8.1 només en té 5 | Pol passa l'esquema; Jaume substitueix | Quan arribi l'esquema de [PS]: substituir cada codi pel codi oficial que hi correspongui, treure'l de `MOTIUS_PROVISIONALS`, de l'`enum` de l'esquema i de `_model_stub.py`, i actualitzar `test_codis_provisionals_son_strings_estables` | Mitjà: l'informe pot mostrar un codi que no és de [PS] (el test el marca com a provisional) |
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
| **A1** | No hi ha `pyproject.toml` | ~~`pytest` sol no troba `tools` ni `muscledecode`~~ **Mitigat (rev. 2):** `conftest.py` buit a l'arrel; `pytest` funciona des de l'arrel. Des d'una altra carpeta encara falla | Jordi (esquelet) | `pyproject.toml` amb `[tool.pytest.ini_options]` `pythonpath = ["."]` i `testpaths = ["tests"]`, i el paquet declarat. Llavors es pot esborrar el `conftest.py` de l'arrel (si el Jordi també en crea un, conflicte add/add: fer `git pull` abans) · **JR-1 (`r4/jr1-packaging-ci`):** `pyproject.toml` amb `pythonpath = ["."]` i el paquet `muscledecode`; provat des d'una altra carpeta i sense el `conftest.py` (1015 passen). L'esborrat del `conftest.py` el decideix en Jaume |
| **A2** | No hi ha llista de dependències | Cadascú instal·la a mà; versions diferents de les de l'hospital | Jordi | Dependències avui: `numpy`, `scipy`, `scikit-image`; `pydicom`, `pylibjpeg`, `pylibjpeg-libjpeg` (R1); `PySide6`, `pyqtgraph` (UI); amb les branques de R4: `jsonschema` ≥ 4 (cal `Draft202012Validator`), `jinja2`, `pyyaml`. Per als tests: `pytest`; opcional `scikit-learn`. **No** cal `pytest-flask` (abans xocava, A16). Fixar versions quan se sàpiga quin Python hi ha a l'hospital (Q3) · **JR-1:** `requirements.txt` amb mínims [PROPOSTA]; `pydicom>=3.0` perquè el codi fa servir `pydicom.pixels`. `scikit-learn` no hi és: cap mòdul l'importa. Fixar versions exactes continua pendent de Q3 |
| **A3** | No hi ha GitHub Action | La regla 5 del flux de Git («tests a cada PR») no es compleix | Jordi | Workflow amb `python -m pytest` sobre Linux i, si pot ser, Windows (en Jaume treballa a Windows) · **JR-1:** `.github/workflows/tests.yml`, Ubuntu i Windows amb Python 3.12 |
| **A4** | No hi ha `tests/security/` ni hook de pre-commit | Seguretat: cap test global de «no s'escriu res» ni bloqueig de `.dcm`/`.nii*` | Joan | Test de no escriptura de tota la cadena (com els de `test_r2_safety.py` i `test_fat_t1_seguretat.py`, però per a l'app) i hook de pre-commit (vegeu `MuscleDecode_Git_branques.md`) |
| **A5** | El primer commit de `main` no va ser l'esquelet del Jordi | El document de branques diu que l'esquelet havia d'anar primer; ara cada branca crea els seus `__init__.py` | Jordi | Quan pugi l'esquelet, fer `git pull` abans; `muscledecode/__init__.py` i `muscledecode/processing/__init__.py` ja existeixen (buits) i **no s'han de tornar a crear** (conflicte add/add) |
| ~~**A6**~~ | ~~La còpia del document mestre al projecte de Claude està desactualitzada~~ | **Resolt (rev. 2):** pujada la versió amb els noms | — | — |
| ~~**A7**~~ | ~~`docs/r2_fusio_estacions_qc.md` diu que R2 està apilada sobre `r3/synthetic-phantom`~~ | **Resolt (rev. 2):** línia treta. ⚠ És un fitxer del Pol: que ho revisi a la PR | — | — |
| **A8** | El `README.md` de l'arrel està en anglès i és d'una sola línia | La resta de documentació és en català; no explica com executar res | Equip | Decidir idioma; afegir instal·lació i `python -m pytest` |
| ~~**A9**~~ | ~~El document de branques diu `git pull --rebase`; a la pràctica s'ha fet `merge`~~ | **Resolt (rev. 2):** document de branques actualitzat (rebase/merge, com esborrar branques, comprovar el merge, estat de les primeres branques) | — | — |
| **A10** | Les branques ja fusionades queden a GitHub (`r3/fat-t1`, `r3/docs-provisionals`) | Soroll | Cadascú | «Delete branch» a la PR i `git fetch --prune` |
| ~~**A11**~~ | ~~La GMM de greix T1 triga minuts amb milions de vòxels (EM exacte; 4 s per cada 100 000 vòxels quan no convergeix)~~ | **Resolt (rev. 2):** EM sobre histograma de 4096 bins a partir de 50 000 vòxels; mateixos resultats (±0,001) en dècimes de segon | — | — |
| ~~**A12**~~ | ~~`fat_t1` acceptava `ajust` amb `abast="muscul"` i l'ignorava en silenci~~ | **Resolt (rev. 2):** ara dona `ValueError` | — | — |
| ~~**A13**~~ | ~~`n_focus` i `focus_max_mm2` compartien el mateix diccionari `parametres` (canviar-ne un canviava l'altre)~~ | **Resolt (rev. 2):** còpies independents | — | — |
| ~~**A14**~~ | ~~`PhantomMuscle(talls=(None, 2))` donava `TypeError` en lloc de `ValueError`~~ | **Resolt (rev. 2)** | — | — |
| ~~**A16**~~ | ~~Els tests d'`app` del Joan fallaven si hi ha el connector `pytest-flask` instal·lat (es segresta una fixture que es diu `app`)~~ | **Resolt (rev. 3):** la fixture es diu `app_ctx` | — | — |
| ~~**A17**~~ | ~~**Seguretat:** el hook de pre-commit no bloquejava `INFORMACIÓ/casos/…` quan `tr` no passa «Ó» a minúscula (treballa per octets)~~ | **Resolt (rev. 3):** el patró és `informaci*/casos/*`. ⚠ Fitxer del Joan: que ho revisi | — | — |
| **A15** | Avisos menors d'estil (ruff): `zip()` sense `strict=` al codi del Pol, imports no usats a tests antics | Cap efecte funcional | Cadascú, quan toqui el fitxer | `ruff check` quan hi hagi `pyproject.toml` |

---

## 3. Problemes de compatibilitat entre peces (C)

| ID | Entre | Problema | Proposta |
|---|---|---|---|
| ~~**C1**~~ | Tothom ↔ `model` (R4). Rev. 3: també `io` del Joan (`muscledecode/io/_model.py`) passa per `tipus.py`, i s'hi ha afegit `Study` (secció 8.2) | ~~Els `try/except ImportError` canviaven en silenci al stub si faltava un nom; es podien barrejar dos jocs de tipus (`is` fallaria)~~ | **Resolt (rev. 2):** tots els consumidors (fantoma, quantificació, ajudes de tests de R2 i R3) passen per `tools/synthetic/tipus.py`, que agafa el `model` real si existeix i **falla amb `ImportError`** si hi falta algun nom. Provat amb un `model` fals complet i incomplet (`test_tipus.py`). ⚠ `r2_helpers.py` és del Pol: que ho revisi |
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
| ~~**C17**~~ | Tests de tots els rols ↔ Windows i paquets d'usuari | ~~Els tests que executen `python -I` en un procés net fallaven a Windows (sense `SYSTEMROOT`: «_Py_HashRandomization_Init») i amb paquets instal·lats a l'usuari (sempre amb el Python de la Microsoft Store: no trobava numpy)~~ | **Resolt (rev. 3) a `main`:** `tools/subproces_net.py` (procés net amb el mateix `sys.path` que pytest i les variables imprescindibles de Windows); fet servir als tests de seguretat i d'`app` del Joan. ⚠ **Les branques `r4/*` del Jordi encara tenen 4 tests amb `python -I` directe** (`test_no_disk_writes_r4`, `test_model_layering`, `test_fingerprint_layering`, `test_review_report_layering`): fallaran igual a Windows. Cal que facin servir `executa_python_net`. **Resolt (rev. 4):** els 5 fitxers del Jordi ja fan servir `executa_python_net` (també `test_knowledge_layering`) |
| ~~**C18**~~ | R3 ↔ R4 | ~~El `Mesura` real del Jordi només accepta els 5 codis de `MotiuNoAvaluable` i rebutja (`TypeError`) els 4 codis provisionals de `fat_t1` (P3). Simulant la fusió de `r4/integracio`: **10 tests de greix T1 fallen**~~ | **Resolt (rev. 5):** D8 decidida, opció (a) |
| **C19** | R4 ↔ Windows / versions de llibreries | Després de fusionar R4 a `main`, a Windows (Python 3.10 de la Microsoft Store): **(1)** 121 tests (validació, fingerprint, informe, avaluació, coneixement) fallaven amb `RefResolutionError: unknown url type: ''`: amb `jsonschema` < 4.18, el `RefResolver` antic no sap resoldre `#/$defs/...` contra l'`$id` `urn:…` de l'esquema i intenta descarregar l'URL buida. **(2)** 3 tests de seguretat trobaven fitxers `home/%SystemDrive%/ProgramData/Microsoft/Windows/Caches/*.db`: memòries cau del sistema que Windows crea en una carpeta literal quan falta `SYSTEMDRIVE` (no són dades de cap cas). **(3)** 4 tests d'UI: `numpy.core.multiarray failed to import` dins de `matplotlib`, que `pyqtgraph` carrega si està instal·lat | **Resolt (rev. 4):** (1) `model/validate.py` fa servir un `RefResolver` amb l'esquema en memòria quan no hi ha `referencing` (jsonschema < 4.18), sense cap accés a la xarxa; els 3 tests que comparaven el text anglès de «llista buida» accepten el text de totes dues versions. Verificat amb jsonschema 4.17.3 i 4.26. (2) `SYSTEMDRIVE`, `PROGRAMDATA` i `ALLUSERSPROFILE` afegides a `tools/subproces_net.VARIABLES_IMPRESCINDIBLES`. (3) **És de l'entorn, no del codi:** `matplotlib` compilat per a NumPy 1.x amb NumPy 2.x instal·lat → `pip install -U matplotlib` (o desinstal·lar-lo: el projecte no el fa servir). Recomanat també `pip install -U "jsonschema>=4.18"`. **Rev. 5:** (3) s'ha resolt al codi: amb `matplotlib` actualitzat, `pyqtgraph` l'importava i `matplotlib` volia crear la seva carpeta de configuració i la memòria cau de fonts (escriptura al disc; a Windows, amb HOME buit, petava amb «Could not determine home directory»). `muscledecode/ui/__init__.py` bloqueja `matplotlib` (el projecte no el fa servir) i `pyqtgraph` ja no el carrega. **(4)** Als tests de seguretat, a Windows amb Python 3.10 la primera crida a `platform.uname()` executa «cmd /c ver» i obre `nul` (els 3 intents `open 'nul' None 130` que es veien): no escriu res, però el hook ho prohibeix. Ara es fa abans d'instal·lar el hook. El `subprocess.Popen` que també sortia ve de `numpy.testing`, que en importar-se prova d'executar `lscpu` (no existeix a Windows i no escriu res); ara també s'importa abans del hook. El hook escriu la pila de crides de cada intent prohibit. A Windows, `USERPROFILE` apunta al HOME buit del test (és el que fa servir `Path.home()`) |
| **C16** | R2 ↔ R3 ↔ R1 (memòria) | Cada `MuscleMask` porta un array booleà del **volum sencer**. Amb dades reals (≈165 × 294 × 448 vòxels i 34 músculs × 2 costats) són ≈1,5 GB només de màscares | Jordi + Pol: decidir si `MuscleMask` guarda la caixa (retall + offset) o si hi ha un mapa d'etiquetes únic. `fat_t1` ja treballa dins de la caixa de cada múscul i guarda el mapa de probabilitat retallat |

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
| ~~**D8**~~ | **Decidida (12/12/2026, Jaume): opció (a)**, aplicada a la rev. 5. Què fer amb els 4 codis provisionals de `fat_t1` (C18) quan entri el `model` real | (a) Afegir-los a `MotiuNoAvaluable` del Jordi, marcats com a provisionals fins tenir l'esquema · (b) mapar-los a codis existents (cap encaixa: seria inventar-ne el significat) · (c) esperar l'esquema de [PS] | **(a)**: és l'opció de P3 («afegir-lo a l'esquema amb acord de l'equip») i manté el principi de fallar en tancat. Cal el sí del Jordi i del Pol | Jordi + Pol + Jaume |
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

- [ ] `muscledecode/model/types.py` amb els noms de `tools/synthetic/tipus.NOMS` (P1). Fixar-hi la convenció de geometria (C14). Pots comprovar la compatibilitat amb `python -m pytest tests/unit/synthetic/test_tipus.py`.
- [ ] Decidir com es guarden les màscares (C16).
- [ ] Decidir `shape` a `Geometry` (C2), `"sintetic"` a `FontMascara` (P8) i la direcció de fase a `SeriesInfo` (C7).
- [ ] `pyproject.toml` amb `pythonpath = ["."]` (A1), dependències (A2), GitHub Action Linux + Windows (A3).
- [ ] **No** tornar a crear `muscledecode/__init__.py` ni `muscledecode/processing/__init__.py` (A5).
- [ ] Decidir com rep el fingerprint `ResultatGreixT1` (P6, C4).
- [x] ~~**Decidir D8 (C18).**~~ Decidida i aplicada a la rev. 5: 4 codis provisionals afegits a `MotiuNoAvaluable` i a l'esquema (`MOTIUS_PROVISIONALS`). Revisa-ho a la PR.
- [ ] Revisar a la PR de `r3/fix-windows-2` els canvis als teus fitxers: `muscledecode/model/validate.py` (compatibilitat amb jsonschema < 4.18) i 6 fitxers de tests (C19, C17).
- [x] ~~**Abans de fusionar `r4/integracio`:** decidir D8 (C18) i canviar els 4 tests amb `python -I` per `tools.subproces_net.executa_python_net` (C17). Prova de fusió feta el 12/12: sense conflictes de Git; 973 tests passen i 14 fallen per aquests dos motius.~~ (R4 ja és a `main`.)

### Joan (R1)

- [ ] `io.read_study` en memòria, amb `gruix_tall_mm` des de `SliceThickness` (C8) i blocs encadenats quan la z es reinicia (P12).
- [x] ~~`tests/security/` i hook de pre-commit (A4).~~ Fet (PR #5–#8).
- [ ] Revisar a la PR de `r3/revisio` els canvis als teus fitxers: `tests/security/test_no_disk_writes.py` i `tests/unit/app/test_app_core.py` (C17, A16), `config/git-hooks/pre-commit` (A17) i `muscledecode/io/_model.py` (C1).
- [ ] Esquelet d'`app` i `ui`. Proposta per a D5.

### Pol (R2)

- [ ] Passar l'esquema JSON i la definició de focus (Q1, Q2).
- [ ] `n4_correct` i `relative_intensity_t1` (P5, C5, C6). Conservar els `NaN` (C12).
- [ ] Un primer segmentador (`ExpertImportSegmenter`) que importi les màscares del fantoma: amb això ja es pot fer la cadena sencera sobre sintètics.
- [ ] Revisar `capacitats["volum"]` (C13).
- [ ] Revisar a la PR de `r3/revisio` els dos canvis als teus fitxers: la línia treta del document (A7) i l'import de `r2_helpers.py` (C1).

### Jaume (R3)

- [ ] Proposar D1 a l'equip i, quan es decideixi, canviar els valors per defecte (P7).
- [ ] Substituir els codis provisionals quan arribi l'esquema (P3) i la definició de focus (P4).
- [ ] Quan arribi `model`: canviar els imports i esborrar `tipus.py` i el stub (P1, P2).
- [ ] Següent: `domain/grading` (Mercuri; bloquejat per D4), distribució espacial, volum i asimetria.
- [x] ~~Tornar a pujar el document mestre al projecte (A6) i actualitzar el document de branques (A9).~~

---

## 8. Com es manté aquest document

- Va a `docs/provisionals_i_compatibilitat.md` i al projecte de Claude.
- Quan una PR resol un element, **la mateixa PR** el marca com a resolt (~~ratllat~~ i data) o l'esborra.
- Elements nous: el següent número lliure de cada lletra. No es reutilitzen números.

---

## 9. Registre de canvis

### Revisió 2 · 12/12/2026 · branca `r3/revisio` (Jaume, amb Claude)

Revisió de tot el codi de `main` (R2 i R3): lectura manual, `ruff`, tests amb `-W error`, tests amb versions antigues (Python 3.10, NumPy 1.26, SciPy 1.11, scikit-image 0.22), prova de rendiment amb mida realista.

- **Codi del Pol (R2):** no s'hi ha trobat cap error funcional. Només avisos d'estil (A15) i els punts de compatibilitat ja llistats (C2, C3, C13).
- **Errors trobats i arreglats a R3:** rendiment de la GMM (A11: l'ajust conjunt amb 2 milions de vòxels passa de minuts a 0,6 s), `ajust` ignorat (A12), diccionari compartit (A13), excepció de tipus incorrecte al fantoma (A14).
- **Verificació:** 462 tests en verd (també amb `-W error` i amb `pytest` sol); 460 + 2 saltats amb Python 3.10, NumPy 1.26, SciPy 1.11 i scikit-image 0.22 (sense scikit-learn). La taula de comparació de mètodes no canvia.
- **Incompatibilitats resoltes:** C1 (punt únic dels tipus, `tools/synthetic/tipus.py`), A1 mitigat (`conftest.py` a l'arrel), A6, A7, A9.
- **Nou:** C16 (memòria de les màscares).
- **Tocat fora de les carpetes de R3** (cal que el Pol ho revisi a la PR): `docs/r2_fusio_estacions_qc.md` (una línia obsoleta) i `tests/unit/processing/r2_helpers.py` (import dels tipus). Fitxer nou a l'arrel: `conftest.py`.

### Revisió 3 · 12/12/2026 · branca `r3/revisio` (Jaume, amb Claude)

Origen: `python -m pytest` a Windows (Python 3.10 de la Microsoft Store) donava 11 fallades i 8 errors als tests d'`app` i de seguretat del Joan.

- **Causes i arreglos:** (1) els tests en procés net perdien `SYSTEMROOT` i els paquets de l'usuari → `tools/subproces_net.py` (C17); (2) el connector `pytest-flask` instal·lat a l'ordinador segrestava la fixture `app` → `app_ctx` (A16, reproduït i verificat amb `pytest-flask` instal·lat); (3) `io` importava el stub directament → passa per `tipus.py`, amb `Study` (C1).
- **Error de seguretat trobat de passada:** el hook de pre-commit no bloquejava `INFORMACIÓ/casos/` en entorns on `tr` no converteix «Ó» (A17).
- **Prova de fusió amb `r4/integracio` (Jordi):** sense conflictes; 14 tests fallen (C17 a les seves branques i C18). Nova decisió D8.
- **Verificació a Linux:** 591 tests passen i 8 se salten (UI sense PySide6). Falta confirmar-ho a Windows.

### Revisió 4 · 12/12/2026 · branca `r3/fix-windows-2` (Jaume, amb Claude)

Origen: `python -m pytest` a Windows després de fusionar `r4/integracio` i `r2/segmentation`: 132 fallades i 12 errors.

- **jsonschema antic** (121 tests): `model/validate.py` compatible amb jsonschema < 4.18 (C19.1).
- **`python -I` als tests del Jordi** (6 tests): `executa_python_net` (C17).
- **`%SystemDrive%` als tests de seguretat** (3 tests): variables de Windows afegides a `tools/subproces_net.py` (C19.2).
- **UI** (4 tests): entorn trencat (`matplotlib` per a NumPy 1.x). Cal `pip install -U matplotlib` (C19.3). No es toca el codi.
- **No resolt, a propòsit:** els 10 tests de greix T1 de C18 esperen la decisió D8 del Jordi.
- **Verificació a Linux:** 999 tests passen, 8 se salten i només fallen els 10 de C18. Model, fingerprint, informe, avaluació, coneixement i seguretat R4 (378 tests) passen també amb jsonschema 4.17.3. Falta confirmar-ho a Windows.

### Revisió 5 · 12/12/2026 · branca `r3/fix-windows-2` (Jaume, amb Claude)

Origen: després de la revisió 4, a Windows quedaven 13 fallades: 3 de seguretat i 10 de greix T1. El codi ja és de tot l'equip i el Jaume pot canviar qualsevol capa.

- **D8, opció (a)** (10 tests): `MotiuNoAvaluable` i l'esquema JSON tenen els 4 codis del greix T1, marcats com a provisionals (`MOTIUS_PROVISIONALS`, propietat `.provisional`). `fat_t1` els agafa del model. Esborrat `quantification/_codis.py`. També s'han afegit a `_model_stub.py`.
- **Seguretat, pipeline i `app`** (2 tests): `platform.uname()` abans del hook (C19.4). El hook escriu la pila de cada intent prohibit.
- **Seguretat, UI** (1 test): bloqueig de `matplotlib` a `muscledecode/ui/__init__.py` (C19.3) i `USERPROFILE` al HOME del test.
- **Verificació a Linux:** 1009 tests passen i 8 se salten. Amb jsonschema 4.17.3: 546 passen (model, fingerprint, informe, avaluació, coneixement, seguretat R4 i quantificació). Els tests d'UI no s'han pogut executar en aquesta màquina (falta `libEGL`). Falta confirmar-ho a Windows.
