#!/usr/bin/env python3
"""Prepara las publicaciones del día para redes sociales.

Elige las ofertas con mayor descuento que no se hayan publicado en la última
semana y deja, en redes/AAAA-MM-DD/, una imagen (1080x1350) y un texto por
oferta. redes/index.html las muestra con botones para copiar el texto.

Uso:  python3 redes.py            (3 ofertas)
      python3 redes.py 5          (5 ofertas)

Las imágenes se dibujan con Google Chrome en modo sin ventana. Si Chrome no
está instalado, igual se generan los textos.
"""
import base64
import datetime
import html
import json
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
REDES = RAIZ / "redes"
HISTORIAL = REDES / "historial.json"
CHROME = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]
DIAS_SIN_REPETIR = 7
DCTO_MINIMO = 15
MESES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
HOY = datetime.date.today()


def leer(ruta):
    return json.loads((RAIZ / ruta).read_text(encoding="utf-8"))


def esc(s):
    return html.escape(str(s), quote=True)


def clp(n):
    return "$" + f"{int(round(n)):,}".replace(",", ".")


cfg = leer("site.config.json")
tiendas = leer("data/tiendas.json")
cats = {c["slug"]: c for c in cfg["categorias"]}
SITIO = cfg["url"].rstrip("/")
DOMINIO = SITIO.split("://")[-1].replace("www.", "")


def cargar():
    """Mismos cálculos que build.py: mejor precio, precio normal y descuento."""
    lista = []
    for p in leer("data/productos.json"):
        ofertas = sorted(p["ofertas"], key=lambda o: o["precio"])
        if not ofertas or p["categoria"] not in cats:
            continue
        mejor = ofertas[0]
        normal = max(p["precioNormal"], mejor["precio"])
        p.update(ofertas=ofertas, mejor=mejor, normal=normal,
                 dcto=round((1 - mejor["precio"] / normal) * 100))
        lista.append(p)
    return sorted(lista, key=lambda p: -p["dcto"])


# Tiendas cuyo precio exige efectivo o transferencia: no se usan en publicaciones,
# porque las imágenes dicen "precios con cualquier medio de pago".
CON_NOTA = {k for k, v in json.loads((RAIZ / "data/tiendas.json").read_text(encoding="utf-8")).items() if v.get("nota")}


def elegir(productos, cuantas, historial):
    limite = (HOY - datetime.timedelta(days=DIAS_SIN_REPETIR)).isoformat()
    recientes = {h["id"] for h in historial if limite <= h["fecha"] < HOY.isoformat()}
    candidatos = [
        p for p in productos
        if p["dcto"] >= DCTO_MINIMO and p["id"] not in recientes and not any(o["tienda"] in CON_NOTA for o in p["ofertas"])
    ]
    elegidos, usadas = [], set()
    # Primero una por categoría, para que el día no sea solo televisores.
    for p in candidatos:
        if len(elegidos) < cuantas and p["categoria"] not in usadas:
            elegidos.append(p)
            usadas.add(p["categoria"])
    for p in candidatos:
        if len(elegidos) < cuantas and p not in elegidos:
            elegidos.append(p)
    return elegidos


FOTOS = {}


def foto(p):
    """Descarga la foto en mayor tamaño y la devuelve lista para incrustar."""
    if p["id"] not in FOTOS:
        FOTOS[p["id"]] = bajar_foto(p)
    return FOTOS[p["id"]]


def bajar_foto(p):
    url = p.get("imagen")
    if not url:
        return ""
    url = url.replace("w=480,h=480", "w=900,h=900")
    try:
        pedido = urllib.request.Request(url, headers={"User-Agent": "price-checker/0.1"})
        with urllib.request.urlopen(pedido, timeout=20) as r:
            tipo = r.headers.get_content_type()
            datos = r.read()
        if not tipo.startswith("image/"):
            return ""
        return "data:" + tipo + ";base64," + base64.b64encode(datos).decode()
    except Exception as e:  # sin foto se usa el ícono de la categoría
        print(f"  Sin foto para {p['id']}: {e}")
        return ""


def texto(p):
    t = tiendas[p["mejor"]["tienda"]]["nombre"]
    lineas = [
        f"🔥 -{p['dcto']}% · {p['nombre']}",
        "",
        f"💰 {clp(p['mejor']['precio'])} en {t}",
        f"Precio normal informado por la tienda: {clp(p['normal'])}",
    ]
    otras = [o for o in p["ofertas"][1:]]
    if otras:
        lineas.append("🏬 También en " + ", ".join(
            tiendas[o["tienda"]]["nombre"] + " " + clp(o["precio"]) for o in otras))
    lineas += [
        "",
        f"👉 Compara en {SITIO}/producto/{p['id']}.html",
        "",
        f"Precio visto el {HOY.strftime('%d-%m-%Y')}. Puede cambiar o agotarse.",
        "",
        "#ofertas #ofertaschile #descuentos #chile #" + p["categoria"],
    ]
    return "\n".join(lineas)


def tarjeta(p, n, total):
    """HTML de la imagen: 1080 x 1350, el formato vertical de Instagram y Facebook."""
    src = foto(p)
    if src:
        media = f'<img src="{src}" alt="">'
    else:
        media = f'<span class="emoji">{p["emoji"]}</span>'
    t = tiendas[p["mejor"]["tienda"]]
    dia = f"{HOY.day} {MESES[HOY.month - 1]}"
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700;12..96,800&display=block" rel="stylesheet">
<style>
*{{box-sizing:border-box;margin:0}}
html,body{{width:1080px;height:1350px;overflow:hidden}}
body{{background:#f6f3ec;color:#17151f;font-family:"Bricolage Grotesque","Arial Black",Arial,sans-serif;
  padding:56px;display:flex;flex-direction:column;gap:36px}}
header{{display:flex;align-items:center;justify-content:space-between}}
.logo{{display:flex;align-items:center;gap:16px;font-weight:800;font-size:48px;letter-spacing:-.03em}}
.logo i{{display:grid;place-items:center;width:64px;height:64px;border-radius:19px;background:#f0401f;color:#fff;
  font-style:normal;font-size:40px;rotate:-8deg}}
.dia{{font-weight:700;font-size:28px;color:#686475;text-transform:uppercase;letter-spacing:.06em}}
.media{{position:relative;flex:1;min-height:0;background:#fff;border-radius:44px;display:grid;place-items:center;
  box-shadow:0 20px 50px -24px rgb(23 21 31/.3)}}
.media img{{position:absolute;inset:6%;width:88%;height:88%;object-fit:contain}}
.emoji{{font-size:300px}}
.badge{{position:absolute;top:-18px;right:-14px;background:#d6fb41;color:#1c2400;font-weight:800;font-size:112px;
  line-height:1;padding:22px 34px;border-radius:40px;rotate:6deg;letter-spacing:-.04em;
  box-shadow:0 14px 30px -14px rgb(23 21 31/.45)}}
.marca{{font-weight:700;font-size:26px;color:#686475;text-transform:uppercase;letter-spacing:.08em}}
h1{{font-weight:700;font-size:44px;line-height:1.12;letter-spacing:-.02em;margin-top:8px;
  display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}}
.fila{{display:flex;align-items:flex-end;justify-content:space-between;gap:24px}}
.precio{{font-weight:800;font-size:124px;line-height:.95;letter-spacing:-.045em}}
.normal{{font-weight:500;font-size:30px;color:#686475;margin-bottom:6px}}
.tienda{{flex:none;background:#17151f;color:#fff;font-weight:700;font-size:30px;padding:18px 28px;border-radius:99px;
  margin-bottom:10px}}
footer{{display:flex;justify-content:space-between;align-items:center;background:#f0401f;color:#fff;
  margin:0 -56px -56px;padding:30px 56px;font-weight:700;font-size:32px}}
footer small{{flex:none;white-space:nowrap;font-weight:500;font-size:24px;opacity:.9}}
</style></head><body>
<header><div class="logo"><i>%</i>{esc(cfg["nombre"])}</div><div class="dia">Oferta del día · {dia}</div></header>
<div class="media">{media}<div class="badge">-{p["dcto"]}%</div></div>
<div><div class="marca">{esc(p["marca"])}</div><h1>{esc(p["nombre"])}</h1></div>
<div class="fila"><div><div class="normal">Precio normal {clp(p["normal"])}</div>
<div class="precio">{clp(p["mejor"]["precio"])}</div></div><div class="tienda">en {esc(t["nombre"])}</div></div>
<footer><span>Compara en {esc(DOMINIO)}</span><small>Precio visto el {HOY.strftime("%d-%m-%Y")} · {n}/{total}</small></footer>
</body></html>"""


def dibujar(html_path, png_path, alto=1350):
    chrome = next((c for c in CHROME if Path(c).exists()), None)
    if not chrome:
        return False
    with tempfile.TemporaryDirectory() as perfil:
        orden = [
            chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
            "--force-device-scale-factor=1", "--window-size=1080," + str(alto), "--virtual-time-budget=8000",
            "--user-data-dir=" + perfil, "--screenshot=" + str(png_path), html_path.as_uri(),
        ]
        try:
            subprocess.run(orden, capture_output=True, timeout=90)
        except Exception as e:
            print(f"  Chrome no pudo dibujar {png_path.name}: {e}")
    return png_path.exists()


ESTILO_VIDEO = """
*{box-sizing:border-box;margin:0}
html,body{width:1080px;height:1920px;overflow:hidden}
body{font-family:"Bricolage Grotesque","Arial Black",Arial,sans-serif;color:#17151f;background:#f6f3ec;
  padding:250px 90px 430px;display:flex;flex-direction:column;justify-content:center;gap:44px}
.oscuro{background:#17151f;color:#f4f1ea}
.naranja{background:#f0401f;color:#fff}
.logo{position:absolute;top:150px;left:90px;display:flex;align-items:center;gap:16px;font-weight:800;font-size:46px;letter-spacing:-.03em}
.logo i{display:grid;place-items:center;width:62px;height:62px;border-radius:18px;background:#f0401f;color:#fff;font-style:normal;font-size:38px;rotate:-8deg}
.naranja .logo i{background:#fff;color:#f0401f}
.sobre{font-weight:700;font-size:38px;letter-spacing:.08em;text-transform:uppercase;opacity:.75}
.giga{font-weight:800;font-size:330px;line-height:.85;letter-spacing:-.06em;color:#d6fb41}
h1{font-weight:800;font-size:92px;line-height:1.02;letter-spacing:-.035em}
h2{font-weight:700;font-size:54px;line-height:1.12;letter-spacing:-.02em;display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
.caja{position:relative;background:#fff;border-radius:52px;height:800px;flex:none;box-shadow:0 24px 60px -28px rgb(23 21 31/.35)}
.caja img{position:absolute;inset:7%;width:86%;height:86%;object-fit:contain}
.caja .emoji{position:absolute;inset:0;display:grid;place-items:center;font-size:340px}
.badge{position:absolute;top:-30px;right:-24px;background:#d6fb41;color:#1c2400;font-weight:800;font-size:120px;line-height:1;padding:24px 36px;border-radius:42px;rotate:6deg;letter-spacing:-.04em}
.antes{font-weight:500;font-size:52px;opacity:.7;text-decoration:line-through}
.precio{font-weight:800;font-size:196px;line-height:.9;letter-spacing:-.05em}
.pildora{align-self:flex-start;background:#d6fb41;color:#1c2400;font-weight:700;font-size:46px;padding:22px 38px;border-radius:99px}
.fila{display:flex;justify-content:space-between;align-items:center;background:#fff;border-radius:34px;padding:38px 44px;font-weight:700;font-size:54px}
.fila b{font-weight:800;letter-spacing:-.03em}
.fila.mejor{background:#17151f;color:#fff}
.fila.mejor small{display:block;font-size:30px;font-weight:700;color:#d6fb41;letter-spacing:.06em;text-transform:uppercase}
.nota{font-weight:500;font-size:34px;opacity:.75;line-height:1.3}
"""
FUENTE = '<link href="https://fonts.googleapis.com/css2?family=Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700;12..96,800&display=block" rel="stylesheet">'


def escenas(p):
    """Las cinco pantallas del video (1080 x 1920) y cuántos segundos dura cada una.

    El contenido queda lejos de los bordes, donde TikTok e Instagram ponen sus botones.
    """
    src = foto(p)
    media = f'<img src="{src}" alt="">' if src else f'<span class="emoji">{p["emoji"]}</span>'
    t = tiendas[p["mejor"]["tienda"]]["nombre"]
    dia = f"{HOY.day} {MESES[HOY.month - 1]}"
    logo = f'<div class="logo"><i>%</i>{esc(cfg["nombre"])}</div>'
    filas = ""
    for i, o in enumerate(p["ofertas"][:4]):
        nombre = esc(tiendas[o["tienda"]]["nombre"])
        if i == 0:
            filas += f'<div class="fila mejor"><span><small>Mejor precio</small>{nombre}</span><b>{clp(o["precio"])}</b></div>'
        else:
            filas += f'<div class="fila"><span>{nombre}</span><b>{clp(o["precio"])}</b></div>'
    n = len(p["ofertas"])
    cuerpos = [
        ("oscuro", f'<div class="sobre">Oferta del día · {dia}</div><div class="giga">-{p["dcto"]}%</div><h1>en {esc(p["marca"])}</h1>', 1.8),
        ("", f'<div class="caja">{media}<div class="badge">-{p["dcto"]}%</div></div><h2>{esc(p["nombre"])}</h2>', 2.8),
        ("naranja", f'<div class="antes">Precio normal {clp(p["normal"])}</div><div class="sobre">Hoy</div><div class="precio">{clp(p["mejor"]["precio"])}</div><div class="pildora">en {esc(t)}</div>', 2.8),
        ("", f'<h1>Lo comparamos en {n} tiendas</h1>{filas}<div class="nota">Precios con cualquier medio de pago.</div>', 3.2),
        ("oscuro", f'<h1>Compara antes de comprar</h1><div class="pildora">Link en el perfil 👆</div><div class="nota">{esc(DOMINIO)}<br>Precio visto el {HOY.strftime("%d-%m-%Y")}. Puede cambiar o agotarse.</div>', 2.6),
    ]
    return [
        (f'<!doctype html><html lang="es"><head><meta charset="utf-8">{FUENTE}<style>{ESTILO_VIDEO}</style></head><body class="{clase}">{logo}{cuerpo}</body></html>', dur)
        for clase, cuerpo, dur in cuerpos
    ]


def armador():
    """Compila video.swift la primera vez (o si cambió). Devuelve la ruta o None."""
    fuente, binario = RAIZ / "video.swift", REDES / ".video"
    if not fuente.exists() or not shutil.which("swiftc"):
        return None
    if not binario.exists() or binario.stat().st_mtime < fuente.stat().st_mtime:
        r = subprocess.run(["swiftc", "-O", "-swift-version", "5", str(fuente), "-o", str(binario)], capture_output=True, text=True)
        if r.returncode != 0:
            print("  No se pudo compilar video.swift: " + r.stderr.strip()[-300:])
            return None
    return binario


def hacer_video(p, n, carpeta, tmp, binario):
    """Dibuja las escenas y las une en un MP4 vertical sin sonido."""
    orden = [str(binario), str(carpeta / f"{n}-{p['id']}.mp4")]
    for k, (pagina, dur) in enumerate(escenas(p), 1):
        fuente = Path(tmp) / f"{n}-escena{k}.html"
        png = Path(tmp) / f"{n}-escena{k}.png"
        fuente.write_text(pagina, encoding="utf-8")
        if not dibujar(fuente, png, alto=1920):
            return ""
        orden += [str(png), str(dur)]
    r = subprocess.run(orden, capture_output=True, text=True, timeout=180)
    if r.returncode != 0:
        print("  No se pudo armar el video: " + r.stderr.strip()[-300:])
        return ""
    return Path(orden[1]).name


def visor(carpeta, posts):
    """Página local para ver las imágenes y copiar los textos con un clic."""
    bloques = []
    for n, (p, txt, img, vid) in enumerate(posts, 1):
        if img:
            cuadro = f'<a href="{carpeta.name}/{img}" download><img src="{carpeta.name}/{img}" alt=""></a>'
        else:
            cuadro = '<p class="falta">Sin imagen: no se encontró Google Chrome.</p>'
        if vid:
            cuadro += f'<video src="{carpeta.name}/{vid}" controls muted loop playsinline></video><a class="bajar" href="{carpeta.name}/{vid}" download>Descargar video</a>'
        bloques.append(f"""<article><div class="medios">{cuadro}</div><div><h2>{n}. {esc(p["nombre"])}</h2>
<textarea readonly rows="12">{esc(txt)}</textarea>
<button type="button">Copiar texto</button></div></article>""")
    pagina = f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Publicaciones de hoy</title>
<style>
body{{font:16px/1.5 system-ui,sans-serif;background:#f6f3ec;color:#17151f;max-width:900px;margin:0 auto;padding:24px}}
h1{{font-size:26px}} p{{color:#686475}} article{{display:flex;gap:20px;flex-wrap:wrap;background:#fff;
border-radius:16px;padding:16px;margin:20px 0}} img,video{{width:200px;border-radius:10px;display:block}}
.medios{{display:flex;gap:12px;flex-wrap:wrap;align-items:flex-start;flex:none}} .bajar{{align-self:flex-end;font-size:14px;color:#f0401f}}
article>div:last-child{{flex:1;min-width:260px}} h2{{font-size:17px;margin:0 0 8px}}
textarea{{width:100%;font:14px/1.45 system-ui,sans-serif;border:1px solid #e4dfd3;border-radius:10px;padding:10px;resize:vertical}}
button{{margin-top:8px;background:#f0401f;color:#fff;border:0;border-radius:10px;padding:10px 16px;font:700 14px system-ui;cursor:pointer}}
</style></head><body>
<h1>Publicaciones del {HOY.strftime("%d-%m-%Y")}</h1>
<p>Haz clic en una imagen para descargarla y usa el botón para copiar su texto. Los videos no tienen sonido:
agrégales música desde TikTok o Instagram al subirlos. En Instagram y TikTok los
enlaces del texto no se pueden abrir: pon la dirección del sitio en tu perfil.</p>
{"".join(bloques)}
<script>
document.querySelectorAll("button").forEach(function(b){{b.onclick=function(){{
var t=b.previousElementSibling;t.select();
(navigator.clipboard?navigator.clipboard.writeText(t.value):Promise.reject()).catch(function(){{document.execCommand("copy")}});
b.textContent="Copiado";setTimeout(function(){{b.textContent="Copiar texto"}},1500)}}}});
</script></body></html>"""
    (REDES / "index.html").write_text(pagina, encoding="utf-8")


def main():
    cuantas = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    REDES.mkdir(exist_ok=True)
    historial = json.loads(HISTORIAL.read_text(encoding="utf-8")) if HISTORIAL.exists() else []
    elegidos = elegir(cargar(), cuantas, historial)
    if not elegidos:
        raise SystemExit(f"No hay ofertas nuevas con {DCTO_MINIMO}% o más de descuento para publicar hoy.")

    carpeta = REDES / HOY.isoformat()
    if carpeta.exists():
        shutil.rmtree(carpeta)
    carpeta.mkdir()
    posts, textos = [], []
    binario = armador()
    if not binario:
        print("  Sin videos: falta video.swift o el compilador swiftc (solo macOS).")
    with tempfile.TemporaryDirectory() as tmp:
        for n, p in enumerate(elegidos, 1):
            txt = texto(p)
            fuente = Path(tmp) / f"{n}.html"
            fuente.write_text(tarjeta(p, n, len(elegidos)), encoding="utf-8")
            nombre = f"{n}-{p['id']}.png"
            ok = dibujar(fuente, carpeta / nombre)
            vid = hacer_video(p, n, carpeta, tmp, binario) if binario else ""
            posts.append((p, txt, nombre if ok else "", vid))
            textos.append(f"===== {n}. {nombre} =====\n{txt}\n")
            print(f"  {n}. -{p['dcto']}%  {p['nombre'][:60]}" + ("" if ok else "  (sin imagen)") + ("" if vid else "  (sin video)"))
    (carpeta / "textos.txt").write_text("\n".join(textos), encoding="utf-8")
    visor(carpeta, posts)

    hoy = HOY.isoformat()
    historial = [h for h in historial if h["fecha"] != hoy] + [{"fecha": hoy, "id": p["id"]} for p in elegidos]
    HISTORIAL.write_text(json.dumps(historial[-400:], ensure_ascii=False, indent=1), encoding="utf-8")
    hechas = sum(1 for x in posts if x[2])
    videos = sum(1 for x in posts if x[3])
    print(f"Listo: {len(posts)} publicaciones ({hechas} con imagen, {videos} con video) → redes/{carpeta.name}/  ·  abre redes/index.html")
    if not hechas:
        print("AVISO: no se pudo dibujar ninguna imagen. Revisa que Google Chrome esté instalado.")


if __name__ == "__main__":
    main()
