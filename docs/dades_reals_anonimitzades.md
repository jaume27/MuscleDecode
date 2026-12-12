# Lectura DICOM amb capçaleres incompletes

Aquesta proposta de Jaume amb Claude i Codex afecta la lectura i l'anàlisi (Joan, R1)
i els paràmetres de fusió (Pol, R2). Les proves del repositori només fan servir
fantomes sintètics. Els llindars són provisionals.

## Camps buits o a zero

- Si falta `PatientPosition` a tots els talls, l'aplicació calcula l'afí amb
  `ImageOrientationPatient`, `ImagePositionPatient` i l'espaiat. L'avís
  `POSICIO_PACIENT_ABSENT` indica que falta una comprovació creuada.
  Un valor desconegut o posicions incoherents dins de la sèrie aturen la lectura.
- El gruix ha de ser positiu i coherent a tots els talls. En cas contrari es
  registra `GRUIX_ABSENT`. El QC descarta aquesta fusió per a la topografia.
  La separació entre talls i el gruix són magnituds diferents.
- Els temps TR, TE i TI no positius es tracten com a absents. Les regles
  d'etiquetes de `io/dicom/sequence.py` tenen prioritat.

## Identificació provisional de T1

Quan falta TR o TE en una sèrie axial sense classificar, es comprova si la descripció
indica T1 i si les etiquetes disponibles són compatibles. Un TR de 800 ms o més,
un TE de 30 ms o més, un TI positiu o múltiples ecos impedeixen la classificació
per contrast. Una descripció T1 TIRM amb temps buits encara requereix la prova de contrast.

`io/dicom/contrast.py` delimita el cos amb 0,3 vegades el llindar d'Otsu i
omple els forats. Divideix la mediana d'una banda interior de profunditat aproximada
d'1,5 a 8 mm pel percentil 95 del cos. Si l'índex arriba a 0,45, queda constància
de `SEQUENCIA_PER_DESCRIPCIO`. Si el contrast és insuficient o no es pot calcular,
la sèrie continua com a `DESCONEGUDA` amb `SEQUENCIA_NO_VERIFICADA`.

**Pendent de validació amb STIR real.** La prova amb supressió de greix simulada
només comprova el comportament del codi amb el fantoma.

## Fusió de les estacions

- **Reinici de z (P12).** Per a blocs axials T1 solapats es comparen les seccions
  als extrems i es prova l'ordre que minimitza la discontinuïtat. La posició entre
  blocs és **estimada**. S'ajusta la translació de l'afí, es conserva la matriu
  de píxels i es registra `Z_ENCADENADA` a la lectura i al resum d'anàlisi.
  Amb solapaments indeterminats, estacions independents, empat de costos o més
  de sis grups es conserva `Z_REINICIA` i es bloqueja la fusió.
- **Repeticions.** Es prioritza la cobertura en pla (files × columnes × àrea del
  píxel). En empat es tria el primer pseudònim. El pas `series_repetides` indica
  les exclusions de la fusió i del QC. El visor conserva totes les sèries.
- **Toleràncies.** La configuració general manté un quart de l'espaiat en z.
  Només quan totes les estacions T1 seleccionades s'han identificat per contrast
  s'aplica `fusio_t1_anonimitzat`. Amb `z_tol_frac: 0.5` s'admet qualsevol
  desplaçament fins al pla més proper, sense interpolar en z. El residu de cada
  estació queda a `residu_z_mm` i el màxim apareix al resum. `orient_tol: 0.02`
  és la tolerància per component de la matriu de direcció. Aquestes opcions
  requereixen revisar l'alineació i els límits entre estacions.

## Comprovar la proposta

Executar `python -m pytest tests/unit/io tests/unit/app/test_app_core.py`.
El Joan pot revisar el reconeixement de seqüències i l'ordre dels blocs.
El Pol pot revisar les toleràncies, les exclusions i la cobertura.

Sense màscares o contorns experts, la segmentació queda pendent i el resultat
pot ser parcial encara que la fusió, el QC i la correcció N4 es completin.
L'estimació de z no permet recuperar distàncies reals entre blocs.
