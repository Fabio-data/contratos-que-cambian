import json
import sys
from pathlib import Path

from pyspark.sql import SparkSession

VIGILADAS = ["estado", "inicio", "fin", "valor", "dias_adicionados"]


def crear_tablas(spark):
    spark.sql("""
        create table if not exists historial (
            id_contrato string, entidad string, nit string, ciudad string, tipo string,
            modalidad string, estado string, firma date, inicio date, fin date,
            valor decimal(20, 2), dias_adicionados int, desde date, hasta date
        ) using delta
    """)
    spark.sql("""
        create or replace view cambios as
        select d.id_contrato, d.entidad, d.tipo, a.firma, d.desde as fecha,
            a.estado as estado_antes, d.estado as estado_despues,
            a.inicio as inicio_antes, d.inicio as inicio_despues,
            a.fin as fin_antes, d.fin as fin_despues,
            a.valor as valor_antes, d.valor as valor_despues,
            a.dias_adicionados as dias_antes, d.dias_adicionados as dias_despues
        from historial d
        join historial a on a.id_contrato = d.id_contrato and a.hasta = d.desde
    """)
    spark.sql("""
        create or replace view resumen as
        select year(firma) as `año`,
            count(*) as contratos,
            count_if(dias_adicionados between 1 and 3650) as con_dias_adicionados,
            percentile(dias_adicionados, 0.5) filter (where dias_adicionados between 1 and 3650) as mediana_dias,
            count_if(dias_adicionados not between 0 and 3650) as con_dias_imposibles
        from historial
        where hasta is null and firma is not null
        group by year(firma)
    """)


def leer_foto(spark, foto):
    spark.read.parquet(str(foto)).createOrReplaceTempView("cruda")
    spark.sql("""
        select id_contrato, trim(nombre_entidad) as entidad, nit_entidad as nit, ciudad,
            tipo_de_contrato as tipo, modalidad_de_contratacion as modalidad,
            estado_contrato as estado,
            cast(fecha_de_firma as date) as firma,
            cast(fecha_de_inicio_del_contrato as date) as inicio,
            cast(fecha_de_fin_del_contrato as date) as fin,
            cast(valor_del_contrato as decimal(20, 2)) as valor,
            cast(dias_adicionados as int) as dias_adicionados
        from cruda
    """).createOrReplaceTempView("foto")


def revisar_foto(spark, fecha):
    [(filas, ids, vigentes)] = spark.sql("""
        select count(*), count(distinct id_contrato),
            (select count(*) from historial where hasta is null)
        from foto
    """).collect()
    if not filas or filas != ids or filas < 0.95 * vigentes:
        raise ValueError(
            f"Foto del {fecha} rechazada: {filas} filas, {ids} contratos, {vigentes} vigentes"
        )


def guardar_cambios(spark, fecha):
    antes, ahora = (", ".join(f"{t}.{c}" for c in VIGILADAS) for t in "hf")
    spark.sql(f"""
        select f.*, date '{fecha}' as desde, cast(null as date) as hasta
        from foto f
        left join historial h on h.id_contrato = f.id_contrato and h.hasta is null
        where h.id_contrato is null or not struct({ahora}) <=> struct({antes})
    """).createOrReplaceTempView("nuevas")

    # Cada contrato nuevo o distinto entra dos veces: con llave cierra la versión vigente
    # y sin llave abre la nueva. Así todo ocurre en un solo MERGE atómico.
    spark.sql(f"""
        merge into historial h
        using (
            select id_contrato as llave, * from nuevas
            union all
            select null as llave, * from nuevas
        ) n
        on h.id_contrato = n.llave and h.hasta is null
        when matched then update set hasta = date '{fecha}'
        when not matched and n.llave is null then insert *
    """)


def actualizar(spark, carpeta):
    crear_tablas(spark)
    [(ultima,)] = spark.sql("select string(max(desde)) from historial").collect()
    for foto in sorted(Path(carpeta).glob("*.parquet")):
        if ultima and foto.stem <= ultima:
            continue
        leer_foto(spark, foto)
        revisar_foto(spark, foto.stem)
        guardar_cambios(spark, foto.stem)
        guardados = spark.table("historial").where(f"desde = '{foto.stem}'").count()
        cambios = spark.table("cambios").where(f"fecha = '{foto.stem}'").count()
        print(
            f"Foto del {foto.stem}: {guardados - cambios} nuevos y {cambios} con cambios"
        )


def exportar(spark, fecha, destino):
    vigentes = "historial where hasta is null and firma is not null"
    con_dias = "count_if(dias_adicionados between 1 and 3650)"

    def filas(consulta):
        return [f.asDict() for f in spark.sql(consulta).collect()]

    trimestres = filas(f"""
        select year(firma) as `año`, count(*) as contratos, {con_dias} as con_dias
        from {vigentes} and month(firma) <= 3 and year(firma) >= 2019
            and make_date(year(firma), 4, 1) <= date '{fecha}'
        group by year(firma) order by year(firma)
    """)
    ultimo = trimestres[-1]["año"] if trimestres else 0
    [totales] = filas("""
        select count(*) as contratos,
            count_if(dias_adicionados not between 0 and 3650) as con_dias_imposibles
        from historial where hasta is null
    """)
    [primera] = spark.sql("select string(min(desde)) from historial").first()
    datos = totales | {
        "foto": fecha,
        "desde": primera,
        "trimestres": trimestres,
        "eneros": filas(f"""
            select year(firma) as `año`, count(*) as contratos, {con_dias} as con_dias
            from {vigentes} and month(firma) = 1 and year(firma) in (2022, 2026)
            group by year(firma) order by year(firma)
        """),
        "entidades": filas(f"""
            select * from (
                select entidad,
                    count_if(year(firma) = {ultimo} - 2) as contratos_antes,
                    {con_dias} filter (where year(firma) = {ultimo} - 2) as con_dias_antes,
                    count_if(year(firma) = {ultimo}) as contratos,
                    {con_dias} filter (where year(firma) = {ultimo}) as con_dias
                from {vigentes} and month(firma) <= 3
                group by entidad
            )
            where contratos_antes >= 50 and contratos >= 50
            order by contratos desc, entidad
        """),
        "dias": filas(
            """
            select fecha, count(*) as cambios from cambios
            where firma is not null group by fecha order by fecha
            """
        ),
        "cambios": filas(f"""
            select * from cambios
            where firma is not null and fecha > date '{fecha}' - interval 30 days
            order by fecha desc, id_contrato
        """),
    }
    Path(destino, "pagina.json").write_text(
        json.dumps(datos, default=str, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    carpeta, destino, esquema = sys.argv[1:]
    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"use {esquema}")
    actualizar(spark, carpeta)
    exportar(spark, max(Path(carpeta).glob("*.parquet")).stem, destino)
    spark.table("resumen").orderBy("año").show()
