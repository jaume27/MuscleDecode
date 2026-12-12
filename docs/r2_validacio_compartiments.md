# R2 · Validació i millora del pla B per compartiments (`r2/po10-validacio`, PO-10)

> Rol **R2** (Pol). Continua la PO-5 i va apilada sobre `r2/po9-cobertura`. Totes les xifres són de **fantomes sintètics** (`tools.synthetic`). No hi ha cap Dice real: amb dades reals no hi ha cap referència experta (vegeu la secció 5).

## 1. Com es reprodueix

```bash
python tests/unit/segmentation/validacio_compartiments.py            # fèmur detectat
python tests/unit/segmentation/validacio_compartiments.py --oracle   # fèmur de referència
```

- **Fantoma:** llavors 0, 1 i 2; 6 × 128 × 224 vòxels; 1 mm al pla i 8,4 mm entre talls.
- **Valor de cada cel·la:** el **pitjor** entre llavors, regions i costats.
- **Mètriques:** `muscledecode/processing/segmentation/validation.py`. Les regressions són a `tests/unit/segmentation/test_validacio_po10.py`.

## 2. Definició de les referències

| Mètrica | Referència |
|---|---|
| `dice_min` | Compartiment de referència = unió dels músculs de veritat del compartiment i costat. **Sense** greix intermuscular, mentre que l'envolupant sí que l'inclou. Per això no pot arribar a 1 |
| `dice_envolupant_min` | `cos ∖ greix_subcutani ∖ fèmur` de referència, per costat. Mesura la delimitació del subcutani |
| `cobertura_min` | Fracció dels vòxels de múscul del compartiment que cauen al compartiment segmentat del mateix costat |
| `mal_assignat_max` | Fracció del múscul d'un costat que cau a un altre compartiment del mateix costat (error de frontera) |
| `contaminacio_max` | Fracció dels vòxels segmentats que són greix subcutani de referència |
| `femur_dice_min`, `femur_error_mm_max` | Fèmur detectat contra el de referència; error del centre al pla per tall |
| `talls_sense_femur`, `talls_omesos` | Talls amb `SENSE_FEMUR` o qualsevol omissió de costat (PO-9) |

## 3. Abans i després

**Abans** (codi de `r2/po9-cobertura`, fèmur detectat):

| Escenari | dice_min | dice_envolupant_min | cobertura_min | mal_assignat_max | contaminacio_max | femur_dice_min | femur_error_mm_max | talls_sense_femur | talls_omesos |
|---|---|---|---|---|---|---|---|---|---|
| base | 0,472 | 0,768 | 0,956 | 0,009 | 0,000 | 0,972 | 0,194 | 0 | 0 |
| soroll σ=0,05 | 0,470 | 0,770 | 0,956 | 0,009 | 0,000 | 0,975 | 0,194 | 0 | 0 |
| soroll σ=0,10 | 0,469 | 0,769 | 0,954 | 0,010 | 0,000 | 0,975 | 0,245 | 0 | 0 |
| biaix lineal 40 % | 0,470 | 0,767 | 0,956 | 0,009 | 0,000 | 0,971 | 0,194 | 0 | 0 |
| biaix radial 40 % | 0,471 | 0,770 | 0,956 | 0,009 | 0,000 | 0,975 | 0,194 | 0 | 0 |
| FOV truncat (180 × 96 mm) | 0,463 | 0,786 | 0,944 | 0,010 | 0,000 | 0,975 | 0,194 | 0 | 0 |
| infiltració 60 % | 0,409 | 0,719 | **0,781** | 0,009 | 0,000 | 0,969 | 0,139 | 0 | 0 |
| infiltració 90 % | 0,304 | 0,617 | **0,496** | 0,010 | 0,000 | 0,973 | 0,194 | 0 | 0 |
| infiltració 60 % + σ=0,05 | 0,412 | 0,721 | **0,786** | 0,010 | 0,000 | 0,973 | 0,231 | 0 | 0 |

**Després** (aquesta branca, fèmur detectat):

| Escenari | dice_min | dice_envolupant_min | cobertura_min | mal_assignat_max | contaminacio_max | femur_dice_min | femur_error_mm_max | talls_sense_femur | talls_omesos |
|---|---|---|---|---|---|---|---|---|---|
| base | 0,438 | 0,801 | 0,956 | 0,009 | 0,000 | 0,972 | 0,194 | 0 | 0 |
| soroll σ=0,05 | 0,447 | 0,794 | 0,956 | 0,009 | 0,000 | 0,975 | 0,194 | 0 | 0 |
| soroll σ=0,10 | 0,456 | 0,786 | 0,954 | 0,010 | 0,000 | 0,975 | 0,245 | 0 | 0 |
| biaix lineal 40 % | 0,447 | 0,801 | 0,956 | 0,009 | 0,001 | 0,971 | 0,194 | 0 | 0 |
| biaix radial 40 % | 0,451 | 0,793 | 0,956 | 0,009 | 0,000 | 0,975 | 0,194 | 0 | 0 |
| FOV truncat (180 × 96 mm) | 0,436 | 0,814 | 0,955 | 0,010 | 0,000 | 0,975 | 0,194 | 0 | 0 |
| infiltració 60 % | 0,440 | 0,768 | **0,878** | 0,009 | 0,000 | 0,969 | 0,139 | 0 | 0 |
| infiltració 90 % | 0,424 | 0,732 | **0,855** | 0,010 | 0,001 | 0,973 | 0,194 | 0 | 0 |
| infiltració 60 % + σ=0,05 | 0,436 | 0,752 | **0,860** | 0,010 | 0,000 | 0,973 | 0,231 | 0 | 0 |

**Fèmur de referència** (`--oracle`, després):

| Escenari | dice_envolupant_min | cobertura_min | mal_assignat_max | contaminacio_max |
|---|---|---|---|---|
| base | 0,802 | 0,958 | 0,009 | 0,000 |
| infiltració 60 % | 0,771 | 0,878 | 0,009 | 0,000 |
| infiltració 90 % | 0,735 | 0,849 | 0,009 | 0,000 |

## 4. Què se'n treu

1. **Principal error de l'abans:** els músculs infiltrats de forma generalitzada. Amb Otsu per cuixa, un múscul al 60–90 % de greix queda per sobre del llindar i es prenia com a greix subcutani: es perdia fins a la meitat del múscul.
2. **Millora:** el tram subcutani de cada raig es talla amb un **llindar local**. És el nivell del greix subcutani del raig (mediana entre 1 i 3 mm de la pell) menys 3σ del soroll, i mai per sota d'Otsu. La σ es calcula amb el MAD del residu respecte de la mediana 3×3 a la banda subcutània, de manera que el biaix lent no la infla. El perfil del raig es suavitza amb una mediana de 2,5 mm. El tram només acaba si el perfil queda fosc **2 mm seguits** (una baixada aïllada és soroll), i la vora de 2 mm al voltant del fèmur compta com a os (volum parcial de la cortical). El mateix llindar defineix el «teixit fosc» de l'envolupant convexa, sense els 3 mm de la pell. Tots els paràmetres són PROPOSTA (`k_sigma_greix`, `suavitzat_perfil_mm`, `persistencia_fosc_mm`, `marge_os_mm`).
3. **Resultat:** cobertura de 0,50 a 0,86 amb infiltració del 90 %, i de 0,78 a 0,88 amb el 60 %. El greix subcutani continua sense entrar (≤ 0,1 %). El Dice de l'envolupant puja a tots els escenaris.
4. **El `dice_min` baixa al cas base (0,47 → 0,44).** No és un empitjorament: l'envolupant ara arriba més a prop de la fàscia i hi entra més greix intermuscular, que la referència «només músculs» no compta. El `dice_envolupant` puja (0,77 → 0,80).
5. **Separació dels errors:** amb el fèmur de referència, la cobertura és la mateixa (diferència ≤ 0,01 a tots els escenaris provats). Per tant, l'error que queda és de l'envolupant (subcutani i múscul infiltrat), no de la detecció del fèmur ni de les fronteres entre compartiments.
6. **Límit físic:** amb el 90 % de greix, el múscul queda a ≈ 0,07 del greix pur. Quan el soroll s'hi acosta, cap llindar no els separa. Un T1 real hi té la fàscia lata (línia fosca), però el fantoma no la té. Les fronteres entre compartiments (`mal_assignat` ≤ 1 %) i el fèmur (Dice ≥ 0,97) no són el problema.
7. **Tall sense músculs** (com el tall 0 de la demo): no s'inventa cap envolupant; queda `SENSE_ENVOLUPANT`. Hi ha una regressió específica, i el test de la UI que ho comprova també passa.
8. **Proves que es conserven:** lateralitat amb columnes invertides (tolerància ≤ 0,5 % de vòxels per l'arrodoniment dels raigs) i compartiments que no s'encavalquen.

## 5. Dades reals (EQ-10)

**No hi ha cap Dice real.** Dins l'entorn autoritzat, el que s'ha de registrar per a cada entrada és:

- la revisió visual dels contorns;
- les omissions per costat;
- `talls_sense_femur`.

Tot això sense atribuir-hi mètriques de solapament mentre no hi hagi una referència experta. La plantilla de registre és a la branca d'EQ-10.
