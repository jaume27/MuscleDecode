# R1 · Lectura d'estudis DICOM en memòria i test de no escriptura (`r1/read-study`)

> Rol **R1 · Plataforma** (Joan). Branca `r1/read-study`, tasca 3 de «Primeres branques» de `MuscleDecode_Git_branques.md`.
> Referències: document mestre, seccions **4** (dades), **7** (capes), **8.2** (tipus), **9.1** (interfície i detall de R1), **10.1** (obrir un estudi) i **13** (seguretat).
> Codi i proves fets només amb DICOM **sintètics** generats a partir dels fantomes de R3. Cap dada clínica.

---

## 1. Visió general i objectiu

`io` és la porta d'entrada del Motor 1 (flux 10.1). Converteix una carpeta d'estudi de només lectura en objectes de `model` que la resta de l'equip ja fa servir:

- **`list_studies(root)`**: carpetes d'estudi amb un pseudònim (`estudi_01`, …). Les carpetes buides no es llisten.
- **`read_study(ref)`** → `(Study, dict[series_uid, ImageVolume])`. Llegeix, agrupa, ordena, reorienta a RAS+ i classifica la seqüència, tot en memòria. Els volums surten en `float32` i de només lectura.
- **`read_study_detailed(ref)`**: el mateix resultat, més les incidències tècniques, les sèries repetides i els recomptes de fitxers.
- **`safe_header(ds)`** i **`classify_sequence(header)`**: les dues funcions auxiliars de la interfície de 9.1.
- **`tests/security/test_no_disk_writes.py`**: el test de no escriptura que la regla 5 de Git exigeix a cada PR.

**Integració** (capes, 7.1):

```text
carpeta DICOM (només lectura)
   └─► io.list_studies ─► io.read_study ─► Study + ImageVolume (RAS+, float32, només lectura)
                                              │
                                              ├─► processing.preproc.fuse_stations (R2)
                                              └─► processing.qc.run_qc (R2) ─► … ─► fingerprint (R4)
```

- `io` no importa `processing`, `domain` ni Qt. Els connecta `app` (pròxima tasca de R1).
- Els tipus surten de `muscledecode.model.types` quan R4 els publiqui. Mentrestant, `io/_model.py` fa servir la còpia provisional de R3 (`tools/synthetic/_model_stub.py`). Aquesta còpia no porta `Study`, així que `_model.py` el defineix amb els camps de 8.2 fins que arribi `model`.

---

## 2. Pipeline de processament d'imatge

| # | Pas | Detall i justificació |
|---|---|---|
| 1 | **Recorregut** | `os.walk` sense seguir enllaços, en ordre alfabètic. Els fitxers ocults (`.DS_Store`) no es miren. |
| 2 | **És DICOM?** | Es llegeixen només 132 octets i es busca «DICM» a la posició 128. Els fitxers sense preàmbul, els DICOMDIR i els objectes sense imatge (sense `Rows`/`Columns`) s'ignoren i es compten. |
| 3 | **Lectura amb llista blanca** | `pydicom.dcmread(specific_tags=…)` amb les etiquetes d'`anonymity.HEADER_WHITELIST`, més `SeriesInstanceUID` (per agrupar) i `PixelData`. **La resta d'elements no es descodifica mai**: nom, ID, *Other Patient IDs*, dates, metges, centre, pes i alçada no arriben a memòria com a elements (13.4). |
| 4 | **Píxels** | pydicom + pylibjpeg + pylibjpeg-libjpeg, que descodifica el JPEG Lossless de les dades. pydicom aplica `BitsStored` i el signe (els bits alts amb brossa es descarten). Després s'aplica RescaleSlope/Intercept tall a tall i el resultat es desa en `float32`. |
| 5 | **Fitxers que no serveixen** | Color (`SamplesPerPixel ≠ 1`, RGB, YBR, paleta) → `COLOR_NO_SUPORTAT`: la RM de magnitud és d'un sol canal, i per tant no hi ha RGB ni BGR. Multifotograma (Enhanced MR) → `MULTIFRAME_NO_SUPORTAT`. Píxels truncats o un flux JPEG corrupte → `FITXER_CORRUPTE`. |
| 6 | **Agrupació** | Primer per carpeta + `SeriesInstanceUID`. Cada grup es divideix després en volums homogenis per orientació, matriu, píxel, `ImageType`, TE i valor b: així el localitzador de tres plans, el Dixon W/F de Philips en una sola sèrie i els ecos d'un T2 surten com a volums separats. |
| 7 | **Falla en tancat per volum** | Si un sol tall del volum està corrupte, cau tot el volum: un volum mai queda amb un forat. També es descarten els volums sense geometria, amb talls duplicats (`TALLS_DUPLICATS`), amb un tall que falta (`ESPAIAT_IRREGULAR`) o amb talls que no s'apilen al llarg de la normal. Cada descart és una incidència amb codi, i la resta de l'estudi continua. |
| 8 | **Ordenació** | Per `ImagePositionPatient` projectada sobre la normal `fila × columna` [PS]. El nom del fitxer no compta. L'espaiat entre talls surt de les posicions, no de `SpacingBetweenSlices`. |
| 9 | **Afí** | `p = IPP + c·Δc·fila + r·Δr·columna + k·pas·normal`, en LPS → RAS = diag(−1, −1, 1). Convenció de `model`: `data (z, y, x)`, columnes de l'afí (x, y, z). |
| 10 | **RAS+ canònica** | Es permuten i s'inverteixen eixos de l'array, sense interpolar, perquè l'afí apunti cap a +R, +A, +S. És l'equivalent de `nibabel.as_closest_canonical`, i un test ho compara amb nibabel. L'orientació original queda a `Geometry.orientacio_original` (p. ex. «LPS»). La lateralitat **sempre surt de l'afí**. |
| 11 | **PatientPosition** | Ha de ser un dels termes definits de DICOM (HFS, FFS…) i igual dins de cada sèrie. Si és absent o desconegut, s'atura el cas amb `StudyReadError("ORIENTACIO")` (→ `qc.error_orientacio`). Un estudi pot barrejar HFS (tronc) i FFS (cames). |
| 12 | **Seqüència** | Regles de [PS 2.1], en aquest ordre: DTI (b > 0) → Dixon (`ImageType` amb `W`, `F`, `IP`, `OP` o `FF`) → STIR (TI > 0 i IR) → mapa T2 (SE amb més d'un TE) → T1-TSE (TR < 800 ms, TE < 30 ms, sense inversió i SE si `ScanningSequence` hi és). Si cap regla decideix: `DESCONEGUDA`. |
| 13 | **Ordre i pseudònims** | Per seqüència i, dins de cada seqüència, de pelvis a peu (centre S). Les sèries reben `serie_01`, `serie_02`…: el `SeriesInstanceUID` real no surt mai d'`io`. |
| 14 | **z reiniciada i sèries repetides** | Per a cada parell de volums de la mateixa seqüència i orientació, si els rangs de z se solapen més d'un **70 %** (criteri del visor) i el **perfil d'àrea del cos** (Otsu, mm² per tall) és semblant, es tracta d'una **sèrie repetida**. Es llista a `series_repetides`, amb incidència `SERIE_REPETIDA`, i no se'n tria cap. Si el perfil és diferent, és una **z reiniciada**: tots dos volums porten `z_reinicia=True` i R2 en refusa la fusió. |
| 15 | **Gruix i separació** | `gruix_tall_mm` surt de `SliceThickness` i `separacio_talls_mm` de la distància entre posicions. **Mai es copia l'un a l'altre** (C8 de `docs/provisionals_i_compatibilitat.md`). Sense `SliceThickness`, el gruix queda `None` amb la incidència `GRUIX_ABSENT`, i el QC de R2 no afirma la topografia. |
| 16 | **Study** | `id_pseudonim` del `StudyRef`. `edat_anys` surt de `PatientAge` (`nnnY/M/W/D`) si és coherent entre fitxers. |

### Test de no escriptura

1. El test genera un estudi sintètic en JPEG Lossless amb dues estacions que se solapen.
2. Executa el pipeline disponible (`list_studies` → `read_study` → `fuse_stations` → `run_qc`) en un **procés Python net** (`-I -B`), amb HOME, `XDG_CACHE_HOME` i TMPDIR buits.
3. Un `sys.addaudithook` intercepta:
   - qualsevol `open`/`os.open` en mode escriptura;
   - `mkdir`, `remove`, `rename`, `replace`, `truncate` i enllaços;
   - les funcions de `shutil` que copien, mouen o esborren;
   - `tempfile`, `sqlite3`, sockets, `urllib` i `subprocess`.
4. Cada intent queda registrat i surt per stderr. Si algun codi captura l'excepció i continua, el procés **igualment acaba amb error** (`atexit`): un intent silenciat no pot passar desapercebut.
5. En acabar, la carpeta de l'estudi ha de ser idèntica, comparant el SHA-256 de cada fitxer, i HOME no pot tenir cap fitxer (ni caches ni temporals).
6. **Controls negatius:** 7 intents d'escriptura o de xarxa han de fallar. Si el hook deixés de funcionar, el test principal no demostraria res.
7. Una carpeta `allowed_dir` (l'informe final, `SaveFinalReport`) es pot autoritzar. Un test comprova que s'hi pot escriure i que fora d'ella no.

---

## 3. Arquitectura i fitxers

```text
muscledecode/io/
  __init__.py            interfície pública
  _model.py              tipus de model (o còpia provisional de R3)
  anonymity.py           HEADER_WHITELIST, GROUPING_TAGS, safe_header, FORBIDDEN_EXAMPLES (tests)
  study.py               StudyRef, list_studies, read_study, read_study_detailed, StudyReadResult,
                         ReadIncidence, StudyReadError
  dicom/reader.py        is_dicom_file, read_slice, SliceRecord, SliceReadError
  dicom/grouping.py      group_slices, SliceGroup
  dicom/sorting.py       sort_by_normal, body_area_profile, overlap_fraction, classify_overlaps, otsu_threshold
  dicom/orientation.py   slice_frame, dicom_affine_ras, to_closest_canonical, axcodes
  dicom/sequence.py      classify_sequence
tests/unit/io/
  dicom_factory.py                   DICOM sintètics (Explicit LE, RLE i JPEG Lossless SV1 amb un codificador propi)
  test_io_reader_anonymity.py   16 tests
  test_io_sequence_orientation.py 46 tests
  test_io_read_study.py         22 tests
tests/security/
  test_no_disk_writes.py         9 tests
```

### Codis

| Àmbit | Codi | Efecte |
|---|---|---|
| Estudi (`StudyReadError`) | `CARPETA_INEXISTENT`, `SENSE_DICOM`, `SENSE_SERIES`, `ORIENTACIO` | No s'obre l'estudi |
| Volum (`ReadIncidence`, descartat) | `COLOR_NO_SUPORTAT`, `MULTIFRAME_NO_SUPORTAT`, `SENSE_PIXELS`, `FITXER_CORRUPTE`, `DESCODIFICADOR_ABSENT`, `RESCALE_INVALID`, `GEOMETRIA_ABSENT`, `GEOMETRIA_INVALIDA`, `GEOMETRIA_INCONSISTENT`, `TALLS_DUPLICATS`, `ESPAIAT_IRREGULAR` | El volum no es retorna; la resta continua |
| Volum (`ReadIncidence`, avís) | `Z_REINICIA`, `SERIE_REPETIDA`, `Z_SOLAPAMENT_INDETERMINAT`, `RESCALE_VARIABLE`, `GRUIX_ABSENT` (gruix `None`) | El volum es retorna amb l'avís |
| Estudi (avís) | `EDAT_INCOHERENT` | `edat_anys = None` |

Les incidències no porten mai rutes, noms de carpeta ni valors de capçalera: només el codi, el pseudònim i un recompte.

### Paràmetres

| Paràmetre | Valor | Origen |
|---|---|---|
| TR / TE màxims del T1-TSE | 800 / 30 ms | [PS 2.1] |
| Solapament que activa la comparació de blocs | 70 % | visor `visor_casos.py` (9.1) |
| Diferència màxima de perfil d'àrea per a «sèrie repetida» | 20 % | PROPOSTA |
| Tolerància de l'espaiat entre talls | 1 % | PROPOSTA |
| Posicions «iguals» (tall duplicat) | 1 µm | PROPOSTA |
| Normals «paral·leles» | cos > 0,999 | PROPOSTA |

---

## 4. Exemple d'ús

```python
from pathlib import Path
from muscledecode.io import list_studies, read_study_detailed, StudyReadError
from muscledecode.processing.preproc import fuse_stations   # des d'`app`, no des d'`io`

refs = list_studies(Path("/ruta/de/nomes/lectura"))      # [StudyRef('estudi_01', …), …]
try:
    res = read_study_detailed(refs[0])
except StudyReadError as e:
    print(e.codi)                                          # p. ex. ORIENTACIO → qc.error_orientacio
    raise
for inc in res.incidencies:
    print(inc.codi, inc.abast, inc.detall)                 # cap dada del pacient
t1 = [v for v in res.volumes.values() if v.series.sequence.value == "T1"]
if not any(v.series.z_reinicia for v in t1) and not res.series_repetides:
    fused = fuse_stations(t1, weighted=True)
```

Proves:

```bash
pip install numpy scipy scikit-image pytest pydicom pylibjpeg pylibjpeg-libjpeg   # nibabel opcional (un test de comparació)
python -m pytest tests -q
python -m pytest tests/security -q      # només el test de no escriptura
```

---

## 5. Limitacions conegudes i consideracions de rendiment

### Limitacions

- **Encadenament de blocs amb z reiniciada no implementat.** Es detecta i es marca (`z_reinicia=True`), i R2 en refusa la fusió. Unir-los per continuïtat anatòmica necessita la lògica de `visor_casos.py`, que no és al repositori, i la distància real entre blocs no surt de cap etiqueta: inventar-la posaria anatomia al lloc equivocat.
- **Perfil d'àrea:** si dos blocs amb la z reiniciada tenen una secció gairebé igual (dos trossos de cuixa semblants), surten com a sèrie repetida. Sigui quin sigui el diagnòstic, la fusió es refusa: mai s'uneixen per una z que no és fiable. Hi ha un test que ho comprova.
- **Sèrie repetida:** es marca, però no se'n tria cap. El criteri (FOV més gran? la darrera?) no està definit.
- **Coherència afí ↔ PatientPosition:** només es comprova que el codi sigui vàlid i constant. Les coordenades DICOM ja són del pacient, i detectar un HFS/FFS introduït malament demanaria una referència anatòmica que cap font defineix.
- **Classificador de contrast de reserva** (greix subcutani brillant…) no implementat: necessita segmentació. Si les regles no decideixen, la sèrie surt `DESCONEGUDA`.
- **Dixon:** només els valors d'`ImageType` del document (`W`, `F`, `IP`, `OP`, `FF`). Els valors reals de cada fabricant (Siemens fa servir `WATER`, `FAT`…) s'han de confirmar.
- **Escala privada dels mapes FF** (p. ex. etiquetes privades de Philips) no es llegeix: cap font diu quina etiqueta és.
- **`estacio_estimada = None`:** no hi ha cap criteri definit per a la regió per bloc.
- Fitxers DICOM **sense preàmbul** i objectes **Enhanced MR** multifotograma no es llegeixen.
- **dcm2niix no es fa servir** perquè escriu fitxers (⚠ PENDENT 9.1).

### Rendiment (mesurat, només CPU, macOS, Python 3.12)

- Lectura en O(nombre de fitxers + vòxels). Cada fitxer es llegeix una sola vegada, i no es fa cap còpia extra fora del pas a `float32` i la reorientació (una permutació sense interpolar).
- 4 sèries × 45 talls × 294 × 448 en JPEG Lossless (180 fitxers, 95 MB en `float32`): **lectura 0,8 s**, i la fusió de R2 a continuació 0,7 s.
- Memòria: els volums de l'estudi en `float32`. A les dades de desenvolupament, menys de 30 MB per sèrie.

---

## Bloquejos i informació pendent

| Què no s'ha implementat | Per què | Què cal | Alternativa provisional |
|---|---|---|---|
| Encadenament de blocs amb z reiniciada (col6, sma), P12 | La lògica és a `visor_casos.py`, fora del repositori, i cap etiqueta dona la distància entre blocs | El codi del visor o el criteri exacte; decidir com es representa la geometria encadenada | Es marca `z_reinicia` i R2 no fusiona |
| Quina sèrie repetida es fa servir (tk2) | Criteri no definit | Decisió de l'equip o del mentor | `series_repetides` + incidència |
| Coherència anatòmica afí ↔ PatientPosition | Cap font defineix la comprovació | Regla acordada | Només codi vàlid i constant |
| Classificador de contrast de reserva | Necessita segmentació (R2) | Màscara de greix subcutani i múscul | `DESCONEGUDA` |
| Escala privada dels mapes FF | No se sap quina etiqueta és | Confirmar-la amb capçaleres reals (a l'hospital) | No es llegeix |
| Regió anatòmica per bloc (`estacio_estimada`) | Cap mètode definit | Criteri | `None` |
| dcm2niix | Escriu fitxers | Autorització d'un espai temporal (⚠ PENDENT) | pydicom en memòria |
| `gruix_tall_mm` desconegut | `SeriesInfo.gruix_tall_mm` és `float` a 8.2, però un gruix absent no es pot inventar (C8) | R4: `Optional[float]` al contracte | `None` + `GRUIX_ABSENT`; el QC ja ho tracta com a desconegut |
| Hook de pre-commit (A4) que bloquegi `.dcm`, `.nii*` i fitxers grans | Fora de l'abast d'aquesta branca (lectura + test de no escriptura) | Una branca `r1/…` pròpia | El `.gitignore` ja els exclou |
| Tipus de `model` i `pyproject.toml` | `r4/model-types` no és a `main` | Que R4 els publiqui (amb les dependències `pydicom`, `pylibjpeg`, `pylibjpeg-libjpeg`) | Còpia provisional de R3 + `Study` local a `io/_model.py` |
| GitHub Action amb `pytest` (regla 5) | Ningú l'ha creada encara, i `.github/` no és de cap rol | Acord de l'equip | Els tests es passen en local |
