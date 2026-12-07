#!/usr/bin/env python3
"""Genera el sitio estático en dist/ a partir de site.config.json y data/*.json.

Uso:  python3 build.py
"""
import datetime
import html
import json
import shutil
from pathlib import Path
from urllib.parse import quote, urlsplit

RAIZ = Path(__file__).resolve().parent
DIST = RAIZ / "dist"
# Se vacía dist/ para que no queden páginas de productos que ya no existen.
if DIST.exists():
    for viejo in DIST.iterdir():
        shutil.rmtree(viejo) if viejo.is_dir() else viejo.unlink()


def leer(ruta):
    return json.loads((RAIZ / ruta).read_text(encoding="utf-8"))


cfg = leer("site.config.json")
tiendas = leer("data/tiendas.json")
guias = leer("data/guias.json")
historial = leer("data/historial.json") if (RAIZ / "data/historial.json").exists() else {}
cats = {c["slug"]: c for c in cfg["categorias"]}
ads = cfg["adsense"]
HOY = datetime.date.today()
EXT = 'target="_blank" rel="nofollow sponsored noopener"'


def esc(s):
    return html.escape(str(s), quote=True)


def clp(n):
    return "$" + f"{int(round(n)):,}".replace(",", ".")


# ---------- Datos ----------
# Enlaces de afiliado a tiendas cuyo precio no revisamos (p. ej. Mercado Libre):
# data/afiliados.json = {id de producto: [{"tienda": ..., "url": ...}]}. Se muestran sin precio.
afiliados = leer("data/afiliados.json") if (RAIZ / "data/afiliados.json").exists() else {}

productos = []
for p in leer("data/productos.json"):
    if p["categoria"] not in cats:
        raise SystemExit(f"Categoría desconocida en {p['id']}: {p['categoria']}")
    ofertas = []
    for o in p["ofertas"]:
        t = tiendas.get(o["tienda"])
        if not t:
            raise SystemExit(f"Tienda desconocida en {p['id']}: {o['tienda']}")
        # Si la oferta trae "url" (enlace directo o de afiliado) se usa tal cual;
        # si no, se enlaza a la búsqueda del producto en la tienda.
        href = o.get("url") or t["buscar"].replace("{q}", quote(p["nombre"].replace('"', "")))
        ofertas.append({**o, "t": t, "href": href})
    if not ofertas:
        continue  # sin precio vigente en ninguna tienda: no se publica
    ofertas.sort(key=lambda o: o["precio"])
    mejor = ofertas[0]
    normal = max(p["precioNormal"], mejor["precio"])
    p.update(
        ofertas=ofertas, mejor=mejor, normal=normal, cat=cats[p["categoria"]],
        dcto=round((1 - mejor["precio"] / normal) * 100), ahorro=normal - mejor["precio"],
    )
    productos.append(p)
productos.sort(key=lambda p: -p["dcto"])
if not productos:
    raise SystemExit("No hay productos con ofertas en data/productos.json")
TIENDAS_USADAS = len({o["tienda"] for p in productos for o in p["ofertas"]})


def pago(o):
    """Aviso cuando el precio de la tienda exige un medio de pago (efectivo o transferencia)."""
    return f' <small class="pago">{esc(o["t"]["nota"])}</small>' if o["t"].get("nota") else ""


def figura(p, clase="emoji"):
    """Foto del producto si existe; si no, el ícono de la categoría."""
    if p.get("imagen"):
        return f'<img class="foto" src="{esc(p["imagen"])}" alt="{esc(p["nombre"])}" loading="lazy" decoding="async" referrerpolicy="no-referrer">'
    return f'<span class="{clase}" aria-hidden="true">{p["emoji"]}</span>'


def con_foto(p):
    return " tiene-foto" if p.get("imagen") else ""


def insignia(p):
    return f'<span class="badge">-{p["dcto"]}%</span>' if p["dcto"] > 0 else ""


def fecha(iso):
    return datetime.date.fromisoformat(iso).strftime("%d-%m-%Y")


# ---------- Componentes ----------
def guias_de(cat, r, titulo="Guías para elegir mejor"):
    """Guías de compra relacionadas con una categoría."""
    lista = [g for g in guias if g.get("categoria") == cat]
    if not lista:
        return ""
    items = "".join(
        f'<a class="guia-card" href="{r}guias/{g["slug"]}.html"><span aria-hidden="true">{g["emoji"]}</span><h3>{esc(g["titulo"])}</h3><p>{esc(g["resumen"])}</p></a>'
        for g in lista
    )
    return f'<section><div class="titulo"><h2>{titulo}</h2></div><div class="guias">{items}</div></section>'


def historial_html(p):
    """Precio más bajo de cada día en que se revisó el producto."""
    puntos = [(datetime.date.fromisoformat(d), v) for d, v in historial.get(p["id"], [])]
    if not puntos:
        return ""
    desde = puntos[0][0].strftime("%d-%m-%Y")
    if len(puntos) < 2:
        cuerpo = f"<p>Seguimos el precio de este producto desde el {desde}, cuando costaba {clp(puntos[0][1])}. A medida que lo revisemos cada día, aquí verás el precio más bajo y el más alto que hayamos visto.</p>"
    else:
        bajo = min(puntos, key=lambda x: x[1])
        alto = max(puntos, key=lambda x: x[1])
        hoy = puntos[-1][1]
        if hoy <= bajo[1]:
            frase = f"El precio actual es el más bajo que hemos visto desde el {desde}."
        else:
            frase = f"El precio actual está {clp(hoy - bajo[1])} sobre el más bajo que hemos visto, el {bajo[0].strftime('%d-%m-%Y')}."
        dias = max((puntos[-1][0] - puntos[0][0]).days, 1)
        rango = max(alto[1] - bajo[1], 1)
        xy = [(round((d - puntos[0][0]).days / dias * 600, 1), round(105 - (v - bajo[1]) / rango * 90, 1)) for d, v in puntos]
        # Línea escalonada: el precio se mantiene hasta el siguiente cambio.
        trazo = [xy[0]]
        for a, c in zip(xy, xy[1:]):
            trazo += [(c[0], a[1]), c]
        linea = " ".join(f"{x},{y}" for x, y in trazo)
        cuerpo = f"""<p>{frase}</p>
<svg class="hist-svg" viewBox="0 0 600 120" preserveAspectRatio="none" role="img" aria-label="Precio entre el {desde} y el {puntos[-1][0].strftime('%d-%m-%Y')}: mínimo {clp(bajo[1])}, máximo {clp(alto[1])}"><polyline points="{linea}"/></svg>
<dl class="specs"><div><dt>Más bajo visto</dt><dd>{clp(bajo[1])} · {bajo[0].strftime('%d-%m-%Y')}</dd></div>
<div><dt>Más alto visto</dt><dd>{clp(alto[1])} · {alto[0].strftime('%d-%m-%Y')}</dd></div>
<div><dt>Días revisados</dt><dd>{len(puntos)} desde el {desde}</dd></div></dl>"""
    return f'<section><div class="titulo"><h2>Historial de precios</h2></div><div class="hist">{cuerpo}<p class="visto">Mejor precio que encontramos cada día entre las tiendas que revisamos, sin tarjetas de tienda.</p></div></section>'


def anuncio(nombre, clase=""):
    slot = ads["slots"].get(nombre)
    if ads["client"] and slot:
        return (
            f'<div class="ad {clase}"><span class="ad-tag">Publicidad</span>'
            f'<ins class="adsbygoogle" style="display:block" data-ad-client="{esc(ads["client"])}" '
            f'data-ad-slot="{esc(slot)}" data-ad-format="auto" data-full-width-responsive="true"></ins>'
            "<script>(adsbygoogle = window.adsbygoogle || []).push({});</script></div>"
        )
    if ads["client"] or not ads.get("mostrarEspacios"):
        return ""  # sin bloque manual: quedan solo los anuncios automáticos (o nada, si aún no hay AdSense)
    return (
        f'<div class="ad ad-demo {clase}"><span class="ad-tag">Publicidad</span>'
        f"<p>Espacio para anuncio de AdSense · <code>{esc(nombre)}</code></p></div>"
    )


def tarjeta(p, r):
    m = p["mejor"]
    n = len(p["ofertas"])
    url = f"{r}producto/{p['id']}.html"
    return f"""<article class="card" data-nombre="{esc(p['nombre'] + ' ' + p['marca'])}" data-precio="{m['precio']}" data-dcto="{p['dcto']}" data-tiendas="{' '.join(o['tienda'] for o in p['ofertas'])}">
  <a class="card-media{con_foto(p)}" href="{url}" style="--h:{p['cat']['tono']}" tabindex="-1" aria-hidden="true">{figura(p)}{insignia(p)}</a>
  <div class="card-body">
    <p class="marca">{esc(p['marca'])}</p>
    <h3><a href="{url}">{esc(p['nombre'])}</a></h3>
    <p class="precios"><strong>{clp(m['precio'])}</strong> <s>{clp(p['normal'])}</s></p>
    <p class="mejor"><i style="background:{m['t']['color']}"></i>Mejor precio en <b>{esc(m['t']['nombre'])}</b> · {n} tienda{'s' if n != 1 else ''}</p>
    <a class="btn" href="{esc(m['href'])}" {EXT}>Ver oferta <span aria-hidden="true">↗</span></a>
  </div>
</article>"""


def grilla(lista, r, interactiva=True):
    partes = []
    for i, p in enumerate(lista, 1):
        partes.append(tarjeta(p, r))
        if interactiva and i % 8 == 0 and i < len(lista):
            partes.append(anuncio("listado", "card-ad"))
    attr = " data-grid" if interactiva else ""
    return f'<div class="grid"{attr}>{"".join(partes)}</div>'


def barra(lista):
    usadas = sorted({o["tienda"] for p in lista for o in p["ofertas"]}, key=lambda t: tiendas[t]["nombre"])
    opciones = "".join(f'<option value="{t}">{esc(tiendas[t]["nombre"])}</option>' for t in usadas)
    return f"""<div class="barra">
  <label class="campo campo-buscar"><span class="sr">Buscar producto</span><input type="search" data-buscar placeholder="Buscar por producto o marca…" autocomplete="off"></label>
  <label class="campo"><span class="sr">Tienda</span><select data-tienda><option value="">Todas las tiendas</option>{opciones}</select></label>
  <label class="campo"><span class="sr">Ordenar</span><select data-orden><option value="dcto">Mayor descuento</option><option value="precio-asc">Menor precio</option><option value="precio-desc">Mayor precio</option></select></label>
  <p class="cuenta" data-cuenta aria-live="polite">{len(lista)} ofertas</p>
</div>"""


VACIO = '<p class="vacio" data-vacio hidden>No encontramos ofertas con esos filtros. Prueba con otra búsqueda.</p>'

TEMA_JS = "<script>try{var t=localStorage.getItem('tema');if(t)document.documentElement.dataset.theme=t}catch(e){}</script>"

rutas = []


def pagina(ruta, titulo, desc, cuerpo, jsonld=None, r=None, indexar=True):
    if r is None:
        r = "../" * ruta.count("/")
    if indexar:
        rutas.append(ruta)
    nav = "".join(
        f'<a href="{r}categoria/{c["slug"]}.html"><span aria-hidden="true">{c["emoji"]}</span> {esc(c["nombre"])}</a>'
        for c in cfg["categorias"]
    )
    medidor = ""
    if cfg.get("cloudflareAnalytics"):
        medidor = (
            "<script defer src=\"https://static.cloudflareinsights.com/beacon.min.js\" "
            "data-cf-beacon='{\"token\": \"" + esc(cfg["cloudflareAnalytics"]) + "\"}'></script>"
        )
    adsense = ""
    if ads["client"]:
        adsense = (
            '<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='
            + esc(ads["client"]) + '" crossorigin="anonymous"></script>'
        )
    ld = ""
    if jsonld:
        ld = '<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False).replace("</", "<\\/") + "</script>"
    demo = ""
    if cfg["modoDemo"]:
        demo = '<p class="demo">Modo demo: los precios y descuentos son datos de ejemplo, no ofertas vigentes.</p>'
    canonica = cfg["url"].rstrip("/") + "/" + ("" if ruta == "index.html" else ruta)
    doc = f"""<!doctype html>
<html lang="es-CL">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(titulo)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{esc(canonica)}">
<meta property="og:title" content="{esc(titulo)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:url" content="{esc(canonica)}">
<link rel="icon" href="{r}assets/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700;12..96,800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="{r}assets/styles.css">
{TEMA_JS}
{adsense}
{medidor}
{ld}
</head>
<body>
{demo}
<header class="top">
  <div class="wrap top-in">
    <a class="logo" href="{r}index.html"><span class="logo-mark" aria-hidden="true">%</span>{esc(cfg['nombre'])}</a>
    <nav class="nav" aria-label="Categorías">{nav}<a href="{r}guias/index.html">Guías</a></nav>
    <button class="tema" type="button" data-tema aria-label="Cambiar entre tema claro y oscuro">◐</button>
  </div>
</header>
<main class="wrap">
{cuerpo(r)}
</main>
<footer class="pie">
  <div class="wrap pie-in">
    <div>
      <a class="logo" href="{r}index.html"><span class="logo-mark" aria-hidden="true">%</span>{esc(cfg['nombre'])}</a>
      <p>{esc(cfg['descripcion'])}</p>
    </div>
    <nav aria-label="Información">
      <a href="{r}acerca.html">Acerca de</a>
      <a href="{r}guias/index.html">Guías de compra</a>
      <a href="{r}privacidad.html">Privacidad y cookies</a>
      <a href="{r}contacto.html">Contacto</a>
    </nav>
    <p class="legal">{esc(cfg['nombre'])} no vende productos: enlazamos a las tiendas, que son responsables del precio final, el stock y el despacho. Los precios pueden cambiar sin aviso; confirma siempre en la tienda. Algunos enlaces pueden ser de afiliado. Actualizado el {HOY.strftime('%d-%m-%Y')}.</p>
  </div>
</footer>
<div class="cookies" data-cookies hidden>
  <p>Usamos cookies propias y de terceros (como Google) para medir visitas y mostrar publicidad. <a href="{r}privacidad.html">Más información</a></p>
  <button class="btn" type="button">Entendido</button>
</div>
<script src="{r}assets/app.js" defer></script>
</body>
</html>
"""
    destino = DIST / ruta
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(doc, encoding="utf-8")


# ---------- Páginas ----------
def inicio(r):
    top = productos[:3]
    top_html = "".join(
        f"""<a class="top-item" href="{r}producto/{p['id']}.html">
      <span class="top-emoji{con_foto(p)}" style="--h:{p['cat']['tono']}" aria-hidden="true">{figura(p, "")}</span>
      <span class="top-txt"><b>{esc(p['nombre'])}</b><span>{clp(p['mejor']['precio'])} en {esc(p['mejor']['t']['nombre'])}</span></span>
      {insignia(p)}</a>"""
        for p in top
    )
    chips = "".join(
        f'<a class="chip" href="{r}categoria/{c["slug"]}.html" style="--h:{c["tono"]}"><span aria-hidden="true">{c["emoji"]}</span>{esc(c["nombre"])}'
        f'<small>{sum(1 for p in productos if p["categoria"] == c["slug"])}</small></a>'
        for c in cfg["categorias"]
    )
    guias_html = "".join(
        f'<a class="guia-card" href="{r}guias/{g["slug"]}.html"><span aria-hidden="true">{g["emoji"]}</span><h3>{esc(g["titulo"])}</h3><p>{esc(g["resumen"])}</p></a>'
        for g in guias[:6]
    )
    return f"""<section class="hero">
  <div class="hero-txt">
    <p class="eyebrow">Comparador de ofertas · Chile</p>
    <h1>El mismo producto, <em>al precio más bajo</em>.</h1>
    <p class="lead">Revisamos {TIENDAS_USADAS} tiendas y te mostramos dónde está más barato cada producto. Un clic y llegas directo a la oferta.</p>
    <form class="hero-form" data-hero role="search">
      <input type="search" name="q" placeholder="¿Qué necesitas? Ej: refrigerador, smart TV…" aria-label="Buscar ofertas" autocomplete="off">
      <button class="btn btn-xl" type="submit">Buscar</button>
    </form>
    <ul class="stats">
      <li><b>{len(productos)}</b> ofertas</li>
      <li><b>{TIENDAS_USADAS}</b> tiendas</li>
      <li>hasta <b>{productos[0]['dcto']}%</b> dcto.</li>
    </ul>
  </div>
  <aside class="hero-top" aria-label="Mayores descuentos">
    <h2>🔥 Mayores descuentos</h2>
    {top_html}
  </aside>
</section>
<section aria-label="Categorías"><div class="chips">{chips}</div></section>
{anuncio('superior')}
<section id="ofertas">
  <div class="titulo"><h2>Todas las ofertas</h2></div>
  {barra(productos)}
  {grilla(productos, r)}
  {VACIO}
</section>
<section>
  <div class="titulo"><h2>Guías para comprar mejor</h2><a href="{r}guias/index.html">Ver todas →</a></div>
  <div class="guias">{guias_html}</div>
</section>"""


pagina("index.html", f"{cfg['nombre']} — {cfg['lema']}", cfg["descripcion"], inicio)

for c in cfg["categorias"]:
    lista = [p for p in productos if p["categoria"] == c["slug"]]
    if not lista:
        continue

    def cuerpo_cat(r, c=c, lista=lista):
        return f"""<nav class="migas" aria-label="Ruta"><a href="{r}index.html">Inicio</a> › <span>{esc(c['nombre'])}</span></nav>
<header class="cab"><span class="cab-emoji" style="--h:{c['tono']}" aria-hidden="true">{c['emoji']}</span>
  <div><h1>Ofertas en {esc(c['nombre'])}</h1><p class="lead">Compara precios entre tiendas y encuentra el más bajo. Hasta {lista[0]['dcto']}% de descuento.</p></div></header>
{barra(lista)}
{grilla(lista, r)}
{VACIO}
{anuncio('superior')}
{guias_de(c["slug"], r)}"""

    pagina(
        f"categoria/{c['slug']}.html",
        f"Ofertas en {c['nombre']} | {cfg['nombre']}",
        f"Compara precios de {c['nombre'].lower()} en las principales tiendas de Chile y encuentra la mejor oferta.",
        cuerpo_cat,
    )

def descripcion(p):
    n = len(p["ofertas"])
    return p.get("descripcion") or f"Compara el precio de {p['nombre']} en {n} tienda{'s' if n != 1 else ''} y compra donde esté más barato."


for p in productos:
    def cuerpo_prod(r, p=p):
        m = p["mejor"]
        filas = ""
        for i, o in enumerate(p["ofertas"]):
            dif = o["precio"] - m["precio"]
            nota = '<span class="tag-mejor">Mejor precio</span>' if i == 0 else f'<span class="dif">+{clp(dif)}</span>'
            filas += f"""<li class="oferta{' es-mejor' if i == 0 else ''}">
        <span class="tienda"><i style="background:{o['t']['color']}"></i>{esc(o['t']['nombre'])}{pago(o)}</span>
        {nota}
        <strong>{clp(o['precio'])}</strong>
        <a class="btn{'' if i == 0 else ' btn-sec'}" href="{esc(o['href'])}" {EXT}>Ir a la tienda <span aria-hidden="true">↗</span></a></li>"""
        for x in afiliados.get(p["id"], []):
            t = tiendas[x["tienda"]]
            filas += f"""<li class="oferta">
        <span class="tienda"><i style="background:{t['color']}"></i>{esc(t['nombre'])} <small class="pago">enlace de afiliado</small></span>
        <span class="dif">No revisamos este precio</span>
        <strong class="sin-precio">Ver en la tienda</strong>
        <a class="btn btn-sec" href="{esc(x['url'])}" {EXT}>Ver precio <span aria-hidden="true">↗</span></a></li>"""
        specs = "".join(f"<div><dt>{esc(k)}</dt><dd>{esc(v)}</dd></div>" for k, v in p.get("specs", {}).items())
        rel = [x for x in productos if x["categoria"] == p["categoria"] and x["id"] != p["id"]][:4]
        rel_html = ""
        if rel:
            rel_html = f'<section><div class="titulo"><h2>Más ofertas en {esc(p["cat"]["nombre"])}</h2></div>{grilla(rel, r, False)}</section>'
        ahorro = f'<p class="ahorro">Ahorras {clp(p["ahorro"])} respecto del precio normal informado por las tiendas.</p>' if p["ahorro"] > 0 else ""
        if p.get("actualizado"):
            ahorro += f'<p class="visto">Precios vistos el {fecha(p["actualizado"])}. Pueden haber cambiado: confirma en la tienda.</p>'
        return f"""<nav class="migas" aria-label="Ruta"><a href="{r}index.html">Inicio</a> › <a href="{r}categoria/{p['cat']['slug']}.html">{esc(p['cat']['nombre'])}</a> › <span>{esc(p['nombre'])}</span></nav>
<article class="prod">
  <div class="prod-media{con_foto(p)}" style="--h:{p['cat']['tono']}">{figura(p)}{insignia(p)}</div>
  <div class="prod-info">
    <p class="marca">{esc(p['marca'])}</p>
    <h1>{esc(p['nombre'])}</h1>
    <p class="lead">{esc(descripcion(p))}</p>
    <div class="prod-precio">
      <div><small>Mejor precio en {esc(m['t']['nombre'])}</small><strong>{clp(m['precio'])}</strong><s>Normal {clp(p['normal'])}</s>{pago(m)}</div>
      <a class="btn btn-xl" href="{esc(m['href'])}" {EXT}>Ver oferta en {esc(m['t']['nombre'])} <span aria-hidden="true">↗</span></a>
    </div>
    {ahorro}
  </div>
</article>
<section>
  <div class="titulo"><h2>Compara en {len(p['ofertas'])} tiendas</h2></div>
  <ul class="ofertas">{filas}</ul>
</section>
{historial_html(p)}
{anuncio('producto')}
<section><div class="titulo"><h2>Características</h2></div><dl class="specs">{specs}</dl></section>
{guias_de(p["categoria"], r, "Antes de comprar")}
{rel_html}"""

    ld = None
    if not cfg["modoDemo"]:
        ld = {
            "@context": "https://schema.org", "@type": "Product", "name": p["nombre"],
            "brand": {"@type": "Brand", "name": p["marca"]}, "description": descripcion(p), **({"image": p["imagen"]} if p.get("imagen") else {}),
            "offers": {
                "@type": "AggregateOffer", "priceCurrency": "CLP", "offerCount": len(p["ofertas"]),
                "lowPrice": p["ofertas"][0]["precio"], "highPrice": p["ofertas"][-1]["precio"],
            },
        }
    pagina(
        f"producto/{p['id']}.html",
        f"{p['nombre']} desde {clp(p['mejor']['precio'])} | {cfg['nombre']}",
        descripcion(p),
        cuerpo_prod, ld,
    )


def guias_indice(r):
    items = "".join(
        f'<a class="guia-card" href="{r}guias/{g["slug"]}.html"><span aria-hidden="true">{g["emoji"]}</span><h3>{esc(g["titulo"])}</h3><p>{esc(g["resumen"])}</p></a>'
        for g in guias
    )
    return f"""<header class="cab"><div><h1>Guías de compra</h1><p class="lead">Consejos prácticos para elegir bien y pagar menos.</p></div></header>
<div class="guias">{items}</div>"""


pagina("guias/index.html", f"Guías de compra | {cfg['nombre']}", "Guías y consejos para comprar electrodomésticos y tecnología al mejor precio.", guias_indice)

for g in guias:
    def cuerpo_guia(r, g=g):
        secciones = "".join(f"<h2>{esc(s['h'])}</h2><p>{esc(s['p'])}</p>" for s in g["secciones"])
        c = cats.get(g.get("categoria"))
        if c:
            boton = f'<a class="btn" href="{r}categoria/{c["slug"]}.html">Ver ofertas en {esc(c["nombre"])}</a>'
        else:
            boton = f'<a class="btn" href="{r}index.html#ofertas">Ver las ofertas de hoy</a>'
        i = guias.index(g)
        vecinas = [guias[(i + k) % len(guias)] for k in (1, 2, 3)]
        otras = "".join(
            f'<a class="guia-card" href="{r}guias/{o["slug"]}.html"><span aria-hidden="true">{o["emoji"]}</span><h3>{esc(o["titulo"])}</h3><p>{esc(o["resumen"])}</p></a>'
            for o in vecinas
        )
        return f"""<nav class="migas" aria-label="Ruta"><a href="{r}index.html">Inicio</a> › <a href="{r}guias/index.html">Guías</a> › <span>{esc(g['titulo'])}</span></nav>
<article class="texto"><h1>{esc(g['titulo'])}</h1><p class="lead">{esc(g['resumen'])}</p>
{secciones}
{anuncio('guia')}
<p>{boton}</p></article>
<section><div class="titulo"><h2>Otras guías</h2><a href="{r}guias/index.html">Ver todas →</a></div><div class="guias">{otras}</div></section>"""

    pagina(f"guias/{g['slug']}.html", f"{g['titulo']} | {cfg['nombre']}", g["resumen"], cuerpo_guia)

N, MAIL = esc(cfg["nombre"]), esc(cfg["contacto"])
ESTATICAS = {
    "acerca.html": ("Acerca de", f"""<h1>Acerca de {N}</h1>
<p class="lead">{esc(cfg['descripcion'])}</p>
<h2>Cómo funciona</h2>
<p>Reunimos el precio de un mismo producto en distintas tiendas y lo ordenamos de menor a mayor. Cuando eliges una oferta te llevamos al sitio de la tienda, donde se realiza la compra.</p>
<h2>Cómo se financia</h2>
<p>El sitio es gratuito. Se financia con publicidad y, en algunos casos, con enlaces de afiliado: si compras después de hacer clic, la tienda puede pagarnos una comisión sin costo adicional para ti. Eso no cambia el orden de los precios.</p>
<h2>Qué no hacemos</h2>
<p>{N} no vende productos ni procesa pagos. El precio final, el stock, el despacho y la garantía dependen de cada tienda.</p>"""),
    "privacidad.html": ("Privacidad y cookies", f"""<h1>Política de privacidad y cookies</h1>
<p class="lead">Última actualización: {HOY.strftime('%d-%m-%Y')}.</p>
<h2>Datos que tratamos</h2>
<p>{N} no pide registro ni recopila datos personales de forma directa. Tu preferencia de tema y el aviso de cookies se guardan solo en tu navegador.</p>
<h2>Publicidad de Google</h2>
<p>Este sitio muestra anuncios mediante Google AdSense. Google y otros proveedores externos usan cookies para mostrar anuncios basados en tus visitas anteriores a este y a otros sitios web. Puedes desactivar la publicidad personalizada en la <a href="https://adssettings.google.com" target="_blank" rel="noopener">configuración de anuncios de Google</a> y conocer cómo usa Google la información en <a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener">esta página</a>.</p>
<h2>Medición de visitas</h2>
<p>Contamos las visitas con Cloudflare Web Analytics, que no usa cookies ni identifica a cada visitante: solo registra datos agregados, como qué páginas se ven y desde qué sitio llegan las visitas.</p>
<h2>Enlaces a tiendas</h2>
<p>Al hacer clic en una oferta sales de {N} y se aplica la política de privacidad de la tienda. Algunos enlaces pueden incluir un identificador de afiliado.</p>
<h2>Contacto</h2>
<p>Para consultas sobre privacidad escríbenos a <a href="mailto:{MAIL}">{MAIL}</a>.</p>"""),
    "contacto.html": ("Contacto", f"""<h1>Contacto</h1>
<p class="lead">¿Viste un precio desactualizado o quieres sugerir una tienda o producto?</p>
<p>Escríbenos a <a href="mailto:{MAIL}">{MAIL}</a> y lo revisamos.</p>
<p>Si tienes un problema con una compra, el contacto es directamente con la tienda donde la hiciste.</p>"""),
}
for ruta, (titulo, cuerpo) in ESTATICAS.items():
    pagina(ruta, f"{titulo} | {cfg['nombre']}", f"{titulo} de {cfg['nombre']}.", lambda r, cuerpo=cuerpo: f'<article class="texto">{cuerpo}</article>')

# La página 404 se sirve desde cualquier dirección, así que sus enlaces parten de la raíz del sitio.
RAIZ_WEB = urlsplit(cfg["url"]).path.rstrip("/") + "/"
pagina(
    "404.html", f"Página no encontrada | {cfg['nombre']}", "La página que buscas no existe.",
    lambda r: f'<article class="texto"><h1>No encontramos esa página</h1><p class="lead">Puede que la oferta haya terminado o que el enlace esté mal escrito.</p><p><a class="btn" href="{r}index.html">Ver las ofertas de hoy</a></p></article>',
    r=RAIZ_WEB, indexar=False,
)

# ---------- Archivos auxiliares ----------
shutil.copytree(RAIZ / "assets", DIST / "assets", dirs_exist_ok=True)
base = cfg["url"].rstrip("/")
urls = "".join(
    f"<url><loc>{esc(base + '/' + ('' if x == 'index.html' else x))}</loc><lastmod>{HOY.isoformat()}</lastmod></url>" for x in rutas
)
(DIST / "sitemap.xml").write_text(
    f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>', encoding="utf-8"
)
if cfg.get("googleVerificacion"):
    (DIST / cfg["googleVerificacion"]).write_text("google-site-verification: " + cfg["googleVerificacion"], encoding="utf-8")
(DIST / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n", encoding="utf-8")
if ads["client"]:
    (DIST / "ads.txt").write_text(f"google.com, {ads['client'].replace('ca-', '')}, DIRECT, f08c47fec0942fa0\n", encoding="utf-8")

pendientes = []
if "tudominio" in cfg["url"]:
    pendientes.append('"url" sigue siendo la de ejemplo: los enlaces canónicos y el sitemap quedarán mal')
if "tudominio" in cfg["contacto"]:
    pendientes.append('"contacto" sigue siendo el correo de ejemplo')
if not ads["client"]:
    pendientes.append("sin ID de AdSense: el sitio se publica sin anuncios ni ads.txt")
if cfg["modoDemo"]:
    pendientes.append("modoDemo está activo")
for x in pendientes:
    print("  PENDIENTE antes de publicar:", x)
print(f"Listo: {len(rutas)} páginas, {len(productos)} productos, {TIENDAS_USADAS} tiendas → dist/")
