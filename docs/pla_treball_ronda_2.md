# MuscleDecode · Pla de treball conjunt de la segona ronda

**12 de desembre de 2026 · Base de codi [304b728](https://github.com/jaume27/MuscleDecode/commit/304b72872674e000e10db0f5ada67f779070444e) · Joan, Pol, Jaume i Jordi**

**Objectiu de la primera versió.** Obrir un estudi de cuixa T1 des de l'aplicació, delimitar la cuixa, revisar i corregir els contorns, obtenir mesures amb les seves limitacions i consultar un informe revisat. Tot el recorregut ha de funcionar en local, sense connexió a cap servidor.

Aquest és el pla operatiu vigent. El [pla anterior](tasques_equip.md) conserva els contractes H1–H3 i els identificadors de la primera ronda. Aquí continuem la numeració. Les tasques, els nous contractes i l'ordre de lliurament són una proposta de treball sobre el codi actual. El termini i el format oficial de l'entrega queden pendents de confirmació.

[Inici](#inici) · [Contractes](#contractes) · [Joan](#joan) · [Pol](#pol) · [Jaume](#jaume) · [Jordi](#jordi) · [Equip](#equip) · [Integració](#integracio) · [Proves](#proves)

<a id="inici"></a>
## 1. Comencem en paral·lel

| Responsable | Primera branca | Primer resultat que ha de poder ensenyar | Qui ho revisa |
|---|---|---|---|
| R1 · Joan | `r1/jo9-obrir-carpeta` | Obrir l'aplicació sense arguments, triar la carpeta arrel i obrir un estudi per pseudònim | Jordi |
| R2 · Pol | `r2/po9-cobertura` | Sis contorns en coordenades del volum complet i motiu de cada omissió per costat | Jaume |
| R3 · Jaume | `r3/ja12-morfometria` | Taula reproduïble d'àrees, cobertura i volum de l'interval sobre màscares sintètiques conegudes | Pol |
| R4 · Jordi | `r4/jr10-contracte-compartiments` | Exemple sintètic vàlid i exemples rebutjats d'un resultat per compartiments, amb validador | Joan |

**Repartiment.** 30 tasques individuals i 6 de conjunt. Les xifres indiquen peces de feina de mida diferent i no equivalen a hores.

| Responsable | P0 | P1 | P2 | Total |
|---|---:|---:|---:|---:|
| Joan | 7 | 2 | 0 | 9 |
| Pol | 4 | 2 | 1 | 7 |
| Jaume | 4 | 2 | 1 | 7 |
| Jordi | 4 | 2 | 1 | 7 |
| Equip | 3 | 3 | 0 | 6 |
| **Total** | **22** | **11** | **3** | **36** |

**Primera reunió d'integració.** Obrir el mateix fantoma `sintetic_07`, comparar els sis identificadors i verificar que els quatre rols interpreten igual el costat, el número de tall, les unitats i els valors absents. Acordar C1–C4 i registrar les decisions a EQ-8. Mentrestant cadascú pot avançar amb dades de prova pròpies.

### Punt de partida verificat

| A `main` ja existeix | Què cal completar |
|---|---|
| [Lectura DICOM](dades_reals_anonimitzades.md), pseudònims, fusió, avisos d'anonimització, QC i correcció N4 | Provar conjuntament lectura i segmentació en els estudis reals autoritzats. Revisar els casos amb z estimada, gruix desconegut o T1 identificada per contrast. |
| [Segmentació de cuixa](r2_segmentacio.md) i `SegmentThighs`. El visor mostra sis compartiments i àrea per tall. Una cuixa coneguda es processa automàticament. Si l'estació és desconeguda es marquen els límits. | El resultat és una proposta que cal revisar. Avui es guarda a `Session.compartiments` i queda fora de les mesures per múscul, de les troballes i de l'informe. |
| `edit_contour` i `apply_contour_correction` generen màscares noves. Existeixen [referències i intensitat relativa](r2_intensitat_relativa.md). | Connectar l'edició al visor, conservar versions, resoldre solapaments i recalcular. Avui `ThighPreview` no conserva les referències de la segmentació. |
| [Quantificació T1](../muscledecode/processing/quantification/README.md), morfometria, asimetria, distribució, convergència i [escales per múscul](r3_observacions_i_escales.md) | Adaptar les mesures aplicables als compartiments. El mínim d'àrea de focus de la demo només val per a fantomes. |
| Empremta per múscul, CSV de graus experts provisional, `ApplyDecision`, `BuildReport`, text i HTML en memòria | Integrar revisió i informe a la interfície i decidir com es representa la nova via per compartiments. |
| 1.463 proves superades a Windows a la base indicada, inclòs el control de xarxa i escriptures | Repetir les proves a cada integració, validar el paquet en un Windows net i fer una prova reservada. Aquest recompte correspon a proves de programari. |

### Abast i estat

- **P0** és imprescindible per al recorregut de la primera versió. **P1** completa la qualitat i l'entrega. **P2** és una ampliació condicionada a dades, temps o aprovació.
- **A** identifica la segmentació amb contorns. **B** calcula mesures amb imatges i màscares. **C** importa anotacions expertes. El Motor 2 compara patrons i queda fora del recorregut mínim.
- Els compartiments anterior, medial i posterior de cada cuixa poden incloure greix intermuscular. Mantenir separats els resultats per compartiment, per múscul i els graus importats. Sense contorns individuals, la via muscular pot continuar `parcial` encara que la revisió dels compartiments s'hagi acabat.
- Cada casella oberta indica feina pendent d'aquesta ronda. A la PR, indiqueu «en curs», «bloquejada» amb el motiu o «en revisió». Marqueu `[x]` només després del merge i de verificar el criteri d'acceptació. Enllaceu-hi la PR o el commit. Si canvia l'abast, deixeu constància de la decisió.

<a id="contractes"></a>
## 2. Interfícies entre els quatre rols

Els noms nous d'aquesta secció són **propostes**. Abans d'integrar-los, confirmeu-los entre qui produeix i qui consumeix cada resultat. Manteniu els contractes musculars H1–H3 i proveu-los després de cada canvi compartit.

| Contracte | Qui lliura → qui integra | Contingut mínim | Prova de compatibilitat |
|---|---|---|---|
| C1 · Segmentació | Pol → Joan i Jaume | T1 de treball, geometria, interval inclusiu, màscares, referències, font, omissions per regió i tall, versió i revisió requerida | Seleccionar els talls 4–9 del visor. Les dades corresponen als índexs 3–8. Els contorns no apareixen fora de l'interval. |
| C2 · Mesures | Jaume → Jordi i Joan | Resultat per regió, àrees per tall, resum, cobertura, parella D/E, unitats, estat, motiu, mètode i versió dels contorns | Un costat absent conserva les dades de l'altre. Es bloqueja la comparació i se n'explica la causa. |
| C3 · Revisió i informe | Jordi → Joan | Resultat validat, evidència amb identificador i tall, decisió, revisor, versió, pendents i text/HTML | Corregir una regió revisada invalida qualsevol informe afectat. Es pot reobrir la revisió i tornar a generar-lo. |
| C4 · Recàlcul | Joan coordina Pol, Jaume i Jordi | Identificador de sessió i revisió de dades, dependències recalculades, errors, invalidació i auditoria | Una resposta tardana d'un càlcul anterior no pot substituir les mesures de la revisió actual. |

### Convencions comunes

1. **Geometria.** Matrius `(z, y, x)` i afí RAS+ aplicat a `[x, y, z, 1]`. D/E correspon al pacient. El visor numera des d'1 i el codi des de 0. Un polígon entra a `edit_contour` en ordre `(fila, columna)`. En retallar, ajustar l'origen de l'afí i conservar el desplaçament cap al volum fusionat.
2. **Identitat.** Conservar `cuixa.compartiment_anterior.D`, `cuixa.compartiment_medial.D` i `cuixa.compartiment_posterior.D` i les tres variants `.E`. Fer servir una branca de dades específica per als compartiments. Evitar que aquestes claus entrin a les regles musculars o substitueixin `Session.anotacions`.
3. **Mesura.** Per a C2 es proposen els camps `id_regio`, `versio_contorns`, `estat`, `valor`, `unitat`, `motiu`, `metode`, `talls_valids` i `talls_seleccionats`. Si falta informació, valor nul amb motiu visible. Un zero mesurat es conserva. Una dada pendent es distingeix d'una dada no avaluable. Cap `NaN` o infinit al JSON.
4. **Cobertura.** Separar fora d'interval, absència de contorn, exclusió de QC i falta de referències. Mostrar la cobertura de cada mesura. Un tall pot tenir àrea mesurable i greix no avaluable. Sense criteri acordat per unir fragments, informar dels trams i bloquejar el total que depengui d'una continuïtat desconeguda.
5. **Traçabilitat.** Conservar font del volum, transformacions, interval, versió de les màscares, correccions, paràmetres, hash de configuració i avisos. Sense camins, noms de fitxer, identificadors reals ni metadades personals als errors o a l'auditoria.

**Exemple sintètic de C2.** És un exemple de treball per acordar el format. Els codis definitius els controla el Jordi.

```json
{
  "id_regio": "cuixa.compartiment_anterior.D",
  "versio_contorns": 2,
  "talls_seleccionats": [3, 4, 5],
  "mesures": {
    "area_mitjana": {"estat": "avaluable", "valor": 120.0, "unitat": "mm2", "metode": "mitjana_talls_valids", "talls_valids": [3, 4], "motiu": null},
    "greix_t1": {"estat": "no_avaluable", "valor": null, "unitat": "%", "metode": "gmm2", "talls_valids": [], "motiu": "SENSE_FONS"}
  }
}
```

<a id="joan"></a>
## 3. R1 · Joan · Aplicació, lectura i interfície

**Àmbit.** `muscledecode/io/`, `app/`, `ui/`, `config/default.yaml`, `tests/unit/{io,app,ui}/` i `tests/security/`. Joan integra les peces dels altres a `RunAnalysis` i `Session`. Jordi revisa les PR.

- [ ] **JO-9 · P0 · Obrir estudis sense PowerShell** — Pot començar ara.
  - A `ui/main.py`, `ui/app_window.py` i `ui/views/study_list.py`, permetre arrencar sense arguments i afegir «Obrir carpeta». Explicar que l'arrel ha de contenir una subcarpeta per estudi. Reutilitzar `list_studies` en un worker i mantenir `--root`, `--demo` i `--demo-compartiments`.
  - **Acceptació.** Cancel·lar conserva la sessió. Carpeta buida, accés denegat i fitxers invàlids tenen missatges diferenciats. En canviar d'estudi es buiden l'anterior, contorns, decisions i informe. La llista només mostra pseudònims.
- [ ] **JO-10 · P0 · Selecció de cuixa i avisos** — Pot començar amb el visor actual. Integra PO-9 i PO-10.
  - A `app/usecases/segment_thighs.py` i `ui/presenters/review.py`, mostrar l'interval seleccionat i el ja calculat, el volum de treball, els talls omesos per costat i els avisos de lectura després d'analitzar. Permetre anar al següent tall amb incidència.
  - **Acceptació.** Selecció en ordre invers, un únic tall, canvi entre T1 i N4 i canvi a sèrie original. Sense cuixa confirmada, esperar selecció. En moure un límit, identificar el resultat anterior com a desactualitzat fins al recàlcul.
- [ ] **JO-11 · P0 · Editor de contorns** — Acordar C1 amb Pol. Integrar PO-11.
  - A `ui/widgets/slice_viewer.py`, permetre triar costat i regió, dibuixar un polígon, previsualitzar, cancel·lar, aplicar, esborrar amb confirmació i desfer. Convertir coordenades del visor a índexs incloent zoom, espaiat i inversions dels eixos.
  - **Acceptació.** En un fantoma asimètric, editar la dreta modifica només el costat i tall triats. Cancel·lar o desfer recupera el contorn corresponent. Una superposició rebutjada manté les dades originals.
- [ ] **JO-12 · P0 · Connectar segmentació, mesures i recàlcul** — Depèn de PO-9, PO-11, JA-12, JA-13, JA-15 i JR-10.
  - Conservar a la sessió els resultats C1–C2, separats dels musculars. Invocar els càlculs fora del fil gràfic. En canviar estudi, interval, màscara o configuració, invalidar versions derivades abans de llançar el càlcul i descartar respostes antigues.
  - **Acceptació.** Provar dues edicions seguides, una excepció i una reanàlisi. Cap taula ni informe antic queda utilitzable. Un error parcial manté la possibilitat de revisar els contorns vàlids. El progrés es completa en acabar la feina real.
- [ ] **JO-13 · P0 · Taula de mesures i navegació** — C2, JA-12 a JA-14. Es pot preparar amb l'exemple sintètic.
  - Crear la vista de compartiments amb les sis regions, cobertura, àrea màxima i mitjana, volum de l'interval, greix T1 i comparació D/E. Mostrar la unitat i el motiu de cada absència. Clicar una dada amb evidència obre el volum, tall i contorn correctes.
  - **Acceptació.** Un zero, una dada pendent i una dada no avaluable es distingeixen també sense color. La taula muscular i la Ruta C segueixen funcionant. Afegir la gràfica opcional de JA-16 quan estigui disponible.
- [ ] **JO-14 · P0 · Revisió pel metge** — Continua JO-2 i JO-7. Coordinar amb JR-11 i JR-12.
  - Connectar `ApplyDecision` i `pending_findings` on correspongui. Mostrar evidència, font i estat. Permetre acceptar, corregir, rebutjar, marcar no avaluable i reobrir. Reutilitzar el pseudònim de revisor i l'auditoria de sessió.
  - **Acceptació.** Cada acció actualitza el recompte. La correcció geomètrica passa per JO-11 i JO-12. Una decisió antiga no aprova una versió nova. Provar també un usuari absent o invàlid.
- [ ] **JO-15 · P0 · Visualització de l'informe** — Continua JO-4. Depèn de JO-14 i JR-13.
  - Connectar `BuildReport` per a les rutes compatibles i la sortida específica de compartiments acordada amb Jordi. Mostrar pendents i enllaçar-los amb la revisió. Renderitzar text i HTML locals en memòria, sense recursos remots.
  - **Acceptació.** No es pot tancar amb revisions pendents o desactualitzades. L'informe revisat es pot consultar, desapareix al tancar l'estudi i no es desa automàticament.
- [ ] **JO-16 · P1 · Importacions i errors** — Continua JO-6. Depèn del format acordat a EQ-8.
  - Adaptar `io/sources/expert_annotations.py` i `app/usecases/expert_route.py` al format d'anotacions confirmat. Per als contorns de PO-14, afegir una entrada diferenciada al visor, comprovar forma, afí, lateralitat i correspondència amb la T1 abans d'invocar `ExpertImportSegmenter`. Mostrar errors per número de fila i un resum de les files acceptades.
  - **Acceptació.** CSV buit, duplicats, escala incorrecta, costat desconegut i fitxer parcialment vàlid no recuperen resultats anteriors. Rebutjar màscares incompatibles sense substituir les vigents. Si el format continua pendent, mantenir el lector provisional identificat.
- [ ] **JO-17 · P1 · Arrencada de Windows** — Amb Jordi a EQ-11.
  - Preparar un iniciador o executable reproduïble amb icona, selector de carpeta, mode demo i errors comprensibles. Evitar rutes de desenvolupament i dependències de carpetes temporals de Codex.
  - **Acceptació.** Doble clic des d'una carpeta amb espais i accents, sense consola obligatòria. Obrir, analitzar, tancar i reobrir dues vegades en un ordinador de prova sense xarxa.

<a id="pol"></a>
## 4. R2 · Pol · Geometria, qualitat i segmentació

**Àmbit.** `muscledecode/processing/{preproc,qc,segmentation}/`, `tests/unit/{processing,segmentation}/` i `docs/r2_*.md`. Jaume revisa les PR.

- [ ] **PO-9 · P0 · Cobertura i referències per regió** — Pot començar ara.
  - A `segmentation/compartments.py` i `base.py`, ampliar el resultat sense trencar `talls_sense_segmentacio`. Diferenciar el costat absent, el fèmur no detectat, el contrast insuficient, l'absència de cos i la falta d'envolupant. Lliurar a Joan i Jaume `cos`, `fons`, `greix_subcutani` i `femur` amb la geometria i l'origen.
  - **Acceptació.** Eliminar només el senyal d'un costat en un fantoma i comprovar que l'altre conserva les dades vàlides quan es pot atribuir la lateralitat. Si aquesta és incerta, declarar l'omissió. Provar retall amb origen diferent de zero i referències a la mateixa graella.
- [ ] **PO-10 · P0 · Validar i millorar la segmentació** — Continua PO-5. Començar amb fantomes i coordinar EQ-10.
  - Mesurar per compartiment i costat el solapament amb la referència sintètica, la cobertura dels músculs, la contaminació de greix subcutani i els talls sense fèmur. Variar soroll, biaix, camp de visió i infiltració simulada. Aïllar els errors de detecció del fèmur dels errors de frontera.
  - **Acceptació.** Taula reproduïble abans/després amb llavors i definició de cada referència. Conservar les proves de lateralitat i no solapament. Si falta una referència experta real, registrar revisió visual i cobertura sense atribuir-hi un Dice real.
- [ ] **PO-11 · P0 · Correcció segura i regeneració de referències** — Continua PO-6. Acordar el protocol amb JO-11.
  - Reutilitzar `edit_contour` i `apply_contour_correction`. Detectar interseccions amb altres màscares, vèrtexs fora de la imatge i polígons invàlids. Proposar el rebuig de solapaments amb indicació de la regió afectada. Recalcular les referències de l'interval quan canvia l'envolupant.
  - **Acceptació.** L'original és immutable. Esborrar l'últim contorn genera `no_identificable`. Una correcció rebutjada no canvia versió ni referències. Una d'acceptada retorna la nova geometria i les dependències afectades.
- [ ] **PO-12 · P0 · QC específic de compartiments** — Continua PO-7. Amb Jaume i Jordi.
  - A `qc/report.py` i `qc/checks.py`, distingir truncament, buits, moviment, obliqüitat, gruix desconegut i posició estimada. Lliurar una matriu d'efectes per mesura i l'abast de cada incidència. Verificar C13 en el cas de només `DIXON_FF` i documentar què queda sense avaluar.
  - **Acceptació.** Orientació invàlida bloqueja l'anàlisi. Els intervals amb buits no es presenten com a continus. Sense gruix vàlid es manté la limitació de topografia. Una referència de greix invàlida no anul·la per si sola una àrea mesurable.
- [ ] **PO-13 · P1 · Localització de la cuixa i confiança** — Després de PO-9 i PO-10.
  - Estudiar `regio_per_bloc`, avui declarada sense avaluar. Proposar un interval a partir de referències anatòmiques. Integrar indicadors de qualitat disponibles i conservar `revisio_requerida`. Sense calibratge, deixar la confiança numèrica absent.
  - **Acceptació.** Comparar amb límits manuals. Amb pelvis, cama, una sola extremitat o evidència insuficient, abstenir-se i mantenir disponible la selecció manual. Registrar falsos positius i omissions.
- [ ] **PO-14 · P1 · Via per múscul individual** — Continua PO-8 i PO-5. Depèn de Q3 i Q4.
  - Prioritzar una prova amb contorns experts autoritzats. Si es disposa de pesos aprovats, documentar llicència, versió, hash, memòria, temps i etiquetes. Adaptar la sortida a `MuscleMask` i comparar lateralitat i geometria amb la referència.
  - **Acceptació.** Prova d'arrencada i inferència sense descàrregues. Sense eina disponible, mantenir la importació experta i documentar la limitació. Evitar deduir músculs individuals a partir dels sectors.
- [ ] **PO-15 · P2 · Cama i pelvis** — Només després de validar la cuixa.
  - Definir etiquetes, referències i casos de prova propis per estació amb Jordi. **Acceptació.** Cada estació admet les seves regions o indica que encara no té suport. El segmentador de cuixa rebutja entrades incompatibles.

<a id="jaume"></a>
## 5. R3 · Jaume · Mesures i validació quantitativa

**Àmbit.** `muscledecode/processing/quantification/`, `domain/grading/`, `tools/synthetic/` i `tests/unit/{quantification,grading,synthetic}/`. Pol revisa les PR. Proposta de mòdul nou `processing/quantification/compartments.py`. La capa de càlcul rep volums i màscares i no importa `Session` ni Qt.

- [ ] **JA-12 · P0 · Àrea, cobertura i volum de l'interval** — Pot començar ara amb màscares de mida coneguda.
  - Reutilitzar `area_per_tall_mm2` i revisar les conversions de `morphometry`. Per regió, retornar àrea per tall en mm², talls vàlids, mitjana aritmètica, màxim i índex del primer màxim. Separar l'àrea dels talls vàlids de l'àrea d'un tall absent.
  - Calcular el volum estimat de l'interval continu en cm³ mitjançant `suma(àrea_mm² × pas_mm) / 1000` quan la graella i el QC ho permetin. Indicar mètode i cobertura. Mantenir separats pas i gruix. En cas de buits o unions estimades sense criteri aprovat, retornar el motiu del bloqueig del total.
  - **Acceptació.** Amb 100 píxels de 0,5 × 0,8 mm per tall, tres talls vàlids i pas de 5 mm, obtenir 40 mm² de mitjana i màxim i 0,60 cm³. Eliminar el tall central deixa cobertura 2/3 i impedeix donar un volum continu. Provar màscara buida, un únic tall i igualtat de màxims.
- [ ] **JA-13 · P0 · Fracció d'àrea de greix T1 per compartiment** — Depèn de PO-9 i PO-12. Amb JA-17 per a focus.
  - Fer servir `relative_intensity_t1_detallat` amb les referències de la mateixa graella, conservar els motius per tall i aplicar les exclusions abans de l'ajust. Reutilitzar `fat_t1_tots` i els controls de convergència. Registrar mètode, paràmetres, cobertura vàlida i denominador.
  - La funció actual demana `focus_min_mm2`. Si Q2 continua pendent, separar el càlcul de la fracció del recompte de focus, amb proves de regressió, o deixar pendent la sortida que en depèn. El valor `demo.focus_min_mm2` queda reservat als fantomes.
  - **Acceptació.** Provar referència absent, contrast invàlid, valors no finits, pocs vòxels i GMM sense convergència. Comparar un control sense greix i diversos nivells simulats. Mostrar percentatge T1 estimat del compartiment, cobertura i limitació pel greix intermuscular. No etiquetar el valor com a PDFF.
- [ ] **JA-14 · P0 · Comparació bilateral** — Depèn de JA-12 i JA-13.
  - Adaptar `asymmetry.py` a parelles del mateix compartiment amb cobertura comparable. Proposar la intersecció de talls vàlids i indicar quins s'han emprat. Recalcular sobre aquests talls o abstenir-se si les dades no permeten una comparació homogènia.
  - **Acceptació.** Per al volum, `100 × (D − E) / ((D + E) / 2)`. Amb 12 i 8 cm³ dona +40 %. Per al greix, 30 % a la dreta i 20 % a l'esquerra dona +10 punts percentuals. Invertir costats canvia el signe. Sense costat, denominador vàlid o talls comuns, explicar l'absència. Sense incertesa validada, evitar etiquetes de rellevància.
- [ ] **JA-15 · P0 · Resultat C2 i recàlcul després d'editar** — Depèn de JA-12 a JA-14 i JR-10.
  - Lliurar una funció provable sense UI que accepti l'interval, màscares, referències, exclusions i configuració. Retornar resultats per identificador, motius, evidències i versió. Si l'ajust és conjunt, recalcular totes les regions participants, les seves parelles i els resums dependents.
  - **Acceptació.** Canviar una sola màscara, recalcular i comparar amb una execució nova del mateix estat. Han de coincidir valors, absències, cobertura i índexs de tall dins la tolerància numèrica documentada. Cap resultat parcial reutilitza valors antics.
- [ ] **JA-16 · P1 · Sèries per a gràfiques i errors de mesura** — Amplia JA-8 i JA-11.
  - Preparar les sèries per tall que consumirà JO-13, amb unitat, costat, exclusions i salts. Ampliar `tools/synthetic/` amb comparacions entre contorns coneguts i estimats, fixant la mateixa definició de regió i la mateixa llavor.
  - **Acceptació.** Taula reproduïble amb biaix, error absolut mitjà, dispersió i nombre de casos avaluables per escenari. Una gràfica no uneix dos trams separats per buits. Distingir error de segmentació i error del càlcul.
- [ ] **JA-17 · P1 · Definició de focus, codis i Mercuri** — Continua JA-6, D1 i D4. Amb Jordi, Pol i Joan.
  - Contrastar la definició de focus, unitats, connectivitat i àrea mínima amb l'especificació rebuda. Acordar els valors de la GMM i la política dels graus no calibrats. Enviar al Joan claus i origen dels valors per al YAML.
  - **Acceptació.** Verificar límits 29/30/60/61 % i extrems sense calibratge en la via muscular. Mantenir els graus per compartiment desactivats mentre no hi hagi criteri específic validat. Si manca acord, conservar la limitació explícita.
- [ ] **JA-18 · P2 · Dixon i STIR** — Continua JA-9, condicionat a Q6.
  - Només si les seqüències formen part de la tasca, definir amb Pol la correspondència espacial, les unitats i els controls. **Acceptació.** Proves de seqüència absent, mapa incompatible i exemple sintètic conegut. Cap dada T1 substitueix automàticament una altra seqüència.

<a id="jordi"></a>
## 6. R4 · Jordi · Contractes, revisió, informes i distribució

**Àmbit.** `muscledecode/model/`, `processing/fingerprint/`, `domain/{knowledge,review,report}/`, `tools/eval/`, proves d'aquestes capes, `tests/integration/`, empaquetatge i CI. Joan revisa les PR. Acordar amb els quatre qualsevol canvi als tipus comuns i a l'esquema vigent.

- [ ] **JR-10 · P0 · Contracte validable de compartiments** — Pot començar ara amb l'exemple C2.
  - Definir tipus, unitats, motius d'absència, versió i validador. Proposar un resultat paral·lel a l'empremta muscular fins que l'esquema oficial permeti representar-lo. Lliurar a Joan i Jaume un exemple amb sis regions, una incompleta, i un altre amb un sol costat avaluable.
  - **Acceptació.** Rebutjar duplicats, lateralitat inconsistent, percentatges fora de rang, valors no finits, àrees negatives, talls fora de cobertura i versió absent. Conservar les proves de les rutes B i C i evitar que les regles musculars consumeixin sectors.
- [ ] **JR-11 · P0 · Efectes del QC i evidències** — Continua JR-2. Depèn de PO-12 i JR-10.
  - Estendre la matriu de `processing/fingerprint/qc_effects.py` o implementar-ne una d'específica per compartiments. Per cada mesura conservar l'abast, la incidència, l'efecte i el motiu. Enllaçar cada resultat amb el volum, regió, versió i tall originals.
  - **Acceptació.** Una incidència local només invalida les dades afectades. Una incidència sense regla explícita queda identificada per revisar. Provar dos costats, una regió sense evidència i un error global d'orientació.
- [ ] **JR-12 · P0 · Revisió i invalidació de decisions** — Continua JR-4. Amb JO-14 i JA-15.
  - Reutilitzar la màquina d'estats i l'auditoria. Definir la revisió dels resultats de compartiment sense inventar troballes musculars. Associar decisió, revisor i evidència a la versió calculada. Especificar quan es pot conservar una decisió sense canvis.
  - **Acceptació.** Provar acceptació, correcció, rebuig, no avaluable i reobertura. Un canvi en l'ajust conjunt pot reobrir altres regions. Si canvia la xifra o l'evidència, una decisió anterior amb el mateix identificador no permet tancar.
- [ ] **JR-13 · P0 · Informe per als resultats disponibles** — Continua JR-7. Depèn de JR-10 a JR-12.
  - Adaptar `domain/report/` amb plantilles de text i HTML. Incloure pseudònim, font, interval, cobertura, mesures revisades, limitacions de QC, omissions, correccions i estat de revisió. Distingir dades calculades, graus experts i resultats de compartiments. Acordar el format final amb els mentors.
  - **Acceptació.** Text i HTML concorden en xifres, unitats i absències. Escapar text lliure. Sense recursos externs. Proves de resultat parcial, revisió pendent, dades desactualitzades i absència de troballes. No presentar un estudi incomplet com a normal.
- [ ] **JR-14 · P1 · Esquema oficial i regles** — Continua JR-6. Depèn de Q1.
  - Comparar l'esquema rebut amb `model/schema/fingerprint.schema.json`, `labels.py`, els motius i el YAML de signes. Documentar conversions i incompatibilitats. Revisar els camps que depenen d'etiquetes musculars individuals.
  - **Acceptació.** Validar exemples de les rutes suportades, rebutjar codis desconeguts i mantenir una prova de compatibilitat. Si l'esquema no arriba, identificar la versió provisional a la demo.
- [ ] **JR-15 · P1 · Paquet, recursos i avaluació** — Amb Joan a EQ-11 i amb l'equip a EQ-12.
  - Verificar que la distribució inclou YAML, esquemes, plantilles, connectors Qt i descodificadors DICOM. Preparar dependències locals per a la plataforma acordada. Adaptar `tools/eval/` a les mètriques oficials i definir denominadors i exclusions.
  - **Acceptació.** Executar `tests/installed_smoke.py` fora de l'arbre font amb el paquet instal·lat. Verificar les mètriques amb dades sintètiques de resultat conegut i indicar quants exemples no són avaluables.
- [ ] **JR-16 · P2 · Motor 2 i patrons** — Continua JR-5. Depèn d'aprovació i dades de referència.
  - Incorporar només regles i signatures amb procedència documentada. Mesurar cobertura, explicar discrepàncies i provar l'abstenció. **Acceptació.** Sense aprovació o evidència suficient no es mostren suggeriments. Mantenir les proves amb perfils ficticis separades de l'informe.

<a id="equip"></a>
## 7. Decisions i entregues conjuntes

| Fet | Tasca | Coordina | Resultat verificable |
|---|---|---|---|
| ☐ | **EQ-8 · P0 · Acordar C1–C4 i resoldre dependències externes** | Jaume | Una mostra sintètica compartida, una decisió escrita per pregunta i una alternativa per a les que continuïn obertes. |
| ☐ | **EQ-9 · P0 · Prova integrada d'edició i recàlcul** | Joan | Amb la implementació real dels quatre rols, editar un contorn, recalcular, reobrir les decisions afectades, revisar i veure l'informe. Afegir prova automàtica de regressió a `tests/integration/` amb Jordi. |
| ☐ | **EQ-10 · P0 · Validar amb les nou entrades de desenvolupament** | Pol | Dins l'entorn autoritzat, registrar quantes entrades s'obren, fusionen, superen QC, tenen cuixa seleccionable, es segmenten i permeten revisió. Comptar a part carpetes buides i omissions. Separar comprovació tècnica i valoració experta. |
| ☐ | **EQ-11 · P1 · Instal·lació sense xarxa i demo** | Joan i Jordi | En un Windows net, sense accés a Internet, instal·lar o obrir el paquet i fer la prova de la secció 9 sense Python de desenvolupament ni carpetes de Codex. Registrar versions, durada, memòria i errors. |
| ☐ | **EQ-12 · P1 · Congelar i avaluar** | Jordi | Fixar commit, configuració, recursos i mètriques abans del cas reservat. Executar una vegada en l'entorn acordat, amb denominadors i limitacions. Si falta referència, declarar quines mètriques no es poden calcular. |
| ☐ | **EQ-13 · P1 · Preparar l'entrega i la presentació** | Jaume | Guia d'inici, versió provada, guió, captures només sintètiques, resultats agregats autoritzats i limitacions. Cada membre assaja la seva part i un altre membre repeteix el recorregut. |

### Registre de decisions d'EQ-8

Actualitzeu cada fila amb la resposta, la data i l'enllaç a la decisió o PR. Els responsables de consulta són una proposta de coordinació.

| Pregunta | Responsable | Si encara falta resposta |
|---|---|---|
| Quina ruta és obligatòria, quines mètriques compten i quin és el termini de demo? Q10 | Jaume i mentors | Prioritzar el recorregut de cuixa T1 i conservar la via de graus experts. No anunciar cap data ni mètrica oficial. |
| Quin esquema, etiquetes, regles i definició de focus s'han de fer servir? Q1–Q2 | Pol recull, Jordi i Jaume adapten | Esquema provisional identificat, focus pendents fora de la demo. |
| Quins llindars de GMM i graus es confirmen? D1, D4, Q7 | Jaume i equip | Conservar la configuració documentada i els graus no calibrats com a no avaluables. |
| Quines eines, versions i pesos es poden executar localment? Q3–Q4 | Pol i Jordi | Mantenir el pla B i els contorns experts, sense descàrregues en execució. |
| Quines seqüències, camps anonimitzats i dades de gruix hi haurà? Q6, Q8 | Pol i Joan | Activar només capacitats disponibles. Conservar les advertències sobre orientació, T1 provisional i z estimada. |
| En quin format arriben graus i contorns? Quin identificador de revisor és adequat? Q9, RV5 | Joan | Conservar el CSV provisional i l'identificador curt de sessió. No inferir contorns a partir de graus. |
| Quin format d'informe i quina exportació es permeten? S'aprova el Motor 2? | Jordi i mentors | Informe en memòria. Sense exportació clínica ni suggeriments del Motor 2 per defecte. |

<a id="integracio"></a>
## 8. Ordre d'integració i treball amb Git

| Fita | PR que poden avançar alhora | Condició per passar a la següent |
|---|---|---|
| 1 · Entrades | JO-9, PO-9, JA-12, JR-10 i EQ-8 | La mateixa prova té sis claus, índexs i unitats coherents. Cada rol pot provar el seu mòdul independentment. |
| 2 · Contorns fiables | JO-10 i JO-11, PO-10 a PO-12, preparació de JA-13, JR-11 i EQ-10 | Es pot corregir una regió, conservar la resta i veure omissions i limitacions. Referències i geometria arriben a R3. |
| 3 · Mesures | JA-13 → JA-14 → JA-15, JO-12 i JO-13, JR-12 | Una correcció canvia les mesures corresponents i invalida decisions dependents. Sense valors antics ni zeros inventats. |
| 4 · Revisió i informe | JO-14, JR-13 → JO-15, EQ-9 i tancament d'EQ-10 | Un revisor completa el flux. Sense revisió, el tancament queda bloquejat. El resultat parcial explica les limitacions. |
| 5 · Entrega | JO-16 i JO-17, PO-13 i PO-14, JA-16 i JA-17, JR-14 i JR-15, EQ-11 → EQ-12 → EQ-13 | Paquet provat sense connexió, prova reservada documentada si està disponible i demo reproduïble. Registrar les P1 ajornades per manca d'entrades externes. |

Les fites indiquen l'ordre d'integració. Les tasques de preparació i les consultes als mentors poden començar abans. PO-15, JA-18 i JR-16 no bloquegen la primera versió.

### Normes de coordinació

- Una branca per tasca des de `origin/main` actualitzat. Si dos agents comparteixen una màquina, feu servir còpies de treball separades. Abans de canviar de branca, reviseu `git status` i preserveu la feina en curs.
- Joan integra a `app/`, `ui/` i `config/default.yaml`. Pol lliura geometria, segmentació i QC. Jaume lliura càlculs i fantomes. Jordi integra tipus, esquema, validació, informe, empaquetatge i proves transversals. Les rutes esmentades per rol són relatives a `muscledecode/`, excepte `config/`, `tests/`, `tools/`, `docs/` i fitxers d'arrel.
- Si necessiteu un canvi compartit, obriu una tasca per al propietari amb l'entrada, sortida i prova necessàries. Acordeu el contracte abans de substituir-lo. Per als tests locals podeu simular la peça absent. Les proves de fita executen les funcions reals.
- A cada PR, indiqueu dependències, canvis de contracte, prova executada, resultat, limitacions i passos per reproduir-la. Joan ↔ Jordi i Pol ↔ Jaume revisen. Actualitzeu només les vostres caselles després de la integració.
- Afegiu al commit únicament els fitxers de la tasca. Reviseu `git diff --cached --stat` i `git diff --cached --check`. Després del merge, verifiqueu que el resultat és a `main` abans de retirar la branca.
- Cap dada real, captura clínica, resultat individual, ruta local o identificador a Git, les PR, la presentació o els assistents d'IA. Les proves automàtiques usen fantomes. La prova real la fa l'equip autoritzat dins l'entorn previst.

**Exemple per iniciar JA-12** des de l'arrel del repositori amb la còpia de treball neta. Els altres rols fan servir la branca de la secció 1.

```powershell
git status --short --branch
git fetch origin
git switch --no-track -c r3/ja12-morfometria origin/main
python -m pytest -q tests/unit/quantification tests/unit/synthetic
```

**Plantilla per passar la tasca a un agent**

> Llegeix `docs/pla_treball_ronda_2.md` a la versió actual de `main`. Treballa com a [rol] en [ID] a [branca]. Revisa primer el codi i les proves existents. Implementa els criteris d'acceptació de la tasca i les regressions amb fantomes. Respecta els contractes i l'àmbit del rol. Si falta una peça externa, documenta qui l'ha de lliurar i prova la teva part aïlladament. Resumeix fitxers, proves, limitacions i integració necessària. Deixa la branca preparada per a revisió.

<a id="proves"></a>
## 9. Verificació i definició d'acabat

Executeu les proves des de l'arrel amb l'entorn del projecte activat. Les ordres per rol són una selecció ràpida. La bateria completa i la CI de Linux i Windows cobreixen les regressions compartides.

| Àmbit | Comanda |
|---|---|
| Joan | `python -m pytest -q tests/unit/io tests/unit/app tests/unit/ui tests/security` |
| Pol | `python -m pytest -q tests/unit/segmentation tests/unit/processing` |
| Jaume | `python -m pytest -q tests/unit/quantification tests/unit/grading tests/unit/synthetic` |
| Jordi | `python -m pytest -q tests/unit/model tests/unit/fingerprint tests/unit/review tests/unit/report tests/unit/knowledge tests/unit/eval tests/unit/r4_security tests/integration` |
| Equip | `python -m pytest -q` |
| Demo amb contorns experts sintètics | `python -m muscledecode.ui.main --demo` |
| Demo per compartiments | `python -m muscledecode.ui.main --demo-compartiments` |

### Guió d'acceptació del producte

| Prova | Acció | Resultat esperat |
|---|---|---|
| T1 · Regressió | Executar els tres estudis de `--demo`, un rere l'altre | Cap barreja de sessions. El recorregut muscular conserva les mesures, l'empremta i l'evidència. |
| T2 · Cuixa | A `sintetic_07`, analitzar, marcar els talls 4–9 i tornar a segmentar | Sis compartiments disponibles, proposta marcada per revisar, sis talls seleccionats, cap contorn fora de l'interval. |
| T3 · Estació desconeguda | Obrir un DICOM sintètic amb camps buits i dues estacions | Avisos visibles. S'espera la selecció de cuixa. Cap inferència del gruix a partir del pas. |
| T4 · Edició | Corregir una regió, desfer i tornar a aplicar. Canviar de volum. | Lateralitat i tall correctes. Resultats dependents recalculats. Sense contorns desplaçats ni revisions antigues. |
| T5 · Dades insuficients | Retirar una referència de greix, un costat o un tall central | Cada absència té motiu i cobertura. Les altres mesures vàlides es conserven. |
| T6 · Revisió | Intentar tancar amb pendents, resoldre'ls, generar l'informe i reobrir una decisió | El tancament es bloqueja, es permet i es torna a bloquejar en aquest ordre. Text i HTML concorden. |
| T7 · Ruta C | Importar graus sintètics amb una fila incorrecta | El resum identifica la fila sense exposar dades. Les entrades vàlides conserven l'origen expert. |
| T8 · Privacitat i errors | Forçar una fallada després d'un èxit, tancar i obrir un altre estudi sense xarxa | Sense resultats obsolets, dades persistides ni intents de connexió. L'error mostra el pas i una acció recuperable. |

**La primera versió funcional es considera acabada** quan els P0 estan integrats, l'equip ha reproduït T1–T8 i ha documentat què s'ha validat amb fantomes i què s'ha revisat amb dades reals. Per a l'entrega, afegiu l'assaig fora de l'entorn de desenvolupament, les mètriques disponibles i les limitacions pendents. Si una prova obligatòria està bloquejada, identifiqueu-la com a tal a la demo.
