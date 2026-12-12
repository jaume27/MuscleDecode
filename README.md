# MuscleDecode
MuscleDecode hackathon prototype (Vall d'Hebron · UPC): a clinician-in-the-loop tool to describe muscle involvement in pediatric neuromuscular MRI. Signal-processing pipeline for per-muscle fat infiltration grading, with every finding traceable and validated by the doctor.

## Instal·lació i proves

Cal Python 3.11 o posterior (recomanat 3.12).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    ·    Linux/macOS: source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip install --no-deps .
python -m pytest
```

- `requirements.txt` és la llista única de dependències; `pyproject.toml` la reutilitza.
- `python -m pytest` funciona des de l'arrel o des de qualsevol carpeta passant-li la ruta dels tests
  (`python -m pytest C:\ruta\MuscleDecode\tests`).
- La interfície s'obre amb `python -m muscledecode.ui.main --demo`. Als servidors sense pantalla (CI), Qt va amb
  `QT_QPA_PLATFORM=offscreen`.
- Les proves fan servir **només fantomes sintètics**. Mai poseu dades clíniques reals al repositori.
- GitHub Actions executa les proves a Linux i Windows a cada PR (`.github/workflows/tests.yml`).
