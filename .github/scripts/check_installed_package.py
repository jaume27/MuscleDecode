"""Comprova els recursos del paquet instal·lat (JR-15). Complementa ``tests/installed_smoke.py``.

Ús, des d'una carpeta **fora** de l'arbre font i amb el paquet instal·lat::

    python -I <repo>/.github/scripts/check_installed_package.py --require-installed

Comprovacions:

1. **Recursos del paquet** amb ``importlib.resources``: esquema JSON, YAML de regles, plantilles i
   ``config/default.yaml`` (empaquetat com a ``muscledecode._defaults``). Es llegeixen i s'analitzen
   en memòria i es carreguen amb les funcions reals (``load_schema``, ``load_default_rules``,
   ``load_config``).
2. **Descodificadors DICOM**: el connector ``libjpeg`` de pylibjpeg està registrat i pydicom el
   fa servir per descodificar en memòria un flux JPEG Lossless SV1 sintètic de 4 × 4 i 12 bits.
3. **Connectors de plataforma de Qt**: PySide6 porta la carpeta ``platforms`` amb el connector
   del sistema i ``offscreen``. Es comprova sense importar Qt (el codi de R4 no importa Qt).

Res s'escriu al disc. Surt amb codi 1 i la llista d'errors si alguna comprovació falla.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from importlib import metadata, resources
from pathlib import Path
from typing import Callable

# Flux JPEG Lossless SV1 (ITU T.81 annex H, SOF3, predictor 1) de la imatge _JPEG_ESPERAT, generat
# amb el codificador sintètic de tests/unit/io/dicom_factory.py. Cap dada real.
_JPEG_LL_HEX = (
    "ffd8ffc3000b0c0004000401011100ffc400240000000000110000000000000000000000000102030405060708"
    "090a0b0c0d0e0f10ffda000801010001000063ff00861b3ff4f90f90f90f919f36c00067ff00b0001800e78c"
    "aaf1915fffd9"
)
_JPEG_ESPERAT = [[0, 1, 2, 4095], [100, 200, 300, 400], [4095, 0, 4095, 0], [7, 77, 777, 3000]]

# Recursos que el paquet ha de portar: (paquet, ruta relativa dins el paquet).
RECURSOS: tuple[tuple[str, str], ...] = (
    ("muscledecode.model", "schema/fingerprint.schema.json"),
    ("muscledecode.model", "schema/compartiments.schema.json"),
    ("muscledecode.domain.report", "templates/compartiments.j2"),
    ("muscledecode.domain.report", "templates/compartiments.html.j2"),
    ("muscledecode.domain.knowledge", "data/regles_signes_i_escales.yaml"),
    ("muscledecode.domain.report", "templates/informe.j2"),
    ("muscledecode.domain.report", "templates/informe.html.j2"),
    ("muscledecode._defaults", "default.yaml"),
)

# Connector de plataforma de Qt propi de cada sistema (prefix del nom del fitxer).
_PLATAFORMA_QT: dict[str, str] = {"win32": "qwindows", "linux": "libqxcb", "darwin": "libqcocoa"}


def _llegeix(paquet: str, ruta: str) -> bytes:
    recurs = resources.files(paquet)
    for part in ruta.split("/"):
        recurs = recurs.joinpath(part)
    if not recurs.is_file():
        raise FileNotFoundError(f"{paquet}:{ruta} no és al paquet")
    dades = recurs.read_bytes()
    if not dades:
        raise ValueError(f"{paquet}:{ruta} és buit")
    return dades


def comprova_recursos() -> list[str]:
    """Llegeix i analitza cada recurs i el carrega amb la funció de producció."""
    import yaml

    from muscledecode.app.config import DEFAULT_CONFIG_PATH, load_config
    from muscledecode.domain.knowledge.rules import load_default_rules
    from muscledecode.domain.report.templates_io import read_template
    from muscledecode.model.validate import load_schema
    from muscledecode.model.validate_compartments import load_example
    from muscledecode.processing.compartment_assessment import assess_po12
    from muscledecode.processing.qc import QCCompartiments
    from muscledecode.domain.review.compartments import CompartmentReview
    from muscledecode.domain.report.compartments import build_compartment_report
    from muscledecode.model.types import ReviewDecision

    for sample in ("sis_regions", "un_costat"):
        data = assess_po12(load_example(sample), QCCompartiments([], True))
        review = CompartmentReview("sintetic", data)
        for item in data.items:
            if item.valor is not None:
                raise RuntimeError("l'orientació invàlida no ha bloquejat la mesura")
            review.apply(ReviewDecision(item.key, "no_avaluable", motiu="Orientació"), "prova")
        doc = build_compartment_report(review, data)
        if not doc.partial or not all("Sense mesures acceptades" in t for t in (doc.text, doc.html)):
            raise RuntimeError("informe parcial de compartiments incorrecte")

    fets: list[str] = []
    for paquet, ruta in RECURSOS:
        dades = _llegeix(paquet, ruta)
        if ruta.endswith(".json"):
            json.loads(dades)
        elif ruta.endswith(".yaml"):
            if not isinstance(yaml.safe_load(dades), dict):
                raise ValueError(f"{paquet}:{ruta} no és un diccionari YAML")
        fets.append(f"{paquet}:{ruta}")
    # Un paquet d'espai de noms pot donar un MultiplexedPath, no una ruta del sistema.
    import muscledecode
    expected = Path(muscledecode.__file__).resolve().parent / "_defaults" / "default.yaml"
    if DEFAULT_CONFIG_PATH.resolve() != expected or expected.read_bytes() != _llegeix("muscledecode._defaults", "default.yaml"):
        raise RuntimeError("DEFAULT_CONFIG_PATH no apunta a la configuració empaquetada")
    if not load_config().sha256:
        raise RuntimeError("load_config no ha retornat cap hash")
    if not load_default_rules():
        raise RuntimeError("load_default_rules no ha retornat cap regla")
    if not load_schema():
        raise RuntimeError("load_schema ha retornat un esquema buit")
    if not (read_template("informe.j2") and read_template("informe.html.j2")):
        raise RuntimeError("read_template no troba les plantilles")
    return fets


def comprova_descodificadors() -> list[str]:
    """Connector pylibjpeg registrat i descodificació real d'un JPEG Lossless SV1 en memòria."""
    import numpy as np
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.encaps import encapsulate
    from pydicom.pixels.decoders import JPEGLosslessSV1Decoder
    from pydicom.uid import JPEGLosslessSV1, MRImageStorage, generate_uid

    noms = {e.name for e in metadata.entry_points(group="pylibjpeg.pixel_data_decoders")}
    if JPEGLosslessSV1 not in noms:
        raise RuntimeError("pylibjpeg-libjpeg no registra el descodificador JPEG Lossless SV1")
    if not JPEGLosslessSV1Decoder.is_available or "pylibjpeg" not in JPEGLosslessSV1Decoder.available_plugins:
        raise RuntimeError("pydicom no troba el connector pylibjpeg per a JPEG Lossless SV1")

    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = MRImageStorage
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = JPEGLosslessSV1
    ds = Dataset()
    ds.file_meta = meta
    ds.Rows, ds.Columns = 4, 4
    ds.SamplesPerPixel = 1
    ds.PhotometricInterpretation = "MONOCHROME2"
    ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 12, 11, 0
    ds.PixelData = encapsulate([bytes.fromhex(_JPEG_LL_HEX)])
    arr = ds.pixel_array
    if not np.array_equal(arr, np.asarray(_JPEG_ESPERAT)):
        raise RuntimeError("la descodificació JPEG Lossless no reprodueix la imatge sintètica")
    return [f"pylibjpeg-libjpeg {metadata.version('pylibjpeg-libjpeg')}: JPEG Lossless SV1 descodificat"]


def comprova_qt() -> list[str]:
    """Carpeta ``platforms`` de PySide6 amb el connector del sistema i ``offscreen`` (sense importar Qt)."""
    spec = importlib.util.find_spec("PySide6")
    if spec is None or not spec.submodule_search_locations:
        raise RuntimeError("PySide6 no està instal·lat")
    arrel = Path(next(iter(spec.submodule_search_locations)))
    fitxers = [p.name.lower() for p in arrel.rglob("*") if p.is_file() and p.parent.name == "platforms"]
    propi = _PLATAFORMA_QT.get(sys.platform)
    necessaris = ["qoffscreen" if sys.platform == "win32" else "libqoffscreen"] + ([propi] if propi else [])
    falten = [n for n in necessaris if not any(f.startswith(n) for f in fitxers)]
    if falten:
        raise RuntimeError(f"falten connectors de plataforma de Qt: {falten}")
    return [f"PySide6 {metadata.version('PySide6-Essentials')}: {', '.join(necessaris)}"]


def comprova_instal_lat() -> list[str]:
    """El paquet importat ve de ``site-packages`` i no de l'arbre font."""
    import muscledecode

    origen = Path(muscledecode.__file__).resolve()
    if not any(p.name in ("site-packages", "dist-packages") for p in origen.parents):
        raise RuntimeError("muscledecode no s'importa des del paquet instal·lat")
    return [f"muscledecode {metadata.version('muscledecode')} instal·lat"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--require-installed", action="store_true",
                    help="falla si muscledecode s'importa des de l'arbre font")
    args = ap.parse_args(argv)
    passos: list[tuple[str, Callable[[], list[str]]]] = [
        ("recursos", comprova_recursos), ("descodificadors DICOM", comprova_descodificadors),
        ("connectors Qt", comprova_qt),
    ]
    if args.require_installed:
        passos.insert(0, ("instal·lació", comprova_instal_lat))
    errors: list[str] = []
    for nom, pas in passos:
        try:
            for linia in pas():
                print(f"OK  {nom}: {linia}")
        except Exception as exc:  # noqa: BLE001 — es recull i es mostra cada fallada
            errors.append(f"{nom}: {type(exc).__name__}: {exc}")
    for e in errors:
        print(f"ERROR  {e}", file=sys.stderr)
    print("Paquet complet" if not errors else f"{len(errors)} comprovacions fallides")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
