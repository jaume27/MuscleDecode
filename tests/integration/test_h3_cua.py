"""JR-3 · Test d'integració de la cua (contracte H3) sobre un fantoma. És l'exemple de JO-1.

Què fa (secció 3 de `docs/tasques_equip.md`, H1 → H2 → H3, amb les funcions reals de `main`):

    sessió després del QC (avui, `RunAnalysis`)
    → segmentació: `ExpertImportSegmenter` amb les màscares de la sessió
    → H1: Ĩ = `relative_intensity_t1(vol_T1_fusionat, seg.referencies)`        (doble, PO-3)
    → H2: `observacions_regions(rel, masks, focus_min_mm2=..., **opcions_gmm)`
    → H2 → H3: `[dataclasses.replace(obs, escales=escales_t1(obs.mesures, llindars)) ...]`
    → H3: `build_fingerprint(study, series, session.fused["T1"], qc, regions, None,
                             config.sha256, versions, referencies={...})`
          `attach_signs(fp, evaluate_signs(fp, load_default_rules()))`
          `findings_from_fingerprint(fp)`
    → revisió: `ReviewStateMachine` (acceptar, corregir + recalcular, rebutjar, no avaluable)
    → `build_report(fp, troballes_revisades)` → `render_report(informe, "html")` (bytes, en memòria)

Com copiar-lo (Joan, JO-1): `fingerprint_h3` és el bloc que va a `RunAnalysis` després del QC, i
`test_cadena_h3_completa_sobre_fantoma` mostra, pas a pas, què guarda la sessió i com es revisa.
Els altres tests comproven que la cadena falla en tancat, que és determinista i que no escriu
res al disc. Només fantomes (`tools.synthetic`); cap dada real.
"""

from __future__ import annotations

import copy
import dataclasses
import os
import textwrap
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from muscledecode.app.config import Config, load_config
from muscledecode.app.session import Session
from muscledecode.domain.grading import REFERENCIES as REF_GRADING
from muscledecode.domain.grading import Thresholds, escales_t1
from muscledecode.domain.knowledge import evaluate_signs, load_default_rules
from muscledecode.domain.report import ReportNotReadyError, build_report, findings_from_fingerprint, render_report
from muscledecode.domain.review import ReviewStateMachine
from muscledecode.model.types import AuditEntry, ImageVolume, MuscleMask, RegionObservation, ReviewDecision
from muscledecode.model.validate import FingerprintValidationError, validate_fingerprint
from muscledecode.processing.fingerprint import FingerprintBuildError, attach_signs, build_fingerprint
from muscledecode.processing.quantification.regions import REFERENCIES as REF_QUANT
from muscledecode.processing.quantification.regions import observacions_regions
from muscledecode.processing.segmentation import ExpertImportSegmenter

try:  # funciona amb `tests/integration/__init__.py` i sense (una altra branca hi afegeix fitxers)
    from ._fantoma_h3 import (FOCUS_MIN_MM2, POLITICA_D4, USUARI, VERSIONS, referencies_fantoma,
                              relative_intensity_t1, rellotge_fix, sessio_analitzada)
except ImportError:
    from _fantoma_h3 import (FOCUS_MIN_MM2, POLITICA_D4, USUARI, VERSIONS, referencies_fantoma,  # type: ignore[no-redef]
                             relative_intensity_t1, rellotge_fix, sessio_analitzada)

ARREL = Path(__file__).resolve().parents[2]
AQUI = Path(__file__).resolve().parent

# Troballes que el metge revisa de manera diferent al test principal (totes existeixen amb les dues
# polítiques de D4, perquè són mesures i no graus).
REGIO_CORREGIDA = "cuixa.adductor_major.D"
ID_CORREGIT = f"regions[{REGIO_CORREGIDA}].mesures.volum"
ID_REBUTJAT = "regions[cuixa.sartori.D].mesures.focus_max_mm2"
ID_NO_AVALUABLE = "regions[cuixa.semitendinos.E].mesures.n_focus"
TALL_ESBORRAT = 4   # el darrer tall on hi ha músculs al fantoma (TALLS_MUSCUL = (1, 5))


# =============================================================================================
# El bloc que va a `RunAnalysis` després del QC (H2 + H3)
# =============================================================================================


def fingerprint_h3(sessio: Session, rel: ImageVolume, masks: dict[str, MuscleMask], llindars: Thresholds,
                   config: Config) -> tuple[dict[str, Any], dict[str, RegionObservation]]:
    """Regions (H2) → escales → fingerprint validat amb signes (H3). Retorna `(fp, per_id)`.

    Falla en tancat: `FingerprintBuildError` (entrades, QC amb error d'orientació) o
    `FingerprintValidationError` (contracte). Si falla, no hi ha fingerprint ni informe.
    """
    # Paràmetres de la GMM (D1, R3), declarats a `config/default.yaml`.
    opcions_gmm = config.section("quantificacio_t1")

    # H2 · una RegionObservation per id_regio, amb les escales BUIDES (processing no crida domain).
    per_id = observacions_regions(rel, masks, focus_min_mm2=FOCUS_MIN_MM2, **opcions_gmm)

    # H2 → H3 · el diccionari es queda a la sessió; el fingerprint rep una LLISTA amb les escales.
    regions = [dataclasses.replace(obs, escales=escales_t1(obs.mesures, llindars)) for obs in per_id.values()]

    # H3 · Ruta B. `session.fused["T1"]` és el FusedVolume (estacions, buits, moviment), no el volum.
    # `referencies` és obligatori (C21): sense les cites de `criteri_ref`, la validació falla.
    fp = build_fingerprint(sessio.study, sessio.study.series, sessio.fused["T1"], sessio.qc, regions, None,
                           config.sha256, VERSIONS, referencies={**REF_QUANT, **REF_GRADING})
    fp = attach_signs(fp, evaluate_signs(fp, load_default_rules()))
    return fp, per_id


def _llindars(politica: str) -> Thresholds:
    # TODO(pendent): D4. Quan `config/default.yaml` tingui la secció `grading`, serà
    # `Thresholds.des_de_config(config.section("grading"))`.
    return Thresholds.des_de_config({"politica_no_calibrat": politica})


def _segmenta_i_rel(sessio: Session) -> ImageVolume:
    """Segmentació experta + Ĩ (els dos passos d'abans de H2). Deixa les màscares a la sessió."""
    refs, geometria_refs = referencies_fantoma()                       # TODO(pendent): PO-2
    seg = ExpertImportSegmenter().segment(sessio.fused["T1"].volume, {
        "anotacions": dict(sessio.masks), "referencies": refs, "geometria_referencies": geometria_refs})
    sessio.masks.clear()
    sessio.masks.update(seg.masks)
    return relative_intensity_t1(sessio.fused["T1"].volume, seg.referencies)   # TODO(pendent): PO-3


def _esborra_tall(mascara: MuscleMask, tall: int) -> MuscleMask:
    """Doble de l'edició del contorn a la UI: el metge esborra el múscul d'un tall.

    TODO(pendent): JO-2 / JR-4. El format de `ReviewDecision.correccio` (polígon per tall) i qui
    aplica la correcció a la màscara encara no estan acordats.
    """
    data = np.array(mascara.data, dtype=bool, copy=True)
    data[tall] = False
    data.flags.writeable = False
    return dataclasses.replace(mascara, data=data, font="corregit_metge")


def _valor(fp: dict[str, Any], id_regio: str, clau: str) -> float:
    reg = next(r for r in fp["regions"] if r["id_regio"] == id_regio)
    return float(reg["mesures"][clau]["valor"])


def _camps(informe, seccio: str) -> list[str]:
    return [f.camp for f in informe.seccions[seccio]]


# =============================================================================================
# Test principal: la cadena sencera, com l'ha de fer l'app
# =============================================================================================


def test_cadena_h3_completa_sobre_fantoma() -> None:
    """Fantoma → fingerprint → signes → troballes → revisió completa → informe HTML en memòria.

    No fa servir fixtures perquè `test_la_cadena_no_escriu_al_disc` l'executa tal qual en un
    procés net amb un audit hook.
    """
    config = load_config()

    # 0 · Sessió després del QC: és el que fa avui `RunAnalysis` (fusió, màscares, QC).
    sessio = sessio_analitzada(config)
    assert sessio.qc.capacitats["grau_t1"] and not sessio.qc.error_orientacio

    # 1 · Segmentació (JO-1): `ExpertImportSegmenter` amb les màscares de la sessió.
    #     H1 exigeix les referències `greix_subcutani` i `fons` (TODO(pendent): PO-2).
    refs, geometria_refs = referencies_fantoma()
    seg = ExpertImportSegmenter().segment(sessio.fused["T1"].volume, {
        "anotacions": dict(sessio.masks), "referencies": refs, "geometria_referencies": geometria_refs})
    sessio.masks.clear()
    sessio.masks.update(seg.masks)

    # 2 · H1: Ĩ sobre el volum T1 fusionat (TODO(pendent): PO-3, doble fidel).
    rel = relative_intensity_t1(sessio.fused["T1"].volume, seg.referencies)

    # 3 · H2 + H3: regions → escales → fingerprint validat → signes.
    llindars = _llindars(POLITICA_D4)
    fp, per_id = fingerprint_h3(sessio, rel, sessio.masks, llindars, config)
    sessio.regions.update(per_id)        # el diccionari per id_regio, per consultar-lo
    sessio.fingerprint = fp
    validate_fingerprint(fp)             # ja validat pel builder; aquí només es comprova
    assert {r["id_regio"] for r in fp["regions"]} == set(sessio.masks)
    assert fp["proveniencia"]["config_sha256"] == config.sha256 and fp["proveniencia"]["ruta"] == "B"
    assert fp["signes"], "els signes s'han avaluat (el trefoil surt no avaluable: llindar sense calibrar)"

    # 4 · Troballes proposades. La màquina d'estats vol un dict id → Finding.
    sessio.findings.update({f.id: f for f in findings_from_fingerprint(fp)})
    assert {ID_CORREGIT, ID_REBUTJAT, ID_NO_AVALUABLE} <= set(sessio.findings)
    assert all(f.estat == "proposada" and f.origen == "motor1" for f in sessio.findings.values())

    # 5 · Revisió. TODO(pendent): JR-4 / JO-1. `Session.audit` guarda `app.session.AuditEntry`, i la
    #     màquina d'estats exigeix una `list[model.types.AuditEntry]`: de moment, una llista a part.
    auditoria: list[AuditEntry] = []
    revisio = ReviewStateMachine(sessio.findings, auditoria, clock=rellotge_fix)
    assert not revisio.can_close_report()
    with pytest.raises(ReportNotReadyError):                 # falla en tancat: tot és pendent
        build_report(sessio.fingerprint, sessio.findings.values())

    # 5a · Corregir + recalcular (D14). El metge corregeix el contorn: la troballa queda `corregida`
    #      i compta com a pendent fins que l'app recalcula el múscul.
    volum_abans = _valor(fp, REGIO_CORREGIDA, "volum")
    revisio.apply(ReviewDecision(ID_CORREGIT, "corregir", motiu="el múscul no és al darrer tall (prova)",
                                 correccio={"contorn": {"tall": TALL_ESBORRAT, "poligons": []}}), USUARI)
    assert ID_CORREGIT in {f.id for f in revisio.pending()}

    #      L'app recalcula H2 + H3 amb la màscara corregida i revalida el fingerprint.
    masks_corregides = {**sessio.masks, REGIO_CORREGIDA: _esborra_tall(sessio.masks[REGIO_CORREGIDA], TALL_ESBORRAT)}
    fp_nou, per_id_nou = fingerprint_h3(sessio, rel, masks_corregides, llindars, config)
    noves = {f.id: f for f in findings_from_fingerprint(fp_nou)}
    # TODO(pendent): JR-4. Si el recàlcul canviés el conjunt de troballes (p. ex. un grau que deixa
    # de ser avaluable), la màquina d'estats no té cap operació per afegir-ne o treure'n.
    assert set(noves) == set(sessio.findings)
    sessio.masks.update(masks_corregides)
    sessio.regions.update(per_id_nou)
    sessio.fingerprint = fp_nou

    #      Torna a `proposada` i se substitueix el text de les troballes que han canviat.
    revisio.reopen_after_recompute(ID_CORREGIT, USUARI)
    canviades = sorted(fid for fid, f in noves.items() if f.afirmacio != sessio.findings[fid].afirmacio)
    assert ID_CORREGIT in canviades
    for fid in canviades:
        # Cap troballa ja decidida no pot quedar amb un valor antic (per això es corregeix primer).
        assert sessio.findings[fid].estat == "proposada", fid
        revisio.replace_finding(noves[fid], USUARI)
    volum_nou = _valor(fp_nou, REGIO_CORREGIDA, "volum")
    assert volum_nou < volum_abans

    # 5b · Rebutjar, 5c · marcar «no avaluable» (amb motiu), 5d · acceptar la resta (també la corregida).
    revisio.apply(ReviewDecision(ID_REBUTJAT, "rebutjar", motiu="focus no plausible (prova)"), USUARI)
    revisio.apply(ReviewDecision(ID_NO_AVALUABLE, "no_avaluable", motiu="artefacte al tall (prova)"), USUARI)
    for f in revisio.pending():
        revisio.apply(ReviewDecision(f.id, "acceptar"), USUARI)
    assert revisio.can_close_report()
    estats = {f.id: f.estat for f in sessio.findings.values()}
    assert estats[ID_CORREGIT] == "acceptada" and estats[ID_REBUTJAT] == "rebutjada"
    assert estats[ID_NO_AVALUABLE] == "no_avaluable"

    #      Auditoria: una entrada per canvi, amb el camí sencer de la correcció.
    cami = [(e.abans, e.despres) for e in auditoria if e.finding_id == ID_CORREGIT]
    assert cami == [("proposada", "corregida"), ("corregida", "proposada"), ("proposada", "proposada"),
                    ("proposada", "acceptada")]
    assert len(auditoria) == len(sessio.findings) + 2 + len(canviades)   # + corregir, reobrir, textos nous
    assert all(e.usuari == USUARI for e in auditoria)

    # 6 · Informe: només sense pendents, sobre el fingerprint ACTUAL (el recalculat).
    informe = build_report(sessio.fingerprint, sessio.findings.values())
    troballes = _camps(informe, "troballes")
    limitacions = _camps(informe, "limitacions")
    assert ID_CORREGIT in troballes and ID_REBUTJAT not in troballes and ID_NO_AVALUABLE not in troballes
    assert ID_NO_AVALUABLE in limitacions                                 # marcada pel metge
    assert all(f"no_avaluable[{i}]" in limitacions for i in range(len(fp_nou["no_avaluable"])))
    assert "qc.incidencies[0]" in limitacions                             # gruix de tall > 6 mm (QC)

    # 7 · Render en memòria (bytes UTF-8). Res no s'escriu: desar és `SaveFinalReport` (JO-4).
    html = render_report(informe, "html")
    text = render_report(informe, "text")
    assert isinstance(html, bytes) and isinstance(text, bytes)
    assert html == render_report(informe, "html")                        # determinista
    html_s = html.decode("utf-8")
    assert f'data-camp="{ID_CORREGIT}"' in html_s and f'data-finding="{ID_REBUTJAT}"' not in html_s
    frase = next(f.text for f in informe.seccions["troballes"] if f.camp == ID_CORREGIT)
    assert frase == noves[ID_CORREGIT].afirmacio and frase in text.decode("utf-8")


# =============================================================================================
# Falla en tancat, altres polítiques i determinisme
# =============================================================================================


@pytest.fixture(scope="module")
def entrades() -> dict[str, Any]:
    """Sessió després de la segmentació, Ĩ i llindars (no es modifiquen als tests que la fan servir)."""
    config = load_config()
    sessio = sessio_analitzada(config)
    rel = _segmenta_i_rel(sessio)
    llindars = _llindars(POLITICA_D4)
    fp, per_id = fingerprint_h3(sessio, rel, sessio.masks, llindars, config)
    return {"config": config, "sessio": sessio, "rel": rel, "llindars": llindars, "fp": fp, "per_id": per_id}


def test_error_d_orientacio_atura_la_cadena_sense_fingerprint(entrades) -> None:
    """[PS 2.5] Amb l'orientació no fiable no hi ha fingerprint i, per tant, no hi ha informe."""
    sessio: Session = entrades["sessio"]
    aturada = copy.copy(sessio)
    aturada.qc = dataclasses.replace(sessio.qc, error_orientacio=True)
    with pytest.raises(FingerprintBuildError, match="orientació"):
        fingerprint_h3(aturada, entrades["rel"], sessio.masks, entrades["llindars"], entrades["config"])


def test_sense_referencies_bibliografiques_no_hi_ha_fingerprint(entrades) -> None:
    """C21: si falten les cites de `criteri_ref`, la validació falla i no surt cap fingerprint."""
    s: Session = entrades["sessio"]
    regions = [dataclasses.replace(o, escales=escales_t1(o.mesures, entrades["llindars"]))
               for o in entrades["per_id"].values()]
    with pytest.raises(FingerprintValidationError):
        build_fingerprint(s.study, s.study.series, s.fused["T1"], s.qc, regions, None,
                          entrades["config"].sha256, VERSIONS)


def test_un_fingerprint_invalid_no_dona_signes_ni_informe(entrades) -> None:
    """Un fingerprint que no valida (aquí, sense referències) no passa ni per `attach_signs` ni per
    `build_report`, encara que totes les troballes estiguin acceptades."""
    fp = entrades["fp"]
    findings = {f.id: f for f in findings_from_fingerprint(fp)}
    revisio = ReviewStateMachine(findings, [], clock=rellotge_fix)
    for f in revisio.pending():
        revisio.apply(ReviewDecision(f.id, "acceptar"), USUARI)
    build_report(fp, findings.values())                                   # control: el bo sí que surt
    dolent = copy.deepcopy(fp)
    dolent["referencies"] = []
    with pytest.raises(FingerprintValidationError):
        attach_signs(dolent, evaluate_signs(fp, load_default_rules()))
    with pytest.raises(FingerprintValidationError):
        build_report(dolent, findings.values())


def test_l_informe_es_refusa_amb_troballes_pendents(entrades) -> None:
    """D16 i R3/R4 de la revisió de R4: cap informe amb `proposada`, `corregida` o sense revisar."""
    fp = entrades["fp"]
    findings = {f.id: f for f in findings_from_fingerprint(fp)}
    revisio = ReviewStateMachine(findings, [], clock=rellotge_fix)
    with pytest.raises(ReportNotReadyError, match="pendents"):
        build_report(fp, findings.values())
    for f in revisio.pending():
        if f.id != ID_CORREGIT:
            revisio.apply(ReviewDecision(f.id, "acceptar"), USUARI)
    with pytest.raises(ReportNotReadyError, match="pendents"):          # en queda una de proposada
        build_report(fp, findings.values())
    revisio.apply(ReviewDecision(ID_CORREGIT, "corregir", correccio={"contorn": {"tall": TALL_ESBORRAT}}), USUARI)
    assert not revisio.can_close_report()
    with pytest.raises(ReportNotReadyError, match="D14"):               # corregida sense recalcular
        build_report(fp, findings.values())
    # Aquí no es recalcula res (el fingerprint no canvia): només es reobre per poder continuar.
    revisio.reopen_after_recompute(ID_CORREGIT, USUARI)
    revisio.apply(ReviewDecision(ID_CORREGIT, "acceptar"), USUARI)
    assert revisio.can_close_report()
    sense_una = [f for f in findings.values() if f.id != ID_REBUTJAT]
    with pytest.raises(ReportNotReadyError, match="sense revisar"):     # no se n'omet cap en silenci
        build_report(fp, sense_una)
    assert render_report(build_report(fp, findings.values()), "html")


def test_amb_la_politica_rang_la_cadena_tambe_dona_informe(entrades) -> None:
    """D4 encara no és decidida: amb `"rang"`, els graus fora del 30–60 % surten com a rang i són troballes."""
    s: Session = entrades["sessio"]
    fp, _ = fingerprint_h3(s, entrades["rel"], s.masks, _llindars("rang"), entrades["config"])
    findings = {f.id: f for f in findings_from_fingerprint(fp)}
    graus = [f for f in findings.values() if ".escales.mercuri_intern_0_5" in f.id]
    assert len(graus) == len(fp["regions"])                               # un grau (o rang) per regió
    revisio = ReviewStateMachine(findings, [], clock=rellotge_fix)
    for f in revisio.pending():
        revisio.apply(ReviewDecision(f.id, "acceptar"), USUARI)
    html = render_report(build_report(fp, findings.values()), "html").decode("utf-8")
    assert "0–2" in html


def test_la_cadena_es_determinista(entrades) -> None:
    """Mateixa llavor i mateixes entrades → mateix fingerprint i mateixes troballes."""
    s: Session = entrades["sessio"]
    fp2, _ = fingerprint_h3(s, entrades["rel"], s.masks, entrades["llindars"], entrades["config"])
    assert fp2 == entrades["fp"]
    assert ([(f.id, f.afirmacio) for f in findings_from_fingerprint(fp2)]
            == [(f.id, f.afirmacio) for f in findings_from_fingerprint(entrades["fp"])])


# =============================================================================================
# Zero escriptures al disc (secció 13, D18): el test principal en un procés net amb audit hook
# =============================================================================================

GUARDA = r'''
import sys
ESDEVENIMENTS = []
_PROHIBITS = ("os.mkdir", "os.rename", "os.replace", "os.remove", "os.rmdir", "os.unlink", "os.truncate",
              "os.symlink", "os.link", "shutil.rmtree", "shutil.copyfile", "shutil.copytree", "shutil.move",
              "tempfile.mkstemp", "tempfile.mkdtemp", "sqlite3.connect", "socket.connect", "socket.bind",
              "subprocess.Popen", "os.system", "os.posix_spawn")
def _hook(event, args):
    if event == "open":
        mode = args[1] if len(args) > 1 else "r"
        flags = args[2] if len(args) > 2 else 0
        if (isinstance(mode, str) and any(c in mode for c in "wax+")) or (isinstance(flags, int) and flags & 0o3):
            ESDEVENIMENTS.append((event, str(args[0])))
    elif event in _PROHIBITS:
        ESDEVENIMENTS.append((event, str(args[0]) if args else ""))
sys.addaudithook(_hook)
'''

COS = """
sys.path[:0] = [{arrel!r}, {aqui!r}]
import test_h3_cua
test_h3_cua.test_cadena_h3_completa_sobre_fantoma()
print("ESDEVENIMENTS", ESDEVENIMENTS)
"""


def _arbre() -> set[str]:
    out: set[str] = set()
    for dirpath, dirnames, filenames in os.walk(ARREL):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        out.update(os.path.join(dirpath, f) for f in filenames)
        out.update(os.path.join(dirpath, d) + os.sep for d in dirnames)
    return out


def _executa_amb_guarda(cos: str, home: Path):
    from tools.subproces_net import executa_python_net   # sys.path i entorn de Windows (C17)

    entorn = {"HOME": str(home), "USERPROFILE": str(home), "TEMP": str(home), "TMP": str(home),
              "TMPDIR": str(home), "XDG_CACHE_HOME": str(home), "PYTHONDONTWRITEBYTECODE": "1",
              "PATH": os.environ.get("PATH", "")}
    return executa_python_net(GUARDA + textwrap.dedent(cos), cwd=ARREL, env=entorn, timeout=300)


def test_la_cadena_no_escriu_al_disc(tmp_path) -> None:
    """Tota la cadena (fantoma → informe HTML) en un procés `python -I -B` amb el hook instal·lat
    abans de cap import: cap `open` d'escriptura, cap fitxer temporal, cap xarxa ni subprocés.
    L'arbre del repositori i el HOME buit del procés no canvien."""
    abans = _arbre()
    r = _executa_amb_guarda(COS.format(arrel=str(ARREL), aqui=str(AQUI)), tmp_path)
    assert r.returncode == 0, r.stderr[-3000:]
    assert "ESDEVENIMENTS []" in r.stdout, r.stdout[-3000:]
    assert _arbre() == abans
    assert list(tmp_path.rglob("*")) == []


def test_la_guarda_detecta_una_escriptura(tmp_path) -> None:
    """Control: la mateixa guarda veu un `open` d'escriptura (dins d'un directori que no existeix,
    així que falla i no s'escriu res)."""
    cos = """
    try:
        open("directori_que_no_existeix_jr3/x.txt", "w")
    except FileNotFoundError:
        pass
    print("ESDEVENIMENTS", ESDEVENIMENTS)
    """
    r = _executa_amb_guarda(cos, tmp_path)
    assert r.returncode == 0, r.stderr[-3000:]
    assert "directori_que_no_existeix_jr3" in r.stdout
