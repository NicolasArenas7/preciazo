#!/usr/bin/env python3
"""Actualiza data/productos.json con precios reales leídos de las tiendas.

Para cada búsqueda de data/consultas.json consulta el listado público de cada
tienda, reconoce el mismo modelo en dos o más tiendas y guarda sus precios.

- Respeta el robots.txt de cada tienda y espera entre peticiones.
- Se identifica con su propio User-Agent; si una tienda bloquea el acceso, se omite.
- Los productos agregados a mano (sin "auto": true) no se tocan.

Uso:  python3 actualizar_precios.py && python3 build.py
"""
import datetime
import html
import json
import re
import time
import unicodedata
import urllib.error
import urllib.request
import urllib.robotparser
from pathlib import Path
from urllib.parse import quote, urlsplit

RAIZ = Path(__file__).resolve().parent
UA = "price-checker/0.1"
PAUSA = 2.5          # segundos entre peticiones a una misma tienda
MAX_POR_CONSULTA = 8  # productos que se conservan por búsqueda
MAX_RAZON = 1.5      # si una tienda cobra 50 % más que otra, se asume que no es el mismo producto

_ultimo, _robots = {}, {}


def bajar(url):
    """Devuelve el HTML de la URL, o None si no está permitido o falla."""
    host = urlsplit(url).netloc
    if host not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            req = urllib.request.Request(f"https://{host}/robots.txt", headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                rp.parse(r.read().decode("utf-8", "replace").splitlines())
        except Exception:
            rp.parse([])
        _robots[host] = rp
    if not _robots[host].can_fetch(UA, url):
        print(f"   robots.txt no permite {url}")
        return None
    espera = PAUSA - (time.time() - _ultimo.get(host, 0))
    if espera > 0:
        time.sleep(espera)
    _ultimo[host] = time.time()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "es-CL"})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read().decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        print(f"   sin acceso a {host}: {e}")
        return None


def numero(v):
    if isinstance(v, list):
        v = v[0] if v else 0
    if isinstance(v, (int, float)):
        return int(v)
    return int(re.sub(r"\D", "", str(v)) or 0)


def next_data(h):
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
    try:
        return json.loads(m.group(1))["props"]["pageProps"] if m else {}
    except (ValueError, KeyError):
        return {}


def precios_grupo_falabella(prices):
    """(precio sin tarjeta de la tienda, precio normal). El precio con tarjeta CMR se ignora."""
    vals = []
    for p in prices or []:
        v = numero(p.get("priceWithoutFormatting") or p.get("price"))
        if v:
            vals.append((str(p.get("type", "")).lower(), v))
    sin_tarjeta = [v for t, v in vals if "cmr" not in t]
    if not sin_tarjeta:
        return None, None
    return min(sin_tarjeta), max(v for _, v in vals)


def foto(urls):
    """Primera foto del artículo, en tamaño de tarjeta."""
    if isinstance(urls, str):
        urls = [urls]
    u = next((x for x in urls or [] if isinstance(x, str) and x.startswith("https://")), "")
    if u.startswith("https://media.falabella.com/") and u.endswith("/public"):
        u = u[: -len("public")] + "w=480,h=480,fit=pad"
    return u


# ---------- Una función por tienda: búsqueda -> lista de artículos ----------
def falabella(q):
    h = bajar("https://www.falabella.com/falabella-cl/search?Ntt=" + quote(q))
    for r in (next_data(h).get("results") or []) if h else []:
        precio, normal = precios_grupo_falabella(r.get("prices"))
        if precio and r.get("url"):
            yield dict(tienda="falabella", nombre=r.get("displayName", ""), marca=r.get("brand", ""), url=r["url"], precio=precio, normal=normal, imagen=foto(r.get("mediaUrls")))


def sodimac(q):
    h = bajar("https://www.sodimac.cl/sodimac-cl/search?Ntt=" + quote(q))
    datos = (next_data(h).get("searchProps") or {}).get("searchData") or {} if h else {}
    for r in datos.get("results") or []:
        precio, normal = precios_grupo_falabella(r.get("prices"))
        if precio and r.get("skuId"):
            specs = {x["key"]: x["value"] for x in (r.get("highlights") or [])[:5] if x.get("key") and x.get("value")}
            yield dict(
                tienda="sodimac", nombre=r.get("displayName", ""), marca=r.get("brand", ""), modelo=r.get("model", ""),
                url="https://www.sodimac.cl/sodimac-cl/search?Ntt=" + quote(str(r["skuId"])), precio=precio, normal=normal, specs=specs, imagen=foto(r.get("mediaUrls")),
            )


def paris(q):
    h = bajar("https://www.paris.cl/search/?q=" + quote(q))
    for m in re.finditer(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', h or "", re.S):
        try:
            ld = json.loads(m.group(1))
        except ValueError:
            continue
        if not isinstance(ld, dict) or not isinstance(ld.get("mainEntity"), dict):
            continue
        for el in ld["mainEntity"].get("itemListElement") or []:
            it = el.get("item") or {}
            oferta = it.get("offers") or {}
            if isinstance(oferta, list):
                oferta = oferta[0] if oferta else {}
            precio = numero(oferta.get("price"))
            if precio and it.get("url"):
                yield dict(tienda="paris", nombre=it.get("name", ""), marca=(it.get("brand") or {}).get("name", ""), url=it["url"], precio=precio, normal=None, imagen=foto(it.get("image")))


# ---------- Tiendas de computación: se lee el listado de una categoría, no la búsqueda ----------
# Su precio de listado es el de efectivo o transferencia; el sitio lo avisa junto al precio.
def _texto(x):
    return html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", x))).strip()


def wei(url):
    h = bajar(url + "?view=icon&perpage=40&page=0&order=disponibilidad")
    for b in (h or "").split('class="box-producto"')[1:]:
        m = re.search(r'class="box-name">\s*<a href="([^"]+)">\s*(?:<span>(.*?)</span>\s*-)?(.*?)</a>', b, re.S)
        precio = re.search(r'class="box-price">.*?\$\s*([\d.]+)', b, re.S)
        img = re.search(r'<img src="([^"?]+)', b)
        if not m or not precio or not re.search(r"\d+\s+unidad", b):
            continue  # sin stock o sin precio
        marca = _texto(m.group(2) or "")
        nombre = _texto(m.group(3))
        if marca and nombre.upper().startswith(marca.upper() + " - "):
            nombre = nombre[len(marca) + 3:]
        yield dict(tienda="wei", nombre=nombre, marca=marca, url=m.group(1), precio=numero(precio.group(1)), normal=None, imagen=img.group(1) if img else "")


def bip(url):
    h = bajar(url)
    partes = (h or "").split('class="product-details"')
    for antes, b in zip(partes, partes[1:]):
        m = re.search(r'<a href="(https://bip\.cl/[^"]+)"[^>]*>\s*<h5[^>]*>(.*?)</h5>', b, re.S)
        precio = re.search(r'<h3 class="theme-color">\s*\$\s*([\d.]+)', b)
        marca = re.search(r'<span class="font-light grid-content">(.*?)</span>', b, re.S)
        if not m or not precio or "Disponible" not in b.split("</h3>", 1)[-1][:200]:
            continue
        img = re.findall(r'<img[^>]*src="(https://[^"]+)"', antes)
        yield dict(tienda="bip", nombre=_texto(m.group(2)), marca=_texto(marca.group(1)) if marca else "", url=m.group(1), precio=numero(precio.group(1)), normal=None, imagen=img[-1] if img else "")


TIENDAS = [falabella, paris, sodimac]
LISTADOS = {"wei": wei, "bip": bip}  # en data/consultas.json: "wei": [direcciones de categoría]

# ---------- Reconocer el mismo modelo en distintas tiendas ----------
UNIDAD = re.compile(r"^\d+(BIT|GHZ|CORE|TOPS|PLUS|NM|PIN|RGB|GB|TB|MB|MHZ|MTS?|MBPS|DPI|PPM|RMS|LTS|BTU|KG|LT|LITRO|RPM|MAH|HZ|CM|MM|ML|PULG|WATT|MP|GR|PCS|PZ|UHD|FHD|HD|IN|QLED|OLED|LED|PA|KPA|W|V|HRS?|H)\w*$")


# Nombres de chip, zócalo o chipset: los comparten productos distintos, no identifican un modelo.
GENERICO = re.compile(r"^(RTX|GTX|RX|LGA|AM|USB|WIFI|PCIE|SATA|GEN|GDDR|DDR|ATX|HDMI|DP|CL|RJ)\d+\w*$|^[ABHXZ]\d{3}[A-Z]{0,2}$|^(I[3579]|R[3579]|M2)\d+\w*$|^\d{4}(XT|TI|KF)\w*$|^GT(710|730|1030)$")
# Artículos que no son el producto nuevo.
DESCARTE = re.compile(r"open\s*box|reacondicionad|refurbished|usad[oa]\b|segunda mano", re.I)


def plano(s):
    s = unicodedata.normalize("NFD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Z0-9]", "", s.upper())


def es_modelo(k):
    return (
        5 <= len(k) <= 20 and sum(c.isdigit() for c in k) >= 2 and sum(c.isalpha() for c in k) >= 2
        and not UNIDAD.match(k) and not GENERICO.match(k) and not re.match(r"^\d+X(\d|DDR|USB|SATA|M2|HDMI|DP)", k)
    )


def claves(art):
    """Códigos de modelo que aparecen en el nombre, el enlace o el campo modelo."""
    ruta = urlsplit(art["url"]).path if art["tienda"] != "sodimac" else ""
    out = set()
    for texto in (art["nombre"], ruta, art.get("modelo", "")):
        toks = [plano(t) for t in re.split(r"[\s\-_/]+", texto) if plano(t)]
        for i, t in enumerate(toks):
            if es_modelo(t):
                out.add(t)
            # "NA231-00" llega partido en dos: se vuelve a unir
            if i + 1 < len(toks) and any(c.isdigit() for c in t) and toks[i + 1].isdigit() and len(toks[i + 1]) <= 3:
                if es_modelo(t + toks[i + 1]):
                    out.add(t + toks[i + 1])
    if art.get("modelo") and es_modelo(plano(art["modelo"])):
        out.add(plano(art["modelo"]))
    return out


def pulgadas(art):
    m = re.search(r"(\d{2,3})\s*(?:\"|''|”|´´|pulg)", art["nombre"], re.I)
    return m.group(1) if m else None


def capacidades(art):
    """Capacidades que nombra el artículo ("16GB", "1TB"), para no unir versiones distintas."""
    return {m.group(1) + m.group(2).upper() for m in re.finditer(r"(\d+)\s?(GB|TB)\b", art["nombre"], re.I)}


def misma_capacidad(g):
    caps = [capacidades(a) for a in g]
    caps = [c for c in caps if c]
    return all(a & b for i, a in enumerate(caps) for b in caps[i + 1:])


def agrupar(articulos):
    por_clave = {}
    for a in articulos:
        if DESCARTE.search(a["nombre"]):
            continue
        for k in claves(a):
            por_clave.setdefault(k, []).append(a)
    grupos, usados = [], set()
    orden = sorted(por_clave.items(), key=lambda kv: (-len({a["tienda"] for a in kv[1]}), -len(kv[0])))
    for clave, arts in orden:
        una_por_tienda = {}
        for a in arts:
            if id(a) not in usados:
                una_por_tienda.setdefault(a["tienda"], a)
        g = list(una_por_tienda.values())
        marcas = {plano(a["marca"]) for a in g if a["marca"]}
        precios = [a["precio"] for a in g]
        tamanos = {pulgadas(a) for a in g} - {None}
        if len(g) < 2 or len(marcas) > 1 or len(tamanos) > 1 or not misma_capacidad(g) or max(precios) > MAX_RAZON * min(precios):
            continue
        usados.update(id(a) for a in g)
        grupos.append((clave, g))
    return grupos


def slug(s):
    s = unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def a_producto(clave, grupo, consulta):
    por_tienda = {a["tienda"]: a for a in grupo}
    base = por_tienda.get("paris") or por_tienda.get("sodimac") or grupo[0]
    marca = next((a["marca"] for a in grupo if a["marca"]), "").strip()
    marca = marca.upper() if len(marca) <= 3 else marca.title()
    nombre = " ".join(base["nombre"].split())
    if nombre.isupper():
        nombre = nombre.title()
    if marca and plano(marca) not in plano(nombre):
        nombre += " " + marca
    if clave not in plano(nombre):
        nombre += " " + clave
    specs = next((a["specs"] for a in grupo if a.get("specs")), {}) or {"Modelo": clave}
    # El mismo modelo se vende en varios tamaños (televisores, monitores): cada tamaño es una ficha distinta.
    tam = next((pulgadas(a) for a in grupo if pulgadas(a)), None)
    return {
        "id": slug(f"{marca}-{clave}" + (f"-{tam}" if tam and tam not in clave else "")), "auto": True, "nombre": nombre, "marca": marca or "Otras marcas",
        "modelo": clave, "categoria": consulta["categoria"], "emoji": consulta["emoji"],
        # La foto se enlaza desde el servidor de la tienda; no se copia al sitio.
        "imagen": next((por_tienda[t]["imagen"] for t in ("falabella", "sodimac", "paris", "wei", "bip") if t in por_tienda and por_tienda[t].get("imagen")), ""),
        # Precio normal: solo el que informa alguna tienda. El precio más alto de otra tienda no cuenta como "normal".
        "precioNormal": max([a["normal"] or 0 for a in grupo] + [min(a["precio"] for a in grupo)]),
        "actualizado": datetime.date.today().isoformat(), "specs": specs,
        "ofertas": [{"tienda": a["tienda"], "precio": a["precio"], "url": a["url"]} for a in sorted(grupo, key=lambda a: a["precio"])],
    }


def registrar_historial(productos):
    """Anota en data/historial.json el mejor precio de hoy de cada producto."""
    archivo = RAIZ / "data/historial.json"
    historial = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
    hoy = datetime.date.today().isoformat()
    for p in productos:
        if not p["ofertas"]:
            continue
        puntos = [x for x in historial.get(p["id"], []) if x[0] != hoy]
        puntos.append([hoy, min(o["precio"] for o in p["ofertas"])])
        historial[p["id"]] = puntos[-365:]
    archivo.write_text(json.dumps(historial, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def main():
    consultas = json.loads((RAIZ / "data/consultas.json").read_text(encoding="utf-8"))
    archivo = RAIZ / "data/productos.json"
    manuales = [p for p in json.loads(archivo.read_text(encoding="utf-8")) if not p.get("auto")] if archivo.exists() else []
    nuevos = {}
    vistos = {}
    for c in consultas:
        articulos = []
        for tienda in TIENDAS:
            encontrados = list(tienda(c["consulta"]))
            articulos += encontrados
            vistos[tienda.__name__] = vistos.get(tienda.__name__, 0) + len(encontrados)
            print(f"{c['consulta']:28} {tienda.__name__:10} {len(encontrados):3} artículos")
        for nombre, leer in LISTADOS.items():
            encontrados = [a for url in c.get(nombre, []) for a in leer(url)]
            if c.get(nombre):
                articulos += encontrados
                vistos[nombre] = vistos.get(nombre, 0) + len(encontrados)
                print(f"{c['consulta']:28} {nombre:10} {len(encontrados):3} artículos")
        productos = [a_producto(k, g, c) for k, g in agrupar(articulos)]
        productos.sort(key=lambda p: -(1 - p["ofertas"][0]["precio"] / p["precioNormal"]))
        for p in productos[:MAX_POR_CONSULTA]:
            nuevos.setdefault(p["id"], p)
        print(f"{'':28} → {len(productos)} modelos en 2 o más tiendas")
    if not nuevos:
        raise SystemExit("No se encontró ningún producto: no se modifica data/productos.json")
    previos = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else []
    habia = {o["tienda"] for p in previos if p.get("auto") for o in p["ofertas"]}
    mudas = sorted(t for t in habia if vistos.get(t, 0) == 0)
    if mudas:
        raise SystemExit(f"Sin respuesta de {', '.join(mudas)}: parece un bloqueo. No se modifica data/productos.json")
    antes = len(json.loads(archivo.read_text(encoding="utf-8"))) - len(manuales) if archivo.exists() else 0
    if len(nuevos) < antes / 2:
        raise SystemExit(f"Solo se encontraron {len(nuevos)} productos (había {antes}): parece un bloqueo o un cambio en una tienda. No se modifica data/productos.json")
    archivo.write_text(json.dumps(manuales + list(nuevos.values()), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nGuardados {len(nuevos)} productos con precio real (+ {len(manuales)} manuales).")
    registrar_historial(manuales + list(nuevos.values()))


if __name__ == "__main__":
    main()
