# R4 · Ronda 2

Estat per a revisió de Joan. Es manté el pla de treball obert fins a la integració.

## De C2 a l'informe C3

```python
from muscledecode.model.validate_compartments import load_example
from muscledecode.processing.compartment_assessment import assess_po12
from muscledecode.processing.qc import QCCompartiments
from muscledecode.domain.review.compartments import CompartmentReview
from muscledecode.domain.report.compartments import build_compartment_report

resultat = load_example("sis_regions")  # també "un_costat"
qc = QCCompartiments([], False)  # només per a l'exemple sintètic
dades = assess_po12(resultat, qc)
revisio = CompartmentReview("sintetic_07", dades)
pendents = revisio.blocking()
# Després de la revisió manual amb revisio.apply(decisio, usuari)
if not revisio.blocking():
    informe = build_compartment_report(revisio, dades)
    assert informe.current(revisio, dades)
```

- **JR-10.** Per a dades externes, passa el diccionari a `validate_compartment_result` i a `CompartmentResult.from_dict`. Els índexs comencen a 0. Es mantenen les sis regions, incloses les omissions amb motiu. Els contractes C2 i muscular són independents.
- **JR-11.** Passa a `assess_po12` el resultat de `qc_compartiments` de [PO-12](r2_qc_compartiments.md). La matriu de Pol encara és una proposta. Es conserven les incidències per regió, costat, estudi i talls, sense imprimir els identificadors d'estació. Un parcial només admet la xifra si ja se n'han tret els talls afectats. Si no, s'oculten el valor i les comparacions dependents fins al recàlcul. Sense regla, cal revisar. Per a incidències manuals es manté `assess(resultat, incidents)`.
- **JR-12.** El visor ha de mantenir una instància per estudi, separada de les troballes musculars. `review.machine.records` associa decisió, revisor i versió. `review.data.items` conté les evidències per clau. En corregir, conserva `review.revision` a l'inici de la tasca i usa `review.reconcile(noves_dades, usuari, motiu, previous=versio)` quan acabi. Només es mantenen decisions amb contingut i evidència idèntics. Controlar també l'identificador de sessió al worker de JO-12.
- **JR-13.** Per mostrar l'informe comprova sempre `informe.current(revisio, dades_actuals)`. Retira'l si resulta fals. Text i HTML són en memòria. No s'exporten fitxers. La via muscular B i els graus experts C conserven els seus informes. Prova reproduïble a `tests/integration/test_compartiments_c3.py`.
- **JR-14.** L'esquema de Pol (Q1) encara falta. No assignar equivalències automàtiques a etiquetes, absències o regles. Quan arribi, contrastar l'esquema, els codis, les etiquetes i el YAML amb l'equip i executar les proves de validació de B i C abans de treure l'avís provisional.
- **JR-16.** Motor 2 desactivat. Per a presentació només s'ha d'usar `ComparePatterns.for_review(approved_version=...)` amb la versió aprovada externament. `execute()` és l'API experimental. Sense aprovació, fonts verificades, cobertura suficient o dades de referència no s'han de presentar patrons. No hi ha cap base clínica aprovada en aquest paquet.

## JR-15 · Distribució i prova local

En un equip de preparació amb Windows x64 i Python 3.12, des de l'arrel del projecte i amb una carpeta de destí buida, executa

```powershell
python -m pip wheel --wheel-dir ..\R4-offline\wheels .
Copy-Item tests/installed_smoke.py,.github/scripts/check_installed_package.py,tools/install_offline.py ..\R4-offline
```

Trasllada la carpeta amb els tres scripts i les rodes a un sistema compatible. Fora del repositori, dins de la carpeta de destí, executa `py -3.12 install_offline.py`. Crea un entorn nou, instal·la sense índex, comprova dependències, plantilles, esquemes, connectors Qt i JPEG Lossless i executa una anàlisi i revisió sintètiques. Inicia el visor amb `.\entorn\Scripts\python.exe -B -m muscledecode.ui.main --demo`. Cal Python de la mateixa plataforma. Aquesta prova no acredita una instal·lació en un ordinador de l'hospital.

## EQ-12 · Mesures de prova

`tools.eval.compartments.agreement` calcula l'error absolut mitjà per regió entre predicció i referència aparellades del mateix estudi. El denominador inicial és sis per estudi. Es compten per separat referències absents, prediccions absents i cobertures diferents, en aquest ordre. Amb zero parelles avaluables retorna `None`. En T1 l'error és en punts percentuals. No és una mètrica oficial fins que es resolgui Q10.

Abans del cas reservat cal acordar les mètriques i congelar commit, hash de configuració, versions de recursos i criteris d'exclusió. El cas reservat no forma part de la prova sintètica.
