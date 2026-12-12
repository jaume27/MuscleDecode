# Traspàs de R1 + R4 (Joan) a l'equip · nit del 12 al 13/12/2026

Aquest document recull **tot el que s'ha fet avui a R1 i R4**, com posar-ho en marxa en un altre PC (què cal descarregar), com funciona per dins i **què falta mirar**. Amb això, qualsevol de vosaltres (o el vostre Claude) pot continuar sense preguntar res.

Documents relacionats:
- [r1_interficie_simple.md](r1_interficie_simple.md): resum curt de la interfície nova.
- [coordinacio_demo_13des.md](coordinacio_demo_13des.md): tasques de Pol i Jaume i horari de la demo.
- [r2_viabilitat_segmentacio.md](r2_viabilitat_segmentacio.md) §7: el MuscleMap d'en Pol.

---

## 0. En 30 segons

- **Entrada:** la carpeta de RM d'un pacient (arrossegar-la o triar-la).
- **Sortida:** la pantalla «Estudi», amb:
  - la imatge amb els músculs o el **heatmap de greix**;
  - una **taula per múscul** (greix dret i esquerre, D − E, grau, volum);
  - la **gràfica del greix al llarg de la cuixa**;
  - el botó **«Validar i descarregar l'informe PDF»**.
- **Contorns:** sense contorns experts, l'aplicació fa servir **MuscleMap** si està instal·lat i configurat. Si no hi és o no troba músculs, **proposa sola on és la cuixa** i en mesura els **compartiments** (anterior, medial i posterior). El metge pot corregir l'interval de cuixa amb dos clics.
- **PDF:** sempre amb els sintètics. Amb els casos reals, només si la configuració local ho autoritza (`informe.exportacio_autoritzada: true`).
- **Per tenir el heatmap per múscul en un PC nou** cal fer tres coses ([§2](#2-posar-ho-en-marxa-en-un-pc-nou-el-que-cal-descarregar)):
  1. instal·lar `torch` i `monai`;
  2. baixar els pesos de MuscleMap;
  3. crear una configuració local amb **`quantificacio.focus_min_mm2`**. Sense aquest valor (Q2), un estudi real no mesura el greix ni dona heatmap ([§5.2](#52-per-què-no-sortia-al-pc-den-joan-i-a-en-pol-sí)).

---

## 1. Què hi ha a `main`

| Commit | Què és |
|---|---|
| `afae94d` | Ronda 2 de R4 (JR-10 a JR-16, d'en Jordi) i de R1 (JO-10 a JO-15 i JO-17: compartiments, correcció de contorns, revisió per regió, informe de compartiments, llançador) |
| `56e8ca3` | MuscleMap d'en Pol (PO-14): botó al mode expert, configuració local, progrés per talls i mida mínima |
| `7ae010d` | **Interfície simple**: inici, «Analitzant…», «Estudi», validar i descarregar el PDF, i MuscleMap automàtic |
| *(aquesta nit)* | Proposta automàtica de l'interval de cuixa, barra «marcar la cuixa», **heatmap també per compartiments**, correcció d'una fallada en fer la gràfica del PDF, dreceres amb configuració local i aquests documents |

Totes les branques de R1 i R4 ja estan fusionades i esborrades.

---

## 2. Posar-ho en marxa en un PC nou (el que cal descarregar)

### 2.1 Python i el projecte

Cal Python 3.12 amb el llançador `py` (Windows).

```powershell
git pull
py -m pip install -r requirements-dev.txt
py -m pip install --no-deps .
py -m pytest -q
```

Sense MuscleMap ja funciona tot, excepte els contorns per múscul automàtics als casos reals (i, per tant, el heatmap per múscul).

### 2.2 MuscleMap: dependències

```powershell
py -m pip install torch --index-url https://download.pytorch.org/whl/cpu
py -m pip install "monai>=1.4"
```

- Amb la versió **CPU** de torch la descàrrega és d'uns 200 MB. La versió per defecte (amb CUDA) passa de 2 GB. Si teniu una GPU NVIDIA, podeu instal·lar la de CUDA; amb `dispositiu: auto`, l'aplicació la farà servir sola.
- Al PC d'en Joan hi ha **torch 2.15.0+cpu** i **monai 1.6.2**. Avís que es pot ignorar: monai treu un `FutureWarning` sobre `Orientation(labels=...)`.

### 2.3 MuscleMap: pesos del model (Zenodo)

Són els pesos oficials de **MuscleMap 1.4**, model de cos sencer, amb llicència **MIT**: DOI [10.5281/zenodo.21929873](https://doi.org/10.5281/zenodo.21929873).

| Fitxer | Mida | MD5 (Zenodo) | SHA-256 |
|---|---|---|---|
| `contrast_agnostic_wholebody_model.pth` | 104.884.148 octets | `910b722aeb641c380404c99ec6d1af97` | `45dfa2843d2e0b1fd842152d6a79bfd4bcb90899c076ceb6346c59da9a79a16c` |
| `contrast_agnostic_wholebody_model.json` | 10.555 octets | `b586ac488b2e40a4e8624a9a1c52d6b5` | `82c74f854ab74d8770e6e2b9a240bd23ccc646a7b71b13e6cfd8f9919d2acb26` |

```powershell
mkdir $HOME\MuscleMap
cd $HOME\MuscleMap
curl.exe -L -o contrast_agnostic_wholebody_model.pth "https://zenodo.org/api/records/21929873/files/contrast_agnostic_wholebody_model.pth/content"
curl.exe -L -o contrast_agnostic_wholebody_model.json "https://zenodo.org/api/records/21929873/files/contrast_agnostic_wholebody_model.json/content"
Get-FileHash .\contrast_agnostic_wholebody_model.pth -Algorithm SHA256
```

- Els dos fitxers han d'estar **a la mateixa carpeta**.
- Han d'estar **fora del repositori** i **no es pugen mai a Git**.
- L'aplicació **mai** no descarrega res en execució. Si el SHA-256 no coincideix amb el de la configuració, MuscleMap es nega a carregar-los (`HASH_PESOS`).

### 2.4 Configuració local (fora del repositori)

Creeu, per exemple, `C:\Users\<vosaltres>\MuscleMap\muscledecode_local.yaml`. S'hi posen només les seccions que canvien, i se superposen a `config/default.yaml`:

```yaml
musclemap:
  model: C:/Users/<vosaltres>/MuscleMap/contrast_agnostic_wholebody_model.pth
  sha256: 45dfa2843d2e0b1fd842152d6a79bfd4bcb90899c076ceb6346c59da9a79a16c
  # opcionals (valors per defecte a config/default.yaml):
  # dispositiu: auto        # cpu | cuda | mps | auto
  # solapament: 0.5         # 0.9 com MuscleMap original: unes 6 vegades més lent
  # volum_min_mm3: 1000.0   # màscares més petites es descarten

# Q2 · IMPRESCINDIBLE per als estudis NO sintètics. Sense aquest valor, el pas «observacions» queda
# pendent i no hi ha % de greix, ni heatmap, ni troballes. PROPOSTA de prototip (README d'en Pol), no validada.
quantificacio:
  focus_min_mm2: 10.0

# NOMÉS si l'organització ho ha autoritzat: permet desar el PDF dels casos reals.
informe:
  exportacio_autoritzada: true
```

Una clau o secció desconeguda dona error en obrir l'aplicació. És a propòsit: així una errada no passa desapercebuda.

### 2.5 Obrir l'aplicació amb la configuració

```powershell
py -m muscledecode.ui.main --config C:\Users\<vosaltres>\MuscleMap\muscledecode_local.yaml
```

O, millor, creeu les dreceres de l'escriptori, que obren sense consola:

```powershell
powershell -ExecutionPolicy Bypass -File tools\r1_crear_drecera.ps1 -Config C:\Users\<vosaltres>\MuscleMap\muscledecode_local.yaml
```

Es creen dues dreceres:
- **«MuscleDecode»**: per als pacients;
- **«MuscleDecode (demo)»**: afegeix pacients sintètics i un cas sense contorns.

### 2.6 Comprovar que MuscleMap està actiu

```powershell
py -c "from pathlib import Path; from muscledecode.app import load_config; from muscledecode.app.usecases.musclemap_route import estat_musclemap; print(estat_musclemap(load_config(local=Path(r'C:\ruta\muscledecode_local.yaml'))))"
```

Ha de sortir `disponible=True`. Si no, el `motiu` diu què falta (fitxers, `torch` o `monai`, configuració). El mateix motiu surt a l'ajuda emergent del botó «Segmentar músculs (MuscleMap)» del mode expert.

---

## 3. Què veu el metge

1. **Inici.** Una zona gran: «Arrossega aquí la carpeta de RM del pacient», amb el botó «Triar la carpeta…». Té un camp opcional per a les inicials. Amb `--demo` hi ha botons de pacients sintètics.
2. **Analitzant…** Hi ha una barra i el pas en curs, p. ex. «MuscleMap, tall 12 de 50». No es mostra res més.
3. **Estudi.**
   - **Imatge.** «Veure: Músculs» mostra els contorns de colors. «Heatmap de greix» és blau al múscul, groc a 0,5 i vermell al greix. Roda: canviar de tall. Ctrl + roda: zoom. Botó dret: contrast.
   - **Taula per múscul.**
     - Greix D i E (%), D − E (punts), grau D i E, volum D i E (cm³).
     - Les cel·les de greix van acolorides amb l'escala del heatmap. Una asimetria de 10 punts o més surt en negreta.
     - Si cliques una fila, la imatge va al tall més gran d'aquell múscul i l'encercla en cian.
   - **Gràfica.** % de greix per tall, dreta (blau) i esquerra (taronja).
   - **Barra «marcar la cuixa».** Només surt sense contorns per múscul: «Aquí comença la cuixa», «Aquí acaba la cuixa» i «Mesurar la cuixa».
   - **Avisos a la capçalera.** Diuen si els contorns són de MuscleMap (cal revisar-los), si n'ha trobat pocs, si l'estudi és per compartiments o si és sintètic.
4. **«Validar i descarregar l'informe PDF».**
   - Demana les inicials si no s'han posat a l'inici.
   - Demana una confirmació: «S'acceptaran les N propostes automàtiques…».
   - Accepta les troballes o els compartiments pendents i ho deixa a l'auditoria (`validacio_estudi`).
   - Demana on desar el PDF. Després, «Obrir el PDF».
5. **«Nou pacient»** tanca l'estudi i torna a l'inici.
6. **«Mode expert»** és la pantalla de treball completa d'abans: visor amb diverses vistes, troballes una a una, edició de contorns de compartiments, graus experts i el botó de MuscleMap. Des d'allà, «← Tornar a l'estudi».

---

## 4. Què passa per dins segons el cas

Codi: `RunAnalysis` (`app/usecases/run_analysis.py`), `ReviewPresenter._auto_font` (`ui/presenters/review.py`) i `SegmentThighs` (`app/usecases/segment_thighs.py`).

| Cas | Contorns | Taula | Heatmap | Informe |
|---|---|---|---|---|
| Estudi amb contorns experts (p. ex. fantomes demo) | Experts | Per múscul, amb grau | Sí, per múscul | Muscular |
| Sense contorns, **MuscleMap disponible**, no sintètic | MuscleMap (`font = preentrenat`, revisió requerida) | Per múscul, amb grau | Sí, per múscul | Muscular |
| Sense contorns i MuscleMap no disponible, o MuscleMap no troba músculs (< `volum_min_mm3`) | Compartiments (pla B). Interval de cuixa: tot el volum si l'estació és cuixa; si no, **proposta de `localitza_cuixa`** (PO-13) | Per compartiment, sense grau | **Sí, per compartiment** (nou aquesta nit) | Compartiments |
| Sense contorns i sense proposta de cuixa | Cap. El metge marca la cuixa amb la barra | — fins que es mesura | — | — |
| Fantoma sintètic sense contorns | Compartiments. MuscleMap no s'activa sol, perquè no hi reconeix res | Per compartiment | Sí | Compartiments |

Notes:
- `_auto_font` tria `"musclemap"` només si no hi ha contorns experts, l'estudi no és sintètic i `estat_musclemap(config).disponible` és cert.
- Al mode expert, «Analitzar» torna a la font experta i «Segmentar músculs (MuscleMap)» força MuscleMap.
- Amb MuscleMap en CPU, el temps depèn de la mida. El fantoma (14 talls de 128 × 224) triga **29 s** al PC d'en Joan. Un cas real de 50 talls de 512 × 512 pot trigar uns minuts. Cal que en Pol mesuri el temps real.

---

## 5. El heatmap

### 5.1 Què és

És la **probabilitat de greix de cada vòxel** dins del múscul (0–1), del model GMM de 2 components sobre la intensitat relativa T1 (Ĩ). És el mateix model que dona el % de la taula: el % és la proporció de vòxels amb probabilitat > 0,5.

- **Per múscul:** surt de `ResultatRegions.greix[id_regio].prob_greix` d'`observa_regions` (JA). `RunAnalysis._observa` el guarda a `Session.mapes_greix`.
- **Per compartiment** (nou): `segment_thighs._mapes_greix` torna a fer servir `relative_intensity_t1_detallat` i `fat_t1_tots` amb els mateixos paràmetres que `greix_t1_compartiments`. El resultat va a `ThighPreview.mapes`. Al fantoma `sintetic_07`, la proporció de vòxels > 0,5 coincideix amb la taula al decimal (70,0 %, 70,2 %, 77,6 %…).
- **On es pinta:** `study_summary.mapa_greix` el posa a la graella sencera (NaN fora del múscul). `display.heat_overlay` el pinta i `report_pdf.heat_slice_rgb` el posa al PDF.

### 5.2 Per què no sortia al PC d'en Joan i a en Pol sí

Hi havia **tres causes**, i en Pol les tenia resoltes al seu PC:

1. **Faltava MuscleMap.** Al PC d'en Joan no hi havia `torch`, `monai` ni els pesos. Un cas real sense contorns anava a compartiments.
2. **Els compartiments no tenien heatmap.** Fins aquesta nit, el heatmap només sortia amb contorns per múscul.
3. **Faltava `quantificacio.focus_min_mm2` (Q2).** És la causa principal. En un estudi **no sintètic**, sense aquest valor el pas `observacions` queda «pendent: cal quantificacio.focus_min_mm2 a la configuració (Q2)». Llavors no es calcula el greix per múscul: ni % a la taula, ni heatmap, ni troballes. Això passa **encara que MuscleMap hagi fet bé els contorns**. Els fantomes no ho necessiten perquè fan servir `demo.focus_min_mm2`. En Pol té el valor al seu fitxer local (commit `6dbd441`, README).

**Què s'ha canviat:**
1. Al PC d'en Joan, MuscleMap ja està instal·lat i configurat (§2), amb dreceres noves a l'escriptori.
2. La configuració local d'en Joan porta `quantificacio.focus_min_mm2: 10.0`. És la proposta de prototip del README d'en Pol, **no validada**: Q2 continua obert.
3. El heatmap també surt amb compartiments.
4. Si falta Q2, la capçalera de «Estudi» ara ho diu clarament («Hi ha contorns, però no s'ha mesurat el greix…»).

**Si encara no surt, comproveu-ho en aquest ordre:**
1. Heu obert l'aplicació **amb `--config`** (amb la drecera nova o la comanda de §2.5)? Sense configuració, MuscleMap està desactivat i en un estudi real no hi ha Q2.
2. La configuració local porta `quantificacio.focus_min_mm2`?
3. Què diu la capçalera de «Estudi»? «Contorns automàtics de MuscleMap» vol dir que l'ha fet servir. «Sense contorns de cada múscul: es mesuren els compartiments» vol dir que no hi era o que no ha trobat músculs.
4. Al mode expert, la pestanya «Anàlisi» té el detall del pas `segmentacio`. Per exemple: «MuscleMap: 18 màscares de 26 músculs…», «MuscleMap no disponible (DEPENDENCIA_ABSENT)…» o «…descartades per mida…».
5. Si el botó «Heatmap de greix» és gris, l'ajuda emergent diu «Aquest estudi no té mapa de greix per vòxel». Vol dir que l'anàlisi no ha arribat a les observacions de greix: mireu la pestanya «Anàlisi».

### 5.3 Què cal validar (Jaume)

- **Vores vermelles.** En alguns músculs del fantoma, la vora surt vermella. Pot ser el patró «perifèric» de greix del fantoma (real) o volum parcial amb el teixit intermuscular (artefacte). Cal comparar-ho amb `veritat["mapa_greix"]` de `make_phantom` i calcular el Dice per múscul.
- **Compartiments.** Inclouen el greix intermuscular dins de la fàscia. Per això el % és alt (≈ 70–78 % al fantoma). No es pot comparar directament amb el % per múscul ni amb Mercuri.
- **Llindar 0,5** (`study_summary.LLINDAR_GREIX`): és el mateix que fa servir la mesura.

---

## 6. L'informe PDF

- Es construeix en memòria (`QTextDocument` i `QPdfWriter`). **L'única escriptura al disc** és desar el PDF validat.
- **Contingut (ruta muscular):**
  - capçalera, resum i troballes revisades;
  - **Resultats per múscul** (taula D/E amb colors), **mapa de greix (heatmap)** i **greix al llarg de la cuixa**;
  - imatge de referència amb contorns, empremta muscular, tècnica i auditoria.
- **Contingut (ruta compartiments):** el mateix, amb les mesures per compartiment, el heatmap i la gràfica.
- **Casos reals:** el PDF està bloquejat mentre `informe.exportacio_autoritzada` sigui `false` (el valor per defecte). Al PC d'en Joan està a `true` a la configuració local, per decisió seva. Feu servir aquesta opció només amb l'autorització de l'organització.
- **Nom per defecte:** `informe_<pseudònim>.pdf`. El pseudònim (`pacient_NN`) l'assigna l'aplicació, i el nom real de la carpeta no surt mai a l'informe. Un test ho comprova.

---

## 7. D'on surt cada xifra

Fitxer: `muscledecode/app/usecases/study_summary.py` (capa `app`, sense Qt). **Si canvieu aquests noms, aviseu en Joan o actualitzeu aquest fitxer.**

| Columna | Origen | Notes |
|---|---|---|
| Greix D / E (%) | `RegionObservation.mesures["fraccio_area_greix_t1"]` | Proporció de l'àrea amb senyal de greix en T1. **No és PDFF ni Dixon.** |
| Grau D / E | `escales["mercuri_intern_0_5"]` si és `avaluable` | Amb D4 (`grading.politica_no_calibrat: no_avaluable`), els límits 0/1 i 1/2 no calibrats donen «n/a». El motiu és a l'ajuda emergent. |
| D − E | diferència en punts | En negreta si és 10 punts o més. Llindar visual, no clínic. |
| Volum (cm³) | `mesures["volum"]` | De l'interval analitzat |
| Compartiments | `ResultatC2.greix[rid]` | `percentatge`, `volum`, `percentatge_per_tall` i `voxels_per_tall` |
| Gràfica per tall | vòxels amb `prob_greix > 0,5` dins de la màscara | Als compartiments, `percentatge_per_tall` ponderat pels vòxels |
| Noms | `NOMS` | Hi ha els 13 músculs de cuixa de MuscleMap i els tres compartiments |

---

## 8. Fitxers i arquitectura

Capes: només `ui` importa Qt. L'ordre és `ui → app → (io | processing | domain) → model`.

| Fitxer | Què hi ha |
|---|---|
| `app/usecases/study_summary.py` | **Nou.** `resum_estudi`, `mapa_greix`, `perfil_greix`, `volum_base`, `mascares_estudi`, `ValidateStudy` |
| `app/usecases/run_analysis.py` | `_observa` (guarda els mapes de greix), `_interval_cuixa` (proposta automàtica de cuixa) i `_segmentacio_musclemap` (d'en Pol) |
| `app/usecases/segment_thighs.py` | Compartiments (JO-11/12/14), més `_mapes_greix` i `ThighPreview.mapes` (heatmap) |
| `app/usecases/musclemap_route.py` | D'en Pol: configuració, `estat_musclemap` i el segmentador en memòria cau |
| `app/session.py` | `mapes_greix`, `font_contorns` (Pol) i l'estat dels compartiments |
| `ui/app_window.py` | Pantalles: inici (0), mode expert (1), estudi (2) i analitzant (3). També el flux de descàrrega i la barra de la cuixa. |
| `ui/views/study.py` | **Nou.** Pantalla «Estudi» |
| `ui/views/welcome.py` | Inici amb la zona d'arrossegar |
| `ui/presenters/review.py` | Senyal `analyzed`, `_auto_font` i imatges noves a l'informe |
| `ui/report_pdf.py` | `study_images`, `study_section_html`, `heat_slice_rgb`, `profile_rgb` |
| `ui/widgets/display.py`, `slice_viewer.py` | `heat_rgb`, `heat_overlay`, `SliceViewer.set_heatmap` |
| `tools/r1_MuscleDecode.pyw`, `tools/r1_crear_drecera.ps1` | Llançador sense consola i dreceres (ara amb `-Config`) |
| `tools/r1_estudis_demo.py` | Crea carpetes DICOM sintètiques: `py tools/r1_estudis_demo.py <carpeta>` |

---

## 9. Proves

- Totes: `py -m pytest -q`. Triga uns 7–9 minuts. L'última vegada: **1903 passades**.
- Només app i UI: `py -m pytest tests/unit/app tests/unit/ui -q` (uns 3–4 minuts).
- Noves d'aquesta nit: `tests/unit/ui/test_ui_estudi_simple.py`. Cobreixen:
  - carpeta → estudi → PDF;
  - compartiments;
  - cancel·lar sense desar res;
  - mode expert i tornada;
  - MuscleMap automàtic només quan toca;
  - marcar la cuixa;
  - proposta automàtica de cuixa.
- Amb `torch` i `monai` instal·lats s'executen també les proves d'inferència de MuscleMap d'en Pol. Sense, se salten.
- Una execució de la bateria va donar **2 fallades mentre s'instal·lava torch al mateix temps**, i a la següent ja no hi eren. Si torneu a veure fallades, executeu `py -m pytest -q -rf` per tenir-ne la llista.
- Per fer captures sense pantalla: `QT_QPA_PLATFORM=offscreen` i `QT_QPA_FONTDIR=C:/Windows/Fonts`.

---

## 10. Què s'ha fet avui (cronologia)

1. **R4:** JR-10 a JR-16 ja eren pujats per en Jordi; no s'ha refet res.
2. **R1, ronda 2:**
   - JO-11: correcció de contorns amb desfer.
   - JO-12: C1 i C2 al mateix worker, amb respostes antigues descartades.
   - JO-14: revisió per regió.
   - JO-15: informe de compartiments.
   - JO-17: llançador i dreceres.
   - Millores de la interfície de compartiments.
   - Fusionat a `main` amb permís d'en Joan.
3. **Interfície simple:** pantalles noves, heatmap, taula, gràfica, PDF nou, validació d'un clic i mode expert.
4. **Integració amb el MuscleMap d'en Pol:** activació automàtica i avís de «poc trobat» a la pantalla «Estudi».
5. **Casos reals sense contorns:**
   - proposta automàtica de l'interval de cuixa (PO-13 d'en Pol);
   - barra «marcar la cuixa»;
   - heatmap per compartiments.
6. **Correcció important:** la gràfica del PDF podia apuntar a memòria ja alliberada i **tancar l'aplicació**. Ara es copia.
7. **PC d'en Joan:**
   - `torch` i `monai` instal·lats;
   - pesos de MuscleMap baixats i comprovats;
   - configuració local a `C:\Users\joant\MuscleMap\muscledecode_local.yaml`;
   - dreceres refetes.
8. **Documents:** aquest, [r1_interficie_simple.md](r1_interficie_simple.md) i [coordinacio_demo_13des.md](coordinacio_demo_13des.md).

---

## 11. Què falta mirar (per prioritat)

### Abans de la demo (P0)

- [ ] **Cas real amb MuscleMap al PC de la demo.** Que la drecera porti `--config`. Mesurar quant triga. Comprovar que surten la taula per múscul i el heatmap.
- [ ] **Qualitat dels contorns de MuscleMap** (Pol): taula per múscul i costat, i quins músculs cal amagar si surten malament.
- [ ] **% de greix contra la veritat del fantoma** (Jaume): taula d'error per múscul i costat, i un fantoma asimètric per comprovar D/E.
- [ ] **Decidir Q2 (`focus_min_mm2`)**: ara hi ha 10 mm² com a prototip al fitxer local. Cal un valor acordat, o dir a la demo que és provisional.
- [ ] **Decidir què ensenyem dels graus** (D4): «n/a» amb explicació, o llindars provisionals marcats com a PROVISIONAL.
- [ ] **Assajar el guió:** arrossegar → estudi → heatmap → clic en un múscul → validar i descarregar → obrir el PDF.

### Després (P1)

- [ ] **Vores del heatmap:** si és volum parcial, erosionar la màscara un vòxel per al heatmap, o fer servir `intensitat_intermuscular`. És decisió de Jaume.
- [ ] **Revisar els contorns de MuscleMap a la pantalla simple:** ara només es poden corregir els compartiments. Els contorns per múscul de MuscleMap s'han d'acceptar o refer al mode expert.
- [ ] **Interval de cuixa:** la proposta de `localitza_cuixa` no està calibrada en casos reals. Cal comparar-la amb els límits que marqui el metge (`compara_amb_manual`).
- [ ] **Temps de MuscleMap en CPU:** si és massa lent, provar `solapament: 0.25`, una GPU, o executar-lo abans de la consulta.
- [ ] **Informe de compartiments:** substituir el d'R1 pel generador de R4 (`domain/report/compartments.py`) i fer la prova EQ-9.
- [ ] **JO-16:** bloquejada per EQ-8.
- [ ] **Exportar també un CSV de la taula per múscul** (útil per a recerca). No està fet.
- [ ] **Avís de pip:** hi ha pip 26.3.1 disponible. No cal actualitzar-lo.

---

## 12. Normes que no es toquen

- **Cap dada real** al repositori, a les PR, a les captures ni als assistents d'IA. De casos reals, només resultats **agregats** i sense identificadors.
- **Des de l'entorn de l'hospital, mai es fa push.**
- Els pesos de MuscleMap i la configuració local van **fora del repositori**. L'aplicació **no descarrega res** en execució.
- Només es desa al disc l'**informe final validat**. Els errors i l'auditoria no porten camins, noms de fitxer ni identificadors reals.
- `MuscleDecode.bat` és local d'en Joan i no es puja.
- A Windows: `py -m pytest` i `py -m pip`.
