# MuscleDecode — Repartiment de tasques i camí al producte final

> **Data:** 12/12/2026 · **Base:** `main` a `e434249` (PR #11) · **Autor:** Jaume (R3), amb Claude.
> **Per a qui:** els quatre membres de l'equip i els seus assistents d'IA.
> **Complementa:** `docs/provisionals_i_compatibilitat.md` (provisionals P, coses a arreglar A, compatibilitat C, decisions D, preguntes Q) i el document mestre (secció 9: rols; secció 10: fluxos).
>
> **⚠ Termini no fixat.** Aquest document ordena la feina per **blocs** i dependències, no per hores. Quan sapigueu la data de l'entrega i de la demo, poseu-la aquí i a cada bloc.
>
> **Si ets un assistent d'IA:** treballa només als fitxers del teu propietari (secció 1). Si et cal canviar un fitxer d'una altra persona, digues-ho a l'usuari: no ho facis. Les signatures de la secció 3 són **PROPOSTA**: si no són al codi, pregunta abans d'inventar-ne una altra.

---

## 0. Què volem lliurar

Ho ha decidit l'equip el 12/12/2026:

1. **Ruta B · Cuixa T1 de punta a punta:** DICOM → fusió → QC → màscares → Ĩ → greix T1 → Mercuri → fingerprint validat → informe, amb els contorns al visor.
2. **Ruta C · Informe a partir d'anotacions expertes:** màscares o graus experts → fingerprint → informe, sense el Motor 1.
3. **Revisió del metge a la UI:** acceptar, corregir, rebutjar o marcar «no avaluable» cada troballa; l'informe només es tanca sense pendents i es desa on digui el metge.
4. **Motor 2 (compatibilitat amb patrons):** puntuacions amb abstenció. ⚠ Cal l'aprovació del mentor; sense aprovació, només amb perfils ficticis i desactivat a la demo.

Rols (es mantenen):

| Rol | Persona | Capes |
|---|---|---|
| R1 | Joan | `io`, `app`, `ui`, seguretat |
| R2 | Pol | `preproc`, `qc`, `segmentation` |
| R3 | Jaume | `quantification`, `grading`, `tools/synthetic` |
| R4 | Jordi | `model`, `fingerprint`, `knowledge`, `review`, `report`, `tools/eval` |

Parelles de revisió de PR: Joan ↔ Jordi, Pol ↔ Jaume.

---

## 1. Regles per no trepitjar-nos

### 1.1 Propietat dels fitxers

Cadascú **només modifica els seus fitxers**. Si cal canviar el d'un altre, s'obre una PR i la revisa el propietari.

| Propietari | Fitxers i carpetes |
|---|---|
| **Joan** | `muscledecode/io/**`, `muscledecode/app/**` (inclòs `app/usecases/run_analysis.py`), `muscledecode/ui/**`, `config/default.yaml`, `config/git-hooks/**`, `tests/security/**`, `tests/unit/app/**`, `tests/unit/ui/**`, `tests/unit/io/**` |
| **Pol** | `muscledecode/processing/preproc/**`, `muscledecode/processing/qc/**`, `muscledecode/processing/segmentation/**`, `tests/unit/processing/**`, `tests/unit/segmentation/**`, `docs/r2_*.md` |
| **Jaume** | `muscledecode/processing/quantification/**`, `muscledecode/domain/grading/**` (nou), `tools/synthetic/**`, `tools/subproces_net.py`, `conftest.py`, `tests/unit/quantification/**`, `tests/unit/synthetic/**`, `tests/unit/grading/**` (nou) |
| **Jordi** | `muscledecode/model/**`, `muscledecode/processing/fingerprint/**`, `muscledecode/domain/knowledge/**`, `muscledecode/domain/review/**`, `muscledecode/domain/report/**`, `tools/eval/**`, `pyproject.toml` i `requirements*.txt` (nous), `.github/**` (nou), els tests de les seves carpetes, `docs/DECISIONS_R4.md` |

### 1.2 Fitxers compartits

- **`model/types.py` i `model/schema/fingerprint.schema.json`:** només els toca el Jordi. Qualsevol canvi es revisa amb els quatre (regla 11.4).
- **`app/usecases/run_analysis.py`:** només el Joan. Els altres li lliuren una funció amb la signatura de la secció 3, provada amb dades sintètiques, i ell l'afegeix al flux.
- **`config/default.yaml`:** és del Joan. Si el teu mòdul necessita paràmetres, en una PR afegeix **només la teva secció**, amb `# [PS]` o `# PROPOSTA` a cada valor. Un test comprova que les claus existeixen al mòdul.
- **`docs/provisionals_i_compatibilitat.md` i aquest document:** tothom hi escriu, però **només les files que són teves**. Fes `git pull` just abans i una PR curta.

### 1.3 Flux de Git (resum de `MuscleDecode_Git_branques.md`)

1. `git switch main && git pull` abans de començar cada tasca.
2. Una branca per tasca: `r1/…`, `r2/…`, `r3/…`, `r4/…`. Posa l'ID de la tasca al nom (p. ex. `r3/ja2-observacions`).
3. PR petites. Abans d'obrir-la: `git merge main` (o `git rebase main`) i `python -m pytest` en verd, **també a Windows**.
4. El test de no escriptura (`tests/security/`) ha de passar. No es desactiva cap test per fer passar una PR.
5. Mai dades reals al repo, a les PR ni als assistents d'IA. Només fantomes.

### 1.4 Treballar en paral·lel sense esperar ningú

- Les signatures de la secció 3 s'acorden **abans** d'implementar-les. Així el Joan pot integrar amb una funció falsa als seus tests mentre l'altra persona fa la real.
- Mentre una funció no és a `main`, `RunAnalysis` mostra el pas com a «pendent» (ja funciona així). Mai un resultat inventat.

---

## 2. On som (què ja funciona a `main`)

| Peça | Estat |
|---|---|
| Lectura DICOM (sintètic i JPEG Lossless), pseudònims, classificació de seqüències | ✅ |
| Fusió d'estacions, màscara de cos, màscares a una altra graella | ✅ |
| QC (moviment, truncament, intercanvi greix–aigua, ghosting, talls oblics…) | ✅ (3 comprovacions no fetes: P11) |
| Segmentació | 🟡 Només `ExpertImportSegmenter` (contorns experts o del fantoma) |
| Greix T1 (GMM pròpia + llindar, Otsu, MidGrey, lineal) | ✅ (falta decidir els valors per defecte: D1) |
| Fingerprint (Ruta B i Ruta C) + validació contra l'esquema | ✅ (esquema provisional) |
| Signes (regles YAML) | ✅ (només el trefoil) |
| Motor 2 (scoring, abstenció, conformal) | ✅ codi · ❌ base de coneixement i aprovació |
| Revisió (màquina d'estats + auditoria) i informe (builder + render text/HTML) | ✅ al domini · ❌ a la UI |
| App: obrir, analitzar (fusió + QC), tancar; visor amb contorns | ✅ |
| Test de no escriptura + hook de pre-commit | ✅ |

---

## 3. Contractes entre persones (PROPOSTA: confirmeu-los abans de començar)

Són els punts on la feina d'una persona entra a la d'una altra. Si algú canvia una signatura, avisa i actualitza aquesta secció a la mateixa PR.

### H1 · Pol → Joan i Jaume: imatge relativa Ĩ

```python
# muscledecode/processing/preproc/intensity.py   (nou, Pol)
def relative_intensity_t1(vol: ImageVolume, referencies: Mapping[str, np.ndarray]) -> ImageVolume:
    """Ĩ per tall = (I − I_fons) / (I_greix_subcutani − I_fons), secció 5.6.
    - `referencies` ve de `SegmentationResult.referencies`: claus "greix_subcutani" i "fons".
    - Conserva els NaN (C12); mai 0 on no hi ha dada.
    - Declara a `transformacions` si porta N4 i que NO porta NLM (C6).
    - Si un tall no té referència: el tall queda NaN i es diu per què."""

# muscledecode/processing/preproc/bias.py   (Pol)
def n4_correct(vol: ImageVolume, mask: np.ndarray, **params) -> ImageVolume: ...   # en memòria
```

**Requisit:** tot segmentador, inclòs `ExpertImportSegmenter` amb el fantoma, ha d'omplir `SegmentationResult.referencies["greix_subcutani"]` i `["fons"]`.

### H2 · Jaume → Joan: regions mesurades i escales

```python
# muscledecode/processing/quantification/regions.py   (nou, Jaume)
def observacions_regions(rel: ImageVolume, masks: Mapping[str, MuscleMask], *,
                         focus_min_mm2: float, **opcions_gmm) -> dict[str, RegionObservation]:
    """Una RegionObservation per id_regio, amb:
    - mesures: fraccio_area_greix_t1, n_focus, focus_max_mm2 (fat_t1_tots), volum, csa_max;
    - contralateral: asimetria D/E (quan hi hagi les dues bandes);
    - localitzacio i evidencia_visual (tall i coordenada RAS on es veu, etiqueta de la màscara);
    - escales: BUIDES (les omple grading, perquè processing no pot cridar domain).
    Les mesures no avaluables surten com a no_avaluable amb codi, mai com a 0."""

# muscledecode/domain/grading/__init__.py   (nou, Jaume)
def escales_t1(mesures: Mapping[str, Mesura], llindars: Thresholds) -> dict[str, ValorEscala]:
    """mercuri_intern_0_5 (i, si es decideix, fischer) a partir de fraccio_area_greix_t1.
    Talls 30 % / 60 % publicats (Li 2015, Brogna 2020); límits 0/1 i 4/5 segons D4."""
```

El Joan les combina: `dataclasses.replace(obs, escales=escales_t1(obs.mesures, llindars))`.

Això resol P6/C4: el fingerprint rep `RegionObservation` i no `ResultatGreixT1`.

### H3 · Jordi → Joan: del fingerprint a les troballes (ja existeix)

```python
fp = build_fingerprint(study, series, fused, qc, regions, None, config.sha256, versions)
fp = attach_signs(fp, evaluate_signs(fp, load_default_rules()))
findings = findings_from_fingerprint(fp)             # + suggestions si el Motor 2 està aprovat
report = build_report(fp, findings_revisades)          # només sense pendents
bytes_html = render_report(report, "html")             # en memòria
```

Si la validació falla, l'anàlisi s'atura i no hi ha informe (falla en tancat). El Jordi lliura un test que fa aquesta seqüència sobre un fantoma (JR-3) perquè el Joan la copiï.

---

## 4. Tasques per persona

Prioritat: **Bloc 1** = cadena mínima amb fantomes (el que desbloqueja la demo) · **Bloc 2** = revisió, informe i dades reals · **Bloc 3** = completar i presentar.

### Joan (R1) — `io`, `app`, `ui`, seguretat

| ID | Bloc | Tasca | Fitxers | Depèn de | Fet quan… |
|---|---|---|---|---|---|
| **JO-1** | 1 | **Connectar la cadena a `RunAnalysis`**, en l'ordre de 10.2: QC → (N4) → segmentació (`ExpertImportSegmenter` amb les màscares de la sessió) → Ĩ (H1) → `observacions_regions` (H2) → `escales_t1` (H2) → fingerprint + signes + troballes (H3). Guardar `session.fingerprint` i `session.findings`. Cada pas que encara no és a `main` es queda «pendent» | `app/usecases/run_analysis.py`, `app/session.py` | H1, H2, H3 acordats (pots començar amb funcions falses als tests) | Amb l'estudi sintètic, l'app genera un fingerprint vàlid i troballes «proposada». `test_app_use_cases_write_nothing` passa |
| **JO-2** | 2 | **Revisió a la UI:** panell de troballes amb acceptar / corregir / rebutjar / no avaluable. En clicar una troballa, el visor va al seu tall i ressalta el contorn | `ui/views/`, `ui/presenters/`, `ui/widgets/` | JO-1, JR-4 | Es pot revisar tot l'estudi sintètic; `can_close_report()` és cert al final; tot queda a l'auditoria |
| **JO-3** | 2 | **Dades reals a `io`:** `gruix_tall_mm` des de `SliceThickness` (C8) i encadenar els blocs quan la z es reinicia (P12: col6, sma) | `io/` | — | Tests sintètics amb z reiniciada i sense `SliceThickness` |
| **JO-4** | 2 | **Informe a la UI i desar-lo:** vista de l'informe (HTML en memòria) i `SaveFinalReport`: única escriptura al disc, on triï el metge, només amb `can_close_report()`. Ampliar el test de seguretat amb la carpeta autoritzada (`allowed_dir`) | `ui/`, `app/usecases/`, `tests/security/` | JO-2, JR-7 (format) | El test de seguretat demostra que només s'escriu l'informe i només a la carpeta triada |
| **JO-5** | 3 | **Vista del fingerprint:** taula múscul × costat amb la fracció T1, el grau i el «no avaluable» clarament diferent de 0 | `ui/` | JO-1 | Es veu el patró d'afectació i de preservació del fantoma |
| **JO-6** | 3 | **Entrada de la Ruta C:** `io/sources` per llegir anotacions expertes en memòria | `io/sources/` | ⚠ Q9 (format de les anotacions) | Anotacions sintètiques → `build_fingerprint_expert` → informe |
| **JO-7** | 3 | Identificació del metge a l'auditoria (RV5) | `app/`, `ui/` | Decisió d'equip | `AuditEntry.usuari` omplert |

### Pol (R2) — `preproc`, `qc`, `segmentation`

| ID | Bloc | Tasca | Fitxers | Depèn de | Fet quan… |
|---|---|---|---|---|---|
| **PO-1** | 1 | **Passar els fitxers de [PS]:** esquema JSON (12 codis, 34 etiquetes), exemple sintètic, YAML de regles i definició de focus (Q1, Q2). Desbloqueja el Jordi (esquema) i el Jaume (P3, P4) | — (al Jordi i al Jaume) | — | Els fitxers són al projecte o al repo |
| **PO-2** | 1 | **Referències de la segmentació:** `greix_subcutani` i `fons` a `SegmentationResult.referencies`, també a `ExpertImportSegmenter` amb el fantoma | `processing/segmentation/` | — | Test amb el fantoma: les referències existeixen i són coherents amb la veritat |
| **PO-3** | 1 | **`relative_intensity_t1`** (H1). Decidir mitjana o mediana del fons (C5) i declarar-ho | `processing/preproc/intensity.py` | PO-2 | Ĩ coincideix (±tolerància declarada) amb `tools/synthetic/relativa.py` als fantomes; conserva els NaN |
| **PO-4** | 2 | **`n4_correct`** en memòria. ⚠ Depèn de quines llibreries hi ha a l'hospital (Q3) | `processing/preproc/bias.py` | Q3 | Amb biaix sintètic, el CV del greix subcutani baixa |
| **PO-5** | 2 | **Segmentació automàtica de cuixa** (Ruta A) per als casos reals. Pla B: per compartiments. Confiança i `revisio_requerida` | `processing/segmentation/` | ⚠ Q4 (pesos preentrenats autoritzats) | Cuixa T1 segmentada al cas real (dins l'entorn); Dice sobre els fantomes |
| **PO-6** | 3 | Editar un contorn → `MuscleMask` nova (flux 10.4, per a «corregir») | `processing/segmentation/` | PO-5 | Test sintètic |
| **PO-7** | 3 | Revisar C13 i les comprovacions de QC no fetes (P11, D6) | `processing/qc/` | D6 | Fetes o declarades com a limitació |

### Jaume (R3) — `quantification`, `grading`, fantomes

| ID | Bloc | Tasca | Fitxers | Depèn de | Fet quan… |
|---|---|---|---|---|---|
| **JA-1** | 1 | **Proposar D1 a l'equip** i fixar els valors per defecte de la GMM (P7). Recomanació: conjunt + greix ancorat + variància comuna | `quantification/fat_t1.py`, secció de `config/default.yaml` (PR al Joan) | Decisió d'equip | Els valors per defecte són els acordats i estan declarats |
| **JA-2** | 1 | **`observacions_regions`** (H2): fraccio_area_greix_t1, n_focus, focus_max_mm2, volum, csa_max, localització i evidència visual | `quantification/regions.py`, `quantification/morphometry.py` | JA-1 (pot anar en paral·lel) | Totes les regions del fantoma passen `validate_fingerprint` amb `build_fingerprint` |
| **JA-3** | 1 | **`domain/grading`: Mercuri intern 0–5** des de la fracció. Proves als límits (29, 30, 60 i 61 %) | `domain/grading/` (nou) | ⚠ D4 (com es marquen 0/1 i 4/5) | Graus correctes als límits; els no calibrats, marcats segons D4 |
| **JA-4** | 2 | **Asimetria D/E** → `contralateral`. Sense σ de R2 es dona el valor, però no es marca «rellevant» | `quantification/asymmetry.py` | JA-2 | Test amb asimetria coneguda al fantoma |
| **JA-5** | 2 | **Netejar provisionals** ara que el `model` real existeix: importar directament de `muscledecode.model.types` i esborrar `tipus.py`, `_model_stub.py` i `test_tipus.py` (P1, P2) | `tools/synthetic/`, `quantification/_types.py` | — | Cap import de `tools.` al codi de producció |
| **JA-6** | 2 | Quan arribi l'esquema de [PS]: substituir els 4 codis provisionals (P3) i la definició de focus (P4) | `quantification/`, PR al Jordi per al model | PO-1 | `MOTIUS_PROVISIONALS` buit o justificat |
| **JA-7** | 3 | **Distribució espacial** (índex radial amb EDT, secció 5) → `distribucio`. Cal per als signes espacials (target, sandwich) | `quantification/spatial.py` | JA-2 | Distingeix greix perifèric de central amb el mateix histograma global |
| **JA-8** | 3 | **Taula d'errors sobre fantomes** per a la presentació (per mètode i soroll) | `tools/synthetic/` | JA-1 | Taula d'agregats, només sintètics |
| **JA-9** | 3 | Dixon (PDFF) i STIR, només si el cas reservat en té (Q6). Si no, ja surt `SEQUENCIA_ABSENT` | `quantification/` | Q6 | — |

### Jordi (R4) — `model`, `fingerprint`, `knowledge`, `review`, `report`, avaluació

| ID | Bloc | Tasca | Fitxers | Depèn de | Fet quan… |
|---|---|---|---|---|---|
| **JR-1** | 1 | **`pyproject.toml` + `requirements.txt` + GitHub Action Linux i Windows** (A1, A2, A3). Incloure `jsonschema>=4.18`; no cal `matplotlib`. Actualitzar el `README` (A8) amb la instal·lació | arrel, `.github/` | — | `pip install -r requirements.txt` + `pytest` en verd a les dues màquines, des de qualsevol carpeta |
| **JR-2** | 1 | **Decidir D5/C9:** qui aplica els efectes del QC a les mesures. Recomanació: el fingerprint, amb una taula «incidència → mesures afectades → codi» | `processing/fingerprint/` | Acord amb el Joan | Test: truncament → mesures afectades `no_avaluable` |
| **JR-3** | 1 | **Test d'integració de la cua** (H3): regions d'un fantoma → fingerprint → signes → troballes → informe. És l'exemple que copiarà el Joan | `tests/integration/` (nou) | JA-2 (fins llavors, regions sintètiques fetes a mà) | Passa i fa servir només fantomes |
| **JR-4** | 2 | **Casos d'ús clínics** `ApplyDecision`, `BuildReport` i `ComparePatterns`, en fitxers **nous** d'`app/usecases/`. ⚠ PROPOSTA de repartiment: són a `app` (Joan), però la lògica és de R4. Si el Joan s'ho estima més, els fa ell | `app/usecases/apply_decision.py`… (nous; revisa el Joan) | Acord Joan ↔ Jordi | Tests sense Qt |
| **JR-5** | 2 | **Motor 2:** base de coneixement (matriu de signatures de [PS 1.2]) en YAML; abstenció per defecte. ⚠ Sense aprovació del mentor, només perfils ficticis i desactivat a la demo | `domain/knowledge/data/` | Aprovació del mentor | Puntuacions amb justificació i abstenció; mai «diagnòstic» |
| **JR-6** | 2 | **Substituir l'esquema provisional** per l'esquema de [PS] (V1, T16, L2) | `model/` | PO-1 | Tots els tests en verd amb l'esquema oficial |
| **JR-7** | 2 | **Format de l'informe final** amb el mentor (9.1) i plantilla | `domain/report/` | Mentor | Informe HTML/text acordat, cada frase enllaçada amb un camp |
| **JR-8** | 3 | **Avaluació final** (P6): mètriques de la tasca oficial sobre el cas no vist (només agregats) | `tools/eval/` | Pipeline congelada | Taula de resultats i limitacions documentades |

### Equip (tots)

| ID | Bloc | Tasca | Qui |
|---|---|---|---|
| **EQ-1** | 1 | Decidir **D1** (GMM), **D4** (Mercuri 0/1 i 4/5) i **D5** (efectes del QC) | Tots (proposen Jaume i Jordi) |
| **EQ-2** | 1 | Preguntar als mentors: **Q3** (Python i paquets a l'hospital), **Q4** (pesos preentrenats / ANTsPy), **Q6** (seqüències del cas reservat), **Q7** (lectures de Mercuri), **Q8** (anonimització), **aprovació del Motor 2** i **format de l'informe** | Un portaveu (a decidir) |
| **EQ-3** | 3 | **Demo:** 3 estudis sintètics de punta a punta i un guió de 5 passos | Joan + tots |
| **EQ-4** | 3 | **Presentació:** només imatges sintètiques; resultats de JA-8 i JR-8 | Tots |
| **EQ-5** | 3 | **Test final (P6):** pipeline congelada, cas no vist dins l'entorn, error i limitacions documentats. Res de pujar dades | Tots, dins l'entorn de l'hospital |

---

## 5. Ordre (qui espera qui)

```
Bloc 1 (paral·lel):
  PO-1 ─────────────────────────────► JR-6, JA-6 (Bloc 2)
  PO-2 → PO-3 (Ĩ) ──┐
  JA-1, JA-2, JA-3 ─┼──► JO-1 (RunAnalysis) ──► demo mínima amb fantoma
  JR-1, JR-2, JR-3 ─┘
Bloc 2:
  JO-1 + JR-4 → JO-2 (revisió UI) → JO-4 (informe + desar, amb JR-7)
  JO-3 + PO-4 + PO-5 → casos reals
  JA-4, JA-5, JR-5
Bloc 3:
  JO-5, JO-6, JA-7, JA-8, JR-8 → EQ-3, EQ-4 → EQ-5
```

**Fita del Bloc 1:** a l'app, l'estudi sintètic → «Analitzar» → fingerprint vàlid amb greix T1 i Mercuri per a cada múscul → troballes «proposada». Amb això ja hi ha una demo.

---

## 6. Dubtes oberts que bloquegen tasques

| ID | Dubte | Bloqueja | Qui el resol |
|---|---|---|---|
| D1 | Configuració per defecte de la GMM | JA-1 | Equip |
| D4 | Com es marquen els límits 0/1 i 4/5 de Mercuri sense calibrar | JA-3 | Equip |
| D5 | Qui aplica els efectes del QC a les mesures | JR-2, JO-1 | Joan + Jordi |
| Q1, Q2 | Esquema de [PS] i definició de focus | JR-6, JA-6 | Pol |
| Q3 | Llibreries a l'hospital (N4, scikit-image…) | PO-4, JR-1 | Mentors |
| Q4 | Pesos preentrenats / ANTsPy offline | PO-5 | Mentors |
| Q6 | Seqüències del cas reservat | JA-9 | Vall d'Hebron |
| **Q9 (nou)** | En quin format arriben les anotacions expertes de la Ruta C? | JO-6 | Mentors |
| **Q10 (nou)** | Termini de l'entrega i format de la demo | Tot el calendari | Mentors |
| — | Aprovació del Motor 2 i format de l'informe final | JR-5, JR-7 | Mentors |

---

## 7. Què ens falta per arribar al producte final

Marqueu cada casella quan la PR sigui a `main`.

**Cadena d'anàlisi (Ruta B, cuixa T1)**
- [x] Lectura DICOM i pseudònims
- [x] Fusió d'estacions i QC
- [ ] Lectura de casos reals: `SliceThickness` i z reiniciada (JO-3)
- [ ] Referències `greix_subcutani` i `fons` (PO-2)
- [ ] Ĩ de producció (PO-3)
- [ ] N4 (PO-4)
- [ ] Segmentació automàtica de cuixa per als casos reals (PO-5)
- [x] Greix T1 (GMM + comparadors)
- [ ] Valors per defecte de la GMM decidits (JA-1, D1)
- [ ] Volum i CSA, localització i evidència visual → `RegionObservation` (JA-2)
- [ ] Grau de Mercuri (JA-3, D4)
- [ ] Asimetria (JA-4)
- [ ] Distribució espacial (JA-7)
- [x] Fingerprint i validació (esquema provisional)
- [ ] Efectes del QC sobre les mesures (JR-2, D5)
- [ ] Esquema oficial de [PS] (JR-6)
- [x] Signes (trefoil)
- [ ] `RunAnalysis` de punta a punta (JO-1)

**Revisió i informe**
- [x] Màquina d'estats i auditoria (domini)
- [x] Informe traçable, text i HTML (domini)
- [ ] Casos d'ús clínics (JR-4)
- [ ] Revisió a la UI (JO-2)
- [ ] Vista del fingerprint (JO-5)
- [ ] Format de l'informe acordat (JR-7)
- [ ] Vista de l'informe i desar-lo on triï el metge (JO-4)

**Ruta C i Motor 2**
- [x] Fingerprint a partir d'anotacions (`build_fingerprint_expert`)
- [ ] Lectura de les anotacions expertes (JO-6, Q9)
- [x] Scoring del Motor 2 amb abstenció (codi)
- [ ] Base de coneixement i aprovació del mentor (JR-5)

**Qualitat, seguretat i entrega**
- [x] Test de no escriptura i hook de pre-commit
- [ ] `pyproject`, dependències, CI Linux + Windows, README (JR-1)
- [ ] Netejar els provisionals del `model` (JA-5)
- [ ] Taula d'errors sobre fantomes (JA-8)
- [ ] Demo amb 3 estudis sintètics (EQ-3)
- [ ] Presentació només amb imatges sintètiques (EQ-4)
- [ ] Test final sobre el cas no vist i mètriques (EQ-5, JR-8)

---

## 8. Com es manté aquest document

- Va a `docs/tasques_equip.md` i al projecte de Claude (`claude/MuscleDecode_Tasques_equip.md`).
- Quan acabes una tasca, marca-la a la secció 7 a la mateixa PR.
- Tasques noves: el següent número lliure del teu prefix (JO, PO, JA, JR, EQ). No es reutilitzen números.
- Si canvies una signatura de la secció 3, avisa i actualitza-la aquí.
