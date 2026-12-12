"""Hook de pre-commit (R1, MuscleDecode_Git_branques.md «Seguretat»; A4 de la guia de provisionals).

Es prova en un repositori git temporal amb fitxers **sintètics**: el hook ha de bloquejar
extensions mèdiques, DICOM sense extensió, pesos de models, la carpeta de casos i fitxers grans,
i deixar passar el codi normal.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ARREL = Path(__file__).resolve().parents[2]
HOOK = ARREL / "config" / "git-hooks" / "pre-commit"
ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

pytestmark = pytest.mark.skipif(shutil.which("git") is None or shutil.which("sh") is None,
                                reason="cal git i sh")


def _git(r, *args, check=True, env=None):
    return subprocess.run(["git", *args], cwd=r, env={**ENV, **(env or {})}, capture_output=True,
                          text=True, check=check)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "test@example.invalid")
    _git(r, "config", "user.name", "Test")
    hooks = r / "hooks"
    hooks.mkdir()
    shutil.copy2(HOOK, hooks / "pre-commit")
    _git(r, "config", "core.hooksPath", str(hooks))
    (r / "README.md").write_text("ok\n")
    _git(r, "add", "README.md")
    _git(r, "commit", "-q", "-m", "inici")
    return r


def _commit(r, rel: str, content: bytes, env=None):
    p = r / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content)
    _git(r, "add", "-f", rel)          # -f: com si algú s'hagués saltat el .gitignore
    res = _git(r, "commit", "-m", "prova", check=False, env=env)
    if res.returncode != 0:
        _git(r, "reset", "-q", "HEAD", "--", rel, check=False)
    return res


def test_hook_is_executable_posix_script():
    assert HOOK.read_text().startswith("#!/bin/sh")
    assert os.access(HOOK, os.X_OK)


@pytest.mark.parametrize("rel", ["codi/modul.py", "docs/nota.md", "tests/dades.json"])
def test_normal_files_pass(repo, rel):
    assert _commit(repo, rel, b"print('hola')\n").returncode == 0


@pytest.mark.parametrize("rel", ["a/IMG0001.DCM", "b/vol.nii", "c/vol.nii.gz", "d/model.pth",
                                 "e/pesos.ckpt", "f/x.pt", "INFORMACIÓ/casos/dmd/nota.txt"])
def test_medical_extensions_weights_and_case_folder_are_blocked(repo, rel):
    res = _commit(repo, rel, b"dades sintetiques")
    assert res.returncode != 0 and "commit bloquejat" in res.stderr and rel.split("/")[-1] in res.stderr


def test_dicom_without_extension_is_blocked(repo):
    res = _commit(repo, "export/IM00042", b"\x00" * 128 + b"DICM" + b"\x02\x00" * 10)
    assert res.returncode != 0 and "contingut DICOM" in res.stderr


def test_large_files_are_blocked_and_limit_is_configurable(repo):
    big = b"x" * (40 * 1024)
    res = _commit(repo, "gran.bin", big, env={"MUSCLEDECODE_MAX_KB": "32"})
    assert res.returncode != 0 and "fitxer gran" in res.stderr
    assert _commit(repo, "gran.bin", big).returncode == 0          # 40 KB < 1024 KB per defecte


def test_one_bad_file_blocks_the_whole_commit(repo):
    (repo / "ok.py").write_text("x = 1\n")
    (repo / "cas.dcm").write_bytes(b"x")
    _git(repo, "add", "-f", "ok.py", "cas.dcm")
    res = _git(repo, "commit", "-m", "barreja", check=False)
    assert res.returncode != 0 and "cas.dcm" in res.stderr and "ok.py" not in res.stderr
