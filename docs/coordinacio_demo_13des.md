# Coordinació per a la demo de dissabte 13/12 a les 12:00

Aquesta nit treballem en paral·lel en tres fronts. Demà a les 8:30 ho ajuntem tot a `main` i ho provem amb el mateix cas.

| Qui | Què | Ha d'estar llest a les 8:30 |
|---|---|---|
| **Joan (R1 + R4)** | Interfície simple: carpeta → «Analitzant…» → pantalla «Estudi» → «Validar i descarregar l'informe PDF». Heatmap, taula per múscul, gràfica i PDF nou. MuscleMap automàtic quan estigui configurat. | A `main`, amb tots els tests en verd. |
| **Pol (R2)** | MuscleMap amb un cas real a l'hospital. Comprovar que els contorns de cada múscul són bons, a la cuixa dreta i a l'esquerra. | Una taula de qualitat per múscul, la configuració local per a la màquina de la demo i el temps que triga. |
| **Jaume (R3)** | Validar el % de greix per múscul i el heatmap. Primer amb el fantoma sintètic, on sabem el valor real. Després amb un cas real, comparat a mà amb els graus Mercuri del radiòleg. | Una taula de veritat contra mesura, una conclusió sobre els graus i les limitacions per a la presentació. |

---

## 1. Què veurà el metge (per entendre on encaixa la vostra feina)

1. **Inici.** Arrossega la carpeta de RM del pacient o la tria amb un botó. No hi ha res més a la pantalla.
2. **Analitzant…** Una barra de progrés. El procés (fusió, QC, segmentació, greix, graus) no es mostra.
3. **Estudi.** A l'esquerra, la imatge amb els músculs acolorits o el **heatmap de greix**. A la dreta, una **taula per múscul** amb el greix de la dreta i de l'esquerra, la diferència, el grau i el volum. A sota, la **gràfica del % de greix al llarg de la cuixa**. Si cliques un múscul a la taula, la imatge el ressalta.
4. **Validar i descarregar l'informe PDF.** Demana les inicials i una confirmació, i desa un PDF amb la taula, el heatmap i la gràfica.
5. **Mode expert.** El visor complet d'abans, per corregir contorns o revisar les troballes una a una.

Sense contorns experts ni MuscleMap, l'estudi es mesura per **compartiments** (anterior, medial i posterior). Aquests no tenen grau Mercuri ni heatmap.

## 2. D'on surten les xifres (no canvieu aquests noms sense avisar en Joan)

La pantalla i el PDF llegeixen `muscledecode/app/usecases/study_summary.py`:

| Què es veu | D'on surt |
|---|---|
| **Greix D / E (%)** | `RegionObservation.mesures["fraccio_area_greix_t1"]`: la proporció de l'àrea del múscul amb senyal de greix en T1. **No és PDFF.** |
| **Grau D / E** | `RegionObservation.escales["mercuri_intern_0_5"]`, només si l'estat és `avaluable`. Si no, surt «n/a» i el motiu. |
| **Volum (cm³)** | `RegionObservation.mesures["volum"]` |
| **Heatmap** | `ResultatRegions.greix[id_regio].prob_greix`, que surt de `observa_regions`. Es col·loca a la graella sencera: blau vol dir múscul, groc 0,5 i vermell greix. |
| **Gràfica per tall** | Vòxels amb `prob_greix > 0,5` dins de la màscara, per tall i per costat (`LLINDAR_GREIX = 0.5`). |
| **Noms dels músculs** | `NOMS` a `study_summary.py`. Ja hi són els 13 músculs de cuixa de MuscleMap. |

Amb el fantoma `sintetic_02`, ara mateix surten 8 músculs per costat, amb una mitjana de greix al voltant del 24 %. Molts graus surten «n/a» perquè els límits 0/1 i 1/2 no estan calibrats (D4).

## 3. Normes que no es toquen

- **Cap dada real** al repositori, a les PR, a les captures ni als assistents d'IA. Tampoc a Claude: no li passeu imatges, captures, informes ni noms de fitxer d'un cas real. Fora de l'hospital només surten **resultats agregats i sense identificadors**: múscul, costat i xifres.
- **Des de l'entorn de l'hospital mai es fa push.**
- Els pesos de MuscleMap **no es descarreguen mai en execució**. La configuració local amb la ruta i el SHA-256 va **fora del repositori**.
- Cada rol treballa a la seva branca i als seus fitxers. Si heu de tocar `app/`, `ui/` o `config/`, aviseu en Joan.
- A Windows: `py -m pytest`, `py -m pip`.

---

## 4. Pol (R2) · MuscleMap amb un cas real

**Objectiu:** a les 8:30 hem de saber si MuscleMap fa contorns bons en una T1 real de cuixa i quins músculs podem ensenyar a la demo.

1. **Preparar la màquina de l'hospital** (ja ho tens documentat al README, a «Segmentar músculs amb MuscleMap»):
   - `py -m pip install torch "monai>=1.4"`
   - Posa el `.pth` i el `.json` del model de cos sencer a la mateixa carpeta.
   - Crea la configuració local fora del repositori, amb `musclemap.model` i `musclemap.sha256`.
   - Obre l'aplicació amb `py -m muscledecode.ui.main --config <fitxer_local>`.
2. **Passar un cas real.** Amb la interfície nova (a `main` aquesta nit), si MuscleMap està configurat i l'estudi no porta contorns experts, l'anàlisi **el fa servir automàticament**. Amb el `main` d'ara, cal prémer «Segmentar músculs (MuscleMap)» al mode expert.
3. **Revisar els contorns de cada múscul**, cuixa dreta i esquerra, en un tall proximal, un de mig i un de distal. Omple aquesta taula, sense cap identificador del pacient:

   | Múscul | Dreta | Esquerra | Comentari |
   |---|---|---|---|
   | Vast lateral | bé / parcial / malament | … | p. ex. «inclou greix subcutani» |
   | … | | | |

   Errors típics que cal mirar:
   - dreta i esquerra intercanviades;
   - músculs petits (sartori, gràcil, adductor curt) mal trobats;
   - contorns que es fiquen al greix subcutani o als vasos;
   - talls sense fèmur;
   - forats dins del múscul.
4. **Temps.** Apunta quant triga l'anàlisi sencera a la CPU. Si passa de 3 minuts, a la demo l'executarem abans de començar.
5. **Codi** (amb el teu Claude, només amb fantomes):
   - Decidir la **mida mínima de màscara** que tens pendent. Les màscares massa petites s'han de descartar amb un motiu d'omissió, perquè no surtin a la taula amb xifres absurdes.
   - Si veus un error sistemàtic (p. ex. el costat), corregeix-lo a `processing/segmentation/musclemap.py` amb el seu test.
   - Branca `r2/...`, i a `main` abans de les 8:30 amb els tests en verd.
6. **Envia a en Joan:**
   - la taula de qualitat;
   - el temps;
   - si a la demo hem d'amagar algun múscul;
   - on queda la configuració local a la màquina de la demo (la ruta, no el contingut del cas).

## 5. Jaume (R3) · Validar el % de greix i el heatmap

**Objectiu:** poder dir a la presentació quant s'equivoca el % de greix per múscul i que el heatmap marca les zones correctes, amb xifres.

1. **Fantoma amb veritat coneguda** (`make_phantom` a `io/sources/phantom.py`, que retorna `imatge, mascares, veritat`). Cada múscul té una `fraccio_greix` a mitja cuixa, que varia amb `pendent_z`, i un patró espacial. `veritat["fraccio_area_greix"]` dona la fracció exacta per regió i `veritat["mapa_greix"]` la fracció de greix per vòxel.
   - Per a diverses llavors i patrons, compara `fraccio_area_greix_t1` amb `veritat["fraccio_area_greix"]` per múscul i costat.
   - Taula: múscul, costat, veritat (%), mesura (%), error en punts. Proposa un criteri d'acceptació (p. ex. |error| ≤ 5 punts) i digues quins músculs el compleixen.
   - Fes un fantoma **asimètric** (amb `fraccions`, només la dreta amb greix) per comprovar que la D i la E no s'intercanvien a la taula ni al PDF.
2. **Heatmap.** Per múscul, calcula el Dice entre `prob_greix > 0,5` i `veritat["mapa_greix"] > 0,5`. Mira també les vores: el volum parcial amb el teixit intermuscular (`intensitat_intermuscular`) pot pintar de vermell la vora del múscul. Si passa, digues-ho i proposa'n la solució.
3. **Graus Mercuri.**
   - Revisa els llindars de % de greix a grau (`domain/grading`) contra els articles que citem.
   - Amb D4 (`politica_no_calibrat: no_avaluable`), molts músculs surten «n/a». Decideix què ensenyem a la demo: mantenir «n/a» amb l'explicació, o uns llindars provisionals marcats com a PROVISIONAL.
   - Deixa clar a la presentació que mesurem la **fracció d'àrea amb senyal de greix en T1**, no PDFF ni Dixon.
4. **Cas real a l'hospital.** Compara a mà el grau Mercuri del radiòleg de cada múscul amb el nostre % i el nostre grau. Fora de l'hospital només en surt la **taula agregada**: múscul, costat, grau del radiòleg, % nostre, grau nostre. Res més.
5. **Documenta-ho** a `docs/r3_validacio_demo.md`: taules, criteri, limitacions i una frase per a la diapositiva. És la base de l'EQ-13.
6. Branca `r3/...`. Si canvies una clau de les que llegeix la pantalla (secció 2), avisa en Joan.

---

## 6. Demà al matí

| Hora | Què |
|---|---|
| 8:30 | Tots fem `git pull` de `main` i `py -m pytest`. Obrim la mateixa carpeta sintètica, `pacient_sintetic_02`. |
| 9:00 | Comprovem la taula contra la veritat del fantoma (Jaume) i contra els articles. Comprovem el heatmap. |
| 9:30 | Pol i Jaume passen el cas real a l'hospital amb la versió de `main`. Només en surten xifres agregades. |
| 10:30 | Congelem el codi. Només s'hi corregeixen errors. |
| 11:00 | Assaig de la demo, dues vegades i amb persones diferents. |
| 12:00 | Demo. |

**Guió de la demo (2 minuts):**
1. Arrossegar la carpeta.
2. «Analitzant…»
3. Pantalla «Estudi»: la taula per múscul.
4. Passar al heatmap.
5. Clicar un múscul amb asimetria.
6. «Validar i descarregar l'informe PDF».
7. Obrir el PDF.

El mode expert només s'ensenya si ho pregunten.

---

## 7. Text per enganxar al Claude de cadascú

**Per al Claude d'en Pol:**

> Som l'equip de MuscleDecode (repo `jaume27/MuscleDecode`). Demà a les 12:00 fem la demo. Jo sóc en Pol (R2: `processing/{preproc,qc,segmentation}`, `tests/unit/{processing,segmentation}`, `docs/r2_*`). Aquesta nit, ajuda'm a: (1) decidir i implementar una mida mínima de màscara per a MuscleMap a `processing/segmentation/musclemap.py`, amb un motiu d'omissió quan es descarta i el seu test; (2) revisar que la lateralitat de MuscleMap (+1 esquerra, +2 dreta) arriba bé fins a les regions `..._D` i `..._E`, amb un test amb un fantoma asimètric; (3) preparar una plantilla de taula de qualitat per múscul i costat (bé, parcial o malament), que ompliré jo a mà a l'hospital. Normes: mai dades reals al repositori, a les PR ni a tu (no et passaré imatges ni captures de casos reals); des de l'hospital mai es fa push; els pesos mai es descarreguen en execució; la configuració local va fora del repositori; Windows amb `py -m pytest`. Branca `r2/...`, fusionada a `main` abans de les 8:30 amb tots els tests en verd. Llegeix `docs/coordinacio_demo_13des.md` i `docs/r2_viabilitat_segmentacio.md` §7.

**Per al Claude d'en Jaume:**

> Som l'equip de MuscleDecode (repo `jaume27/MuscleDecode`). Demà a les 12:00 fem la demo. Jo sóc en Jaume (R3: mesures i validació quantitativa, fantomes). Aquesta nit, ajuda'm a: (1) fer un script o test que, amb `make_phantom` de `io/sources/phantom.py`, compari per múscul i costat `veritat["fraccio_area_greix"]` amb `fraccio_area_greix_t1` de `observa_regions`, per a diverses llavors i patrons, i en tregui una taula amb l'error en punts; (2) calcular el Dice per múscul entre `prob_greix > 0,5` i `veritat["mapa_greix"] > 0,5`, i mirar l'efecte del volum parcial a les vores (`intensitat_intermuscular`); (3) un fantoma asimètric (només la dreta amb greix) que comprovi que D i E no s'intercanvien; (4) revisar els llindars % → grau Mercuri de `domain/grading` i la política D4 (`no_avaluable`), i proposar què ensenyem a la demo; (5) escriure-ho a `docs/r3_validacio_demo.md` amb les limitacions (mesurem la fracció d'àrea amb senyal de greix en T1, no PDFF). Normes: mai dades reals al repositori, a les PR ni a tu; del cas real de l'hospital només et donaré xifres agregades sense identificadors; Windows amb `py -m pytest`. No canviïs les claus que llegeix `app/usecases/study_summary.py` sense avisar en Joan. Branca `r3/...`, fusionada a `main` abans de les 8:30. Llegeix `docs/coordinacio_demo_13des.md`.
