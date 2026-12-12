# Interfície simple: de la carpeta del pacient a l'informe en PDF

**Joan (R1 + R4) · 12/12/2026 · a `main` des de `7ae010d` · 1901 tests en verd**

Fins ara, l'aplicació era un visor de treball amb moltes pestanyes. Per a un metge no era clar per on començar ni on acabava. Ara hi ha un camí directe:

> **Entrada:** la carpeta de RM del pacient, arrossegada o triada. Res més.
> **Sortida:** l'estudi complet per múscul, amb el heatmap de greix, i l'informe en PDF a un clic.

La pantalla de treball d'abans es manté com a **«Mode expert»**.

---

## 1. Com provar-ho

```powershell
git pull
py -m pytest -q
pyw tools/r1_MuscleDecode.pyw --demo --demo-compartiments
```

Amb MuscleMap configurat, afegiu-hi `--config <fitxer_local>` (vegeu el README).

1. **Inici.** Arrossegueu una carpeta DICOM a la finestra, o feu servir «Triar la carpeta…». També hi ha botons de pacients sintètics de demostració, a sota. Si no teniu carpetes sintètiques, `py tools/r1_estudis_demo.py <carpeta>` en crea tres.
2. **Analitzant…** Una barra de progrés. El procés (fusió, QC, segmentació, greix, graus) no es mostra.
3. **Estudi.**
   - A l'esquerra, la imatge. «Veure: Músculs» mostra els contorns acolorits. «Heatmap de greix» mostra la probabilitat de greix de cada vòxel: blau és múscul, groc és intermedi i vermell és greix.
   - A la dreta, la **taula per múscul**: greix dret i esquerre (%), D − E en punts, grau Mercuri-equivalent i volum (cm³). Les cel·les de greix van acolorides amb la mateixa escala. Una asimetria de 10 punts o més surt en negreta.
   - Si cliqueu un múscul de la taula, la imatge va al seu tall més gran i l'encercla, en cian sobre el heatmap.
   - A sota, la **gràfica del % de greix al llarg de la cuixa**, dreta i esquerra.
4. **«Validar i descarregar l'informe PDF».** Demana les inicials, si no s'han posat a l'inici, i una confirmació. Accepta totes les propostes automàtiques amb aquelles inicials i ho deixa a l'auditoria (`validacio_estudi`). Després demana on desar el PDF.
5. **«Obrir el PDF»** l'obre. **«Nou pacient»** torna a l'inici. **«Mode expert»** obre el visor complet. Des d'allà, «← Tornar a l'estudi» torna a aquesta pantalla.

Sense contorns experts ni MuscleMap, l'estudi es mesura per **compartiments** (anterior, medial i posterior de cada cuixa). La pantalla i el PDF són els mateixos, però sense heatmap ni grau.

## 2. MuscleMap

La interfície fa servir el treball d'en Pol (PO-14), ja fusionat:

- A l'anàlisi automàtica, **MuscleMap s'activa sol** si es compleixen quatre condicions: està configurat, els fitxers i les dependències hi són (`estat_musclemap(...).disponible`), l'estudi no porta contorns experts i no és un fantoma sintètic (MuscleMap no hi reconeix res). És `ReviewPresenter._auto_font`.
- La pantalla «Estudi» avisa que els contorns són de MuscleMap i que cal revisar-los. Si MuscleMap en troba pocs (l'avís «ATENCIÓ» d'en Pol), la capçalera ho diu clarament.
- Al mode expert hi continua el botó «Segmentar músculs (MuscleMap)».

## 3. D'on surten les xifres

Tot es llegeix a `muscledecode/app/usecases/study_summary.py` (capa `app`, sense Qt). **Si canvieu aquests noms, aviseu-me.**

| Què es veu | D'on surt |
|---|---|
| Greix D / E (%) | `RegionObservation.mesures["fraccio_area_greix_t1"]`: la proporció de l'àrea del múscul amb senyal de greix en T1. **No és PDFF.** |
| Grau D / E | `escales["mercuri_intern_0_5"]`, només si és `avaluable`. Si no, «n/a» amb el motiu a l'ajuda emergent de la cel·la. |
| Volum | `mesures["volum"]` (cm³) |
| Compartiments | `ResultatC2.greix[...]` (percentatge i volum per regió) |
| Heatmap | `ResultatRegions.greix[id].prob_greix` de `observa_regions`, posat a la graella sencera (`mapa_greix`). L'anàlisi el guarda a `Session.mapes_greix`. |
| Gràfica per tall | Vòxels amb `prob_greix > 0,5` dins de la màscara (`LLINDAR_GREIX`). Als compartiments, el `percentatge_per_tall` ponderat pels vòxels. |
| Validar | `ValidateStudy(session, bus).execute()`: accepta les troballes pendents o decideix els compartiments com a acceptats. |

## 4. Fitxers

| Fitxer | Què hi ha |
|---|---|
| `app/usecases/study_summary.py` | **Nou.** `resum_estudi`, `mapa_greix`, `perfil_greix`, `volum_base`, `mascares_estudi`, `ValidateStudy` |
| `app/usecases/run_analysis.py` | `_observa`: guarda els mapes de greix quan es fa servir `observa_regions` |
| `app/session.py` | `mapes_greix` (es buida en tornar a analitzar i en tancar) |
| `ui/views/study.py` | **Nou.** Pantalla «Estudi» |
| `ui/views/welcome.py` | Inici amb una sola zona per arrossegar la carpeta |
| `ui/app_window.py` | Pantalles: inici (0), mode expert (1), estudi (2) i analitzant (3). També el flux de descàrrega. |
| `ui/presenters/review.py` | Senyal `analyzed`, `_auto_font` (MuscleMap) i imatges noves a l'informe |
| `ui/report_pdf.py` | Secció «Resultats per múscul», heatmap i perfil al PDF (`study_images`, `study_section_html`) |
| `ui/widgets/display.py`, `slice_viewer.py` | Colors del heatmap (`heat_rgb`, `heat_overlay`) i `SliceViewer.set_heatmap` |
| `tests/unit/ui/test_ui_estudi_simple.py` | **Nou.** Carpeta → estudi → PDF, compartiments, cancel·lar sense desar res, mode expert i activació de MuscleMap |

Les normes es mantenen: només `ui` importa Qt, l'única escriptura al disc és desar l'informe validat, no hi ha xarxa i els errors no porten cap camí ni nom real.

## 5. El que encara cal mirar (sobretot en Jaume i en Pol)

- **Graus «n/a».** Molts músculs surten sense grau perquè els límits 0/1 i 1/2 no estan calibrats (D4, `no_avaluable`). Cal decidir què ensenyem a la demo.
- **Vores vermelles al heatmap.** En alguns músculs, la vora surt vermella. Al fantoma pot ser greix perifèric real (el patró del múscul) o volum parcial amb el teixit intermuscular. Cal comprovar-ho contra la veritat del fantoma.
- **% de greix contra la veritat.** Cal la taula de Jaume (fantoma) i la comparació amb els graus Mercuri del radiòleg (cas real, només xifres agregades).
- **Contorns de MuscleMap en un cas real.** Cal la taula de qualitat d'en Pol, per múscul i costat.
- Detall de les tasques i horari de demà: [coordinacio_demo_13des.md](coordinacio_demo_13des.md).

## 6. Abans d'avui (també a `main`)

- **R4 (Jordi):** JR-10 a JR-16, ja pujats per en Jordi; no s'ha refet res.
- **R1 ronda 2 (JO-11 a JO-15 i JO-17):**
  - Segmentar cuixes per compartiments, amb revisió per regió (acceptar, rebutjar o no avaluable).
  - Dibuixar i corregir contorns al visor, amb desfer.
  - Recàlcul sense respostes antigues.
  - Informe de compartiments.
  - Llançador sense consola i accés directe a l'escriptori.
- **Pendent:**
  - JO-16, bloquejada per EQ-8.
  - Substituir l'informe de compartiments d'R1 pel generador de R4 i fer la prova EQ-9 (`docs/r1_ronda2.md`).
