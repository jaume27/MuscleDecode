# JA-17 · Focus T1, codis i Mercuri

## Proposta per al Joan, en Pol i en Jordi

El document mestre de l'equip (§§ 3.8, 5.7 i 9.3) demana el nombre de focus i l'àrea del més gran. No hi consta una definició validada de la connectivitat ni de l'àrea mínima. Q2 i Q7 continuen pendents. Les decisions D1 i D4 següents reflecteixen la configuració actual del projecte i s'han de confirmar amb l'equip. No s'ha modificat el YAML compartit.

| Clau | Valor de treball | Origen i ús |
|---|---|---|
| `quantificacio_t1.metode` | `gmm2` | Document mestre §5.7, dues classes sobre intensitat T1 relativa. |
| `quantificacio_t1.abast` | `conjunt` | Proposta D1 de R3. Un ajust per a les regions participants. |
| `quantificacio_t1.ancorar_greix` | `true` | Proposta D1. Mitjana del component de greix fixada a 1. |
| `quantificacio_t1.variancia_comuna` | `true` | Proposta D1. Variància compartida. |
| `demo.focus_min_mm2` | `0.0` | Només fantomes. Es compten tots els components. |
| `quantificacio.focus_min_mm2` | Sense valor numèric aprovat | Q2. A H2 es pot passar `"pendent"` per obtenir la fracció i deixar els dos focus sense valor. |
| `quantificacio.connectivitat_focus` | 8 al motor | Proposta provisional 2D. També admet 4. Cal confirmar-la amb en Pol. |
| `grading.politica_no_calibrat` | `no_avaluable` | D4. Fora del tram 30–60 % no s'assigna un grau exacte. |
| `grading.tall_2_3_pct`, `grading.tall_3_4_pct` | 30 i 60 | Valors de `Thresholds` segons la taula interna del §3.8. Són inclusius. |

### Integració muscular H2

En l'ús fora de la demo, si Q2 continua pendent, el Joan pot passar explícitament `focus_min_mm2="pendent"` a `observacions_regions`. Si omet la clau, el flux actual de `RunAnalysis` deixa les observacions pendents. Cal mantenir la configuració de demo aïllada. Un valor numèric de producció exigeix l'acord de Q2. No es proposa cap tall nou.

Amb llindar numèric, cada focus és un component connex **dins la màscara i dins un sol tall**. Els píxels diagonals s'uneixen amb connectivitat 8. Amb 4 només s'uneixen els veïns ortogonals. No es connecten talls consecutius. Es compara l'àrea física `n_píxels × dx × dy` amb el mínim inclusiu. `n_focus` és el recompte total (unitat `focus`) i `focus_max_mm2` l'àrea màxima (unitat `mm2`). Si cap component arriba al mínim, els dos resultats són zero. El càlcul de la fracció és independent del filtre d'àrea.

| Estat | Resultat del motor |
|---|---|
| Q2 pendent amb fracció vàlida | Focus sense valor amb `LLINDAR_NO_CALIBRAT`. |
| GMM sense convergència necessària | `QC_ARTEFACTE` amb incidència `GMM_NO_CONVERGENT`. |
| Mitjana muscular igual o superior a l'àncora | No es publica un zero fictici. `DISTRIBUCIO_UNIMODAL` (provisional D8) amb incidència `GMM_SENSE_SEPARACIO`. |
| Fracció muscular avaluable al 29 o 61 % | Sense grau amb `LLINDAR_NO_CALIBRAT` segons el YAML actual. També s'aplica al 0 i al 100 %. |
| Fracció muscular avaluable al 30 o 60 % | Grau intern 3. |
| Sector de cuixa, també amb contorn corregit | `escales_t1` retorna un diccionari buit. Una crida directa a `mercuri` amb la fracció del sector retorna `LLINDAR_NO_CALIBRAT`. El camp anatòmic de compartiment d'un múscul individual no el converteix en sector. |

Cal validar els codis amb en Jordi quan arribi l'esquema definitiu. Els resultats per compartiment continuen sense graus fins que hi hagi criteris específics validats.

Proves amb el YAML del repositori, senyals sintètics i àrea de píxel anisòtropa a `tests/unit/quantification/test_focus_mercuri.py`.
