# Contratos que cambian

¿Cuánto cambia un contrato público después de firmarse? SECOP II muestra cómo está cada contrato hoy, pero no siempre qué decía ayer. Este proyecto toma una foto diaria de los contratos de Antioquia y guarda cada versión: estado, fechas, valor y días añadidos.

![pruebas](https://github.com/Fabio-data/contratos-que-cambian/actions/workflows/pruebas.yml/badge.svg)
![diario](https://github.com/Fabio-data/contratos-que-cambian/actions/workflows/diario.yml/badge.svg)

## Lo que encontré

Cifras de la foto del 28 de diciembre de 2026, con 542.225 contratos.

- **Más de un tercio de los contratos firmados de enero a marzo de 2026 ya tiene días añadidos:** el 36,2 % de 52.081. En los mismos meses de 2025 fue el 14,8 % y en los de 2024, el 5,9 %. Comparo los mismos meses porque un contrato reciente ha tenido menos tiempo para prorrogarse. Todavía no sé si se prorroga más o si ahora se registra mejor.
- **La mitad de los contratos de 2026 con días añadidos sumó 35 días o más.**
- **Hay 12 contratos con días añadidos imposibles,** como 730.546. Quedan en el historial, pero no entran en esas cuentas.

Que un contrato cambie no significa que algo ande mal: es una señal para mirar, no una acusación.

## Cómo funciona

1. GitHub Actions descarga cada día la foto completa de Antioquia con [`ingesta.py`](ingesta.py) y la sube a un volumen de Databricks.
2. Un job de Databricks corre [`historial.py`](historial.py): PySpark limpia la foto, la revisa y la compara con la versión vigente de cada contrato.
3. Un solo `MERGE` sobre Delta Lake cierra las versiones que cambiaron y abre las nuevas (SCD2).

| Tabla o vista | Una fila por |
|---|---|
| `historial` | versión de un contrato, con las fechas `desde` y `hasta` |
| `cambios` | cambio detectado, con el antes y el después |
| `resumen` | año de firma |

## Decisiones

- **Foto completa, no incremental.** El portal vuelve a publicar toda la tabla cada noche, y a 179.633 contratos de Antioquia les falta la fecha de actualización. Bajar solo lo nuevo perdería cambios.
- **Sin datos personales.** La fuente publica cuentas bancarias y documentos de identidad. La ingesta pide 12 columnas y ninguna de esas.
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

US$0: Databricks Free Edition, GitHub Actions y datos abiertos.

## Fuente y licencia

[SECOP II - Contratos Electrónicos](https://www.datos.gov.co/d/jbjy-vk9h), Colombia Compra Eficiente, CC BY-SA 4.0. El código tiene licencia [MIT](LICENSE).
