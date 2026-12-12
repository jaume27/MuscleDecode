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

## Segmentar músculs amb MuscleMap (opcional)

Si l'estudi no porta contorns experts, MuscleMap pot proposar el contorn de cada múscul de la cuixa. Després,
l'anàlisi continua igual: graus, empremta, troballes i informe. És la resposta de treball a Q3 i Q4
([PO-14](docs/r2_viabilitat_segmentacio.md)): un model local, a la CPU, que mai es descarrega en execució.

1. Instal·leu les dependències opcionals: `python -m pip install torch "monai>=1.4"`.
2. L'organització posa els dos fitxers del model de cos sencer de MuscleMap a la mateixa carpeta:
   `contrast_agnostic_wholebody_model.pth` i `.json`.
3. Anoteu-ne el SHA-256 (`shasum -a 256 …pth`) i creeu un fitxer de configuració **local, fora del repositori**
   (p. ex. `~/MuscleMap/muscledecode_local.yaml`). Hi va només la secció que canvia; la resta surt de
   `config/default.yaml`:

   ```yaml
   musclemap:
     model: /ruta/a/contrast_agnostic_wholebody_model.pth
     sha256: <SHA-256 del .pth>
   ```

   Obriu l'aplicació amb `python -m muscledecode.ui.main --demo-compartiments --config ~/MuscleMap/muscledecode_local.yaml`.
   No poseu mai aquesta ruta a `config/default.yaml` ni a Git.
4. Obriu l'estudi i premeu **Segmentar músculs (MuscleMap)**. El botó diu «MuscleMap treballant…» i la barra
   d'estat mostra per quin tall va. Amb `dispositiu: auto` fa servir la GPU (CUDA o la del Mac) si n'hi ha.
   A la CPU, una cuixa real pot trigar uns quants minuts.

**Troballes en estudis no sintètics (Q2).** Sense `quantificacio.focus_min_mm2`, l'anàlisi queda pendent al
pas `observacions` i no surt cap troballa. Q2 no té cap valor aprovat, i per això `config/default.yaml` no en
porta. Per provar el prototip, el valor es pot fixar al fitxer local:

```yaml
quantificacio:
  focus_min_mm2: 10.0   # PROPOSTA de prototip, no validada
```

Els estudis sintètics continuen fent servir `demo.focus_min_mm2`.

Els contorns surten com a `font: preentrenat` i amb revisió requerida, i les troballes, com a proposades.
**Analitzar** torna a la ruta habitual. Si el model no hi és, el botó queda desactivat i en diu el motiu.
