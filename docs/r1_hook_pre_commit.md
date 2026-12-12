# R1 · Hook de pre-commit (`r1/pre-commit-hook`)

> Rol **R1 · Plataforma** (Joan). Compleix la norma de seguretat de `MuscleDecode_Git_branques.md` («Hook de pre-commit que bloquegi `.dcm`, `.nii*` i fitxers grans») i el punt A4 de `docs/provisionals_i_compatibilitat.md`.

## 1. Visió general i objectiu

El `.gitignore` evita que `git add .` hi posi imatges, però no protegeix de `git add -f` ni dels DICOM **sense extensió**, que és com arriben les exportacions reals. El hook revisa cada fitxer que entra a l'índex abans de cada commit i, si en troba un de prohibit, atura **tot** el commit.

## 2. Què bloqueja

| Regla | Com es detecta | Origen |
|---|---|---|
| Extensions DICOM | `.dcm`, `.dicom`, `.ima` (sense distingir majúscules) | Document de Git |
| Volums mèdics | `.nii`, `.nii.gz`, `.mgz`, `.nrrd`, `.mha`, `.mhd` | Document de Git (`.nii*`) + formats equivalents: PROPOSTA |
| Pesos de models | `.pth`, `.pt`, `.ckpt`, `.onnx`, `.safetensors` | `.gitignore` (13.1: no conservar pesos entrenats amb casos) |
| Carpeta de casos | Ruta dins d'`INFORMACIÓ/casos/` | `.gitignore` |
| DICOM sense extensió | Contingut: «DICM» a l'octet 128 (es llegeix de l'índex, no del disc) | Secció 4: els noms no tenen extensió |
| Fitxers grans | Mida > `MUSCLEDECODE_MAX_KB` (per defecte 1024 KB) | Document de Git; **llindar: PROPOSTA** |

## 3. Arquitectura i fitxers

```text
config/git-hooks/pre-commit          script POSIX sh (funciona a macOS, Linux i Git Bash de Windows)
tests/security/test_pre_commit_hook.py   14 tests en un repositori git temporal amb fitxers sintètics
```

El hook no escriu res: només llegeix l'índex amb `git diff --cached` i `git cat-file`.

## 4. Ús

Un cop per clon (cadascú al seu ordinador):

```bash
git config core.hooksPath config/git-hooks
```

Per provar-lo:

```bash
python -m pytest tests/security/test_pre_commit_hook.py -q
```

Si bloqueja un fitxer, el missatge en diu el motiu. Per treure'l de l'índex: `git restore --staged <fitxer>`.

## 5. Limitacions

- `git commit --no-verify` se'l salta: és una norma de l'equip, no una barrera tècnica. La GitHub Action (A3, de R4) hauria de repetir la comprovació al servidor.
- Els hooks no es clonen: cada membre ha d'executar el `git config` de dalt.
- No detecta captures de pantalla (`.png`, `.jpg`) del cas real: les imatges sintètiques del README i de les PR són legítimes, i el contingut no permet distingir-les.
- Els noms de fitxer amb salts de línia no es tracten.
