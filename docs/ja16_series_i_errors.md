# JA-16 · Sèries de C2 i errors en fantomes

## Consum des de JO-13

```python
from muscledecode.processing.quantification.series_c2 import series_per_tall

series = series_per_tall(resultat)  # sortida de calcula_c2 de la revisió vigent
dreta = series["cuixa.compartiment_anterior.D"]["greix_t1"]
for tram in dreta.trams:
    x = [punt.tall + 1 for punt in tram]  # la UI numera des d'1
    y = [punt.valor for punt in tram]
    # Dibuixar una línia independent amb marcadors per a aquest tram.
```

Cada regió ofereix `area` (mm²) i `greix_t1` (%), amb costat del pacient i versió dels contorns. Cada element de `punts` inclou l'índex absolut del tall, el valor i el motiu si falta. Les exclusions trenquen la línia de la mesura afectada. Les unions estimades també separen trams, encara que hi hagi dades als dos costats. Cal conservar punts aïllats i zeros. En canviar la revisió, cal substituir les sèries senceres.

## Protocol reproduïble

Des de l'arrel, executar `python -m tools.synthetic.errors_compartiments`. Cada escenari empra les llavors 0, 1 i 2 amb sis talls de 128 × 224 píxels, píxel d'1 mm² i pas de 8,4 mm. S'ha desactivat el volum parcial per obtenir una referència binària per vòxel. S'avalua la imatge de cada llavor dues vegades amb les mateixes referències de fons i greix subcutani.

La regió coneguda és el sector de l'envolupant interna del fantoma sense fèmur, centrat al fèmur real. Tant la referència com la predicció segueixen els angles de `DEFAULT_COMPARTMENT_PARAMS` i inclouen el greix intermuscular. La veritat es calcula comptant píxels, aplicant el pas i unint el greix intermuscular amb els mapes de greix muscular del generador. Aquesta definició difereix de la unió de músculs de PO-10.

- **Càlcul** és el resultat amb contorn conegut menys la veritat.
- **Contorn** és el resultat amb contorn estimat menys el resultat amb contorn conegut. Inclou el canvi de l'ajust conjunt que provoca la màscara.
- **Total** és el resultat amb contorn estimat menys la veritat. Els errors amb signe se sumen abans de calcular les estadístiques.

Cada fila indica els casos amb alguna regió avaluable (màxim 3) i les parelles de regions amb els sis talls avaluables en ambdues execucions (màxim 18). Cada parella pesa igual. Biaix és la mitjana dels errors amb signe, EAM la mitjana dels valors absoluts i DE la desviació estàndard poblacional dels errors. El guió indica mostra buida. Els escenaris tenen σ de 0, 0,02 i 0,10, i biaix lineal del 40 % amb σ de 0,02.

## Resultats sintètics

En el cas base, el canvi de contorn redueix l'estimació mitjana del greix en uns 8,19 punts percentuals. En les tres imatges sense soroll, el segmentador no identifica l'envolupant (`SENSE_ENVOLUPANT`). Cal revisar aquest cas amb R2. La taula avalua aquests fantomes concrets i no permet inferir precisió clínica.

| Escenari | Mesura | Error | Casos | Regions | Biaix | EAM | DE |
|---|---|---|---:|---:|---:|---:|---:|
| sense soroll | area_mitjana (mm²) | calcul | 0 | 0 | — | — | — |
| sense soroll | area_mitjana (mm²) | contorn | 0 | 0 | — | — | — |
| sense soroll | area_mitjana (mm²) | total | 0 | 0 | — | — | — |
| sense soroll | volum_interval (cm³) | calcul | 0 | 0 | — | — | — |
| sense soroll | volum_interval (cm³) | contorn | 0 | 0 | — | — | — |
| sense soroll | volum_interval (cm³) | total | 0 | 0 | — | — | — |
| sense soroll | greix_t1 (pp) | calcul | 0 | 0 | — | — | — |
| sense soroll | greix_t1 (pp) | contorn | 0 | 0 | — | — | — |
| sense soroll | greix_t1 (pp) | total | 0 | 0 | — | — | — |
| base | area_mitjana (mm²) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| base | area_mitjana (mm²) | contorn | 3 | 18 | -453.259 | 453.259 | 254.863 |
| base | area_mitjana (mm²) | total | 3 | 18 | -453.259 | 453.259 | 254.863 |
| base | volum_interval (cm³) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| base | volum_interval (cm³) | contorn | 3 | 18 | -22.844 | 22.844 | 12.845 |
| base | volum_interval (cm³) | total | 3 | 18 | -22.844 | 22.844 | 12.845 |
| base | greix_t1 (pp) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| base | greix_t1 (pp) | contorn | 3 | 18 | -8.192 | 8.192 | 1.661 |
| base | greix_t1 (pp) | total | 3 | 18 | -8.192 | 8.192 | 1.661 |
| soroll alt | area_mitjana (mm²) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| soroll alt | area_mitjana (mm²) | contorn | 3 | 18 | -453.241 | 453.241 | 254.629 |
| soroll alt | area_mitjana (mm²) | total | 3 | 18 | -453.241 | 453.241 | 254.629 |
| soroll alt | volum_interval (cm³) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| soroll alt | volum_interval (cm³) | contorn | 3 | 18 | -22.843 | 22.843 | 12.833 |
| soroll alt | volum_interval (cm³) | total | 3 | 18 | -22.843 | 22.843 | 12.833 |
| soroll alt | greix_t1 (pp) | calcul | 3 | 18 | -0.000 | 0.012 | 0.018 |
| soroll alt | greix_t1 (pp) | contorn | 3 | 18 | -8.195 | 8.195 | 1.652 |
| soroll alt | greix_t1 (pp) | total | 3 | 18 | -8.195 | 8.195 | 1.657 |
| biaix lineal | area_mitjana (mm²) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| biaix lineal | area_mitjana (mm²) | contorn | 3 | 18 | -453.583 | 453.583 | 253.828 |
| biaix lineal | area_mitjana (mm²) | total | 3 | 18 | -453.583 | 453.583 | 253.828 |
| biaix lineal | volum_interval (cm³) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| biaix lineal | volum_interval (cm³) | contorn | 3 | 18 | -22.861 | 22.861 | 12.793 |
| biaix lineal | volum_interval (cm³) | total | 3 | 18 | -22.861 | 22.861 | 12.793 |
| biaix lineal | greix_t1 (pp) | calcul | 3 | 18 | 0.000 | 0.000 | 0.000 |
| biaix lineal | greix_t1 (pp) | contorn | 3 | 18 | -8.211 | 8.211 | 1.633 |
| biaix lineal | greix_t1 (pp) | total | 3 | 18 | -8.211 | 8.211 | 1.633 |
