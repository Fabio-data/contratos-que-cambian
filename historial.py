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
        select d.id_contrato, d.entidad, d.tipo, d.desde as fecha,
            a.estado as estado_antes, d.estado as estado_despues,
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


if __name__ == "__main__":
    carpeta, esquema = sys.argv[1:]
    spark = SparkSession.builder.getOrCreate()
    spark.sql(f"use {esquema}")
    actualizar(spark, carpeta)
    spark.table("resumen").orderBy("año").show()
