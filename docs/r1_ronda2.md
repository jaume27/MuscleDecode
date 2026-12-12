# R1 · Segona ronda (Joan): estat de JO-11 a JO-17

Branca `r1/ronda2-compartiments` (sobre `r1/ui-visor-starviewer` + `main`). Només fantomes sintètics.

| Tasca | Estat | On |
|---|---|---|
| JO-11 · Editor de contorns | Fet | `ui/widgets/slice_viewer.py` (eina `contorn`), `ui/widgets/compartment_panel.py`, `CorrectThighContour` |
| JO-12 · Segmentació, mesures i recàlcul | Fet | `app/usecases/segment_thighs.py`: C1 a la graella completa, C2 (`calcula_c2`) al worker, `Session.compartiments_rev` |
| JO-13 · Taula de mesures i navegació | Fet | pestanya «Compartiments» del Visor |
| JO-14 · Revisió pel metge (compartiments) | Fet | `ReviewCompartments`: acceptar, rebutjar, no avaluable, reobrir; decisió lligada a la versió |
| JO-15 · Informe | Fet per a compartiments | `ui/report_pdf.build_compartments_html`, `SaveFinalReport.route()` |
| JO-16 · Importacions | Pendent d'EQ-8 (format) | es manté el lector provisional identificat |
| JO-17 · Arrencada de Windows | Fet | `tools/r1_MuscleDecode.pyw` (sense consola), `tools/r1_crear_drecera.ps1` |

## Com funciona per al metge

1. Obrir la carpeta del pacient → anàlisi automàtica. Si no hi ha contorns per múscul, es proposen els
   sis compartiments de cuixa (anterior, medial, posterior; dreta i esquerra).
2. Pestanya «Compartiments»: taula amb cobertura, àrea màxima i mitjana, volum, greix T1 i D/E. Cada
   absència es llegeix en text (`n/a (motiu)`, `pendent`), no només amb color. Clicar una fila porta al
   tall d'evidència.
3. Corregir: seleccionar una regió, «Dibuixar contorn», clicar els punts al tall, doble clic o botó dret
   per tancar, «Aplicar». Un contorn que trepitja una altra regió es rebutja sense canviar res. «Esborrar
   del tall» demana confirmació. «Desfer» torna a la versió anterior.
4. Revisar les sis regions. Una correcció invalida les decisions de les regions afectades (la regió, la
   parella D/E i el greix que en depèn), que tornen a «pendent».
5. Pestanya «Informe» → «Desar informe PDF…» només quan les sis regions estan revisades.

## Límits

- Les claus `cuixa.compartiment_*` no entren a l'empremta ni a les regles musculars.
- L'informe de compartiments és el de R1. Quan es fusioni `r4/ronda2-integrada` (JR-11…13), cal
  substituir-lo pel builder de R4 (`domain/report/compartments.py`) i fer la prova EQ-9.
- Volum de l'interval: només si el QC de compartiments (PO-12) diu que l'interval és continu.
