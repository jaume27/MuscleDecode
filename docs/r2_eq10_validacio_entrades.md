# EQ-10 · Validació amb les nou entrades de desenvolupament: protocol i plantilla

> Coordina **Pol (R2)**. Tasca de conjunt del [pla de la segona ronda](pla_treball_ronda_2.md), secció 7.
> Aquest document és el **protocol**. **No conté cap resultat**: l'execució es fa dins l'entorn autoritzat, i aquí només s'hi tornen a escriure **recomptes agregats**.

## 1. Regles

- **Dades:** la prova la fa l'equip autoritzat dins l'entorn previst. Res d'aquest procés surt de l'entorn: ni camins, ni noms de carpeta, ni pseudònims, ni captures, ni valors per pacient. Fora només hi va la taula de la secció 4, amb recomptes.
- **Dues columnes separades:** la **comprovació tècnica** (el programari fa el pas sense error i amb els avisos esperats) i la **valoració experta** (el metge revisa i opina sobre el resultat). Una segmentació tècnicament completa no és una segmentació correcta.
- **Sense Dice real:** sense contorns experts de referència no hi ha mètriques de solapament. Es registra la revisió visual (PO-10, secció 5).
- **Versió fixada:** commit, `config` i hash de configuració anotats abans de començar. Si es canvia res, es torna a començar el recompte.

## 2. Etapes per entrada (en aquest ordre)

| # | Etapa | Comprovació tècnica (pas superat si…) | Funció / pas de l'aplicació |
|---|---|---|---|
| 0 | Carpeta | Conté fitxers DICOM llegibles. Les carpetes buides **es compten a part** | `list_studies` |
| 1 | S'obre | `read_study` sense error; es registren els avisos de lectura (z estimada, gruix desconegut, T1 per contrast) | JO-9 |
| 2 | Es fusiona | Fusió T1 sense error; es registren buits i moviment | `fuse_stations` |
| 3 | Supera el QC | Sense `error_orientacio`; es registren les incidències per tipus | `run_qc`, `qc_compartiments` |
| 4 | Cuixa seleccionable | Hi ha un interval de cuixa: el proposat per `localitza_cuixa` (PO-13) o el manual. Es registra quin, i l'abstenció si n'hi ha | JO-10 |
| 5 | Es segmenta | `CompartmentSegmenter` retorna les 6 regions; es registren les omissions per costat i motiu (PO-9) | `SegmentThighs` |
| 6 | Permet revisió | El metge pot obrir els contorns, corregir-ne un (PO-11) i desar la decisió | JO-11, JO-14 |

Una entrada que falla en una etapa no passa a la següent. S'anota l'etapa i el **codi** de l'error, mai el missatge si conté dades.

## 3. Valoració experta (per entrada segmentada)

| Pregunta al metge | Respostes |
|---|---|
| L'interval de cuixa és correcte? | sí · massa curt · massa llarg · incorrecte |
| Els contorns dels compartiments són acceptables per revisar? | sí · amb correccions menors · no |
| Hi ha greix subcutani dins dels compartiments? | no · en alguns talls · en molts |
| Hi ha músculs fora del seu compartiment? | no · pocs · molts |
| Les omissions són raonables? | sí · no (quin motiu no ho era) |

## 4. Plantilla de registre (només recomptes)

**Execució:** data ____ · commit ____ · hash de configuració ____ · entrades totals ____ · carpetes buides ____

| Etapa | Entrades que la superen | Fallades (codi → n) | Avisos (codi → n) |
|---|---|---|---|
| 1 S'obre | | | |
| 2 Es fusiona | | | |
| 3 Supera el QC | | | |
| 4 Cuixa seleccionable (proposta / manual / abstenció) | | | |
| 5 Es segmenta | | | |
| 6 Permet revisió | | | |

| Omissions de segmentació (PO-9) | Talls (n) |
|---|---|
| `SENSE_COS` · `COSTAT_ABSENT` · `LATERALITAT_INCERTA` · `CUIXA_SENSE_CONTRAST` · `SENSE_FEMUR` · `SENSE_ENVOLUPANT` · `ESTACIO_INCOMPATIBLE` | |

| Valoració experta | Recompte per resposta |
|---|---|
| Interval correcte | |
| Contorns acceptables | |
| Greix subcutani dins | |
| Músculs fora del compartiment | |
| Omissions raonables | |

**Limitacions observades** (sense dades identificatives): ____

## 5. Què es fa amb el resultat

- Les fallades tècniques es converteixen en tasques per al propietari de l'etapa: R1 per a lectura i UI; R2 per a fusió, QC i segmentació.
- Les valoracions «no» de la segmentació ajusten els paràmetres PROPOSTA de la PO-10. Cada canvi es torna a validar amb la taula sintètica (`tests/unit/segmentation/validacio_compartiments.py`) abans de repetir l'EQ-10.
- La taula agregada s'enllaça a la PR de tancament de l'EQ-10. El checkbox d'EQ-10 al pla només es marca després de la integració.
