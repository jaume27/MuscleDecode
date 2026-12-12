# Decisions de R4 (contractes, fingerprint, Motor 2, revisió i informe)

> Propietari: R4 (Jordi). Cada decisió es marca com a **[FONT]** (surt del document mestre o de [PS]/[GA]),
> **[PROPOSTA]** (decisió de disseny de R4 que l'equip pot canviar) o **[PENDENT]** (depèn d'un fitxer o
> d'una resposta que encara no tenim; marcat al codi amb `# TODO(pendent)`).
> Referències de secció: `MuscleDecode_Document_mestre_equip.md` v1.0.

## Fase 1 · `r4/model` (`muscledecode/model/`)

### Abast i dependències

| # | Decisió | Tipus |
|---|---|---|
| M1 | `model` no importa cap paquet del projecte ni Qt. Només stdlib i `numpy` (§7.1). | [FONT] |
| M2 | Excepció: `validate.py` importa `jsonschema` (§14.2). `import muscledecode.model.types` no el necessita, i un test ho comprova amb `jsonschema` bloquejat. | [PROPOSTA] |
| M3 | Python ≥ 3.10 (`dataclasses.KW_ONLY`). L'entorn local és 3.12.10. | [PROPOSTA] |
| M4 | L'esquema es llegeix amb `importlib.resources` i viu en memòria (`lru_cache`). Cap escriptura al disc: un test amb `sys.addaudithook` en un subprocés ho comprova. | [FONT §13] |

### Tipus (`types.py`)

| # | Decisió | Tipus |
|---|---|---|
| T1 | Tipus, noms i camps de la §8 (classes en anglès, claus JSON en català). | [FONT §8] |
| T2 | **Convenció d'eixos:** `data` és `(z, y, x)`, l'afí rep el vòxel `(i, j, k) = (x, y, z)` i `spacing_mm` és `(dx, dy, dz)`. És la que ja fan servir R2 (`preproc/_geometry.py`) i R3 (`tools/synthetic`). | [PROPOSTA acordada] |
| T3 | `Geometry` només valida l'estructura (afí 4×4 finit, 3 espaiats > 0). La coherència fina afí/espaiat és de `processing` (`frame_of` de R2). | [PROPOSTA] |
| T4 | **D2:** `Mesura.origen` i `ValorEscala.origen` ∈ {`motor1`, `expert`}, paraula clau **obligatòria** (`origen="motor1"`). | [PROPOSTA aprovada] |
| T5 | **D3:** `RegionObservation.escales` només admet graus del Motor 1 i `escales_expert`, només graus experts. Un grau expert no pot tenir `derivat_de` ni `origen_llindars`. Mai es barregen ni se substitueixen (§8.8). | [PROPOSTA aprovada] |
| T6 | **D4:** `RegionObservation.segmentacio` és `Optional[MuscleMask]`. Sense màscara (Ruta C), cap mesura pot tenir `origen="motor1"` i `escales` ha de ser buit. `evidencia_visual` continua sent obligatòria. | [PROPOSTA aprovada] |
| T7 | `EvidenciaVisual.etiqueta_mascara` és `Optional[int]`: `None` només a la Ruta C. Si hi ha màscara, l'etiqueta ha de coincidir amb la de la màscara. | [PROPOSTA] |
| T8 | Mesura o grau `no_avaluable` amb `valor` (fins i tot 0) → error: un valor absent no és zero. `NaN`, `inf` i `bool` no són valors vàlids. | [FONT §8.8] |
| T9 | `ValorEscala` aplica les mateixes regles d'estat que `Mesura` (la §8 només les posava a `Mesura`). | [PROPOSTA] |
| T10 | Un avaluable no pot portar `motiu_codi` ni `motiu` (estat inequívoc). | [PROPOSTA] |
| T11 | `SignResult` afegeix `motiu_codi` i `motiu` perquè un signe `no_avaluable` (p. ex. `LLINDAR_NO_CALIBRAT`) porti codi i motiu. | [PROPOSTA] |
| T12 | `DiseaseScore`: `S is None` ⇔ `abstencio`, abstenció amb motiu, `S` ∈ [0, 100] i `cobertura` ∈ [0, 1]. | [FONT §6.4] |
| T13 | `Finding` sense `camps_suport` → error (una troballa sense ancoratge no es pot redactar). | [FONT §9.4] |
| T14 | `ReviewDecision`: `corregir` exigeix `correccio` i `no_avaluable` exigeix `motiu`. | [PROPOSTA] |
| T15 | `to_dict()` deterministes (claus ordenades, sense `None` ni col·leccions buides). Les màscares mai surten al JSON: només el resum `segmentacio`. | [PROPOSTA] |
| T16 | `MotiuNoAvaluable` només té els 5 codis coneguts. Els altres 7 no s'inventen, i un codi desconegut fa fallar la validació. | [PENDENT §8.1] |
| T17 | `SeriesInfo` no porta la direcció de fase que demana R2: és un canvi de contracte que cal acordar entre els quatre. | [PENDENT] |

### Etiquetes (`labels.py`)

| # | Decisió | Tipus |
|---|---|---|
| L1 | Taula única de 33 identificadors de la §8.3. Són 5 confirmats per [PS] i 28 [PROPOSTA]. | [FONT §8.3] |
| L2 | [PS] declara 34 etiquetes i la taula en té 33 (el peu, `intrinseca_peu`, en pot ser una o dues). Es resoldrà amb l'esquema de pol. | [PENDENT] |
| L3 | `validate_fingerprint` rebutja un múscul que no sigui a la taula (falla en tancat). El constructor `MuscleId` només comprova el format `snake_case`. | [PROPOSTA] |

### Esquema i validació (`schema/fingerprint.schema.json`, `validate.py`)

| # | Decisió | Tipus |
|---|---|---|
| V1 | JSON Schema draft 2020-12, provisional (`x-provisional: true`, `x-versio: 0.1.0`). Se substitueix sencer per l'esquema de pol quan arribi. | [PENDENT §2.1] |
| V2 | Blocs obligatoris: `estudi`, `proveniencia`, `adquisicio`, `qc`, `capacitats`, `regions` (≥ 1), `agregats`, `signes`, `troballes_atipiques`, `no_avaluable`, `referencies`. | [FONT §8.7] |
| V3 | `estudi` amb `additionalProperties: false` perquè no s'hi pugui colar cap identificador. | [PROPOSTA §13] |
| V4 | `evidencia_visual` amb `additionalProperties: false`: no hi cap `fitxer` ni `tipus` (tot és en memòria). | [FONT §8.7, ⚠ PENDENT mentor] |
| V5 | `capacitats` = els 7 booleans de [PS 1.3], els mateixos que el `QCReport` de R2. | [FONT] |
| V6 | Regles creuades: `id_regio` coherent i únic, músculs coneguts, evidència coherent, Ruta C només expert, graus separats, cap `NaN`/`inf`, tot `no_avaluable` llistat a `no_avaluable[]` amb el mateix codi, tot `criteri_ref` resolt a `referencies[]`. | [FONT §8.8 + PROPOSTA] |
| V7 | `capacitats.pdff = false` prohibeix una `mesures.pdff` avaluable del Motor 1. Les altres capacitats no tenen correspondència definida amb claus de mesura. | [PROPOSTA] |
| V8 | Camins canònics: `regions[<id_regio>].<bloc>.<clau>`, `agregats[<id>].mesures.<clau>` i `signes[<signe>]`. Els fan servir el builder, el validador i l'informe. | [PROPOSTA] |
| V9 | Format provisional d'`agregats[]`: `{id, nivell: compartiment|estacio|global, membres, mesures}`. El de `troballes_atipiques[]`: `{tipus, id_regio?, descripcio, camps_suport ≥ 1}`. | [PENDENT esquema de pol] |
| V10 | `FingerprintValidationError(ValueError)` retorna **tots** els errors junts (esquema i regles creuades) i no modifica l'entrada. | [PROPOSTA] |

## Compatibilitat i integració amb els companys

Estat de les branques el 12/12/2026: `origin/r2/fuse-qc` (Pol), `origin/r3/synthetic-phantom` (Jaume). No hi ha cap branca de R1.

| Company | Què fa servir | Impacte de `r4/model` |
|---|---|---|
| R3 · `tools/synthetic` | `_model_stub.py` amb `Geometry`, `ImageVolume`, `MuscleId`, `MuscleMask`, `SequenceClass` i `SeriesInfo`. Amb `muscledecode.model.types` disponible, l'importa sol. | **Compatible.** Els 211 tests de R3 passen amb els tipus reals (prova feta en una còpia temporal fora del repo). Quan es fusioni, cal esborrar `_model_stub.py` i actualitzar el comentari que diu `r4/model-types`: la branca es diu `r4/model`. |
| R2 · `preproc`, `qc` | No importa `model`: té dobles propis (`r2_doubles.py`) i treballa per duck typing amb `dataclasses.replace`. | **Compatible.** En substituir els dobles, cal omplir tots els camps de la §8: `Geometry` no té valors per defecte, `MuscleId` té `compartiment` i `MuscleMask` té 10 camps. La convenció d'eixos és la seva. |
| R3 · `quantification`, `grading` (futur) | `Mesura`, `ValorEscala` | **Canvi:** `origen="motor1"` és obligatori, en paraula clau. La veritat del fantoma dona `fraccio_area_greix` entre 0 i 1, i el JSON vol `fraccio_area_greix_t1` en `%`. |
| R1 · `io.sources.ExpertAnnotations` (futur) | `Mesura`/`ValorEscala` amb `origen="expert"`, `RegionObservation(segmentacio=None)` | Ruta C admesa: graus experts a `escales_expert` i evidència amb tall i coordenada. |
| Tots | `__init__.py` | `muscledecode/__init__.py` és buit i idèntic al de `r2/fuse-qc` (mateix blob): no farà conflicte. |

Fitxers compartits que R4 **no** toca:
- No hi ha `pyproject.toml`, `requirements.txt` ni `config/default.yaml` a cap branca.
- Els `.gitignore` de r2 i r3 són diferents (r3 hi afegeix `.pytest_cache/`), i hi haurà conflicte quan es fusionin.
- Proposta: un `pyproject.toml` amb `package-data` per a `*.schema.json` (si no, l'esquema no s'instal·la amb el paquet) i `addopts = "-p no:cacheprovider"`.

Com executar els tests sense escriure caches:

```bash
python -B -m pytest -q -p no:cacheprovider tests/unit/model
```

## Fase 2 · `r4/fingerprint` (`muscledecode/processing/fingerprint/`)

`muscledecode/model/` queda congelat: aquesta fase no hi toca res.

| # | Decisió | Tipus |
|---|---|---|
| F1 | `build_fingerprint(study, series, fused, qc, regions, signes, config_sha256, versions)` amb la signatura de la §9.4. Omple els 11 blocs de la §8.7 i crida `validate_fingerprint` abans de retornar. | [FONT §9.4] |
| F2 | Ampliacions per paraula clau: `referencies={id: cita}`, perquè cada `criteri_ref` es pugui resoldre (la §9.4 no la preveia), i `agregar=True`. | [PROPOSTA] |
| F3 | **D5:** `FusedLike` i `QCLike` (`protocols.py`) són interfícies estructurals amb els camps de la PROPOSTA §9.2. No s'importa cap codi de R2. | [PROPOSTA] |
| F4 | **D6:** `signes` pot ser `None`. `attach_signs(fp, signes)` en retorna una còpia amb els signes substituïts, les seves limitacions actualitzades i tot revalidat. | [PROPOSTA] |
| F5 | **D7:** `build_fingerprint_expert(study, regions, config_sha256, versions)` per a la Ruta C. Només accepta dades amb `origen="expert"`, té les capacitats totes a `false`, deixa constància amb la incidència `sense_motor1` i no fa agregats. | [PROPOSTA] |
| F6 | El builder **no modifica cap mesura** ni decideix què és avaluable. Les entrades no canvien, i un test ho comprova. **Excepció (JR-2):** els efectes declarats pel QC, sobre còpies (vegeu QE1). | [FONT §8.9] |
| F7 | `qc.error_orientacio = True` → `FingerprintBuildError`: el cas s'atura i no hi ha fingerprint. | [FONT §9.2, PS 2.5] |
| F8 | `capacitats` ha de tenir exactament les 7 claus i totes booleanes. Si no, error. | [FONT] |
| F9 | Les limitacions de `capacitats` van a `no_avaluable[]` només quan el codi és inequívoc. Si falta la seqüència, `SEQUENCIA_ABSENT`; per a `grau_atrofia`, `SENSE_NORMA_REFERENCIA`. Una capacitat fallida per QC (p. ex. `topografia`) no té cap dels 5 codis i es queda a `capacitats` i a `qc.incidencies`. | [PROPOSTA / PENDENT] |
| F10 | El `detall` de les incidències de R2 es converteix a JSON. Els escalars de numpy passen a Python, `NaN`/`inf` passen a `null` (absent, no 0) i els arrays de més de 16 elements es **rebutgen**, perquè cap dada d'imatge pot anar al JSON. `qc.no_avaluat` de R2 es copia a `qc`. | [PROPOSTA] |
| F11 | Les regions s'ordenen pel catàleg de `labels.py` (pelvis → peu, D i després E) i els signes, per nom. La sortida és idèntica entre execucions. | [PROPOSTA] |
| F12 | **Agregats** (`aggregates.py`): `volum` és la suma i `fraccio_area_greix_t1`/`pdff` són la mitjana ponderada pel volum, per compartiment+costat i per estació+costat. Mai es barregen costats. Només es calcula si tots els membres tenen la mesura avaluable amb la mateixa unitat i el mateix origen. Si un membre és `no_avaluable`, l'agregat també ho és, amb el mateix codi. Si falta informació, no s'escriu. No es propaga cap incertesa. | [PROPOSTA] |
| F13 | `global` i «FF sum» no es calculen perquè la seva definició està pendent. | [PENDENT] |
| F14 | **Troballes atípiques** (`atypical.py`): asimetria rellevant si \|Δ\| > 2·√(σD²+σE²) en punts de greix, o si \|Δgrau\| ≥ 1. | [FONT §5.12] |
| F15 | σ = `Mesura.incertesa` de cada costat. Sense incertesa no es marca res (no s'inventa cap σ). Només es comparen la mateixa unitat i el mateix origen, i graus del mateix bloc (mai un derivat amb un d'expert). | [PROPOSTA] |
| F16 | El Motor 1 no coneix el diagnòstic: es marca `asimetria_rellevant`, no «atípica per a LMNA». | [FONT §6.1] |
| F17 | La discordança senyal–volum, la hipertròfia i el peu alterat necessiten normes que no tenim i no es generen. | [PENDENT §5.10] |

### Compatibilitat

- **R2:** `FakeFused` i `FakeQC` dels tests reprodueixen els camps de `FusedVolume` i `QCReport` de `r2/fuse-qc`, amb el mateix format (`incidencies` amb `tipus`, `abast`, `efecte` i `detall`, i les 7 capacitats).
- **R3:** un test construeix el fingerprint de les 16 regions del fantoma (`tools.synthetic.make_phantom`). Al repo se salta (`importorskip`) mentre `tools/` no sigui a la branca, però passa en una còpia temporal amb el codi de `r3/synthetic-phantom`.
- **R1 (`app`):** l'ordre és `build_fingerprint` → `evaluate_signs(fp)` → `attach_signs(fp, signes)`.

## Fase 3 · `r4/knowledge` (`muscledecode/domain/knowledge/`)

Capa `domain`: importa només la biblioteca estàndard, `numpy`, `yaml` i `muscledecode.model`. Mai `processing` (capa germana), `io`, `app`, `ui` ni Qt. Consumeix només el fingerprint estructurat i **no el modifica** (ho comproven tests). No escriu res al disc (test amb `sys.addaudithook`).

### Regles i signes (`rules.py`, `signs.py`, `data/regles_signes_i_escales.yaml`)

| # | Decisió | Classe |
|---|---|---|
| K1 | Format de regla compatible amb `SignRule` de la secció 9.4: `signe`, `font`, `nivell`, `condicions [{muscul, metrica, op, valor}]`, `rendiment_publicat`, `avis`. S'hi afegeixen `provisional`, `lateralitat` i `comparar_amb` (preservació relativa). El format real de pol (6 escales, 17 regles) no l'hem rebut. | [FONT §9.4] / [PENDENT] |
| K2 | Càrrega en tancat amb `yaml.safe_load`: claus desconegudes, operadors fora de `< <= > >= == !=`, mètriques que no són `<bloc>.<clau>` d'una regió, rendiments fora de [0, 1] o signes repetits fan fallar la càrrega. | [PROPOSTA] |
| K3 | El YAML del paquet és **provisional** i només té el trefoil (Zheng 2015, sens. 41,6 %, esp. 99,2 %, músculs de §3.5). El llindar de «preservat» no surt de cap font: `valor: null`. | [FONT §3.5, §15.3] / [PENDENT] |
| K4 | `valor: null` → el signe surt `no_avaluable` amb `LLINDAR_NO_CALIBRAT` i no s'avalua cap condició. | [FONT §9.4] |
| K5 | **D8:** una regla `cada_costat` s'avalua a cada costat per separat i dona dos resultats (`<signe>_d`, `<signe>_e`). Mai se sumen com a evidències independents. | [PROPOSTA] |
| K6 | **D10:** una condició no avaluable va a `condicions_no_avaluables` amb el motiu, i el signe continua `avaluable`. Si cap condició és avaluable i totes tenen codi, el signe és `no_avaluable` amb el codi més freqüent (mai un codi nou). Si falten músculs o mètriques, queda `avaluable` amb 0 condicions avaluades i un avís. | [PROPOSTA] |
| K7 | Un múscul o una mètrica que no són al fingerprint són **desconeguts**, mai preservats. | [FONT §6.4] |
| K8 | Les regles llegeixen el bloc que diuen (`escales.` és Motor 1). Per a la Ruta C caldrà una regla sobre `escales_expert.` o una opció explícita; no es barregen orígens en silenci. | [PENDENT] |

### Motor 2 (`kb.py`, `scoring.py`)

| # | Decisió | Classe |
|---|---|---|
| K9 | **D13:** `KnowledgeBase` (a `kb.py`) és una llista de `Feature`: una condició (mateix format que les regles), `grup` d'evidència correlacionada, `font`, `cohort`, `evidence_status`, factors `D`, `E`, `A` i `ordinal` opcionals. Les columnes de [GA §7.2] van a `metadades`. **No hi ha cap fila real:** els tests usen perfils ficticis. | [PROPOSTA] / [PENDENT] |
| K10 | `w = D·E·A·Q`, `s = Σw·l / Σw`, `S = 100(1 − s)`. `S` és compatibilitat 0–100, **mai una probabilitat**. `l` binari (0 complerta, 1 no complerta). | [FONT §6.4] |
| K11 | Modes de pes: `iguals` (baseline, D·E·A = 1), `ordinal` (1–3, emet `HeuristicWeightWarning`: heurístic i pendent de revisió experta) i `factors` (D·E·A de la base; serveix per reproduir l'exemple del sartori amb pesos 2, 2, 4 a escala 0,5, 0,5, 1). Si a una característica li falta el pes que demana el mode, la hipòtesi s'absté: no s'inventa. | [FONT §6.4] / [PROPOSTA] |
| K12 | Una condició sense costat s'avalua als dos costats i `l` és la **mitjana** (D8): una sola evidència, no dues. | [PROPOSTA] |
| K13 | `a_favor`, `en_contra` i `desconeguts` separats. Una característica amb `l = 0,5` (un costat concorda i l'altre no) surt a favor i en contra. | [FONT §6.4] |
| K14 | No se sumen log-LR. Les evidències del mateix `grup` comparteixen un pes màxim (`limit_pes_grup`): si el superen, s'escalen proporcionalment. | [FONT §6.4] |
| K15 | Duplicats: la mateixa condició, hipòtesi i `cohort` (p. ex. els dos fitxers de Hayes 2024) es compten una vegada. Els descartats queden a `KnowledgeBase.duplicats`. Un `id` repetit és un error. | [FONT §6.4] |
| K16 | **D12:** `cobertura = Σw avaluables / Σ D·E·A pertinents` (denominador abans d'excloure per qualitat). `Q` per defecte: `confianca` de la segmentació, 0 si `no_identificable`, 1 sense màscara (Ruta C). Heurístic. | [PROPOSTA] |
| K17 | **D11:** abstenció si no hi ha `ScoringPolicy`, si no hi ha característiques verificades, si el pes bibliogràfic o el denominador són 0, o si la cobertura < `cobertura_minima`. `cobertura_minima` i `limit_pes_grup` **no tenen valor per defecte**. | [PROPOSTA] / [PENDENT] |
| K18 | Per defecte només compten les característiques `verificat`. | [PROPOSTA] |
| K19 | Rànquing: puntuades de més a menys `S`, abstencions al final, empats per nom. | [PROPOSTA] |

### Conformal (`conformal.py`)

| # | Decisió | Classe |
|---|---|---|
| K20 | Mòdul separat i **inactiu per defecte**: `ConformalPredictor` només s'activa amb un `CalibrationSet` declarat `independent=True` i `n` ≥ mínim teòric. Si no, `predict` retorna `None`. | [FONT §6.4] |
| K21 | `k = ⌈(n+1)(1−α)⌉`; `q = +∞` si `k > n`. Mínims teòrics 9/19/99 per a α = 0,10/0,05/0,01; no són mides recomanades. Garantia només **marginal**. Amb empats, només val la cota inferior. | [FONT §6.4, GA §9] |
| K22 | `k` es calcula amb `Fraction`: en coma flotant, `150·(1−0,18)` dona 123,00000000000001 i el `ceil` és 124. | [PROPOSTA] |
| K23 | Una hipòtesi abstinguda (`S = None`) es manté dins del conjunt, al final. | [PROPOSTA] |

### Compatibilitat

- **R1 (`app`):** `evaluate_signs(fp, load_default_rules())` → `attach_signs(fp, signes)` (Fase 2). Un test d'integració ho fa amb un fingerprint real del builder i el valida amb l'esquema. `score_compatibility(fp, kb, pesos, policy=...)` només s'ha de mostrar si els mentors aproven el Motor 2.
- **R2 i R3:** no en depenen. El Motor 2 només llegeix el fingerprint.
- **Pol:** quan arribi `regles_signes_i_escales.yaml`, cal adaptar-lo a K1 o adaptar `rules.py` al seu format.

## Fase 4 · `r4/review-report` (`muscledecode/domain/review/`, `muscledecode/domain/report/`)

Capa `domain`: importa només la biblioteca estàndard, `jinja2`, `muscledecode.model` i `muscledecode.domain`. Mai `processing`, `io`, `app`, `ui` ni Qt. Revisar, construir i renderitzar l'informe no escriu res al disc (test amb `sys.addaudithook`). Desar l'informe final és `SaveFinalReport` de R1 (§10.6).

### Revisió (`state_machine.py`, `audit.py`)

| # | Decisió | Classe |
|---|---|---|
| RV1 | `ReviewStateMachine(findings, audit)` amb `apply`, `pending` i `can_close_report` de la secció 9.4. Treballa sobre el `dict` i la `list` que rep (`Session.findings` i `Session.audit` de R1) i substitueix cada `Finding` per una còpia; no el muta. | [FONT §9.4] |
| RV2 | **D14:** `apply(corregir)` → `corregida`, amb la correcció guardada (`decision_for`). Després del recàlcul, `app` crida `reopen_after_recompute(id, usuari)` → `proposada`, amb una altra entrada d'auditoria. `replace_finding` substitueix el text d'una troballa `proposada` regenerada, també auditat. | [PROPOSTA] |
| RV3 | **D15:** una decisió presa es pot canviar sempre amb `AuditEntry`. Repetir la mateixa decisió sense canvi és `InvalidTransition`; tornar a corregir sí que es permet. `proposada` només s'hi arriba des de `corregida`. | [PROPOSTA] |
| RV4 | Auditoria només d'afegir: una entrada per canvi, amb qui (`usuari` obligatori), quan (ISO 8601, rellotge injectable per als tests) i què (`decisio`, `motiu`, resum de la correcció). Els contorns i arrays es resumeixen per mida: l'auditoria no guarda dades d'imatge. | [FONT §9.4] / [PROPOSTA] |
| RV5 | Com s'identifica el metge (`usuari`) és un pendent de R1. | [PENDENT §9.1] |

### Informe (`findings.py`, `phrasing.py`, `contract.py`, `builder.py`, `render.py`, `templates/`)

| # | Decisió | Classe |
|---|---|---|
| RP1 | `findings_from_fingerprint(fp, suggestions)`: una troballa per grau avaluable (`escales` i `escales_expert`), per mesura avaluable, per signe avaluable, per troballa atípica i per hipòtesi puntuada del Motor 2. `id` = camí del camp. El que és `no_avaluable` no és troballa: va a limitacions. | [PROPOSTA] |
| RP2 | Frases deterministes a `phrasing.py`, en català i amb coma decimal. `fraccio_area_greix_t1` → «proporció de l'àrea muscular amb senyal de greix en T1»; `pdff` → «PDFF (Dixon)». Una clau sense terme surt entre cometes, sense inventar-ne el nom. | [FONT §5.7, §9.4] |
| RP3 | `ReportSentence` (text, id_regio, camp, evidencia) més `tipus` (tècnica, observació, mesura, context, hipòtesi, limitació, referència) i `finding_id`. `tipus` separa observació, mesura, context i hipòtesi. | [FONT §9.4] / [PROPOSTA] |
| RP4 | Contracte comprovat en tancat (`check_report`): cada frase té camp; si no és `plantilla`, el camp existeix al fingerprint; les frases `plantilla` no porten xifres; les de regió porten `id_regio` i evidència d'aquesta regió; mai «fracció de greix» (només s'admet «fracció de greix física»); tots els `no_avaluable[]` surten a limitacions. | [FONT §9.4, PS 4.3] |
| RP5 | **D16:** `build_report` llança `ReportNotReadyError` si hi ha alguna `proposada` o `corregida` (vegeu R3 de la revisió posterior). Les `rebutjada` no surten. Les `no_avaluable` marcades pel metge van a limitacions. | [PROPOSTA] |
| RP6 | Les frases es regeneren des del fingerprint validat; no es copia `Finding.afirmacio`, excepte al Motor 2, que no té camp al fingerprint (`motor2[H]`, només a «patrons»). | [PROPOSTA] |
| RP7 | Ordre: tècnica (ruta, camp magnètic, sèries, capacitats), troballes (ordre del catàleg), patrons (signes com a concordança, «es compleixen n de m…, no un diagnòstic»; hipòtesis del Motor 2 «sobre 100, no és una probabilitat»), limitacions (capacitats sense codi, incidències i comprovacions de QC, `no_avaluable[]`, dependències de calibratge local i de referència adulta), referències. | [FONT §9.4] |
| RP8 | `calibrat_localment` i `referencia_adulta: true` surten a limitacions només quan la frase que en depèn és a l'informe. | [FONT §9.4] |
| RP9 | Sempre es recorda que el catàleg de signes i patrons és incomplet. Si no hi ha cap patró revisat, es diu. | [FONT §9.4] |
| RP10 | **D17:** `render_report(report, "text" \| "html")` → `bytes` en memòria. Jinja2 amb `StrictUndefined`, carregador en memòria des del paquet, escapament automàtic a l'HTML i atributs `data-camp`, `data-id-regio` i `data-evidencia` per enllaçar cada frase amb el visor. El format final està pendent dels mentors. | [PROPOSTA] / [PENDENT] |
| RP11 | La capçalera no porta la data de generació perquè la sortida sigui idèntica entre execucions. La data i el metge els pot afegir `app` en desar. | [PROPOSTA] |
| RP12 | El model de llenguatge local opcional no s'implementa. | [PENDENT] |

### Compatibilitat

- **R1 (`app`, `ui`):** l'ordre és `findings_from_fingerprint` → `ReviewStateMachine` → (`can_close_report`) → `build_report` → `render_report`. Cal que `app` cridi `reopen_after_recompute` després d'una correcció i que guardi `Session.audit`.
- **R3:** un test construeix l'informe del fantoma (16 regions). Al repo se salta; passa en una còpia temporal amb `tools/` de `r3/synthetic-phantom`.
- **R2:** les incidències de `QCReport` surten a limitacions amb el seu camp `qc.incidencies[i]`.

## Fase 5 · `r4/eval` (`tools/eval/`) i proves transversals

`tools/eval` és fora de l'app: importa `numpy`, `scipy`, `muscledecode.model` i `muscledecode.domain`, mai Qt. Res s'escriu al disc. Les mètriques per múscul o per cas es queden en memòria i només s'exporten agregats (§12.3).

| # | Decisió | Classe |
|---|---|---|
| E1 | `tools/__init__.py` és buit i idèntic (mateix blob) al de `r3/synthetic-phantom`. Les dues branques es poden fusionar sense conflicte, cosa que s'ha comprovat amb una còpia temporal amb `tools/synthetic`: 386 tests de R4 i 211 de R3 passen. | [PROPOSTA] |
| E2 | **D19:** Dice amb les dues màscares buides = `nan` amb avís, no 1,0. HD95 amb alguna buida = `nan` amb avís. | [PROPOSTA] |
| E3 | Les màscares segueixen els eixos (z, y, x) de `ImageVolume.data`. `spacing` va en l'ordre del projecte (dx, dy, dz) i s'inverteix per als eixos de l'array. Un test comprova que dz = 8 mm s'aplica a l'eix z. | [FONT conveni d'eixos de la Fase 1] |
| E4 | HD95 = màxim dels dos percentils 95 de les distàncies dirigides entre superfícies, com a MONAI. Superfície = màscara menys l'erosió amb connectivitat 1. Es contrasta amb un càlcul de força bruta. | [PROPOSTA] |
| E5 | **D19:** kappa de Cohen ponderada quadràtica per defecte (lineal opcional), contrastada amb `sklearn`. `nan` si només hi ha una categoria o si el desacord esperat és zero. Els pesos usen el valor del grau, i `categories` (p. ex. `range(6)`) valida el rang. | [PROPOSTA] |
| E6 | `weighted_kappa` i `mae_ordinal` rebutgen graus absents: un no avaluable no és un 0. `grade_agreement` els separa i en dona el recompte. | [PROPOSTA] |
| E7 | Rànquing: el rang de la classe correcta és pessimista amb empats. Si la classe s'ha abstingut o no és al catàleg, no té rang: compta com a error a top-k i com a 0 al MRR, i surt a `n_sense_rang`. També es calculen la cobertura i l'abstenció. | [PROPOSTA] |
| E8 | `conformal_metrics`: cobertura empírica, mida mitjana i cobertura per classe. Els casos amb el mòdul inactiu es compten a part. | [FONT §12.2] |
| E9 | `report_metrics(report, referencia, fp=None)`. La referència és una llista de `{id_regio, clau}`. Calcula omissions, errors de lateralitat (omissió que surt al costat contrari), afirmacions no sustentades (fora de la referència o amb camp inexistent) i traçabilitat. El format de la referència és una proposta. | [PROPOSTA] / [PENDENT] |
| E10 | `summarize_by_patient`: primer la mitjana dins de cada pacient i després entre pacients. Els `nan` es compten a part. Amb un sol pacient, avís explícit. `min_pacients` és obligatori i **sense valor per defecte**: per sota, les estadístiques es suprimeixen. | [FONT §12.3] / [PENDENT] |
| E11 | **D18:** el test transversal de no escriptura de R4 és a `tests/unit/r4_security/test_no_disk_writes_r4.py`. S'executa en un subprocés `python -B -I` amb el hook instal·lat abans de cap import, cobreix tot R4 i comprova que l'arbre del repo no canvia. Un test de control comprova que el hook detecta les escriptures. El de tota l'app és de R1. | [PROPOSTA] |
| E12 | `test_layer_imports_r4.py` resol també els imports relatius i comprova les regles de capes de tots els paquets de R4. | [FONT §7.1] |

## Revisió posterior · `r4/review-fixes`

Correccions d'una revisió de correcció de tot el codi de R4, cadascuna amb un test que falla sense la correcció.

| Id | Decisió | Etiqueta |
|---|---|---|
| R1 | Una sèrie sense `SliceThickness` (C8 de R1: `gruix_tall_mm=None`) ja no trenca el fingerprint: la clau s'omet i no s'inventa cap valor. El tipus de `SeriesInfo.gruix_tall_mm` encara diu `float`: posar-hi `Optional[float]` és un canvi de `model` que queda proposat a part. | [FONT R1 C8] / [PENDENT] |
| R2 | L'asimetria de grau també es detecta amb enters de numpy (`ValorEscala` ja els admetia). | [PROPOSTA] |
| R3 | **D14 reforçat:** una troballa `corregida` compta com a pendent (`pending`, `can_close_report`) i `build_report` la rebutja: el fingerprint encara té el valor antic fins al recàlcul. Després del recàlcul torna a `proposada` i el metge l'accepta amb el valor nou; la correcció queda a l'auditoria. Ja no hi ha frases «corregit a la revisió». | [PROPOSTA] |
| R4 | Les troballes revisades han de ser **exactament** les que proposa el fingerprint actual: si en falta alguna (no revisada) o en sobra alguna (d'un fingerprint anterior), `ReportNotReadyError`. Res s'omet en silenci. | [PROPOSTA] |
| R5 | L'`id` d'una troballa atípica surt del contingut (`atypical_id`: `atipica:<tipus>:<camps_suport>`), no de la posició a la llista. El camí `troballes_atipiques[i]` es torna a calcular sobre el fingerprint actual. | [PROPOSTA] |
| R6 | A «patrons», les hipòtesis marcades com a no avaluables entren abans de decidir el text per defecte, i l'avís de «rànquing exploratori» només surt si hi ha alguna hipòtesi puntuada acceptada. | [PROPOSTA] |
| R7 | Motor 2: en una condició de preservació relativa (`comparar_amb`), `Q` és el mínim de la qualitat dels dos músculs. Heurístic, com K16. | [PROPOSTA] |
| R8 | `tools/eval/ranking`: `S` pot ser un real de numpy (com admet `DiseaseScore`), mai booleà. | [PROPOSTA] |
| R9 | Pendents de `model` (congelat, cal acord): `Mesura.to_dict` copia `parametres` sense normalitzar-los a JSON, i `validate` no detecta un `NaN` de numpy dins de `parametres`. Proposta: passar `parametres` pel mateix normalitzador que el `detall` del QC. | [PENDENT] |

## Integració de R4 a main

Les notes de cada branca recullen les decisions originals. En integrar-les s'han verificat els punts següents.

- **JR-1.** El paquet inclou `config/default.yaml`, regles, esquema i plantilles. `python -I tests/installed_smoke.py` prova el paquet instal·lat amb un fantoma, revisió simulada i informes en memòria. El flux de GitHub Actions repeteix aquesta prova i la bateria de tests a Windows i Ubuntu.
- **JR-9.** H1–H3 utilitzen els mòduls reals. JA-5 ja valida l'espaiat i ignora els vòxels no finits de les referències sintètiques.
- **JR-2.** `biaix_n4` és un avís per estació. Per a `buits_material`, l'aplicació ja exclou els vòxels abans de quantificar. El fingerprint manté tots dos avisos. El test de cobertura inclou també identificadors amb xifres.
- **JR-3.** La prova de la Ruta B executa `OpenStudy`, `RunAnalysis` i `edit_contour`. Contrasta el resultat amb el càlcul per etapes i torna a quantificar després de corregir un contorn.
- **JR-4.** Els casos d'ús es poden importar des de `muscledecode.app`. Les decisions i els informes empren l'usuari de la sessió si no se n'indica un altre. El Motor 2 està desactivat per defecte. El panell de revisió i la vista de l'informe corresponen a JO-2 i JO-4.

## JR-1 · `r4/jr1-packaging-ci` (empaquetat, dependències i CI)

- **[FONT]** `docs/tasques_equip.md` (JR-1) i `docs/provisionals_i_compatibilitat.md` (A1, A2, A3, A8): `pyproject.toml`, `requirements.txt` amb `jsonschema>=4.18` i sense `matplotlib`, CI a Linux i Windows, README.
- **[PROPOSTA]** `requirements.txt` és la font única de dependències; `pyproject.toml` la llegeix (`dynamic = ["dependencies"]`). Així no hi ha dues llistes que es desincronitzin.
- **[PROPOSTA]** Mínims de versió: els que exigeix una API usada (`pydicom>=3.0` per `pydicom.pixels`, `jsonschema>=4.18` per `referencing`) i, per a la resta, versions recents provades. Instal·lat i provat a Windows: numpy 2.4.1, scipy 1.17.0, scikit-image 0.26.0, pydicom 3.0.2, PySide6 6.12.1, pyqtgraph 0.14.0, jsonschema 4.26.0.
- **[PROPOSTA]** `requires-python = ">=3.11"`. Provat només amb 3.12.
- **[PROPOSTA]** `pythonpath = ["."]` a `[tool.pytest.ini_options]`: `python -m pytest <ruta>/tests` funciona des de qualsevol carpeta, també sense el `conftest.py` de l'arrel. No l'esborro: és d'en Jaume.
- **[PROPOSTA]** El paquet instal·lable només porta `muscledecode` (amb l'esquema JSON, el YAML de regles i les plantilles). `tools/` no és codi de producció i no s'empaqueta.
- **[PROPOSTA]** CI: Ubuntu i Windows, Python 3.12, `QT_QPA_PLATFORM=offscreen` i les llibreries EGL/GL de Qt a Linux.
- **[PENDENT]** Versions exactes segons el Python i els paquets de l'hospital (Q3). La CI no s'ha pogut provar a GitHub fins que la branca es pugi.

## JR-9 · `r4/jr9-contractes-h1-h3`

Tests d'integració dels contractes H1, H2 i H3 de `docs/tasques_equip.md` §3, sobre un fantoma (`tools.synthetic.make_phantom`). Fitxers: `tests/integration/test_contractes_h1.py`, `test_contractes_h2.py`, `test_contractes_h3.py` i l'ajuda `_fantoma_contractes.py`. Sense `conftest.py` ni `__init__.py`: els noms no xoquen amb `test_h3_cua*.py` ni `_fantoma_h3.py` (JR-3). Una única correcció de codi: la guarda d'entrada de `regions` al builder.

| # | Decisió | Tipus |
|---|---|---|
| J1 | La cadena és real fins on hi ha codi a `main`: fantoma partit en dues estacions amb un tall de buit → `fuse_stations` → `run_qc` → `ExpertImportSegmenter` (referències `greix_subcutani` i `fons` del fantoma al `context`) → Ĩ → `observacions_regions` (JA-2) → `escales_t1` (JA-3) → `list(per_id.values())` → `build_fingerprint`. El `NaN` el posa la fusió real al buit (C12), no el test. | [PROPOSTA] |
| J2 | La prova importa directament `relative_intensity_t1` de PO-3 i comprova la signatura amb `ImageVolume`. | Verificat |
| J3 | C5 usa la mediana de les referències finites. Amb les mateixes màscares la comparació accepta un error absolut de fins a 1e-6 i exigeix els mateixos NaN. | Verificat |
| J4 | C6: el test exigeix que les entrades noves de `transformacions` diguin explícitament `nlm` i que conservin la traça anterior com a prefix. El format exacte del text no està fixat. | [FONT C6] / [PROPOSTA format] |
| J5 | H1 diu que d'un tall sense referència «es diu per què», però la signatura retorna només un `ImageVolume` i no defineix on va el motiu. El test només comprova que el tall surt sencer `NaN`, mai 0. | [PENDENT Pol] |
| J6 | D4 no està decidida. Els tests d'escales fan servir les dues polítiques de `POLITIQUES` (`no_avaluable` i `rang`) i els talls publicats de `thresholds.py`. No s'inventa cap llindar ni cap codi. | [FONT JA-3] |
| J7 | **Diccionari a H3:** abans, un `dict` a `build_fingerprint` recorria les claus i fallava amb el missatge genèric «regions ha de contenir RegionObservation». Un diccionari buit deia «cal almenys una regió» i una sola observació donava `TypeError`. Ara `_sorted_regions`, que és la validació d'entrada de `build_fingerprint` i de `build_fingerprint_expert`, llança `FingerprintBuildError` amb missatges en català. Un `Mapping` dona «és un diccionari… Passa list(per_id.values())». Una entrada que no és una col·lecció dona el tipus. Un element invàlid dona l'índex i el tipus, amb una pista si és una clau `id_regio`. `per_id.values()`, tuples i iteradors continuen admesos. | [PROPOSTA] |
| J8 | La guarda és a `_sorted_regions`, no a la primera línia de `build_fingerprint`. Així cobreix les dues rutes amb un diff de poques línies, lluny del bloc de QC que edita una altra branca. Abans s'executa `_check_inputs` (estudi, hash i versions). | [PROPOSTA] |

### Què queda verificat amb funcions reals

| Contracte | Real | Doble o pendent |
|---|---|---|
| H1 | `fuse_stations`, `ExpertImportSegmenter`, `relative_intensity_t1` | — |
| H2 | `observacions_regions`, `escales_t1` i `Thresholds` | D4 provisional |
| H3 | `build_fingerprint` i `build_fingerprint_expert` amb `FusedVolume` i `QCReport` reals | — |

Els tests cobreixen el buit entre estacions, les referències i la conversió del diccionari de regions en una llista d'observacions.

### Observacions originals de JR-9 resoltes durant la integració

| # | Punt | Tipus |
|---|---|---|
| J9 | El segmentador lliura les referències de greix i fons sobre la graella del volum. | PO-2 |
| J10 | L'exemple H3 i l'aplicació passen les cites de quantificació i graduació al constructor. | JO-1 |
| J11 | La referència sintètica calcula les medianes dels vòxels finits. | JA-5 |
| J12 | La quantificació valida l'espaiat de cada màscara i el de la imatge. | JA-5 |

Com executar-los:

```bash
python -B -m pytest -q -p no:cacheprovider tests/integration tests/unit/fingerprint
```

## JR-2 · `r4/jr2-qc-efectes`

Decisió D5 / compatibilitat C9: **el fingerprint aplica els efectes del QC a les mesures**, amb una
sola taula declarativa a `muscledecode/processing/fingerprint/qc_effects.py`. `build_fingerprint`
la crida en un sol punt (`_qc_effects`), després de validar `qc` i `capacitats` i abans d'assemblar.
`model/` no canvia.

### Taula «incidència → mesures afectades → codi»

| Incidència (`tipus` de `run_qc`) | Abast | Mesures afectades | `motiu_codi` | Etiqueta |
|---|---|---|---|---|
| `truncament` | `regio`: només l'`id_regio` de l'abast | `mesures.volum` | `QC_ARTEFACTE` | [FONT C9 + `efecte` del QC: «volum complet no avaluable»] · codi [PROPOSTA] |
| `talls_oblics` | `os`: `femur.D/E` → cuixa del costat; `tibia.D/E` → cama del costat | `mesures.csa_max`, `mesures.focus_max_mm2`, `mesures.n_focus` | `QC_ARTEFACTE` | [FONT C9: «àrees no fiables»; `efecte`: «abans de mesurar àrees»] per a les àrees · `n_focus` (depèn del llindar en mm²), os → estació i codi [PROPOSTA] |
| `intercanvi_greix_aigua` | `global` | `mesures.pdff` | `INTERCANVI_GREIX_AIGUA` | [FONT `efecte` del QC] · abast global [PROPOSTA] |
| `rang_fisic_ff` | `global` | `mesures.pdff` | `QC_ARTEFACTE` | [FONT `efecte`: «s'atura el càlcul de PDFF»] · codi [PROPOSTA] |
| `capacitats.grau_t1 = false` | totes les regions | `mesures.fraccio_area_greix_t1`, `mesures.n_focus`, `mesures.focus_max_mm2`, `escales.mercuri_intern_0_5` | `SEQUENCIA_ABSENT` si no hi ha T1; si n'hi ha, `QC_ARTEFACTE` | [FONT C9] · llista de mesures i cas «amb T1» [PROPOSTA] |

Incidències **sense efecte** sobre les mesures (`SENSE_EFECTE`, cadascuna amb el seu motiu al codi):

| Incidència | Per què | Etiqueta |
|---|---|---|
| `moviment_entre_estacions` | L'`efecte` declarat és «revisar contorns al solapament»: una acció de revisió. Es queda a `qc.incidencies` i a les limitacions de l'informe. **A confirmar amb el Joan** (alternativa: invalidar `volum`/`csa_max` de les regions de l'estació). | [PROPOSTA] |
| `gruix_tall` | Afecta el gradient proximal–distal i la topografia (`capacitats.topografia`). Cap mesura actual en depèn: la distribució radial (JA-7) és en pla. | [PENDENT: quan hi hagi mesures de topografia] |
| `buit_cobertura` | Els músculs que travessen el buit ja surten com a `truncament` en z (`mask_truncation`). | [PROPOSTA] |
| `z_reinicia`, `mascara_buida`, `orientacio` | Acció de `io`; R3 ja dona `MASCARA_INSUFICIENT` o no construeix la regió; `error_orientacio` atura el cas abans. | [FONT codi de R2/R3] |
| Ghosting | No és una incidència: només `puntuacio_estacio`. Cap font fixa un llindar d'incidència ([PS 2.5], comentari de `run_qc`). No s'inventa. | [FONT] |

### Regles

| # | Decisió | Etiqueta |
|---|---|---|
| QE1 | Una mesura afectada passa a `no_avaluable` amb el codi de la taula. `valor`, `unitat` i `incertesa` desapareixen (mai 0). Es conserven `origen`, `metode`, `sequencia`, `capa` i `criteri_ref`, i a `parametres` s'hi afegeix `efecte_qc` amb el camí de la causa (`qc.incidencies[i]` o `capacitats.<x>`). | [FONT §8.8] / [PROPOSTA] |
| QE2 | El `motiu` cita la incidència: `Efecte del QC (qc.incidencies[i], «tipus», abast …): <efecte declarat pel QC>.` | [PROPOSTA] |
| QE3 | Només s'invaliden valors del Motor 1 `avaluable`. Un `no_avaluable` existent conserva el seu codi i motiu (no se sobreescriu), i els valors experts no es toquen. | [PROPOSTA] |
| QE4 | Si dues causes afecten el mateix camp, guanya la primera (ordre de `qc.incidencies`, després les capacitats): el resultat és determinista. | [PROPOSTA] |
| QE5 | **Derivats:** `escales` amb `derivat_de` cap a una mesura invalidada, i `distribucio`/`contralateral` amb `parametres.mesura_font` igual a la clau (a `contralateral`, de qualsevol regió de `parametres.parella`), passen també a `no_avaluable` amb el mateix codi. Els agregats ja propaguen el codi del membre (F12). | [PROPOSTA] |
| QE6 | Un `tipus` que no és a cap taula, o una incidència sense `tipus`/`abast`/`efecte`, fa fallar la construcció (`FingerprintBuildError`). Una comprovació nova de R2 s'ha d'afegir a la taula. Un test llegeix `processing/qc/report.py` i comprova que tots els `_inc("…")` hi són. | [PROPOSTA] |
| QE7 | `abast` sense el format esperat en una fila `os` → totes les regions (falla en tancat). Un `abast` de `truncament` que no coincideix amb cap regió no afecta res. | [PROPOSTA] |
| QE8 | `intercanvi_greix_aigua` amb abast `fused_ff` invalida la PDFF de **totes** les regions: el fingerprint no té la geometria del mapa FF per saber quins músculs hi ha als talls del clúster. Si R2 posa els `id_regio` afectats a l'abast, es pot canviar la fila a `regio`. | [PROPOSTA, a confirmar amb el Pol] |
| QE9 | `capacitats.pdff = false` **no** és a la taula: si arriba una PDFF avaluable sense cap incidència `rang_fisic_ff`, la validació continua fallant en tancat (V7). | [PROPOSTA] |
| QE10 | `capacitats.volum`, `edema`, `topografia` i `dti` no invaliden cap mesura actual: cap clau de mesura hi correspon sense ambigüitat. | [PENDENT] |
| QE11 | Els signes passats directament a `build_fingerprint` s'avaluen abans dels efectes. L'ordre recomanat continua sent `build_fingerprint` → `evaluate_signs(fp)` → `attach_signs` (F4), que ja llegeix les mesures corregides. | [PROPOSTA] |
| QE12 | Els codis són provisionals: quan arribi l'esquema de [PS] (T16), `QC_ARTEFACTE` de `truncament`, `talls_oblics` i `rang_fisic_ff` es pot substituir pel codi oficial (`# TODO(pendent)` al codi). | [PENDENT §8.1] |

### Impacte als companys

- **Joan (R1, `app`):** cap canvi de signatura. `RunAnalysis` passa el `QCReport` a `build_fingerprint` com fins ara i les mesures afectades surten `no_avaluable` amb el motiu. Si una comprovació nova de R2 arriba abans que la taula, l'anàlisi s'atura amb `FingerprintBuildError` (falla en tancat). Cal confirmar el tractament de `moviment_entre_estacions` (D5).
- **Pol (R2):** cap canvi. Si afegeix un `tipus` nou a `run_qc`, cal afegir-lo a la taula a la mateixa PR (un test de R4 ho detecta). QE8: si pot, que l'abast de `intercanvi_greix_aigua` digui quins músculs toca.
- **Jaume (R3):** cap canvi. `fat_t1` continua sense llegir el QC (C9). Les mesures de R3 han de portar `parametres.mesura_font` als derivats (ja ho fan `asymmetry.py` i `spatial.py`) i `derivat_de` a les escales (ja ho fa `mercuri.py`).

## JR-3 · `r4/jr3-integracio-cua`

Test d'integració de la cua (contracte H3) sobre un fantoma: `tests/integration/test_h3_cua.py`, amb l'ajuda `tests/integration/_fantoma_h3.py`. És l'exemple que copia el Joan per a JO-1. No toca cap codi de producció.

La sessió sintètica es crea amb el flux real de la Ruta B. El test compara l'empremta i les troballes abans de fer la revisió amb la màquina d'estats del domini.

| # | Decisió | Classe |
|---|---|---|
| I1 | El bloc H2 + H3 és una funció del test (`fingerprint_h3`) que es crida dues vegades: a l'anàlisi i al recàlcul després d'una correcció. És el tros que va a `RunAnalysis`. | [PROPOSTA] |
| I2 | La sessió és una `app.session.Session` real. `session.fused["T1"]` és el `FusedVolume` (estacions, buits, moviment), no l'`ImageVolume`. La Ĩ es calcula sobre `session.fused["T1"].volume`. | [FONT H3, `app/session.py`] |
| I3 | `build_fingerprint` necessita `referencies={**REF_QUANT, **REF_GRADING}`, encara que l'exemple de H3 a `tasques_equip.md` no ho digui. Sense aquest paràmetre, la validació falla en tancat (C21). | [FONT `docs/r3_observacions_i_escales.md`] |
| I4 | `findings_from_fingerprint` retorna una llista i `ReviewStateMachine` vol un `dict` id → `Finding`: `session.findings = {f.id: f for f in ...}`. La màquina d'estats modifica aquest mateix diccionari. | [FONT codi] |
| I5 | Ordre de la revisió a l'exemple: primer es corregeix, es recalcula, es reobre (`reopen_after_recompute`) i se substitueix el text de les troballes que han canviat (`replace_finding`). Després es rebutja, es marca «no avaluable» i s'accepta la resta. El test comprova que cap troballa ja decidida queda amb un valor antic. | [PROPOSTA] |
| I6 | Correcció simulada: s'esborra el múscul d'un tall (`font="corregit_metge"`). `correccio={"contorn": {"tall": k, "poligons": []}}` només és un exemple: el format no està acordat. | [PENDENT JO-2, JR-4] |
| I7 | L'auditoria de la revisió és una llista a part. `Session.audit` guarda `app.session.AuditEntry` (`accio`, `detall`, `usuari`), i `AuditLog` rebutja qualsevol element que no sigui un `model.types.AuditEntry`. Això contradiu RV1, que deia que la màquina treballa sobre `Session.audit`. | [PENDENT JR-4, JO-1] |
| I8 | Les referències provenen del lector sintètic i la normalització prové de PO-3. | Verificat |
| I9 | La prova carrega el llindar de la demo, les opcions de GMM i la política de graus del YAML. També prova la política alternativa de rangs. | Verificat |
| I10 | Falla en tancat: l'error d'orientació del QC i la falta de referències no deixen crear el fingerprint. Un fingerprint que no valida no passa per `attach_signs` ni per `build_report`. L'informe es refusa si hi ha troballes `proposada` o `corregida`, o si en falta alguna. | [FONT §9.2, D16] |
| I11 | Zero escriptures: el test principal s'executa tal qual en un procés `python -I -B` amb un audit hook instal·lat abans de cap import. Es vigilen les escriptures, els temporals, la xarxa i els subprocessos, amb el HOME buit. També es comprova que l'arbre del repositori no canvia. Un test de control demostra que la guarda detecta una escriptura. | [FONT §13, D18] |
| I12 | `tests/integration/` no té `__init__.py` ni `conftest.py`: una altra branca hi afegeix `test_contractes_*.py`. El test importa l'ajuda amb `from ._fantoma_h3` i, si falla, amb `from _fantoma_h3`, així que funciona amb paquet i sense. | [PROPOSTA] |

Límits de la revisió i canvis de la integració

- **Recàlcul i troballes ja decidides (R4, JR-4).** Amb `abast="conjunt"`, editar un contorn torna a ajustar la GMM de tots els músculs. Si una troballa ja acceptada canvia de valor, no hi ha cap operació per tornar-la a `proposada`. Si el recàlcul canvia el conjunt de troballes, tampoc no se'n poden afegir ni treure amb auditoria. Al fantoma només canvien les troballes de la regió corregida.
- **Correccions.** Es bloqueja l'acceptació directa d'una troballa corregida. L'aplicació ha de recalcular i reobrir la proposta. Si canvia el text revisat, `BuildReport` bloqueja l'informe encara que coincideixi l'identificador.
- **Frases (C23, R4).** `csa_max`, `n_focus` i `focus_max_mm2` no tenen terme, i `n_focus` surt com a «4,0 focus», perquè `Mesura.to_dict` converteix el valor a `float` (`model`, congelat).

## JR-4 · `r4/jr4-usecases-revisio`

Tres casos d'ús nous a `muscledecode/app/usecases/` (excepció JR-4 de `docs/tasques_equip.md` §1.1): `apply_decision.py`, `build_report.py` i `compare_patterns.py`. Segueixen la convenció d'`OpenStudy` i `RunAnalysis`: classe amb `(session, bus)` i `execute()`, sense estat propi, sense Qt i sense escriure res al disc. Tests a `tests/unit/app/test_usecases_revisio.py`. No s'ha modificat cap fitxer existent del Joan ni de `model`.

| # | Decisió | Classe |
|---|---|---|
| U1 | `ApplyDecision(session, bus, *, usuari=None, clock=utc_now_iso)`. `execute(decision, usuari=None) -> Finding` passa la `ReviewDecision` per `ReviewStateMachine` sobre `Session.findings` i publica `FindingUpdated(finding_id)`. `reopen(finding_id, usuari=None, *, detall=None)` és el pas de D14 després del recàlcul. | [FONT §9.4, §10.5] |
| U2 | **Sense estat propi.** Cada crida crea la màquina sobre `Session.findings`, que és l'única font de l'estat de les troballes. En tancar l'estudi no queda cap referència al cas fora de la sessió. Es perd `decision_for()` entre crides; la correcció queda resumida a l'auditoria. | [PROPOSTA] |
| U3 | **Desajust d'`AuditEntry`.** `Session.audit` és `list[app.session.AuditEntry]` (`accio`, `detall`, `usuari`) i `ReviewStateMachine` exigeix `list[model.types.AuditEntry]`: passar-li `Session.audit` dona `TypeError` tan bon punt `OpenStudy` hi ha escrit. El cas d'ús dona a la màquina una llista temporal i en copia cada entrada a `Session.audit` com a `AuditEntry("revisio", "<id>: <abans> -> <després>; moment=<ISO>; <detall>", usuari)`. No es toca cap dels dos tipus. | [PROPOSTA] |
| U4 | Per a cada decisió es valida l'usuari de la crida, del constructor o de la sessió, per aquest ordre. Si manca, es rebutja la decisió. | JO-7 |
| U5 | Les transicions invàlides (`InvalidTransition`: troballa desconeguda, decisió repetida sense canvi, `reopen` d'una troballa no corregida) no canvien la sessió, no s'auditen i no publiquen res. | [PROPOSTA] |
| U6 | `BuildReport(session, bus, *, template="informe.j2")`. `execute(formats=("text", "html"), usuari=None) -> BuiltReport(report, rendered)`, amb `rendered` com a `format → bytes` de només lectura. Escriu `AuditEntry("informe", ...)` i publica `ReportReady()`. **No escriu res al disc**: desar és JO-4. | [FONT §10.6] / [PROPOSTA] |
| U7 | `BuildReport` falla en tancat abans de construir res: sense estudi o sense fingerprint, `ReportNotReadyError`; amb alguna troballa `proposada` o `corregida` (D14, D16), `ReportBlockedError(ReportNotReadyError)` amb `pending` (ids ordenats). No hi ha cap esdeveniment de refús a `app/events.py`, i per això el refús és una excepció. Els errors del domini (troballes d'un altre fingerprint, contracte) es propaguen. | [PROPOSTA] |
| U8 | Els formats es validen abans de fer res (buit, repetit o fora de `("text", "html")` → `ValueError`). El format final és JR-7. | [PENDENT JR-7] |
| U9 | `ComparePatterns(session, bus, kb=None, *, enabled=False, pesos="iguals", policy=None)`. **Desactivat per defecte:** `execute()` retorna `None` sense mirar la sessió, sense cridar el domini, sense auditoria ni esdeveniments. | [FONT §6.4] / [PENDENT JR-5] |
| U10 | Activat, exigeix una `KnowledgeBase` explícita (no n'hi ha cap de real) i no posa cap `ScoringPolicy` per defecte: sense política, totes les hipòtesis s'abstenen (K17). Retorna `Suggestion(SUGGESTION_TEXT, fonts de la base, scores)`, escriu `AuditEntry("motor2", ...)` i **no modifica** `Session.findings`. | [PROPOSTA] |
| U11 | La revisió i l'informe no depenen mai del Motor 2. Convertir la suggeriment en troballes (`findings_from_fingerprint(fp, [suggestion])`) és una decisió d'`app` (JO-1) un cop aprovat el Motor 2. Les hipòtesis abstingudes no generen cap troballa. | [PROPOSTA] |

### Integració amb l'aplicació i propostes pendents

1. **Fet.** Els casos d'ús estan disponibles a `muscledecode.app` i `muscledecode.app.usecases`.
2. **`Session`** (`app/session.py`), camps opcionals i buidats a `clear()`:
   - `report: Optional[BuiltReport] = None`: l'últim informe construït, per a la vista i per a `SaveFinalReport` (JO-4);
   - `suggestions: list[Suggestion]`: la sortida de `ComparePatterns`, només si el Motor 2 s'aprova;
   - opcional, `review_audit: list[model.types.AuditEntry]`: el registre del domini complet, si es vol desar amb l'informe. Amb aquest camp, `ApplyDecision` el podria passar directament a la màquina.
3. **Unificar `AuditEntry`** (`app/session.py:13` i `model/types.py:700`), si l'equip ho vol. Es pot fer servir el de `model` per a la revisió o fer que `AuditLog` admeti tots dos tipus. Fins llavors, val la còpia d'U3.
4. **Esdeveniment de refús** opcional a `app/events.py` (p. ex. `ReportBlocked(pending: tuple[str, ...])`) si la UI el prefereix a l'excepció.
5. **Configuració del Motor 2** (`config/default.yaml`): no s'hi afegeix cap secció. Si s'aprova, `motor2.activat: false` per defecte, sense cap valor de `ScoringPolicy` mentre no tingui font.

### Correcció de documentació pròpia

- `ApplyDecision` utilitza la llista temporal d'U3 i adapta l'auditoria al format de la sessió.
