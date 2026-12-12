# R1 · Sessió, configuració i anàlisi a l'aplicació

> Rol **R1 · Plataforma** (Joan). Seccions **7.1** (capes), **9.1** (interfície d'`app`), **10.1–10.2** (fluxos) i **14.1** (configuració amb SHA-256).
> Tot es prova amb dades sintètiques. `app` no importa Qt (hi ha un test que ho comprova).

## 0. Resum: què ha fet R1 (12/12/2026)

| Tasca | Estat | Què vol dir |
|---|---|---|
| JO-1 · Cadena de «Analitzar» | ✅ codi i tests | Executa tots els passos en ordre. Si la peça d'un company encara no és a `main`, el pas surt «pendent» i no s'inventa cap resultat. |
| JO-8 · Estats finals | ✅ | Cada anàlisi acaba `completa`, `parcial`, `fallida` o `no_avaluable`, amb el pas i el motiu visibles. |
| JO-5 · Pestanya «Empremta» | ✅ | Taula múscul × costat (grau 0–5 i % de greix T1). «n/a» i «—» no es confonen mai amb un 0. El doble clic obre el tall si és al volum. |
| JO-6 · Ruta C (graus experts) | ✅ bloc 1 · ⚠ format provisional (Q9) | Botó «Graus experts…»: llegeix un CSV, valida fila a fila i en fa l'empremta i les troballes proposades. |
| JO-7 · Usuari a l'auditoria | ✅ · ⚠ provisional (RV5) | `--usuari dr.x` en obrir l'app; queda a cada entrada d'auditoria. No és una contrasenya. |
| EQ-6 · Prova real amb el fantoma | `completa` | Les rutes B i C generen empremtes vàlides i troballes proposades. Prova de fallada controlada a la UI. |
| JO-2 · JO-4 | Pendents a la UI | JR-4 ja permet revisar i construir l'informe en memòria. El format definitiu depèn de JR-7. |
| JO-3 | ⏳ bloquejada | Espera els criteris del reinici de z (P12). |

Per provar-ho: `py -m muscledecode.ui.main --demo --usuari jtv` → obrir `sintetic_00` → «Analitzar».

## 0a. Ús per al metge: carpeta DICOM → anàlisi → revisió → informe PDF

1. **Obrir**: doble clic a `MuscleDecode.bat` (o `py -m muscledecode.ui.main`). La pantalla d'inici explica què cal fer. **Entrada = la carpeta d'un pacient** amb els fitxers DICOM (exportació del PACS o del CD; pot tenir subcarpetes per sèrie). Botó «Obrir carpeta del pacient…» o arrossegar-la a la finestra (o damunt del `.bat`). Cada carpeta rep un pseudònim (`pacient_01`…): **mai es mostra el nom de la carpeta**. Si la carpeta no és bona, la pantalla d'inici diu què cal triar.
2. **Analitzar**: en obrir-la, l'anàlisi comença sola (es pot repetir amb «Analitzar»).
3. **Revisar** (JO-2, amb `ApplyDecision` de JR-4): pestanya lateral «Troballes» → seleccionar (Ctrl/Maj + clic, o «Seleccionar pendents») → «Acceptar», «Rebutjar» o «No avaluable…» (demana el motiu). Una entrada d'auditoria per troballa, amb qui revisa («Qui revisa?» a l'inici o `--usuari`).
4. **Informe** (JO-4): pestanya «Informe». Diu què falta fins que tot està revisat; després mostra la vista prèvia (igual que el PDF) i «Desar informe PDF…». El PDF es fa **en memòria** (`ui/report_pdf.py`, Qt) i `app.SaveFinalReport` el desa: **única escriptura al disc**, només on tria el metge, i només si l'exportació és permesa (estudis sintètics sempre; casos clínics només amb `informe.exportacio_autoritzada: true`, que per defecte és `false`). A l'auditoria hi va el nom del fitxer, mai la ruta. Test de seguretat: `test_final_report_pdf_is_written_only_where_the_doctor_chose`.

El PDF porta: capçalera (pseudònim, data, qui revisa, versió), avís **ESTUDI SINTÈTIC** si escau, resum, imatge de referència amb contorns, taula de l'empremta, el text de l'informe de R4 (cada frase enllaçada a un camp), qualitat de la imatge i traçabilitat.

**Estudis per practicar**: `py tools/r1_estudis_demo.py CARPETA --n 3` escriu pacients DICOM sintètics (fantoma de cuixa, dues estacions T1) fora del repositori. Porten la marca `[MD-SINTETIC seed=… nz=…]` a SeriesDescription; en obrir-los, `OpenStudy` hi afegeix els contorns i les referències de veritat del fantoma (`io.sources.synthetic.attach_synthetic_truth`) i la cadena real arriba fins a l'informe. Una carpeta DICOM real no porta la marca i no rep cap contorn: sense segmentació automàtica (PO-8), l'anàlisi hi surt `parcial`.

## 0b. Interfície tipus Starviewer (branca `r1/ui-visor-starviewer`)

Disposició del mockup: miniatures de sèries a l'esquerra · visors al centre amb barra d'eines · panells a la dreta (Músculs, Troballes, Anàlisi) · pestanya «Empremta». Tema fosc. Tot amb PySide6 + pyqtgraph; els càlculs són a `ui/widgets/display.py` (sense Qt, provats sols).

| Què | Com s'usa |
|---|---|
| Finestra/nivell | Eina **W** + arrossegar (horitzontal = contrast, vertical = brillantor), o **botó dret** amb qualsevol eina. Preajustos per percentils (a la RM la intensitat no té unitats fixes). |
| Desplaçar · Zoom | Eines **P** i **Z**; també **botó del mig** (desplaçar) i **Ctrl+roda** (zoom). |
| Passar talls | **Roda**, **↑/↓**, **RePàg/AvPàg** (de 5 en 5), **Inici/Fi**. |
| Mesurar | Eina **M** + arrossegar: distància en mm (la imatge es pinta en mm, amb la mida de píxel de l'afí). |
| Vista inicial | **R**: imatge sencera, zoom 1× i finestra automàtica. |
| Cantonades | Pseudònim i sèrie · tall · W/L · zoom i mida de píxel. D/E/A/P als costats, sempre des de l'afí. **Mai** nom ni identificadors. |
| Miniatures | Clic: la sèrie va a la vista activa. |
| Vistes 1×1 · 1×2 · 2×2 | Tecles **1**, **2**, **4**. Les vistes noves s'omplen soles. Vista activa = vora blava. **Sincronització per posició física** (mm, amb l'afí de cada sèrie, no pel número de tall); si una sèrie no arriba a aquella altura, ho diu: «fora del volum (sinc.)». |
| Troballes | Llista de troballes proposades; clic = la vista activa va al tall. Acceptar/corregir/rebutjar arribarà amb JR-4 (JO-2). |

Fitxers nous: `ui/widgets/{viewer_grid, viewer_toolbar, series_strip, findings_panel}.py`, `ui/theme.py`. Reescrits: `ui/widgets/slice_viewer.py`, `ui/views/review.py`. Tests: `tests/unit/ui/test_ui_viewer.py` (inclou ratolí de debò) i ampliacions de `test_ui_display.py` i `test_ui_window.py`.

## 1. Visió general i objectiu

`app` és la capa que orquestra. La `ui` li dona ordres i rep esdeveniments; `app` crida `io`, `processing` i `domain`. Aquestes tres capes no s'importen entre elles. Tot l'estat d'un estudi viu en una `Session` en memòria, que es buida en tancar-lo.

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

**Configuració:** `config/default.yaml` es llegeix sense escriure res. El SHA-256 es calcula sobre els octets del fitxer i es registra a `proveniencia`. L'auditoria en conserva els primers dotze caràcters. Les seccions `qc` i `fusio` només accepten claus que existeixin al codi de R2: una errada tipogràfica dona `ConfigError` en lloc de quedar ignorada. Un test comprova que els valors coincideixen amb `DEFAULT_QC_PARAMS`.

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
tests/unit/app/test_app_core.py          cadena de RunAnalysis amb etapes reals i dobles de prova (JO-1, JO-8)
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

## 5. Integració i límits

- **Ruta B.** `RunAnalysis` aplica N4 al volum fusionat, calcula la intensitat relativa i passa les opcions de `quantificacio_t1` a `observacions_regions`. La segmentació necessita contorns experts i referències de greix subcutani i fons. Sense aquestes entrades el procés queda parcial.
- **Focus (Q2).** La font `SyntheticStudyRef` admet `demo.focus_min_mm2 = 0.0` per comptar tots els focus del fantoma. El registre del pas ho indica. Per a les altres fonts cal un valor explícit a `quantificacio.focus_min_mm2`. Si falta, les mesures queden pendents.
- **Mercuri (D4).** `Thresholds.des_de_config` llegeix `grading`. Provisionalment, els graus sense calibrar es marquen com a `no_avaluable`. La pestanya «Empremta» manté el percentatge T1 quan es pot mesurar i mostra el motiu del grau no avaluable en passar-hi el ratolí. «—» indica que manca la dada.
- **QC (D5).** L'aplicació exclou els vòxels de `mascares_exclusio` del càlcul del greix T1. JR-2 aplica els efectes del control de qualitat al fingerprint abans d'avaluar signes i proposar troballes. Les observacions originals continuen disponibles a la sessió. Queda pendent la comprovació del camp de biaix N4 per estació.
- **Ruta C (Q9).** El CSV encara té format provisional. L'auditoria permet relacionar els graus amb les files d'origen. Cal seleccionar el fitxer de l'estudi correcte, perquè el format provisional no inclou cap identificador d'estudi. El visor avisa si el tall demanat queda fora del volum seleccionat.
- **Tasques pendents.** Revisió i informe a la interfície (JO-2 i JO-4), reinici de z (JO-3), format definitiu de graus experts (JO-6) i acord sobre l'identificador de l'usuari (JO-7, RV5). Només es fusionen les seqüències amb regla de R2.

## 6. Prova d'integració EQ-6 (12/12/2026)

Amb les funcions reals i la configuració per defecte, els tres fantomes de la demo han completat la Ruta B. Cada estudi ha generat una empremta vàlida amb 16 regions, 8 files bilaterals i 84 troballes proposades per revisar. La Ruta C també ha generat una empremta vàlida després de canviar de ruta. Aquests resultats verifiquen el funcionament del programari amb dades sintètiques.

El test `test_open_analyze_contours_and_close` obre el fantoma a Qt, prem «Analitzar», comprova la taula i el visor i repeteix l'anàlisi amb una clau de QC desconeguda. La segona execució acaba en `fallida`, identifica el pas de configuració i buida l'empremta i les troballes. La prova d'importació d'un CSV inexistent comprova el mateix comportament a la Ruta C.
