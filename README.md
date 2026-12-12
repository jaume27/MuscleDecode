# MuscleDecode
MuscleDecode hackathon prototype (Vall d'Hebron · UPC): a clinician-in-the-loop tool to describe muscle involvement in pediatric neuromuscular MRI. Signal-processing pipeline for per-muscle fat infiltration grading, with every finding traceable and validated by the doctor.

## Treball de l'equip

**[Pla de treball vigent · Segona ronda](docs/pla_treball_ronda_2.md)** · Tasques de Joan, Pol, Jaume i Jordi, dependències, ordre d'integració i proves d'acceptació.

## Instal·lació i proves

Cal Python 3.11 o posterior (recomanat 3.12).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    ·    Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps .
python -m pytest
```

- `requirements.txt` fixa les dependències d'execució. `requirements-dev.txt` afegeix les eines de prova.
- [Ronda 2 de Jordi, contractes C2 i C3 i instal·lació sense xarxa](docs/r4_ronda_2.md).
- `python -m pytest` funciona des de l'arrel o des de qualsevol carpeta passant-li la ruta dels tests
  (`python -m pytest C:\ruta\MuscleDecode\tests`).
- La interfície s'obre amb `python -m muscledecode.ui.main --demo`. Als servidors sense pantalla (CI), Qt va amb
  `QT_QPA_PLATFORM=offscreen`.
- Les proves fan servir **només fantomes sintètics**. Mai poseu dades clíniques reals al repositori.
- GitHub Actions executa les proves a Linux i Windows a cada PR (`.github/workflows/tests.yml`).

## Segmentar cuixes sense contorns experts

Per provar el pla B amb una cuixa sintètica en memòria, executeu
`python -m muscledecode.ui.main --demo-compartiments`. Obriu `sintetic_07`
i premeu **Analitzar**. Si totes les estacions T1 estan identificades com a cuixa,
es calcula la proposta automàticament després del control de qualitat.

En un estudi DICOM sense contorns i amb l'estació desconeguda, obriu **Analitzar**
i visualitzeu `fusio_T1` o `n4_T1`. Seleccioneu només la zona de cuixa.

1. Desplaceu el visor a un extrem de la cuixa i premeu **Marcar inici**.
2. Aneu a l'altre extrem i premeu **Marcar final**. S'inclouen els dos extrems en qualsevol ordre.
3. Premeu **Segmentar cuixes**. Reviseu els contorns, el rang processat i els talls amb omissions.
   Podeu ajustar els límits i repetir el càlcul. El càlcul fa servir N4 quan està disponible.

El visor mostra les àrees estimades en mm² per tall dels compartiments anterior, medial i
posterior de cada costat. Un guió indica que falta el contorn. Les caselles permeten amagar-lo.
El resultat continua sent **parcial**. Aquestes propostes requereixen revisió i poden incloure
greix intermuscular. Queden fora dels graus per múscul, de les troballes i de l'informe.
Es conserven en memòria fins a la reanàlisi, el canvi o el tancament de l'estudi.
Vegeu [mètode i limitacions del pla B](docs/r2_segmentacio.md).
