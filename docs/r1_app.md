# R1 · Esquelet d'`app`: sessió, esdeveniments, configuració i casos d'ús (`r1/app-skeleton`)

> Rol **R1 · Plataforma** (Joan). Seccions **7.1** (capes), **9.1** (interfície d'`app`), **10.1–10.2** (fluxos) i **14.1** (configuració amb SHA-256). Apilada sobre `r1/read-study`.
> Tot es prova amb dades sintètiques. `app` no importa Qt (hi ha un test que ho comprova).

## 0. Resum: què ha fet R1 (12/12/2026)

| Tasca | Estat | Què vol dir |
|---|---|---|
| JO-1 · Cadena de «Analitzar» | ✅ codi i tests | Executa tots els passos en ordre. Si la peça d'un company encara no és a `main`, el pas surt «pendent» i no s'inventa cap resultat. |
| JO-8 · Estats finals | ✅ | Cada anàlisi acaba `completa`, `parcial`, `fallida` o `no_avaluable`, amb el pas i el motiu visibles. |
| JO-5 · Pestanya «Empremta» | ✅ | Taula múscul × costat (grau 0–5 i % de greix T1). «n/a» i «—» no es confonen mai amb un 0. Doble clic → el visor va al tall. |
| JO-6 · Ruta C (graus experts) | ✅ bloc 1 · ⚠ format provisional (Q9) | Botó «Graus experts…»: llegeix un CSV, valida fila a fila i en fa l'empremta i les troballes proposades. |
| JO-7 · Usuari a l'auditoria | ✅ · ⚠ provisional (RV5) | `--usuari dr.x` en obrir l'app; queda a cada entrada d'auditoria. No és una contrasenya. |
| EQ-6 · Prova real amb el fantoma | `parcial` | Fusió, segmentació i QC fets; la resta espera H1 (Pol) i H2 (Jaume). Ruta C: `completa`. |
| JO-2 · JO-4 | ⏳ bloquejades | Esperen JR-4 (casos d'ús de revisió) i JR-7 (format de l'informe), del Jordi. |
| JO-3 | ⏳ bloquejada | Espera els criteris del reinici de z (P12). |

Per provar-ho: `py -m muscledecode.ui.main --demo --usuari jtv` → obrir `sintetic_00` → «Analitzar».

## 1. Visió general i objectiu

`app` és la capa que orquestra. La `ui` li dona ordres i rep esdeveniments; `app` crida `io`, `processing` i, més endavant, `domain`. Aquestes tres capes no s'importen entre elles. Tot l'estat d'un estudi viu en una `Session` en memòria, que es buida en tancar-lo.

```text
ui ──ordres──► OpenStudy · RunAnalysis · CloseStudy ──► io.open_any (DICOM o sintètic)
 ▲                         │                          ──► preproc.fuse_stations, mask_to_geometry (R2)
 └──── EventBus ◄──────────┘                          ──► qc.run_qc (R2)
       StudyOpened · AnalysisProgress · AnalysisFinished · StudyClosed
```

## 2. Flux

| Cas d'ús | Què fa |
|---|---|
| `OpenStudy(session, bus).execute(ref)` | 1. Tanca l'estudi anterior, si n'hi ha.<br>2. Llegeix amb `io.open_any`, que serveix tant per a una carpeta DICOM com per a un estudi sintètic.<br>3. Omple `volumes`, `masks` (només les anotacions de les fonts sintètiques o expertes), `incidencies_lectura` i `series_repetides`.<br>4. Publica `StudyOpened`.<br>Si la lectura falla, la sessió queda buida. |
| `RunAnalysis(session, bus, config, etapes).execute(progress)` | **Cadena de la Ruta B (JO-1)**, en aquest ordre:<br>1. Fusió de cada seqüència (`fusio_<SEQ>`).<br>2. `segmentacio`: `ExpertImportSegmenter` amb els contorns i les referències de la sessió. Va abans del QC perquè el QC fa servir les màscares i les referències (com a `docs/r2_segmentacio.md`).<br>3. `qc`.<br>4. `n4` (PO-4).<br>5. `intensitat_relativa` (H1).<br>6. `observacions` (H2).<br>7. `escales` (H2).<br>8. `fingerprint` (H3; si la validació falla, no hi ha informe).<br>9. `signes`.<br>10. `troballes` → `session.fingerprint`, `session.findings`.<br>Les peces dels altres rols les busca `app/usecases/etapes.py` pel nom de la secció 3 de `docs/tasques_equip.md`. Si encara no són a `main`, el pas i els que en depenen queden **`pendent`** amb el motiu: mai un resultat inventat.<br>**Estat final (JO-8)** a `session.resultat` i a `AnalysisFinished(ok, estat, pas, motiu)`: `completa`, `parcial` (passos pendents, o un error en una seqüència que no és T1), `fallida` (el pas i el motiu) o `no_avaluable` (sense T1, error d'orientació o `grau_t1` no avaluable). Abans de començar es descarten tots els resultats anteriors, i amb `fallida` o `no_avaluable` no es conserva cap troballa ni fingerprint. |
| `CloseStudy(session, bus).execute()` | `Session.clear()` buida tots els contenidors in situ (qui en guardés una referència tampoc hi troba res) i publica `StudyClosed`. |
| `AnalyzeExpertAnnotations(session, bus, config).execute(anotacions)` | **Ruta C, bloc 1 (JO-6).** Els graus que posa el metge a cada múscul (llegits amb `io.sources.expert_annotations`) es converteixen en regions amb `escales_expert`, i d'aquí `build_fingerprint_expert` → signes → troballes «proposada». Cada fila rebutjada (falta una columna, múscul desconegut, valor fora de 0–5, duplicat, «n/a») surt com a pas `error` amb el número de fila i el motiu, i el resultat és `parcial`. Sense cap fila vàlida → `no_avaluable`. Si alguna cosa falla → `fallida` i no queda cap resultat. **Format provisional (Q9)**: columnes `id_regio, escala, valor, tall_index, x_mm, y_mm, z_mm`, separador `,` o `;`. |

**Configuració:** `config/default.yaml` es llegeix sense escriure res. El SHA-256 es calcula sobre els octets del fitxer i queda a l'auditoria de cada anàlisi, i més endavant anirà a `proveniencia` [PS]. Les seccions `qc` i `fusio` només accepten claus que existeixin al codi de R2: una errada tipogràfica dona `ConfigError` en lloc de quedar ignorada. Un test comprova que els valors coincideixen amb `DEFAULT_QC_PARAMS`.

**Font sintètica** (`io/sources/synthetic.py`, carpeta de R1 segons 7.2): talla el fantoma de R3 en dues estacions que se solapen, amb guanys diferents, i les lliura amb el mateix contracte que `read_study` (RAS+, `float32`, de només lectura, pseudònims). Les màscares de veritat hi van com a anotacions amb `font="expert"` (P8). Les referències de veritat (`greix_subcutani`, `fons`, `femur`, `cos`…) hi van com a `StudyReadResult.referencies`, amb la seva geometria: la segmentació les porta al volum i les fa servir Ĩ (PO-2, H1). Serveix per a la demo i per als tests, sense cap fitxer.

## 3. Arquitectura i fitxers

```text
muscledecode/app/
  session.py          Session, AuditEntry
  events.py           EventBus, StudyOpened, StudyClosed, AnalysisProgress, AnalysisFinished, FindingUpdated, ReportReady
  config.py           Config, load_config, ConfigError, DEFAULT_CONFIG_PATH
  usecases/           open_study.py · run_analysis.py · close_study.py
                      etapes.py (peces de R2 i R3 que endolla RunAnalysis; None = pendent)
                      expert_route.py (Ruta C, JO-6)
muscledecode/io/sources/
  expert_annotations.py  lector provisional (Q9) dels graus experts: validació fila a fila
  synthetic.py        SyntheticStudyRef, synthetic_ref, read_synthetic
  dicom_folder.py     open_any (despatx per tipus de referència)
muscledecode/ui/
  views/fingerprint.py   pestanya «Empremta» (JO-5): taula múscul × costat; doble clic → el visor va al tall
  widgets/display.py     fingerprint_rows(): el fingerprint en files, sense Qt (es prova sol)
  main.py                --usuari ID (JO-7, provisional RV5)
config/default.yaml   paràmetres de QC i de fusió, amb l'origen de cada valor ([PS] o PROPOSTA)
tests/unit/app/test_app_core.py          cadena de RunAnalysis amb etapes falses (JO-1, JO-8)
tests/unit/app/test_app_ruta_c.py        Ruta C i usuari a l'auditoria (JO-6, JO-7)
tests/unit/io/test_io_expert_annotations.py  lector de graus experts
tests/unit/io/test_io_synthetic_source.py 6 tests
tests/unit/ui/test_ui_window.py · test_ui_display.py  pestanya Empremta, botó «Graus experts…», --usuari
tests/security/test_no_disk_writes.py    + test dels casos d'ús d'app amb l'audit hook
```

## 4. Exemple d'ús

```python
from muscledecode.app import Session, EventBus, OpenStudy, RunAnalysis, CloseStudy, AnalysisProgress
from muscledecode.io import synthetic_ref, list_studies

session, bus = Session(), EventBus()
bus.subscribe(AnalysisProgress, lambda e: print(e.pas, e.percent, e.estat))
OpenStudy(session, bus).execute(synthetic_ref())          # o list_studies(Path(...))[0]
RunAnalysis(session, bus).execute()
print(session.qc.capacitats, session.derived["fusio_T1"].data.shape)
CloseStudy(session, bus).execute()                        # sessió buida
```

```bash
python -m pytest tests/unit/app tests/security -q
```

## 5. Limitacions i rendiment

- **Avui a `main`** (sense H1 ni H2), l'estudi sintètic acaba `parcial`: fusió, segmentació i QC fets; N4, Ĩ, observacions, escales, fingerprint, signes i troballes pendents. Amb funcions falses als tests (`tests/unit/app/test_app_core.py`), la cadena genera un fingerprint vàlid i troballes «proposada».
- `observacions_regions` necessita `quantificacio.focus_min_mm2` a la configuració (D2, valor sense font): fins que el Jaume no hi afegeixi la seva secció, el pas queda pendent. `escales_t1` rep la secció `grading` de la configuració com a llindars: ⚠ cal confirmar-ho amb el Jaume (contracte H2).
- Falten els casos d'ús que depenen de peces que encara no existeixen:
  - `EditContour` depèn de la segmentació (R2);
  - `ApplyDecision`, `ComparePatterns` i `BuildReport` depenen de la revisió, el Motor 2 i l'informe (R4);
  - `SaveFinalReport` depèn del format de l'informe, que és ⚠ PENDENT (9.1). El test de seguretat ja preveu una carpeta autoritzada.
- **Qui aplica els efectes del QC a les mesures (D5/C9):** no està decidit. La proposta de la guia és una taula única «incidència → mesures → codi» al fingerprint (R4). `app` no ho fa.
- **Usuari (JO-7, PROVISIONAL fins RV5):** `--usuari dr.x` en obrir l'aplicació. Es valida (1–32 caràcters, sense espais, per no convidar a posar-hi el nom complet) i va a cada `AuditEntry` (obrir, analitzar, Ruta C). No és autenticació: no hi ha contrasenya. Es manté en tancar l'estudi; l'auditoria del cas, no.
- **Pestanya «Empremta» (JO-5):** «n/a» (no avaluable, cursiva, motiu al tooltip) i «—» (sense dada) es veuen sempre diferents d'un 0. El % és la proporció de l'àrea amb senyal de greix en T1 (no és PDFF). Només mostra el que hi ha al fingerprint: avui, a `main`, la Ruta B no en fa (vegeu el primer punt) i la pestanya només s'omple amb la Ruta C.
- **EQ-6 (12/12/2026):** app sencera sobre el fantoma sense cap peça falsa → `parcial`, pas `n4`: fusió (2 estacions, 14 talls), segmentació (16 màscares + 5 referències) i QC (2 incidències) fets; els altres 7 passos, pendents. Ruta C sobre el mateix fantoma → `completa`, empremta vàlida i troballes proposades.
- **Encara no es pot fer:** JO-2 i JO-4 depenen dels casos d'ús de Jordi (JR-4: `ApplyDecision`, `BuildReport`) i del format de l'informe (JR-7). JO-3 (enllaç automàtic del reinici de z, P12) espera els criteris del visor de casos.
- Només es fusionen les seqüències per a les quals R2 té regla. DTI i `DESCONEGUDA` no es fusionen.
- Rendiment: l'anàlisi de l'estudi sintètic (2 estacions × 8 talls × 128 × 224 i 16 màscares) triga menys d'1 s. Amb 4 estacions de 45 × 294 × 448: fusió 0,7 s i QC 1,1 s (mesures de R2).
