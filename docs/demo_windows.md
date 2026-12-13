# MuscleDecode · Guia de demostració per a Windows x64

Extreu la carpeta sencera en una ruta curta, per exemple C:\MuscleDecode. Mantén els executables al costat de les carpetes app i runtime. Aquesta versió portable inclou Python, les biblioteques i MuscleMap per CPU. Funciona localment. Els executables de la demo no tenen signatura digital.

## Demostració en uns dos minuts

1. Obre «MuscleDecode Demo.exe» i introdueix les inicials de prova JM. Tria «Músculs · 02». Explica que és un estudi sintètic amb contorns coneguts. La demo sintètica no aplica MuscleMap automàticament.
2. Amb la roda, recorre els talls. Selecciona «Vast lateral» a la taula per destacar-lo. «Mostra-ho tot» recupera els contorns. «Vista inicial» restaura també el zoom i el contrast.
3. Activa «Mapa de greix». El color representa la probabilitat estimada de greix de cada vòxel en T1. La taula mostra la proporció d’àrea classificada com a greix. No equival a PDFF. La diferència D − E s’expressa en punts percentuals. Un grau n/a queda sense avaluar.
4. Clica la gràfica per saltar de tall. La gràfica resumeix totes les regions de cada costat al tall, encara que hagis seleccionat un sol múscul. La mitjana de la taula resumeix les regions de l’interval complet.
5. Entra al mode expert per veure les propostes individuals. Torna a l’estudi. Després de revisar la imatge i els contorns, marca la casella, prem «Valida i desa el PDF» i confirma les propostes. Obre el PDF. La primera pàgina resumeix les mesures i la segona mostra les imatges.
6. Amb «Nou pacient», tria «Compartiments · 07» per mostrar l’alternativa quan falten contorns individuals. Els tres compartiments inclouen greix intermuscular. No comparis aquests percentatges amb els de cada múscul.

## Carpeta DICOM autoritzada

Obre «MuscleDecode.exe». Comprova l’indicador de MuscleMap, que informa de la presència dels fitxers i paquets. Arrossega una sola carpeta amb la sèrie T1. Sense contorns experts, la inferència local pot trigar uns minuts. Comprova a la capçalera quins contorns s’han obtingut. Si falten contorns, revisa «Mode expert» → «Anàlisi». Verifica sempre els costats i l’interval de cuixa.

Eina de recerca. El recompte de focus queda pendent de calibratge en estudis reals. L’exportació de dades reals està desactivada en aquest paquet. Fes servir només els estudis sintètics per a presentacions públiques.

## Comprovació i reconstrucció

Des de la carpeta portable, a PowerShell, executa `& '.\MuscleDecode Demo.exe' --check | Out-Null` i comprova `$LASTEXITCODE`. El valor 0 indica que s’han carregat l’entorn aïllat i el model i s’ha provat el recorregut sintètic sense connexions de xarxa de Python. La comprovació no certifica la precisió dels contorns.

Per reconstruir el paquet des de l’arrel del repositori, fes servir Windows x64 amb el compilador de .NET Framework 4 i un entorn dedicat de Python 3.11 amb requirements.txt, torch CPU, monai, nibabel i Pillow. Els dos fitxers del model MuscleMap 1.4 han de ser a la carpeta MuscleMap de l’usuari. La compilació parteix dels fitxers de l’aplicació de l’índex Git i requereix una destinació nova fora del repositori.

```powershell
& "$HOME\MuscleMap\venv-muscledecode\Scripts\python.exe" -B tools\windows\build_portable.py ..\MuscleDecode_Portable
```

El paquet conserva les versions de les biblioteques a runtime\versions.txt. Els pesos procedeixen de https://doi.org/10.5281/zenodo.21929873. Cap pes, informe ni fitxer de pacient s’ha de versionar al repositori.
