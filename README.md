# Contratos que cambian

¿Cuánto cambia un contrato público después de firmarse? SECOP II muestra cómo está cada contrato hoy, pero no siempre qué decía ayer. Este proyecto toma una foto diaria de los contratos de Antioquia y guarda cada versión: estado, fechas, valor y días añadidos.

**[Ver la página](https://fabio-data.github.io/contratos-que-cambian/)**

![pruebas](https://github.com/Fabio-data/contratos-que-cambian/actions/workflows/pruebas.yml/badge.svg)
![diario](https://github.com/Fabio-data/contratos-que-cambian/actions/workflows/diario.yml/badge.svg)

## Lo que encontré

Cifras de la foto del 28 de diciembre de 2026, con 542.225 contratos.

- **Más de un tercio de los contratos firmados de enero a marzo de 2026 ya tiene días añadidos:** el 36,2 % de 52.081. En los mismos meses de 2025 fue el 14,8 % y en los de 2024, el 5,9 %. Comparo los mismos meses porque un contrato reciente ha tenido menos tiempo para prorrogarse. Todavía no sé si se prorroga más o si ahora se registra mejor.
- **No es cosa de unas pocas entidades.** De las 107 con al menos 50 contratos de enero a marzo en 2024 y en 2026, el porcentaje subió en 100.
- **Las elecciones no bastan para explicarlo.** Antes de unas elecciones presidenciales, la Ley de Garantías restringe la contratación directa y las entidades firman mucho en enero: 27.095 contratos en 2022 y 48.992 en 2026. Pero de los de 2022 solo el 6,1 % tiene días añadidos; de los de 2026, el 36,6 %.
- **La mitad de los contratos de 2026 con días añadidos sumó 35 días o más.**
- **Hay 12 contratos con días añadidos imposibles,** como 730.546. Quedan en el historial, pero no entran en esas cuentas.

Que un contrato cambie no significa que algo ande mal: es una señal para mirar, no una acusación.

## Cómo funciona

![Arquitectura: GitHub Actions descarga la foto, Databricks guarda el historial y GitHub Pages publica la página](docs/arquitectura.svg)

1. GitHub Actions descarga cada día la foto completa de Antioquia con [`ingesta.py`](ingesta.py) y la sube a un volumen de Databricks.
2. Un job de Databricks corre [`historial.py`](historial.py): PySpark limpia la foto, la revisa y la compara con la versión vigente de cada contrato.
3. Un solo `MERGE` sobre Delta Lake cierra las versiones que cambiaron y abre las nuevas (SCD2).
4. El job deja un resumen en JSON. Actions lo baja, arma la página con [`pagina.py`](pagina.py) y la publica en GitHub Pages.

| Tabla o vista | Una fila por |
|---|---|
| `historial` | versión de un contrato, con las fechas `desde` y `hasta` |
| `cambios` | cambio detectado, con el antes y el después |
| `resumen` | año de firma |

## Decisiones

- **Foto completa, no incremental.** El portal vuelve a publicar toda la tabla cada noche, y a 179.633 contratos de Antioquia les falta la fecha de actualización. Bajar solo lo nuevo perdería cambios.
- **La página solo muestra cambios de contratos ya firmados.** El historial también guarda los borradores.
- **Sin datos personales.** La fuente publica cuentas bancarias y documentos de identidad. La ingesta pide 12 columnas y ninguna de esas.
- **La página no consulta Databricks.** Se arma una vez al día con el resumen: carga rápido y no gasta cómputo con cada visita.
- **Los textos se revisan solos.** Si los datos dejan de sostener lo que dice la página, `pagina.py` falla y no se publica.
- **Una foto mala no toca el historial.** Se rechaza si está vacía, si repite contratos o si trae menos del 95 % de los vigentes.
- **Si un contrato desaparece de la fuente,** su última versión sigue vigente.

## Correrlo en local

Las pruebas necesitan [uv](https://docs.astral.sh/uv/) y Java 17.

```bash
uv run python ingesta.py
uv run pytest
```

Para desplegarlo en Databricks Free Edition: `databricks bundle deploy`.

## Costo

US$0: Databricks Free Edition, GitHub Actions, GitHub Pages y datos abiertos.

## Fuente y licencia

[SECOP II - Contratos Electrónicos](https://www.datos.gov.co/d/jbjy-vk9h), Colombia Compra Eficiente, CC BY-SA 4.0. El código tiene licencia [MIT](LICENSE).
