# R1 · Esquelet d'`app`: sessió, esdeveniments, configuració i casos d'ús (`r1/app-skeleton`)

> Rol **R1 · Plataforma** (Joan). Seccions **7.1** (capes), **9.1** (interfície d'`app`), **10.1–10.2** (fluxos) i **14.1** (configuració amb SHA-256). Apilada sobre `r1/read-study`.
> Tot es prova amb dades sintètiques. `app` no importa Qt (hi ha un test que ho comprova).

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
| `RunAnalysis(session, bus, config).execute(progress)` | 1. Fusiona les estacions de cada seqüència: les ponderades amb `weighted=True`, i FF i T2 amb `weighted=False` (5.3).<br>2. Porta les màscares a la graella del T1 fusionat amb el veí més proper.<br>3. Passa el QC.<br>4. Marca com a **`pendent`** N4, segmentació, quantificació i fingerprint: no són a `main` i no s'inventen resultats.<br>Un error de fusió (p. ex. `Z_REINICIA`) queda com a pas amb estat `error` i l'anàlisi continua, sense petar. |
| `CloseStudy(session, bus).execute()` | `Session.clear()` buida tots els contenidors in situ (qui en guardés una referència tampoc hi troba res) i publica `StudyClosed`. |

**Configuració:** `config/default.yaml` es llegeix sense escriure res. El SHA-256 es calcula sobre els octets del fitxer i queda a l'auditoria de cada anàlisi, i més endavant anirà a `proveniencia` [PS]. Les seccions `qc` i `fusio` només accepten claus que existeixin al codi de R2: una errada tipogràfica dona `ConfigError` en lloc de quedar ignorada. Un test comprova que els valors coincideixen amb `DEFAULT_QC_PARAMS`.

**Font sintètica** (`io/sources/synthetic.py`, carpeta de R1 segons 7.2): talla el fantoma de R3 en dues estacions que se solapen, amb guanys diferents, i les lliura amb el mateix contracte que `read_study` (RAS+, `float32`, de només lectura, pseudònims). Les màscares de veritat hi van com a anotacions amb `font="expert"` (P8). Serveix per a la demo i per als tests, sense cap fitxer.

## 3. Arquitectura i fitxers

```text
muscledecode/app/
  session.py          Session, AuditEntry
  events.py           EventBus, StudyOpened, StudyClosed, AnalysisProgress, AnalysisFinished, FindingUpdated, ReportReady
  config.py           Config, load_config, ConfigError, DEFAULT_CONFIG_PATH
  usecases/           open_study.py · run_analysis.py · close_study.py
muscledecode/io/sources/
  synthetic.py        SyntheticStudyRef, synthetic_ref, read_synthetic
  dicom_folder.py     open_any (despatx per tipus de referència)
config/default.yaml   paràmetres de QC i de fusió, amb l'origen de cada valor ([PS] o PROPOSTA)
tests/unit/app/test_app_core.py          15 tests
tests/unit/io/test_io_synthetic_source.py 6 tests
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

- Falten els casos d'ús que depenen de peces que encara no existeixen:
  - `EditContour` depèn de la segmentació (R2);
  - `ApplyDecision`, `ComparePatterns` i `BuildReport` depenen de la revisió, el Motor 2 i l'informe (R4);
  - `SaveFinalReport` depèn del format de l'informe, que és ⚠ PENDENT (9.1). El test de seguretat ja preveu una carpeta autoritzada.
- **Qui aplica els efectes del QC a les mesures (D5/C9):** no està decidit. La proposta de la guia és una taula única «incidència → mesures → codi» al fingerprint (R4). `app` no ho fa.
- `AuditEntry.usuari` és buit: no està decidit com s'identifica el metge (⚠ PENDENT 9.1).
- Només es fusionen les seqüències per a les quals R2 té regla. DTI i `DESCONEGUDA` no es fusionen.
- Rendiment: l'anàlisi de l'estudi sintètic (2 estacions × 8 talls × 128 × 224 i 16 màscares) triga menys d'1 s. Amb 4 estacions de 45 × 294 × 448: fusió 0,7 s i QC 1,1 s (mesures de R2).
