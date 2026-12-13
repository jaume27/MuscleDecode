<p align="center">
  <img src="docs/imatges/muscledecode.png" alt="" width="76">
</p>

<h1 align="center">MuscleDecode</h1>

<p align="center">
  <strong>Revisió de ressonàncies musculars en malalties neuromusculars pediàtriques</strong><br>
  Prototip de recerca · Hackató Vall d’Hebron i UPC · Aplicació d’escriptori
</p>

<p align="center">
  <a href="#inici">Instal·lació</a> ·
  <a href="#demo">Demo guiada</a> ·
  <a href="#expert">Mode expert</a> ·
  <a href="#dicom">DICOM</a> ·
  <a href="#musclemap">MuscleMap</a> ·
  <a href="#ajuda">Ajuda</a> ·
  <a href="#desenvolupament">Desenvolupament</a>
</p>

![Estudi sintètic 02 amb contorns musculars de les dues cuixes, taula de resultats i gràfica de greix T1 per tall](docs/imatges/estudi.png)

**MuscleDecode** permet obrir un estudi de ressonància magnètica (RM), comparar la cuixa dreta i l’esquerra i tornar al tall d’imatge que sustenta cada troballa. El revisor pot comprovar els contorns, decidir quines propostes accepta i generar un informe PDF.

El processament es fa a l’ordinador, sense enviar les imatges a cap servidor. **Pots provar el recorregut fins al PDF amb els casos sintètics inclosos**, sense fitxers DICOM, GPU ni pesos de cap model.

> [!IMPORTANT]
> És un prototip de recerca sense validació clínica. Les mesures i els contorns automàtics requereixen revisió. L’aplicació no emet diagnòstics. Totes les captures d’aquest document mostren dades sintètiques.

<a id="inici"></a>

## Instal·lació

| Què tens? | Per on començar |
| --- | --- |
| El paquet portable de Windows x64 | Extreu-lo i obre `MuscleDecode Demo.exe`. Ja inclou Python, les biblioteques i MuscleMap per a CPU. |
| El codi de GitHub | Segueix els passos per a [Windows](#windows) o [Linux i macOS](#unix). La instal·lació base inclou els quatre casos de demostració. |
| Un equip sense accés a Internet | Prepara el paquet en un altre equip compatible amb la [guia d’instal·lació sense xarxa](docs/r4_ronda_2.md). |

### Paquet portable de Windows

Si l’equip t’ha facilitat `MuscleDecode_Portable.zip`, extreu **tota la carpeta** en una ruta curta, per exemple `C:\MuscleDecode`. Mantén els dos executables al costat de les carpetes `app` i `runtime`.

- **`MuscleDecode Demo.exe`** obre el selector amb els exemples sintètics.
- **`MuscleDecode.exe`** obre la pantalla per triar una carpeta DICOM.

El ZIP de **Code → Download ZIP** de GitHub conté el codi font. Els executables i els pesos es distribueixen per separat. La [guia de Windows](docs/demo_windows.md) explica com comprovar i reconstruir el portable.

### Instal·lació des del codi

Cal **Python 3.11 o posterior**. Les proves de GitHub fan servir Python 3.12. La primera instal·lació necessita accés als paquets de Python. Un cop preparat l’entorn, l’anàlisi funciona localment.

Si tens Git, descarrega el projecte amb aquestes ordres. Si ja n’has extret el codi, obre un terminal a la carpeta que conté `pyproject.toml`.

```bash
git clone https://github.com/jaume27/MuscleDecode.git
cd MuscleDecode
```

<a id="windows"></a>

#### Windows · PowerShell

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\.venv\Scripts\python.exe -m muscledecode.ui.main --demo --demo-compartiments
```

Si tens Python 3.12, canvia `py -3.11` per `py -3.12`. Per tornar a obrir l’aplicació només cal repetir l’última ordre.

<a id="unix"></a>

#### Linux i macOS · Terminal

```bash
python3 -m venv .venv
.venv/bin/python -m pip install .
.venv/bin/python -m muscledecode.ui.main --demo --demo-compartiments
```

<details>
<summary>Biblioteques de Qt a Ubuntu</summary>

Si el visor no arrenca per manca de biblioteques gràfiques, aquestes són les dependències de sistema que instal·la la [integració contínua](.github/workflows/tests.yml).

```bash
sudo apt-get update
sudo apt-get install -y libegl1 libgl1 libxkbcommon0 libdbus-1-3
```

</details>

<a id="demo"></a>

## Primera demo en dos minuts

![Pantalla inicial amb el selector de carpeta DICOM i els quatre casos sintètics](docs/imatges/inici.png)

1. **Obre «Músculs · 02».** L’anàlisi comença automàticament. Aquest cas té vuit músculs amb contorns als dos costats. Per provar la validació pots fer servir les inicials de prova `JM`.
2. **Tria «Vast lateral» a la taula.** El visor destaca el múscul. Mou la roda per recórrer els talls o clica un punt de la gràfica per anar-hi directament. «Mostra-ho tot» recupera els altres contorns.
3. **Activa «Mapa de greix».** Compara la imatge amb els percentatges de la taula i amb la corba de cada costat. La gràfica resumeix totes les regions de cada costat al tall, fins i tot si n’has seleccionat només una.
4. **Entra a «Mode expert» → «Troballes».** Escriu `greix`, selecciona una proposta i comprova a quin tall correspon. Pots acceptar-la, rebutjar-la o marcar-la com a no avaluable.
5. **Torna a l’estudi.** Després de revisar la imatge i els contorns, marca la casella de revisió i prem **«Valida i desa el PDF»**. La confirmació en bloc accepta les propostes pendents amb les inicials del revisor. Tria on vols desar l’informe.
6. **Prem «Nou pacient» i obre «Compartiments · 07».** Aquest cas mostra què passa quan falten contorns individuals. Compara’n el resultat amb l’exemple anterior.

### Com llegir els resultats

![Mapa de probabilitat de greix amb la taula bilateral i el perfil per tall](docs/imatges/mapa-greix.png)

| Indicador | Què representa |
| --- | --- |
| **Mapa de greix** | Probabilitat estimada de greix per vòxel en T1, de 0 a 1. |
| **Greix D / Greix E** | Percentatge de l’àrea de la regió classificat com a greix en T1. És una estimació diferent de la fracció de greix per densitat protònica (PDFF). |
| **D − E** | Diferència en punts percentuals. Per exemple, un 30 % a la dreta i un 25 % a l’esquerra donen **+5 punts**. |
| **Grau** | Escala interna equivalent a Mercuri, de 0 a 5, quan es pot estimar. |
| **Àrea i volum** | Àrea en mm² i volum en cm³. La cobertura dels talls pot limitar el càlcul del volum. |
| **n/a · — · 0** | `n/a` indica que no es pot avaluar, `—` que falta la dada i `0` que s’ha obtingut un zero. Passa el cursor per la cel·la per consultar-ne el motiu quan estigui disponible. |

<a id="expert"></a>

## Mode expert

![Mode expert amb una cerca de greix, les troballes filtrades i el tall de la proposta seleccionada](docs/imatges/mode-expert.png)

Al **Visor**, tria una sèrie a l’esquerra i revisa la imatge al centre. Pots sincronitzar fins a quatre vistes. El panell dret agrupa la informació en quatre pestanyes.

| Pestanya | Què hi pots fer |
| --- | --- |
| **Músculs** | Mostrar o amagar contorns individuals, tot un costat o tots dos. |
| **Troballes** | Cercar per múscul, costat o mesura, filtrar per estat i saltar al tall associat. «Selecciona pendents visibles» respecta els filtres. «Detall tècnic» mostra l’origen i els camps de suport. |
| **Compartiments** | Consultar la cobertura i les mesures de cada regió, corregir contorns i revisar o reobrir decisions. |
| **Anàlisi** | Veure quines etapes s’han completat, consultar avisos i mesures disponibles o copiar el registre tècnic. |

**Dreceres del visor** · `W` finestra i nivell · `P` desplaçament · `Z` zoom · `M` distància en mm · `R` vista inicial · `1`, `2`, `4` nombre de vistes.

<details>
<summary><strong>Empremta muscular</strong> · Comparar els graus dels dos costats</summary>

La pestanya **Empremta** agrupa els resultats per múscul i costat. Fes doble clic en una cel·la amb evidència per anar al tall corresponent. El botó **Graus experts…** permet carregar un CSV amb el [format provisional de graus experts](docs/r1_app.md). Comprova que el fitxer correspon a l’estudi obert.

![Empremta amb graus i percentatges de greix T1 per múscul i costat](docs/imatges/empremta.png)

</details>

<details>
<summary><strong>Informe</strong> · Veure el resum després de la revisió</summary>

Si queden decisions pendents, la pestanya **Informe** et porta a les troballes o als compartiments que falten. Quan la revisió està completa i l’exportació està autoritzada, pots triar **Desar informe PDF…**.

![Vista prèvia de l’informe del cas sintètic 02 amb les 84 propostes revisades](docs/imatges/informe.png)

</details>

<a id="dicom"></a>

## Treballar amb una carpeta DICOM

Obre **Tria la carpeta DICOM** o arrossega a la finestra la carpeta d’un sol estudi autoritzat. L’aplicació també llegeix les subcarpetes. Agrupa les sèries, fusiona les estacions T1 compatibles, comprova la qualitat i aplica la correcció d’intensitat N4 quan és possible.

| Contorns disponibles | Resultat que pots revisar |
| --- | --- |
| Contorns individuals aportats amb l’estudi | Mesures per múscul, comparació bilateral, graus i troballes segons les dades disponibles. |
| Sense contorns individuals i amb MuscleMap configurat | En estudis no sintètics, el model local intenta proposar contorns per múscul. Revisa la cobertura i els costats abans de validar. |
| Sense contorns individuals útils | Si hi ha una T1 apta, es poden mesurar els compartiments anterior, medial i posterior de cada cuixa. |

### Quan cal marcar la cuixa?

Si totes les estacions T1 corresponen a la cuixa, el programa fa servir l’interval complet. Si l’estudi també inclou altres zones, intenta localitzar la cuixa. **Pots corregir la proposta o delimitar-la manualment** quan no hi ha prou informació.

1. Recorre els talls i prem **Aquí comença la cuixa** i **Aquí acaba la cuixa** als dos extrems. L’interval inclou tots dos talls.
2. Prem **Mesurar la cuixa**. Al mode expert, els controls equivalents són **Marcar inici**, **Marcar final** i **Segmentar cuixes** sobre `fusio_T1` o `n4_T1`.
3. Obre **Compartiments → Mesures**. Comprova els talls vàlids, les omissions i les diferències entre costats. A **Contorns** pots corregir la proposta abans de revisar-la.

![Cas sintètic 07 amb els sis compartiments de la cuixa i les mesures de la regió anterior dreta](docs/imatges/compartiments.png)

En aquest exemple, **12/14** indica que hi ha mesures vàlides en 12 dels 14 talls. L’àrea màxima està disponible, però el volum queda sense avaluar perquè falten contorns. L’anàlisi muscular pot constar com a **parcial** i, alhora, permetre un informe de compartiments revisats. Aquests inclouen greix intermuscular i no s’han de comparar directament amb músculs individuals.

> [!NOTE]
> **Privacitat i exportació.** Els estudis es processen en memòria. En tancar l’estudi es buida la sessió. Els PDF que hagis desat continuen a la ubicació triada. Les inicials identifiquen la revisió, però no autentiquen l’usuari. La [configuració per defecte](config/default.yaml) permet exportar casos sintètics i manté desactivada l’exportació de casos reals fins que l’organització l’autoritzi. Mantén dades, informes, pesos i configuracions locals fora del repositori.

<a id="musclemap"></a>

## MuscleMap opcional

La demo sintètica utilitza els contorns coneguts o la via de compartiments. Per tant, veure **«Sense MuscleMap»** en una instal·lació base és normal. La versió portable preparada amb el model ja inclou els fitxers i les dependències.

<details>
<summary><strong>Configurar MuscleMap des del codi font</strong></summary>

En les ordres següents, substitueix `python` per `.\.venv\Scripts\python.exe` a Windows o `.venv/bin/python` a Linux i macOS.

**1. Instal·la les dependències opcionals** al mateix entorn que MuscleDecode.

```bash
python -m pip install torch "monai>=1.4"
```

**2. Prepara els pesos.** Col·loca els dos fitxers del [model de cos sencer de MuscleMap 1.4](https://doi.org/10.5281/zenodo.21929873) a la carpeta `MuscleMap` del teu directori d’usuari.

- `contrast_agnostic_wholebody_model.pth`
- `contrast_agnostic_wholebody_model.json`

Compara els SHA-256 amb els valors de referència del [constructor del paquet](tools/windows/build_portable.py). A PowerShell pots executar `Get-FileHash "$HOME\MuscleMap\contrast_agnostic_wholebody_model.*" -Algorithm SHA256`.

**3. Crea el fitxer local** `MuscleMap/muscledecode_local.yaml` al teu directori d’usuari. El hash següent correspon al fitxer de pesos de la versió indicada.

```yaml
musclemap:
  model: "~/MuscleMap/contrast_agnostic_wholebody_model.pth"
  sha256: "45dfa2843d2e0b1fd842152d6a79bfd4bcb90899c076ceb6346c59da9a79a16c"
  dispositiu: auto

quantificacio:
  focus_min_mm2: "pendent"
```

El valor `"pendent"` permet estimar la proporció de greix T1 sense aplicar un llindar de focus encara no calibrat. En estudis no sintètics, ometre la clau pot deixar pendent tota l’etapa de mesures per múscul. Els casos de demostració tenen una configuració independent.

**4. Obre l’aplicació** amb el fitxer local. Aquesta ordre funciona a PowerShell i a terminals de Linux i macOS amb el Python de l’entorn.

```bash
python -m muscledecode.ui.main --config "$HOME/MuscleMap/muscledecode_local.yaml"
```

Comprova l’indicador de la pantalla inicial. L’opció `auto` fa servir CUDA o MPS si estan disponibles i, altrament, la CPU. El càlcul pot trigar uns minuts. L’aplicació no descarrega pesos durant l’anàlisi. Pots tornar a executar la segmentació amb **Segmentar músculs (MuscleMap)** quan el botó estigui disponible.

[Detalls i limitacions del model](docs/r2_viabilitat_segmentacio.md) · [Quantificació i llindars](muscledecode/processing/quantification/README.md)

</details>

<a id="ajuda"></a>

## Preguntes freqüents

| Què passa? | Què cal comprovar? |
| --- | --- |
| No veig els casos de prova. | Obre `MuscleDecode Demo.exe` o inicia el visor amb `--demo --demo-compartiments`. |
| No apareix cap múscul individual. | Revisa la font dels contorns a la capçalera. Passa el cursor per l’indicador de MuscleMap i consulta **Anàlisi → Avisos**. Si només hi ha compartiments, no hi haurà graus per múscul. |
| L’anàlisi queda parcial. | Selecciona l’etapa pendent a **Anàlisi → Procés**. Consulta **Mesures** per saber què és avaluable i **Registre** per al detall tècnic. |
| No puc desar el PDF. | Comprova les inicials, la casella de revisió, les propostes pendents i si l’exportació està autoritzada per a aquest estudi. Revisa també si hi ha resultats suficients per generar l’informe. |
| Falten dades a les capçaleres DICOM. | Consulta els [efectes de l’anonimització](docs/dades_reals_anonimitzades.md). Un gruix desconegut, per exemple, pot impedir avaluar la topografia. |

<a id="desenvolupament"></a>

## Desenvolupament i proves

Des de l’arrel del projecte, utilitza `.\.venv\Scripts\python.exe` a Windows o `.venv/bin/python` a Linux i macOS en lloc de `python` si no has activat l’entorn virtual.

```bash
python -m pip install -r requirements-dev.txt
python -m pip install --no-deps .
python -m pytest -q
```

Per comprovar només la interfície, executa `python -m pytest -q tests/unit/ui`. En entorns sense pantalla, defineix `QT_QPA_PLATFORM=offscreen`. [GitHub Actions](.github/workflows/tests.yml) executa les proves a Linux i Windows en cada petició de fusió i cada publicació a `main`.

<details>
<summary>Opcions de la línia d’ordres</summary>

Afegeix les opcions després de `python -m muscledecode.ui.main`. Amb `--help` pots consultar la llista completa.

| Argument | Funció |
| --- | --- |
| Sense arguments | Obre la pantalla d’inici. |
| `"ruta/a/estudi"` | Obre directament un estudi DICOM. |
| `--root "ruta/a/estudis"` | Llista un estudi per subcarpeta amb pseudònims. |
| `--demo` | Afegeix els casos musculars 00, 01 i 02. |
| `--demo-compartiments` | Afegeix el cas 07 sense contorns individuals. |
| `--config "ruta/local.yaml"` | Aplica una configuració local sobre els valors per defecte. |
| `--usuari JM` | Defineix el codi del revisor per a l’auditoria de la sessió. |

</details>

### Mapa del projecte

| Capa | Codi i documentació |
| --- | --- |
| Entrada i geometria | [Lectura DICOM](muscledecode/io/) · [Fusió d’estacions i qualitat](docs/r2_fusio_estacions_qc.md) · [Correcció N4](docs/r2_n4.md) |
| Segmentació i mesures | [Processament](muscledecode/processing/) · [Localització de la cuixa](docs/r2_localitzacio_cuixa.md) · [Compartiments](docs/r2_segmentacio.md) · [Observacions i escales](docs/r3_observacions_i_escales.md) |
| Dades i informes | [Models i esquemes](muscledecode/model/) · [Regles i plantilles](muscledecode/domain/) · [Dixon i STIR](docs/ja18_dixon_stir.md) |
| Aplicació | [Casos d’ús](muscledecode/app/) · [Interfície Qt](muscledecode/ui/) · [Configuració](config/default.yaml) |
| Verificació | [Proves](tests/) · [Generadors sintètics](tools/synthetic/) · [Eines de Windows](tools/windows/) |

### Equip

- **Joan** · plataforma, lectura DICOM i visor
- **Pol** · processament d’imatge, qualitat i segmentació
- **Jaume** · quantificació, asimetries i visualització
- **Jordi** · models de dades, revisió i informes

[Pla de treball de l’equip](docs/pla_treball_ronda_2.md) · [Documentació tècnica](docs/) · [Torna a la instal·lació](#inici)
