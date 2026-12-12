# Quantificació del greix en T1 (R3 · Jaume)

Secció **5.7** (fórmules), **5.6** (Ĩ) i **9.3** (interfície i proves) del document mestre.

## Què fa

Per a cada múscul, a partir del T1 **relatiu** Ĩ (0 ≈ fons, 1 ≈ mediana del greix subcutani del mateix tall):

| Mesura | Unitat | Què és |
|---|---|---|
| `fraccio_area_greix_t1` | % | Fracció d'àrea amb senyal de greix. **No és PDFF**: mai s'anomena «fracció de greix» a l'informe |
| `n_focus` | focus | Nombre de focus de greix (definició **provisional**, vegeu més avall) |
| `focus_max_mm2` | mm² | Àrea del focus més gran (provisional) |

Cada valor és una `Mesura` (secció 8.4) amb mètode, paràmetres i `criteri_ref`. Si no es pot mesurar: `no_avaluable` amb codi i motiu. El mapa de probabilitat de greix es queda **en memòria** (`ResultatGreixT1.prob_greix`, retallat a la caixa del múscul). No s'escriu res al disc.

```python
from muscledecode.processing.quantification import fat_t1_tots

# Integració amb R1. Cal passar el mínim de focus acordat per separat.
opcions = config.section("quantificacio_t1")
res = fat_t1_tots(rel, mascares, focus_min_mm2=focus_min_mm2, **opcions)
res["cuixa.vast_lateral.D"].mesures["fraccio_area_greix_t1"].valor
```

`rel` ha de ser Ĩ, **calculat per R2** (Pol) sobre la imatge amb N4 i sense NLM. Aquest mòdul no el calcula. Per als tests hi ha `tools/synthetic/relativa.py`, que el calcula amb les màscares de veritat del fantoma.

## Mètodes

| `metode` | Font | Paràmetres obligatoris |
|---|---|---|
| `gmm2` (principal) | [PS 3.3] | — |
| `gmm2_suau` | [GA §4] H_GMM | — |
| `llindar` | [GA §4] H_T1 | `llindar` (T sobre Ĩ) |
| `otsu` | [GA §4] | — (`nbins` = 256, el de skimage) |
| `midgrey` | [GA §4], Lawal 2021 adaptat a múscul | `radi_mm`, `constant_c`, `finestra` |
| `lineal` | [RD §8.1] | `mu_muscul` o una GMM |

Opcions de la GMM (decisió de l'equip: implementar-les totes i comparar):

- `abast="muscul"`: un ajust per múscul (lectura literal de [PS]).
- `abast="conjunt"`: un sol ajust amb tots els músculs avaluables.
- `ancorar_greix=True`: la mitjana del greix es fixa a Ĩ = 1 ([RD §8.1]).
- `variancia_comuna=True`: una sola variància per als dos components (GMM *tied*).

**D1 al prototip de R3.** `fat_t1_tots` aplica per defecte `gmm2` amb ajust conjunt, greix ancorat i variància comuna. La secció `quantificacio_t1` de `config/default.yaml` coincideix amb la signatura. R1 l'ha de passar explícitament en integrar JO-1 per reflectir canvis del YAML.

Per reproduir la variant original cal passar `abast="muscul", ancorar_greix=False, variancia_comuna=False`. Les funcions de baix nivell `fat_t1` (una sola màscara) i `ajusta_gmm_t1` conserven els valors originals. Per obtenir un ajust compartit cal cridar `fat_t1_tots` amb totes les màscares alhora.

## Comparació sobre fantomes (12/12/2026)

`python -m tools.synthetic.comparacio_greix_t1 --llavors 3`. Error absolut mitjà / màxim en punts percentuals; 3 fantomes × 16 músculs per escenari.

| Mètode | soroll 2 % | soroll 5 % | soroll 10 % | 5 % + biaix 30 % sense N4 | 5 %, intermuscular = múscul |
|---|---|---|---|---|---|
| gmm2 · múscul ([PS] literal) | 15.3 / 21.0 | 10.1 / 19.9 | 2.4 / 11.3 (10 NA) | 10.2 / 22.7 | 5.1 / 11.2 (12 NA) |
| gmm2 · múscul · var. comuna | 5.8 / 18.8 (6 NA) | 3.3 / 14.8 | 1.1 / 6.3 (9 NA) | 3.3 / 14.8 | 0.8 / 2.5 (12 NA) |
| gmm2 · múscul · ancorat | 6.9 / 18.8 | 3.2 / 10.2 | 1.4 / 5.6 | 3.4 / 15.4 | 3.8 / 13.9 |
| gmm2 · múscul · ancorat · var. comuna | 0.9 / 3.5 | 0.9 / 2.8 | 1.0 / 3.3 | 1.1 / 5.5 | 1.1 / 4.2 |
| gmm2 · conjunt | 16.2 / 20.8 | 7.6 / 13.6 | 1.4 / 5.0 | 7.1 / 12.8 | 3.8 / 8.1 |
| gmm2 · conjunt · var. comuna | 0.5 / 1.4 | 0.4 / 1.3 | 0.8 / 3.2 | 0.6 / 2.6 | 0.5 / 2.2 |
| gmm2 · conjunt · ancorat | 15.7 / 20.1 | 4.5 / 11.0 | 0.9 / 2.7 | 3.6 / 8.3 | 3.4 / 7.1 |
| **gmm2 · conjunt · ancorat · var. comuna** | **0.8 / 2.8** | **0.7 / 1.9** | **0.9 / 2.6** | **1.0 / 5.1** | **0.9 / 3.1** |
| gmm2_suau · conjunt · ancorat · var. comuna | 0.7 / 2.4 | 0.7 / 2.0 | 1.0 / 2.4 | 1.0 / 4.5 | 0.9 / 2.9 |
| lineal · μ de la GMM conjunta ancorada | 1.7 / 3.9 | 2.1 / 4.7 | 3.3 / 7.5 | 2.7 / 6.0 | 1.6 / 3.9 |
| llindar T = 0,65 (valor de prova) | 0.5 / 1.4 | 0.4 / 1.3 | 0.9 / 2.7 | 0.7 / 3.7 | 0.7 / 2.4 |
| otsu | 5.5 / 19.1 | 6.0 / 23.4 | 13.4 / 48.4 | 6.5 / 30.9 | 14.2 / 57.4 |
| midgrey r = 15 mm, C = 0 (valors de prova) | 3.3 / 9.2 | 1.6 / 4.4 | 0.9 / 2.6 | 1.5 / 3.8 | 1.2 / 2.9 |

**⚠ Limitació important:** el fantoma només té dues intensitats pures (múscul 0,3 i greix 1,0). Per això el llindar a 0,65 (el punt mig exacte) surt tan bé: **no es pot extrapolar a imatges reals**. La taula serveix per comparar mètodes entre ells, no per prometre un error.

### Troballes

1. **El volum parcial trenca la GMM amb variàncies lliures.** Els vòxels de la vora (barreja múscul–greix) queden entre les dues classes. El component de greix es fa ample (σ ≈ 0,25) i se'ls emporta: la frontera de decisió baixa fins a Ĩ ≈ 0,36 i la fracció surt inflada fins a +20 punts. Per això el BIC hi prefereix **3** components (múscul, barreja, greix), tal com avisava la secció 5.7 («comprovar si calen 2 o 3 components»). Amb **variància comuna**, la frontera queda al mig i l'error baixa a ~1 punt.
2. **Ancorar el greix a Ĩ = 1 amb variància comuna redueix els falsos positius en aquests fantomes.** Sense ancoratge, un múscul sa ajustat sol surt `no_avaluable` (DISTRIBUCIO_UNIMODAL) o amb greix fals.
3. **Otsu és el pitjor**, sobretot en músculs sans: hi separa artificialment una distribució unimodal (secció 5.7 ja ho deia).
4. **MidGrey depèn molt de C:** en una zona uniforme, màx = mín i, amb C = 0, cap vòxel és greix; amb C > 0, tots ho són. Als fantomes funciona perquè el soroll eixampla el màx − mín. El radi i la C s'han de verificar (no els hem inventat: són obligatoris).
5. **El contorn pesa més que el mètode.** Dilatar la màscara 1 píxel cap al greix intermuscular afegeix ~+17 punts; 2 píxels, ~+30. Erosionar 1 píxel dona ~4 punts d'error mitjà, sobretot als músculs amb greix perifèric. La qualitat de la segmentació (R2) és crítica. Per a Dixon, la secció 5.8 ja preveu erosionar 1 vòxel; per a T1 no hi ha res decidit.
6. **El biaix en pla sense N4** afegeix poc error amb la configuració recomanada (màxim ~5 punts), perquè Ĩ ja treu el biaix constant de cada tall. Quan el Pol tingui N4, cal tornar-ho a mesurar.

## Justificació de D1 (JA-1, JA-8 i JA-11)

La configuració del prototip prioritza limitar les falses deteccions quan tot l'estudi és a 0 % i mantenir la cobertura. La validació amb referències independents continua pendent.

Amb les llavors 0–2, el mètode actual per múscul perd 10 de 48 observacions al 10 % de soroll, 8 per falta de convergència. Quan la intensitat intermuscular és la del múscul en perd 12, 9 per falta de convergència. La taula anterior resumeix només els errors avaluables. L'eina també mostra RMSE, biaix, cobertura, màxim a 0 % i regions afectades per la falta de convergència.

### Contrast amb altres llavors

Python 3.11.1, NumPy 2.4.6, SciPy 1.17.1 i scikit-image 0.26.0 a Windows. Per repetir el contrast:

```sh
python -m tools.synthetic.comparacio_greix_t1 --inici 3 --llavors 5 --conjunt-comuna
python -m tools.synthetic.comparacio_greix_t1 --inici 3 --llavors 5 --conjunt-comuna --sense-greix
```

Cada fila compara dues GMM conjuntes de variància comuna. Les dues han avaluat 80 de 80 regions per escenari (5 llavors × 16 regions). Valors en punts percentuals. La DE és la mitjana de les desviacions estàndard mostrals de l'error entre llavors, calculades per separat per regió. Només s'hi inclouen les regions amb totes les rèpliques avaluables.

| Escenari amb infiltració variable | MAE lliure | MAE ancorada | DE lliure | DE ancorada |
|---|---:|---:|---:|---:|
| Soroll 2 % | 0,56 | 0,84 | 0,27 | 0,30 |
| Soroll 5 % | 0,54 | 0,79 | 0,41 | 0,35 |
| Soroll 10 % | 0,91 | 1,07 | 0,69 | 0,57 |
| Soroll 5 % i biaix lineal 30 % | 0,73 | 1,09 | 0,42 | 0,35 |
| Soroll 5 % i intermuscular igual al múscul | 0,63 | 1,00 | 0,32 | 0,36 |

La variant lliure té menys error mitjà en aquests cinc escenaris. L'ancorada subestima la fracció d'àrea de manera sistemàtica (biaix entre −0,97 i −0,72 punts). Quan tots els músculs tenen 0 % de greix simulat, la diferència canvia de sentit.

| Control a 0 % | MAE lliure | MAE ancorada | Màxim lliure | Màxim ancorada |
|---|---:|---:|---:|---:|
| Soroll 2 % | 12,26 | 0,00 | 18,75 | 0,00 |
| Soroll 5 % | 8,12 | 0,00 | 14,45 | 0,00 |
| Soroll 10 % | 5,68 | 0,04 | 11,33 | 0,78 |

Aquests resultats quantifiquen la variabilitat del simulador amb contorns i referències coneguts. Les llavors poden canviar tant el patró com el soroll. Les regions d'un mateix volum comparteixen ajust. La DE no s'ha d'interpretar com una incertesa clínica individual. Cal repetir la comparació amb la normalització de producció i referències independents abans d'extrapolar-la.

## Convergència (JA-10)

Si falla K=2, les tres mesures dependents queden `no_avaluable`, sense mapa ni fraccions per tall. Això també afecta el mètode lineal quan estima la mitjana muscular amb la GMM. Sense ancoratge, K=1 ha de convergir per poder comparar els BIC. Una fallada de K=3 només exclou el seu BIC del resum.

El model compartit encara no té un codi específic per a la no convergència. Provisionalment es fa servir `QC_ARTEFACTE` amb `parametres["incidencia_calcul"] = "GMM_NO_CONVERGENT"` i la llista de K afectats a `parametres["gmm"]["k_sense_convergencia"]`. És una incidència del càlcul i no implica cap artefacte a la imatge. Cal acordar el codi definitiu amb R4.

## Decisions declarades (detalls d'implementació)

- GMM 1D pròpia (`gmm1d.py`), perquè scikit-learn no pot fixar una mitjana. Els tests la comparen amb scikit-learn.
- **Rendiment:** amb més de 50 000 vòxels, l'EM es fa sobre un histograma de 4096 bins (recomptes com a pesos). Amb milions de vòxels (dades reals, ajust conjunt), l'EM exacte trigava minuts; ara triga dècimes de segon i les mitjanes coincideixen amb l'EM exacte a ±0,001. `parametres["gmm"]["n_bins"]` diu quin mode s'ha fet servir.
- **Classificació monòtona:** Ĩ ≤ μ_múscul → múscul; Ĩ ≥ μ_greix → greix.
- Els vòxels amb Ĩ no finita s'exclouen i es compten a `parametres`.
- Fracció del múscul = Σ A_k·f_k / Σ A_k ([RD]); amb píxel constant, equival a comptar vòxels.
- MidGrey: màxim i mínim sobre el tall sencer (com ImageJ), vores `nearest`, greix = brillant.
- Músculs amb < 10 vòxels → `no_avaluable` (secció 9.3).

## Geometria i tipus compartits

La quantificació importa els tipus de `muscledecode.model.types`. Abans de mesurar o ajustar la GMM conjunta, comprova la forma, la transformació afí i els tres components de `spacing_mm` de la imatge i de cada màscara. La tolerància absoluta de l'afí és de 0,0001 i la de l'espaiat és de 0,000001 mm amb tolerància relativa de 0,00001. `frame_of` també valida la coherència de l'espaiat amb les columnes de l'afí.

## Provisionals (s'han de substituir)

| Què | On | Quan es treu |
|---|---|---|
| Codis `MASCARA_NO_IDENTIFICABLE`, `MASCARA_INSUFICIENT`, `VALORS_NO_FINITS`, `DISTRIBUCIO_UNIMODAL` | `muscledecode/model/types.py` (`MotiuNoAvaluable`, `MOTIUS_PROVISIONALS`) i l'esquema JSON (decisió D8) | Quan tinguem l'esquema JSON de [PS] (12 codis): substituir-los pels oficials |
| Definició de focus: components connexos 2D per tall, connectivitat 8, `n_focus` = total, `focus_max_mm2` = el més gran, mida mínima obligatòria | `fat_t1.py` | Quan el Pol confirmi la definició de [PS] |

## Decisions pendents (equip)

1. **D1.** Revisar la integració del YAML amb el Joan i comprovar els resultats amb la normalització de producció.
2. **`focus_min_mm2`**: quin valor? No n'hi ha cap al document.
3. **T del llindar, radi i C de MidGrey**: verificar abans de fer-los servir com a comparadors (els de la taula són valors de prova).
4. **Erosió de la màscara en T1** (com la d'1 vòxel de la PDFF a 5.8)?

## JA-12 · Morfometria dels compartiments de cuixa

La funció treballa amb una màscara booleana per regió, sobre la graella T1 completa.
Accepta tant els contorns proposats pel segmentador com els corregits que conserven
l'identificador de compartiment. L'interval és inclusiu i compta des de zero.
Exemple per als talls 4–9 del visor amb la continuïtat verificada i el volum permès pel QC.

```python
from muscledecode.processing.quantification.compartments import morfometria_compartiment

r = morfometria_compartiment(
    mascara, 3, 8, volum_permes=True, unions_estimades=(), exclusions_qc={}
)
```

| Sortida | Significat |
|---|---|
| `arees_mm2`, `omissions` | L'índex és el del volum complet. Fora de l'interval no hi ha clau. A dins, un contorn absent o exclòs dona `None` i un motiu. |
| `talls_valids`, `cobertura`, `trams` | Índexs amb àrea mesurable, fracció de talls vàlids respecte dels seleccionats i parelles d'extrems inclusius dels trams continus. |
| `area_mitjana`, `area_maxima`, `tall_max` | Dues `Mesura` en mm² sobre els talls vàlids i índex absolut del primer màxim. Si no hi ha cap tall vàlid, les mesures són no avaluables i l'índex és `None`. |
| `volum` | `Mesura` en cm³ estimada per a l'interval seleccionat. Es multiplica la suma d'àrees pel pas de la graella en mm i es divideix per 1.000. |

L'aplicació ha de passar explícitament el permís de volum i les unions de z estimada.
Una unió `k` separa els talls `k-1` i `k`. Si l'interval travessa la unió, si
hi ha omissions (també als extrems) o si el QC impedeix el volum, es mantenen
les àrees vàlides i es bloqueja el total. Si es desconeix la continuïtat, passeu
`volum_permes=False`. Les exclusions de QC són un diccionari d'índex a motiu per
a la regió concreta. Una omissió de l'altre costat no implica excloure aquest costat.

Per a un sol tall seleccionat i vàlid, l'estimació representa un pas de graella,
sempre que el QC ho permeti. El pas surt de `spacing_mm[2]` i és independent del
gruix DICOM. La funció muscular `morphometry` continua expressant la CSA en cm².

Prova reproduïble amb màscares sintètiques de mida coneguda i amb els sis compartiments de R2.

```bash
python -m pytest -q tests/unit/quantification/test_compartments_morphometry.py
```

## Tests

`tests/unit/quantification/`: `test_gmm1d.py` (EM, scikit-learn, BIC, mitjana fixa, variància comuna), `test_fat_t1_api.py` (contracte, validació, `no_avaluable`, immutabilitat), `test_fat_t1_metodes.py` (resultats exactes a mà, MidGrey, focus), `test_fat_t1_fantoma.py` (exactitud, patrons, gradients, errors de contorn), `test_fat_t1_seguretat.py` (no escriu ni obre la xarxa), `test_integracio_r2_r3.py` (fusió i QC del Pol + greix T1).

## JA-13 · Fracció d'àrea de greix T1 per compartiment de cuixa

Després de validar l'orientació i el QC, cal passar el volum T1 corregit i la segmentació a la mateixa graella.

```python
from muscledecode.processing.quantification.compartment_fat import greix_t1_compartiments

resultats = greix_t1_compartiments(
    t1, segmentacio,
    exclusions_qc=qc.mascares_exclusio,
    exclusions_per_regio=exclusions_locals,
)
dreta = resultats["cuixa.compartiment_anterior.D"]
mesura = dreta.fraccio_area_greix_t1
```

- Amb PO-9, si s'ha segmentat un retall, cal reinserir-lo amb `reinsereix_resultat` abans de passar el T1 complet. Es respecten l'interval inclusiu i les omissions amb índexs absoluts. Sense interval es considera tot el volum.
- `exclusions_qc` conté màscares booleanes, com ara `buits_material`. S'apliquen al fons i al greix subcutani abans de normalitzar cada tall i als compartiments abans de l'ajust conjunt. `exclusions_locals` és un diccionari opcional de regió a tall i motiu, per exemple `{"cuixa.compartiment_anterior.D": {3: "truncament"}}`. La connexió amb el QC regional de PO-12 i la interfície correspon a la integració posterior.
- `percentatge_per_tall` conserva els zeros mesurats. Un tall sense resultat té `None` i el motiu a `omissions`. La cobertura és el nombre de talls amb percentatge dividit pel nombre de talls seleccionats. `voxels_per_tall` compta els vòxels aptes abans de l'ajust. Sense convergència, la mesura queda sense valor encara que hi hagi vòxels aptes.
- L'ajust GMM de dos components es comparteix entre les regions avaluables. Cada percentatge global es pondera per àrea vàlida. Amb 20 de 50 píxels i 80 de 100 píxels, el resultat és 100 de 150, un 66,67 %. El mètode, els paràmetres, els talls vàlids i el denominador (`n_voxels_aptes`) queden registrats a la mesura.
- Cal mostrar **fracció d'àrea de greix T1 estimada del compartiment (%)**, la cobertura i `mesura.parametres["limitacio"]`. Pot incloure greix intermuscular. No s'ha d'interpretar com a PDFF ni atribuir a un múscul individual.
- Mentre Q2 estigui pendent, `focus_min_mm2="pendent"` permet calcular la fracció i deixa les dues mesures de focus sense avaluar. Amb una fracció vàlida, el motiu és `LLINDAR_NO_CALIBRAT`. Es manté el comportament anterior amb llindars numèrics. El llindar de la demo es reserva als fantomes.

Les proves sintètiques són a `tests/unit/quantification/test_compartment_fat.py`.

## JA-14 · Comparació bilateral per compartiment

`asimetria_compartiment` rep el nom del compartiment (`anterior`, `medial` o `posterior`) i dos diccionaris per identificador de regió amb els resultats de JA-12 i JA-13. Cal obtenir-los sobre la mateixa graella, sessió i revisió dels contorns. JA-14 comprova els afins RAS i la coincidència dels paràmetres de l'ajust conjunt T1. La comprovació de la revisió correspon a qui prepara C2.

```python
from muscledecode.processing.quantification.asymmetry import asimetria_compartiment

# A la integració amb PO-12, primer i ultim són índexs absoluts inclusius.
from muscledecode.processing.qc import efectes_compartiments

qc_parelles = {
    rid: efectes_compartiments(qcc, rid, primer, ultim)["asimetria"]
    for rid in segmentacio.masks
}
bilateral = asimetria_compartiment("anterior", morfometria, greix, qc_asimetria=qc_parelles)
```

Per a proves aïllades es pot ometre `qc_asimetria`. En aquest cas només es comproven els bloquejos i les exclusions que ja porten JA-12 i JA-13. En integrar PO-12, cal passar la fila d'asimetria dels dos costats. Una fila absent o amb efecte `bloqueja` impedeix les dues comparacions. Els avisos queden a `parametres["qc_asimetria"]`. Les exclusions parcials per tall s'han d'haver aplicat a les mesures d'entrada.

| Mesura | Talls emprats i càlcul | Exemple |
|---|---|---|
| `index_asimetria_volum` | Als talls comuns amb àrea, recalcular els cm³ de cada costat amb el pas de graella. Cal un interval continu permès pel QC i sense unions estimades internes. Aplicar `100 × (D − E) / ((D + E) / 2)`. | 12 i 8 cm³ donen +40 %. |
| `delta_greix_pp` | Als talls comuns amb greix T1 vàlid, ponderar els percentatges de cada costat pels seus vòxels aptes, mantenint l'ajust conjunt. Cal assolir el mínim de vòxels a cada costat. Restar E de D. | 30 % i 20 % donen +10 punts percentuals. |

Cada `Mesura` registra `talls_valids_d`, `talls_valids_e`, `talls_comuns` i `talls_emprats` amb índexs absoluts des de zero. Per exemple, si D té els talls 0–2 i E els talls 1–3, es comparen només 1–2. Els valors recalculats `valor_d` i `valor_e` es refereixen a aquesta intersecció. No substitueixen els totals de cada costat. Si falta un costat, el denominador és invàlid o la comparació està bloquejada, el valor és nul amb motiu i la llista de talls emprats queda buida.

El signe positiu indica un valor més alt a la dreta del pacient. El greix T1 pot incloure greix intermuscular. No s'assigna rellevància a les diferències sense incertesa validada.

Proves amb dades sintètiques a `tests/unit/quantification/test_compartment_asymmetry.py`.

## JA-15 · Resultat C2 i recàlcul després d'una correcció

`calcula_c2` treballa en memòria amb una única revisió del T1 complet i de la segmentació. L'interval és inclusiu i compta des de zero. Les màscares i les referències de `segmentacio` han d'estar a la graella del T1. Si C1 declara un interval, només se'n pot seleccionar un subconjunt. La selecció limita les àrees, els volums, l'ajust conjunt del greix i les comparacions.

```python
from muscledecode.processing.quantification.resultat_c2 import ConfiguracioC2, calcula_c2

config = ConfiguracioC2(
    volum_permes=volum_permes,
    unions_estimades=tuple(unions_estimades),
)
resultat = calcula_c2(
    t1, segmentacio, interval=(primer, ultim),
    versio_contorns=versio_contorns, config=config,
    exclusions_qc=report.mascares_exclusio,
    exclusions_per_regio=exclusions_locals,
    efectes_qc=efectes_per_regio,
    transformacions=etiquetes_tecniques,
)
dreta = resultat.c2.region("cuixa.compartiment_anterior.D")
greix = dreta.mesures["greix_t1"]
diferencia = resultat.c2.comparison("anterior", "greix_t1")
```

### Entrades i control de qualitat

- Cal passar la versió de la segmentació vigent. Si C1 inclou `versio`, ha de coincidir. Cada unió estimada `k` separa els talls `k-1` i `k`. La decisió `volum_permes` prové del QC i de la continuïtat de l'interval.
- `exclusions_qc` conté màscares booleanes de senyal que afecten les referències i el greix. `exclusions_per_regio` relaciona identificadors amb diccionaris de tall i motiu, per exemple `{"cuixa.compartiment_anterior.D": {3: "truncament"}}`. Afecta tant l'àrea com el greix.
- Amb PO-12, cal regenerar el QC i passar `{rid: efectes_compartiments(qcc, rid, primer, ultim) for rid in segmentacio.masks}`. Es comproven les files d'àrea, resum, volum, greix i asimetria. Si un truncament és parcial i no se n'han localitzat els talls exclosos, es bloqueja la mesura afectada. Sense matriu regional, el resultat incorpora un avís i només aplica els controls de les entrades disponibles.
- Cal passar només etiquetes de transformacions tècniques verificades. El SHA-256 identifica la configuració de quantificació. La sessió conserva la identitat de l'estudi i l'historial de correccions.

### Resultat i actualització

`resultat.c2` és el `CompartmentResult` provisional de JR-10. Conté sis regions i sis comparacions amb estat, unitats, talls i motiu d'absència. Una regió absent conserva la seva entrada amb valors nuls. Cada mesura té cobertura pròpia. La falta de referències de greix permet conservar les àrees. Per mostrar evidències, `resultat.morfometria`, `resultat.greix` i `resultat.bilateral` mantenen els càlculs detallats locals. Per serialitzar C2 s'utilitza exclusivament `resultat.c2.to_json()`.

Després d'una edició acceptada per PO-11, cal emprar `correccio.resultat`, les seves referències actualitzades i `correccio.versio`. El mateix càlcul torna a processar totes les regions i les seves parelles encara que s'hagi modificat un sol tall. L'ajust conjunt T1 pot canviar el resultat de qualsevol regió participant. JO-12 ha d'invalidar la revisió anterior abans del càlcul i descartar respostes d'una altra sessió o revisió. Una correcció rebutjada conserva la revisió vigent.

Les proves de `tests/unit/quantification/test_resultat_c2.py` validen el JSON amb JR-10 i exigeixen coincidència exacta entre el recàlcul i una execució nova del mateix estat sintètic al mateix entorn (tolerància absoluta i relativa zero). Aquesta comprovació de reproducibilitat no estableix una tolerància clínica.
