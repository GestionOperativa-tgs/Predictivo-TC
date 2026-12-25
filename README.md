# Predictivo de Turbocompresores · GPM

Tablero web (GitHub Pages) del seguimiento predictivo de los turbocompresores TC1 (Solar Mars 100) de PC Tratayén y PC Salliqueló. Ordenado por tema, como los informes predictivos:

- **Condición operativa (SCADA):** histórico HistoryView por sistema (general, T5, lubricación, seal gas, buffer air, admisión, vibraciones del motor, compresor HPC). Registros horarios filtrados a operación (Ngp > 5 %) y agregados por día.
- **Novedades de paradas:** eventos de TC de la pestaña EVENTOS del tablero de Confiabilidad y Disponibilidad (`FUENTE.confUrl`).
- **Análisis de aceite:** muestras del laboratorio YPF AUCTOR contra valores Mín/Máx del lubricante, y ensayos de oxidación RPVOT, RULER y MPC.
- **Hallazgos y seguimiento.**

## Gráficos
- Cada sistema se arma con `grupos` en la constante `SCADA`: un grupo es una línea, con uno o dos gráficos.
- La barra de fechas de Condición operativa mueve todos los gráficos juntos.
- Los días sin línea se marcan solos: gris = equipo detenido (0 h en marcha), rayado = sin registro en el SCADA. No se completan valores.
- **Visor:** un clic en un gráfico lo abre a pantalla completa, con rango de fechas, panorama del año, comparación con otra variable y descarga CSV. Trabaja con los agregados diarios de `scada_<período>.js`; el detalle horario está en el Historizador.

## Archivos
- `index.html`: el tablero. Lee aceite, oxidación y hallazgos del Google Sheets (Apps Script).
- `embebido.js`: copia de respaldo de la base; se usa si la URL del Apps Script falla o está vacía (lo indica el pie).
- `Code.gs`: Apps Script que expone el Google Sheets como JSON.
- `BASE_PREDICTIVO_TC.xlsx`: base para crear el Google Sheets (pestañas VIBRACIONES, LIMITES_VIB, ACEITE, LIMITES_ACEITE, OXIDACION, HALLAZGOS, AYUDA).
- `scada_<período>.js`: agregados diarios de la condición operativa, uno por período (p. ej. `scada_2026.js`; `scada_2026-S1.js` queda como fuente de Salliqueló ene–jun).
- `build_scada.py`: genera el archivo de un período a partir de los CSV o Excel de HistoryView.

## Puesta en marcha del Google Sheets
1. Subir `BASE_PREDICTIVO_TC.xlsx` a Drive y guardarlo como Hojas de cálculo de Google.
2. Extensiones > Apps Script: pegar `Code.gs` e implementarlo como aplicación web (Ejecutar como: Yo · Acceso: Cualquier usuario). Copiar la URL `/exec`.
3. En `index.html`, completar `const FUENTE = { appsScriptUrl: "https://script.google.com/macros/s/.../exec" };`.
4. GitHub: Settings > Pages > Deploy from branch `main` / root.

## Carga
- **VIBRACIONES:** ya no se muestra; la vibración sale del SCADA. LIMITES_VIB sigue dando los valores de alarma.
- **ACEITE:** una fila por muestra; diagnóstico y criticidad al menos en la última de cada planta.
- **OXIDACION:** una fila por informe RPVOT / RULER / MPC.
- **HALLAZGOS:** solo lo que requiere acción. El tablero muestra los que no están `Cerrado`.

## Cargar un período nuevo de SCADA
El período es el año completo. Acepta los CSV de HistoryView directamente y puede unir un `scada_<período>.js` anterior:
```
python3 build_scada.py 2026 2026-01-01 2027-01-01 --tty "hour 1226 tratayen.csv" --sql scada_2026-S1.js "salliquello 1226.csv"
```
Subir el `scada_2026.js` generado, poner su `<script src>` en `index.html` y el período en `PERIODO_ACTUAL` y `PERIODOS`.

## Criterios
- Semáforo: Atención desde el 60 % del valor de alarma o con hallazgo abierto (constante `UMBRAL`).
- Termocupla T5 fuera de servicio: lectura < 50 % de la mediana del resto durante 24 h o más en operación. Pone el tema en Atención solo si ocurrió en los últimos 30 días del período.
- Vibraciones (SCADA): todo en µm. Salliqueló usa la Alarma/Paro de Tratayén (mismo modelo; sin documentación propia).
