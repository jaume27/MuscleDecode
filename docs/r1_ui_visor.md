# R1 · Esquelet de `ui` i visor bàsic (`r1/ui-viewer`)

> Rol **R1 · Plataforma** (Joan). Seccions **7.1** (només `ui` importa Qt), **7.3** (pantalles), **9.1** (UI, workers) i **11.1** («`io.read_study` + visor bàsic; esquelet d'`app` i `ui`»). Apilada sobre `r1/app-skeleton`.
> Demo i tests amb dades sintètiques (fantoma de R3) i Qt en mode `offscreen`.

## 1. Visió general i objectiu

Primera versió de la interfície (PySide6 + pyqtgraph), amb dues de les quatre pantalles de 7.3:

- **Llista d'estudis**: només pseudònims, mai noms de carpeta.
- **Revisió**:
  - selector de volum (originals i fusionats);
  - visor de talls en mm amb finestra/nivell;
  - contorns per múscul, que es poden amagar;
  - lletres D/E/A/P calculades des de l'afí;
  - panell amb els passos de l'anàlisi, les capacitats i les incidències de QC.

Obrir i analitzar es fan en un **worker** (`QThreadPool`): el fil gràfic no es bloqueja mai. Tancar l'estudi o la finestra buida la `Session`.

```bash
python -m muscledecode.ui.main --demo            # 3 estudis sintètics en memòria
python -m muscledecode.ui.main --root CARPETA    # una subcarpeta DICOM per estudi (només lectura)
```

## 2. Flux

1. `StudyListView.openRequested` → `ReviewPresenter.open_study` → worker: `OpenStudy` → la `ui` omple el selector, la llista de músculs i el panell.
2. «Analitzar» → worker: `RunAnalysis`. El progrés arriba per l'`EventBus` des del fil del worker, i un pont Qt (`_Bridge`) el reemet com a senyal, que Qt lliura al fil gràfic. En acabar es mostra `fusio_T1` amb els contorns.
3. **Contorns:** només es pinten si la màscara és a la **mateixa graella** que el volum (mateixa forma i mateixa afí). Si no, no es pinten. La `ui` mai remostreja: això ho fa `app` amb `mask_to_geometry`.
4. **Convenció radiològica** (`ui/widgets/display.py`, sense Qt): la dreta del pacient a l'esquerra de la pantalla i l'anterior a dalt. Les inversions i les lletres surten de l'afí, mai de l'índex de la matriu. Un test comprova que els contorns «.D» queden a la meitat esquerra.
5. «Tancar estudi» → `CloseStudy` → la sessió i les vistes queden buides.

## 3. Arquitectura i fitxers

```text
muscledecode/ui/
  main.py                    punt d'entrada (--demo / --root)
  app_window.py              AppWindow: llista + revisió, barra d'estat i progrés; tancar = buidar sessió
  views/study_list.py        StudyListView
  views/review.py            ReviewView
  widgets/slice_viewer.py    SliceViewer (pyqtgraph: imatge, superposició RGBA, HistogramLUT)
  widgets/muscle_list.py     MuscleList (caselles)
  widgets/display.py         presentació sense Qt: screen_slice, orientation_labels, contour_overlay…
  presenters/review.py       ReviewPresenter (vistes ↔ casos d'ús; no calcula res d'anàlisi)
  workers/pool.py            Task / WorkerPool (QThreadPool + senyals)
tests/unit/ui/test_ui_display.py   6 tests (sense Qt)
tests/unit/ui/test_ui_window.py    5 tests (Qt offscreen; se salten si no hi ha PySide6)
tests/security/test_no_disk_writes.py  + la ui sencera sota l'audit hook (estudi sintètic i DICOM)
```

## 4. Ús

```bash
pip install PySide6 pyqtgraph pyyaml        # a més de les dependències d'io i processing
python -m muscledecode.ui.main --demo
python -m pytest tests/unit/ui tests/security -q
```

## 5. Limitacions i rendiment

- Falten la vista coronal de context, el panell de troballes, el heatmap bilateral, la vista d'informe i l'edició de contorns: depenen de peces de R2 (segmentació, edició) i de R4 (troballes, revisió, informe).
- Abans d'analitzar no es veuen contorns: les anotacions del fantoma són a la graella del volum complet i les estacions no. Després es veuen sobre `fusio_T1`.
- Les lletres D/E/A/P donen per fet que la imatge es mostra en el pla de l'array (axial a les dades). No hi ha reformatació.
- **Seguretat de Qt:** l'audit hook de Python no veu les escriptures que Qt fa des de C++. El test ho cobreix de manera parcial: comprova que HOME (on van caches i preferències) queda buit. No es fan servir `QSettings` ni diàlegs de fitxers natius, que guarden historial.
- Rendiment: obrir i analitzar l'estudi sintètic triga menys d'1 s, i canviar de tall és immediat (només es reorienta un tall).
