# JA-18 · Dixon i STIR per múscul

S'ha confirmat l'abast de les dues seqüències (Q6). La implementació segueix el document mestre de l'equip, §§ 5.8, 5.11 i 9.3. Les convencions següents són la proposta d'integració per a en Pol i en Joan. Les dades utilitzades per a les proves són sintètiques.

## Correspondència espacial i qualitat

1. Unir només volums i màscares de la mateixa sessió, estació, costat, interval i revisió. El consumidor ha de comprovar el registre i la cobertura abans de marcar `qc_validat=True`. Un afí coincident per si sol no descarta moviment entre adquisicions.
2. Si el registre està confirmat i la graella és diferent, en Pol pot aplicar `mask_to_geometry(mask, mapa.geometry, mapa.data.shape)` amb veí més proper i verificar-ne la cobertura. La màscara viatja al mapa. El motor de mesura no interpola ni modifica el mapa. Exigeix forma, afí RAS concordant (tolerància absoluta 0,0001) i geometria coherent.
3. Passar la decisió de QC de la seqüència i de la regió. Per a FF cal comprovar escala, rang i greix subcutani a R2 i indicar expressament si la zona té intercanvi greix-aigua. Un error d'orientació o de correspondència bloqueja el càlcul. El motor només accepta contorns musculars individuals. Una seqüència absent o d'una altra classe dona `SEQUENCIA_ABSENT`. T1, aigua i greix separats no substitueixen el mapa FF ni STIR.

## Dixon

```python
from muscledecode.processing.quantification.fat_dixon import fat_dixon, contractile_volume

dixon = fat_dixon(ff, mascara_ff, dos_punts=es_dos_punts, qc_validat=qc_ff,
                  unitat=unitat_confirmada, intercanvi=intercanvi_a_la_regio)
if "pdff" in dixon:
    contractil = contractile_volume(volum, dixon["pdff"], mateixa_regio_i_interval=coincidencia)
```

- El tipus de mapa s'ha d'haver confirmat a l'origen. Només s'accepta `DIXON_FF` ja expressat en percentatge. Si es desconeix l'escala o el mètode, cal bloquejar la mesura. No es pot distingir 0–1 de 0–100 només mirant el màxim. Cap N4 ni normalització sobre el mapa.
- `dos_punts=False` requereix PDFF confirmada. La mitjana és `pdff`. Amb dos punts la clau és `ff_dixon_2p`. Ambdós casos incorporen els sufixos `_mediana`, `_p10` i `_p90` amb percentils lineals. Totes les mesures són en %. La màscara es redueix un vòxel en 3D amb connectivitat 6 (proposta). Han de quedar almenys 10 vòxels, finits i dins de 0–100.
- El volum contràctil en cm³ és `volum × (1 − pdff / 100)`. Requereix la mitjana de PDFF i confirmació de coincidència. La fracció T1 i el Dixon de dos punts queden exclosos.

## STIR

```python
from muscledecode.processing.quantification.edema import mediana_stir_estacio, edema_stir

ref = mediana_stir_estacio(stir, contorns_validats, qc_validat=qc_stir) if stir is not None else None
senyal = edema_stir(stir, mascara_stir, ref, qc_validat=qc_stir)
```

La proposta utilitza la mediana de la unió de contorns musculars de l'estació, sense duplicar vòxels. La referència ha de ser positiva i finita. `stir_ratio` és la mediana del múscul dividida per la referència, adimensional (unitat `1`). `stir_hiperintens_pct` compta els vòxels amb senyal relatiu estrictament superior a `llindar_relatiu` i retorna un percentatge. Sense llindar calibrat es conserva la ràtio i es retorna `LLINDAR_NO_CALIBRAT` per al percentatge. No es deriva cap grau d'edema.

Aquestes funcions són independents del visor i de C2. Cal integrar-les al flux muscular amb els controls de R2. Proves reproduïbles amb `python -m pytest -q tests/unit/quantification/test_dixon_stir.py`.
