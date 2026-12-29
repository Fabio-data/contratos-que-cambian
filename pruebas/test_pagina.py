import csv

import pytest

from pagina import construir

CAMBIO = {
    "id_contrato": "CO1.PCCNTR.1",
    "entidad": "ENTIDAD <A>",
    "tipo": "Obra",
    "fecha": "2027-01-05",
    "estado_antes": "En ejecución",
    "estado_despues": "En ejecución",
    "inicio_antes": None,
    "inicio_despues": None,
    "fin_antes": "2026-12-31",
    "fin_despues": "2027-03-30",
    "valor_antes": "1000.00",
    "valor_despues": "2500000.00",
    "dias_antes": 0,
    "dias_despues": 89,
}


@pytest.fixture
def datos():
    entidad = {"contratos_antes": 100, "con_dias_antes": 5, "contratos": 1200}
    return {
        "foto": "2027-01-05",
        "desde": "2026-12-27",
        "contratos": 5000,
        "con_dias_imposibles": 3,
        "trimestres": [
            {"año": 2024, "contratos": 1000, "con_dias": 59},
            {"año": 2025, "contratos": 1000, "con_dias": 148},
            {"año": 2026, "contratos": 1000, "con_dias": 362},
        ],
        "eneros": [
            {"año": 2022, "contratos": 1000, "con_dias": 61},
            {"año": 2026, "contratos": 1000, "con_dias": 366},
        ],
        "entidades": [
            entidad | {"entidad": "SUBE", "con_dias": 600},
            entidad | {"entidad": "BAJA", "con_dias": 0},
        ],
        "dias": [{"fecha": "2027-01-05", "cambios": 2}],
        "cambios": [
            CAMBIO
            | {
                "fin_despues": "2026-12-31",
                "dias_despues": 0,
                "estado_despues": "Cerrado",
            },
            CAMBIO,
        ],
    }


def generar(datos, tmp_path):
    construir(datos, tmp_path / "sitio")
    return (tmp_path / "sitio" / "index.html").read_text(encoding="utf-8")


def test_muestra_las_cifras_de_los_datos(datos, tmp_path):
    html = generar(datos, tmp_path)
    assert "<strong>el 36,2 %</strong>" in html
    assert "Subió en 1 de 2 entidades" in html
    assert "<td>5,0 %</td><td>50,0 %</td><td>1.200</td>" in html
    assert (
        "<strong>2 contratos</strong> ya firmados: 1 con más plazo, 2 con otro valor, 1 cerrados"
        in html
    )


def test_un_cambio_muestra_solo_lo_que_cambio_y_escapa_los_nombres(datos, tmp_path):
    datos["cambios"] = [CAMBIO]
    html = generar(datos, tmp_path)
    lista = html[html.index('class="cambios"') : html.index('id="metodo"')]
    assert "ENTIDAD &lt;A&gt;" in lista and "<A>" not in lista
    assert "31 dic 2026" in lista and "30 mar 2027" in lista
    assert "$1.000" in lista and "$2.500.000" in lista
    assert "Estado" not in lista and "Inicio" not in lista


def test_el_csv_trae_todos_los_cambios(datos, tmp_path):
    generar(datos, tmp_path)
    with open(tmp_path / "sitio" / "cambios.csv", encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == 2


def test_la_tira_de_dias_aparece_con_una_semana(datos, tmp_path):
    assert 'class="tira"' not in generar(datos, tmp_path)
    datos["dias"] = [{"fecha": f"2027-01-0{d}", "cambios": d} for d in range(1, 8)]
    assert 'class="tira"' in generar(datos, tmp_path)


def test_no_publica_textos_que_los_datos_contradicen(datos, tmp_path):
    datos["trimestres"][0]["con_dias"] = 200
    with pytest.raises(SystemExit, match="revisa los textos"):
        generar(datos, tmp_path)
