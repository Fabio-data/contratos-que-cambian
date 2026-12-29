import csv
import json
import shutil
from datetime import date
from html import escape
from pathlib import Path

ESTATICOS = Path("estaticos")
REPO = "https://github.com/Fabio-data/contratos-que-cambian"
SITIO = "https://fabio-data.github.io/contratos-que-cambian/"
OBSERVATORIO = "https://fabio-data.github.io/observatorio-datos-abiertos/"
HOMICIDIOS = "https://fabio-data.github.io/un-homicidio-tres-cifras/"
PORTAFOLIO = "https://fabio-marulanda.netlify.app"
FUENTE = "https://www.datos.gov.co/d/jbjy-vk9h"
CIRCULAR = "https://www.colombiacompra.gov.co/wp-content/uploads/2025/10/Circular-006-ABC-de-Ley-de-Garantias-Dig.pdf"
MESES = [
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
]
CAMPOS = [
    ("estado", "Estado"),
    ("inicio", "Inicio"),
    ("fin", "Fin"),
    ("valor", "Valor"),
    ("dias", "Días añadidos"),
]
CERRADOS = {"Cerrado", "terminado"}
VISIBLES = 12
MAX_CAMBIOS = 60
FAVICON = (
    "data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'>"
    "<rect width='16' height='16' rx='3' fill='%230d1317'/>"
    "<rect x='3' y='9' width='2.6' height='4' rx='.6' fill='%236b7d89'/>"
    "<rect x='6.7' y='7' width='2.6' height='6' rx='.6' fill='%236b7d89'/>"
    "<rect x='10.4' y='3' width='2.6' height='10' rx='.6' fill='%23f3a640'/></svg>"
)


def num(n):
    return f"{n:,}".replace(",", ".")


def pct(parte, total):
    return round(100 * parte / total, 1)


def coma(x):
    return f"{x:.1f}".replace(".", ",")


def fecha(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def corta(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {MESES[d.month - 1][:3]} {d.year}"


def mostrar(campo, valor):
    if valor is None:
        return "sin dato"
    if campo in ("inicio", "fin"):
        return corta(valor)
    if campo == "valor":
        return f"${num(round(float(valor)))}"
    if campo == "dias":
        return num(valor)
    return escape(valor[:1].upper() + valor[1:])


def distintos(c):
    return [
        (campo, nombre, c[f"{campo}_antes"], c[f"{campo}_despues"])
        for campo, nombre in CAMPOS
        if c[f"{campo}_antes"] != c[f"{campo}_despues"]
    ]


def mas_plazo(c):
    return (
        c["fin_antes"] and c["fin_despues"] and c["fin_despues"] > c["fin_antes"]
    ) or ((c["dias_despues"] or 0) > (c["dias_antes"] or 0))


def barras_por_año(trimestres):
    techo = -(-max(pct(t["con_dias"], t["contratos"]) for t in trimestres) // 10) * 10
    return "".join(
        f"<li{' class=ultima' if t is trimestres[-1] else ''}>"
        f"<b>{coma(p)} %</b>"
        f'<i style="height:{100 * p / techo:.1f}%"></i>'
        f"<span>{t['año']}</span></li>"
        for t in trimestres
        for p in [pct(t["con_dias"], t["contratos"])]
    )


def filas_entidades(entidades):
    filas = ""
    for i, e in enumerate(entidades):
        a = pct(e["con_dias_antes"], e["contratos_antes"])
        b = pct(e["con_dias"], e["contratos"])
        filas += (
            f'<tr{" data-extra" if i >= VISIBLES else ""}><th scope="row">{escape(e["entidad"])}</th>'
            f'<td class="riel" aria-hidden="true"><div>'
            f'<i class="tramo" style="left:{min(a, b)}%;width:{abs(b - a):.1f}%"></i>'
            f'<i class="antes" style="left:{a}%"></i><i class="ahora" style="left:{b}%"></i></div></td>'
            f"<td>{coma(a)} %</td><td>{coma(b)} %</td><td>{num(e['contratos'])}</td></tr>"
        )
    return filas


def filas_cambios(cambios):
    filas = ""
    for i, c in enumerate(cambios):
        detalle = "".join(
            f"<li><span>{nombre}</span> {mostrar(campo, antes)} "
            f'<i aria-hidden="true">→</i><span class="sr-only"> pasó a </span> <b>{mostrar(campo, despues)}</b></li>'
            for campo, nombre, antes, despues in distintos(c)
        )
        filas += (
            f"<li{' data-extra' if i >= VISIBLES else ''}><div><h3>{escape(c['entidad'])}</h3>"
            f"<p>{escape(c['tipo'] or 'Sin tipo')} · <code>{escape(c['id_contrato'])}</code></p></div>"
            f"<ul>{detalle}</ul></li>"
        )
    return filas


def tira_de_dias(dias):
    if len(dias) < 7:
        return ""
    dias = dias[-30:]
    techo = max(d["cambios"] for d in dias)
    barras = "".join(
        f'<li><i style="height:{100 * d["cambios"] / techo:.1f}%"></i>'
        f'<span class="sr-only">{fecha(d["fecha"])}: {num(d["cambios"])} cambios</span></li>'
        for d in dias
    )
    return (
        f'<figure class="tira"><ol>{barras}</ol><figcaption><span>{corta(dias[0]["fecha"])}</span>'
        f"<span>Contratos que cambiaron cada día (máximo: {num(techo)})</span><span>{corta(dias[-1]['fecha'])}</span></figcaption></figure>"
    )


def revisar_textos(tasas, eneros):
    if not (
        max(p for a, p in tasas.items() if a <= 2024) < 10 < tasas[2025]
        and eneros[2026] > 2 * eneros[2022]
    ):
        raise SystemExit(
            "Los datos ya no cuentan lo que dice la página: revisa los textos"
        )


def construir(datos, salida):
    trimestres = datos["trimestres"]
    tasas = {t["año"]: pct(t["con_dias"], t["contratos"]) for t in trimestres}
    eneros = {e["año"]: e for e in datos["eneros"]}
    tasa_enero = {a: pct(e["con_dias"], e["contratos"]) for a, e in eneros.items()}
    revisar_textos(tasas, tasa_enero)

    ultimo = trimestres[-1]["año"]
    antes = ultimo - 2
    entidades = datos["entidades"]
    suben = sum(
        e["con_dias"] / e["contratos"] > e["con_dias_antes"] / e["contratos_antes"]
        for e in entidades
    )
    dia = datos["cambios"][0]["fecha"] if datos["cambios"] else datos["foto"]
    del_dia = [c for c in datos["cambios"] if c["fecha"] == dia]
    del_dia.sort(
        key=lambda c: (not mas_plazo(c), c["valor_antes"] == c["valor_despues"])
    )
    conteos = [
        (sum(bool(mas_plazo(c)) for c in del_dia), "con más plazo"),
        (
            sum(c["valor_antes"] != c["valor_despues"] for c in del_dia),
            "con otro valor",
        ),
        (
            sum(
                c["estado_despues"] in CERRADOS
                and c["estado_antes"] != c["estado_despues"]
                for c in del_dia
            ),
            "cerrados o terminados",
        ),
    ]
    muestra = del_dia[:MAX_CAMBIOS]
    recorte = (
        f" Aquí hay {len(muestra)}; el resto está en el CSV."
        if len(muestra) < len(del_dia)
        else ""
    )

    hero = "".join(
        f'<li{" class=ultima" if t is trimestres[-1] else ""}><span class="h-nombre">Firmados en {t["año"]}</span>'
        f"<b>{coma(tasas[t['año']])} %</b>"
        f"<p>{num(t['con_dias'])} de {num(t['contratos'])} contratos</p></li>"
        for t in trimestres[-3:]
    )
    descripcion = (
        f"El {coma(tasas[ultimo])} % de los contratos públicos que Antioquia firmó de enero a marzo de {ultimo} "
        f"ya tiene días añadidos. En los de {antes} es el {coma(tasas[antes])} %. Historial diario de SECOP II."
    )
    css = (ESTATICOS / "estilo.css").read_text(encoding="utf-8")
    js = (ESTATICOS / "app.js").read_text(encoding="utf-8")

    salida.mkdir(exist_ok=True)
    shutil.copytree(ESTATICOS / "fuentes", salida / "fuentes", dirs_exist_ok=True)
    shutil.copy(ESTATICOS / "og.png", salida)
    with open(salida / "cambios.csv", "w", encoding="utf-8", newline="") as f:
        columnas = ["fecha", "id_contrato", "entidad", "tipo"] + [
            f"{campo}_{cuando}"
            for campo, _ in CAMPOS
            for cuando in ("antes", "despues")
        ]
        tabla = csv.DictWriter(f, columnas, extrasaction="ignore")
        tabla.writeheader()
        tabla.writerows(datos["cambios"])

    (salida / "index.html").write_text(
        f"""<!DOCTYPE html>
<html lang="es-CO">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Contratos que cambian</title>
<meta name="description" content="{descripcion}">
<meta name="theme-color" content="#0d1317">
<link rel="canonical" href="{SITIO}">
<link rel="icon" href="{FAVICON}">
<meta property="og:type" content="website">
<meta property="og:locale" content="es_CO">
<meta property="og:title" content="Contratos que cambian">
<meta property="og:description" content="{descripcion}">
<meta property="og:url" content="{SITIO}">
<meta property="og:image" content="{SITIO}og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="Contratos que cambian: porcentaje de contratos de Antioquia con días añadidos, por año de firma.">
<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="fuentes/instrument-sans.woff2" as="font" type="font/woff2" crossorigin>
<style>{css}</style>
<script>document.documentElement.classList.add("js")</script>
</head>
<body>
<a class="skip" href="#contenido">Saltar al informe</a>
<header class="wrap top">
<a class="brand" href="{PORTAFOLIO}">fabio<span>.refinery</span></a>
<nav aria-label="Enlaces del informe">
<a href="#metodo">Método</a>
<a href="cambios.csv" download>CSV</a>
<a href="{REPO}">Código</a>
</nav>
</header>
<main id="contenido">
<section class="wrap hero" aria-labelledby="titulo">
<div>
<h1 id="titulo">Contratos que cambian</h1>
<p class="respuesta">¿Cuánto cambia un contrato público después de firmarse? De los que Antioquia firmó de enero a marzo de {ultimo}, <strong>el {coma(tasas[ultimo])} %</strong> ya tiene días añadidos.</p>
</div>
<ol class="cifras" aria-label="Contratos con días añadidos, por año de firma">{hero}</ol>
</section>

<section class="wrap bloque" aria-labelledby="t-salto">
<div class="cabeza">
<h2 id="t-salto">El salto empezó en 2025</h2>
<p>Hasta 2024, los contratos con días añadidos nunca llegaron al 10 %. Comparo siempre los firmados de enero a marzo. Los más viejos han tenido más tiempo para prorrogarse y, aun así, tienen menos días añadidos.</p>
</div>
<ol class="barras" aria-label="Porcentaje de contratos con días añadidos, por año de firma">{barras_por_año(trimestres)}</ol>
<p class="nota">Contratos de Antioquia en SECOP II, según la foto del {fecha(datos["foto"])}. No cuento {num(datos["con_dias_imposibles"])} contratos con días añadidos negativos o de más de diez años, porque parecen errores de registro.</p>
</section>

<section class="wrap bloque" aria-labelledby="t-causa">
<div class="cabeza">
<h2 id="t-causa">Las elecciones no bastan para explicarlo</h2>
<p>Antes de unas elecciones presidenciales, la <a href="{CIRCULAR}">Ley de Garantías</a> restringe la contratación directa, y las entidades firman mucho en enero. Pasó en 2022 y en 2026, pero solo en 2026 se añadieron tantos días.</p>
</div>
<div class="marco"><table class="tabla">
<caption class="sr-only">Contratos firmados en enero de los dos años electorales</caption>
<thead><tr><th scope="col">Firmados en</th><th scope="col">Contratos</th><th scope="col">Con días añadidos</th></tr></thead>
<tbody>{"".join(f'<tr><th scope="row">Enero de {a}</th><td>{num(e["contratos"])}</td><td>{coma(tasa_enero[a])} %</td></tr>' for a, e in eneros.items())}</tbody>
</table></div>
<p class="nota">Quedan dos explicaciones: que ahora se prorrogue más o que ahora se registre mejor. Con una sola foto no se distinguen. Por eso guardo el historial de cada día.</p>
</section>

<section class="wrap bloque" aria-labelledby="t-entidades">
<div class="cabeza">
<h2 id="t-entidades">Subió en {suben} de {len(entidades)} entidades</h2>
<p>No es cosa de unas pocas. Comparo las entidades que firmaron al menos 50 contratos de enero a marzo, tanto en {antes} como en {ultimo}. Un porcentaje alto no es una falta: prorrogar es legal y a veces necesario.</p>
</div>
<div class="barra-lista">
<label class="buscar" for="buscar">Busca una entidad<input id="buscar" type="search" autocomplete="off" placeholder="Ej.: Envigado"></label>
<ul class="clave" aria-hidden="true"><li><i class="m antes"></i>{antes}</li><li><i class="m ahora"></i>{ultimo}</li></ul>
</div>
<div id="entidades" data-lista>
<table class="entidades">
<caption class="sr-only">Porcentaje de contratos con días añadidos por entidad, en {antes} y en {ultimo}</caption>
<thead><tr><th scope="col">Entidad</th><td aria-hidden="true"></td><th scope="col">{antes}</th><th scope="col">{ultimo}</th><th scope="col">Contratos {ultimo}</th></tr></thead>
<tbody>{filas_entidades(entidades)}</tbody>
</table>
<p class="vacio" role="status" hidden></p>
<button type="button" class="mas" hidden>Ver las {len(entidades)} entidades</button>
</div>
<p class="nota">De mayor a menor número de contratos en {ultimo}. Los nombres aparecen como están en SECOP II.</p>
</section>

<section class="wrap bloque" aria-labelledby="t-cambios">
<div class="cabeza">
<h2 id="t-cambios">Lo último que cambió</h2>
<p>En la foto del {fecha(dia)} cambiaron <strong>{num(len(del_dia))} contratos</strong> ya firmados: {", ".join(f"{num(n)} {texto}" for n, texto in conteos)}. Un contrato puede estar en varios grupos o en ninguno.{recorte}</p>
</div>
{tira_de_dias(datos["dias"])}
<div data-lista>
<ol class="cambios">{filas_cambios(muestra)}</ol>
<button type="button" class="mas" hidden>Ver {len(muestra)} cambios</button>
</div>
</section>

<section class="wrap bloque" id="metodo" aria-labelledby="t-metodo">
<div class="cabeza"><h2 id="t-metodo">Cómo lo sigo</h2></div>
<div class="metodo">
<div>
<p>SECOP II muestra cómo está cada contrato hoy, pero no siempre qué decía ayer. Cada día descargo la foto completa de Antioquia, la comparo con la anterior y guardo una versión nueva de cada contrato que cambió. Vigilo cinco datos: estado, inicio, fin, valor y días añadidos.</p>
<p>Que un contrato cambie no significa que algo ande mal: es una señal para mirar, no una acusación.</p>
<p>El historial empezó el {fecha(datos["desde"])}. Lo que cambió antes no se puede reconstruir, y los días añadidos son los que registra cada entidad. La descarga no incluye contratistas, documentos de identidad ni cuentas bancarias.</p>
</div>
<ul class="fichas">
<li><div><a href="{FUENTE}">SECOP II - Contratos Electrónicos</a><span>{num(datos["contratos"])} contratos de Antioquia en la foto del {fecha(datos["foto"])}.</span></div></li>
<li><div><a href="{REPO}">Código y pruebas</a><span>PySpark y Delta Lake en Databricks, con GitHub Actions.</span></div></li>
<li><div><a href="cambios.csv" download>Cambios en CSV</a><span>Los de los últimos 30 días, con el antes y el después.</span></div></li>
</ul>
</div>
</section>
</main>
<footer class="wrap pie">
<p>Datos de Colombia Compra Eficiente en datos.gov.co, procesados por mí. <a href="cambios.csv" download>El CSV</a> se comparte con licencia <a href="https://creativecommons.org/licenses/by-sa/4.0/deed.es">CC BY-SA 4.0</a>.</p>
<p>Lo hizo <a href="{PORTAFOLIO}">Fabio Marulanda</a>, que también mide <a href="{OBSERVATORIO}">si los datos abiertos se actualizan</a> y <a href="{HOMICIDIOS}">si las cifras de homicidios coinciden</a>.</p>
</footer>
<script>{js}</script>
</body>
</html>
""",
        encoding="utf-8",
    )
    print(f"{salida / 'index.html'}: foto del {datos['foto']}, {len(del_dia)} cambios")


if __name__ == "__main__":
    construir(
        json.loads(Path("datos/pagina.json").read_text(encoding="utf-8")), Path("sitio")
    )
