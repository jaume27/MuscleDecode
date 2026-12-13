"""Executar codi Python en un procés net per als tests de seguretat i de capes (tots els rols).

Per què existeix (guia de provisionals, C17): diversos tests executaven
`python -I -B -c ...` amb un entorn mínim. Això falla en dues situacions habituals:

1. **Windows sense `SYSTEMROOT`:** Python no pot inicialitzar els nombres aleatoris i mor amb
   «Fatal Python error: _Py_HashRandomization_Init».
2. **Paquets instal·lats a l'usuari** (`pip install --user`, i *sempre* amb el Python de la
   Microsoft Store): `-I` desactiva el `site-packages` de l'usuari i ja no troba numpy, pydicom,
   jsonschema… o en troba una versió antiga del sistema.

Solució: es manté `-I -B` (sense variables `PYTHON*`, sense `.pyc`, sense el directori actual al
camí), però el procés fill rep **el mateix `sys.path` que el procés de pytest**, i l'entorn
conserva les variables imprescindibles de Windows.
"""
from __future__ import annotations

import os
import subprocess
import sys
from typing import Mapping, Optional

# Variables sense les quals Python o les llibreries bàsiques no arrenquen a Windows.
# No porten dades de cap cas.
# SYSTEMDRIVE / PROGRAMDATA / ALLUSERSPROFILE: sense elles, Windows no pot expandir
# «%SystemDrive%\ProgramData» i crea les seves memòries cau del sistema (Caches\*.db) en una
# carpeta literal «%SystemDrive%» dins del directori de treball (guia C19).
VARIABLES_IMPRESCINDIBLES = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS",
                             "PROCESSOR_ARCHITECTURE", "SYSTEMDRIVE", "PROGRAMDATA",
                             "ALLUSERSPROFILE")


def camins_del_pare() -> list[str]:
    """El `sys.path` actual (només carpetes i zips que existeixen)."""
    return [p for p in sys.path if p and os.path.exists(p)]


def prefaci_camins(extra: tuple[str, ...] = ()) -> str:
    """Línia de codi que posa al procés fill els mateixos camins que el pare (i `extra` davant)."""
    camins = [*extra, *[p for p in camins_del_pare() if p not in extra]]
    return f"import sys; sys.path[:0] = [p for p in {camins!r} if p not in sys.path]"


def entorn_minim(base: Optional[Mapping[str, str]] = None) -> dict[str, str]:
    """`base` (o un entorn buit) + les variables imprescindibles del sistema que hi hagi."""
    env = dict(base or {})
    for k in VARIABLES_IMPRESCINDIBLES:
        if k in os.environ and k not in env:
            env[k] = os.environ[k]
    return env


def executa_python_net(codi: str, *, cwd=None, env: Optional[Mapping[str, str]] = None,
                       camins_extra: tuple[str, ...] = (), timeout: float = 600) -> subprocess.CompletedProcess:
    """Executa `codi` amb `python -I -B`.

    env: None → s'hereta l'entorn actual; un dict → entorn mínim (aquest dict + imprescindibles).
    """
    entorn = None if env is None else entorn_minim(env)
    # Python 3.11 a Windows consulta la versió amb «cmd /c ver» i obre NUL una
    # vegada. Inicialitza només aquesta dada del sistema abans del codi de prova,
    # tal com fa tests/security/test_no_disk_writes.py. Els imports del projecte
    # i tota la cadena continuen sota els hooks, sense excepcions per a Popen.
    inici = ""
    if sys.platform == "win32" and sys.version_info < (3, 12):
        inici = "import platform; platform.uname()\n"
    complet = inici + prefaci_camins(tuple(camins_extra)) + "\n" + codi
    return subprocess.run([sys.executable, "-I", "-B", "-c", complet], cwd=cwd, capture_output=True,
                          text=True, env=entorn, timeout=timeout, check=False)
