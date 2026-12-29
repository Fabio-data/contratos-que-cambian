from pathlib import Path
from urllib.parse import quote

import duckdb

PORTAL = "https://www.datos.gov.co"
CONJUNTO = "jbjy-vk9h"
DONDE = "departamento='Antioquia'"
COLUMNAS = [
    "id_contrato",
    "nombre_entidad",
    "nit_entidad",
    "ciudad",
    "tipo_de_contrato",
    "modalidad_de_contratacion",
    "estado_contrato",
    "fecha_de_firma",
    "fecha_de_inicio_del_contrato",
    "fecha_de_fin_del_contrato",
    "valor_del_contrato",
    "dias_adicionados",
]


def consulta(formato, **parametros):
    partes = "&".join(f"${k}={quote(v)}" for k, v in parametros.items())
    return f"{PORTAL}/resource/{CONJUNTO}.{formato}?{partes}"


def tomar_foto(con, carpeta):
    [(fecha, total)] = con.execute(
        """
        select (fecha at time zone 'America/Bogota')::date, n
        from read_json(?, columns = {fecha: 'TIMESTAMPTZ', n: 'BIGINT'})
        """,
        [
            consulta(
                "json", select="max(:updated_at) as fecha,count(*) as n", where=DONDE
            )
        ],
    ).fetchall()

    con.execute(
        "create or replace table foto as select * from read_csv(?, header = true, all_varchar = true)",
        [consulta("csv", select=",".join(COLUMNAS), where=DONDE, limit=str(total + 1))],
    ).fetchall()
    [(recibidos,)] = con.execute("select count(*) from foto").fetchall()
    if recibidos != total:
        raise SystemExit(
            f"Llegaron {recibidos} de {total} contratos. No guardo una foto incompleta."
        )

    carpeta.mkdir(exist_ok=True)
    destino = carpeta / f"{fecha}.parquet"
    con.execute(f"copy foto to '{destino.as_posix()}' (compression zstd)").fetchall()
    print(f"{destino}: {total} contratos")


if __name__ == "__main__":
    con = duckdb.connect()
    con.execute("set http_timeout = 600").fetchall()
    tomar_foto(con, Path("fotos"))
