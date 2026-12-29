import json

import pytest
from delta import configure_spark_with_delta_pip
from pyspark.sql import SparkSession

from historial import actualizar, exportar
from ingesta import COLUMNAS


@pytest.fixture(scope="session")
def spark(tmp_path_factory):
    constructor = (
        SparkSession.builder.master("local[2]")
        .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("tablas")))
        .config("spark.sql.shuffle.partitions", "2")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
    )
    sesion = configure_spark_with_delta_pip(constructor).getOrCreate()
    yield sesion
    sesion.stop()


@pytest.fixture
def fotos(spark, tmp_path):
    spark.sql("drop table if exists historial")

    def guardar(fecha, *contratos):
        base = dict.fromkeys(COLUMNAS) | {
            "estado_contrato": "En ejecución",
            "fecha_de_firma": "2026-01-10T08:00:00.000",
            "valor_del_contrato": "1000.50",
            "dias_adicionados": "0",
        }
        filas = [tuple((base | c).values()) for c in contratos]
        esquema = ", ".join(f"{c} string" for c in COLUMNAS)
        spark.createDataFrame(filas, esquema).write.parquet(
            str(tmp_path / f"{fecha}.parquet")
        )
        actualizar(spark, tmp_path)

    return guardar


def versiones(spark):
    return [
        tuple(f)
        for f in spark.sql("""
            select id_contrato, estado, dias_adicionados, string(desde), string(hasta)
            from historial order by id_contrato, desde
        """).collect()
    ]


def test_solo_guarda_los_contratos_que_cambian(spark, fotos, capsys):
    fotos("2026-12-26", {"id_contrato": "A"}, {"id_contrato": "B"})
    fotos(
        "2026-12-27",
        {"id_contrato": "A"},
        {"id_contrato": "B", "estado_contrato": "Modificado", "dias_adicionados": "30"},
        {"id_contrato": "C"},
    )
    assert versiones(spark) == [
        ("A", "En ejecución", 0, "2026-12-26", None),
        ("B", "En ejecución", 0, "2026-12-26", "2026-12-27"),
        ("B", "Modificado", 30, "2026-12-27", None),
        ("C", "En ejecución", 0, "2026-12-27", None),
    ]
    assert "Foto del 2026-12-27: 1 nuevos y 1 con cambios" in capsys.readouterr().out
    [cambio] = spark.table("cambios").collect()
    assert (cambio.id_contrato, cambio.dias_antes, cambio.dias_despues) == ("B", 0, 30)


def test_una_fecha_que_aparece_cuenta_como_cambio(spark, fotos):
    fotos("2026-12-26", {"id_contrato": "A"})
    fotos(
        "2026-12-27",
        {"id_contrato": "A", "fecha_de_fin_del_contrato": "2027-01-31T23:59:00.000"},
    )
    assert len(versiones(spark)) == 2


def test_repetir_la_corrida_no_duplica(spark, fotos, tmp_path):
    fotos("2026-12-26", {"id_contrato": "A"})
    antes = versiones(spark)
    actualizar(spark, tmp_path)
    assert versiones(spark) == antes


@pytest.mark.parametrize("mala", [["A"], ["A", "A", "B"], ["A", None]])
def test_rechaza_fotos_incompletas_o_repetidas(spark, fotos, mala):
    fotos("2026-12-26", {"id_contrato": "A"}, {"id_contrato": "B"})
    antes = versiones(spark)
    with pytest.raises(ValueError, match="rechazada"):
        fotos("2026-12-27", *({"id_contrato": i} for i in mala))
    assert versiones(spark) == antes


def test_el_resumen_aparta_los_dias_imposibles(spark, fotos):
    fotos(
        "2026-12-26",
        {"id_contrato": "A", "dias_adicionados": "20"},
        {"id_contrato": "B", "dias_adicionados": "730546"},
        {"id_contrato": "C"},
    )
    [fila] = spark.table("resumen").collect()
    assert tuple(fila) == (2026, 3, 1, 20.0, 1)


def test_exporta_lo_que_necesita_la_pagina(spark, fotos, tmp_path):
    viejos = [
        {"id_contrato": f"V{i}", "nombre_entidad": "E", "fecha_de_firma": "2024-02-01"}
        for i in range(50)
    ]
    nuevos = [{"id_contrato": f"N{i}", "nombre_entidad": "E"} for i in range(50)]
    fuera = [
        {"id_contrato": "abril", "fecha_de_firma": "2026-04-01"},
        {"id_contrato": "incompleto", "fecha_de_firma": "2027-01-02"},
        {"id_contrato": "sin firma", "fecha_de_firma": None},
    ]
    fotos("2026-12-26", *viejos, *nuevos, *fuera)
    nuevos[0]["dias_adicionados"] = "30"
    nuevos[1]["dias_adicionados"] = "730546"
    fuera[2]["estado_contrato"] = "Aprobado"
    fotos("2027-01-05", *viejos, *nuevos, *fuera)
    exportar(spark, "2027-01-05", tmp_path)
    datos = json.loads((tmp_path / "pagina.json").read_text(encoding="utf-8"))
    assert datos["trimestres"] == [
        {"año": 2024, "contratos": 50, "con_dias": 0},
        {"año": 2026, "contratos": 50, "con_dias": 1},
    ]
    assert datos["entidades"] == [
        {
            "entidad": "E",
            "contratos_antes": 50,
            "con_dias_antes": 0,
            "contratos": 50,
            "con_dias": 1,
        }
    ]
    assert (datos["contratos"], datos["con_dias_imposibles"]) == (103, 1)
    assert (datos["foto"], datos["desde"]) == ("2027-01-05", "2026-12-26")
    assert datos["dias"] == [{"fecha": "2027-01-05", "cambios": 2}]
    assert [c["dias_despues"] for c in datos["cambios"]] == [30, 730546]
