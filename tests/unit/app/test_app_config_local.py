"""Configuració local (--config): se superposa a la per defecte, fora del repositori."""
from __future__ import annotations

import pytest

from muscledecode.app.config import ConfigError, load_config
from muscledecode.ui.main import build_parser


def test_superposa_nomes_les_claus_de_la_seccio(tmp_path):
    f = tmp_path / "local.yaml"
    f.write_text("musclemap:\n  model: /x/m.pth\n  sha256: abc\nqc:\n  marge_cos_px: 5\n", encoding="utf-8")
    base, c = load_config(), load_config(local=f)
    assert c.section("musclemap") == {**base.section("musclemap"), "model": "/x/m.pth", "sha256": "abc"}
    assert c.section("qc") == {**base.section("qc"), "marge_cos_px": 5}
    assert c.section("fusio") == base.section("fusio")
    assert c.sha256 != base.sha256                      # la proveniència reflecteix la configuració local


@pytest.mark.parametrize("text,missatge", [
    ("musclemapp:\n  model: /x\n", "seccions desconegudes"),
    ("musclemap: 3\n", "mateix tipus"),
    ("- llista\n", "diccionari"),
    ("musclemap: [\n", "YAML invàlid"),
])
def test_configuracio_local_incorrecta(tmp_path, text, missatge):
    f = tmp_path / "local.yaml"
    f.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=missatge):
        load_config(local=f)


def test_fitxer_inexistent(tmp_path):
    with pytest.raises(ConfigError, match="no es pot llegir"):
        load_config(local=tmp_path / "no.yaml")


def test_opcio_config_de_la_linia_d_ordres(tmp_path):
    args = build_parser().parse_args(["--demo", "--config", str(tmp_path / "l.yaml")])
    assert args.config == tmp_path / "l.yaml"
    assert build_parser().parse_args([]).config is None
