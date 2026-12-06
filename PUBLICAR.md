# Cómo publicar Preciazo

El sitio es estático: todo lo que se publica es la carpeta `dist/`, que se genera con `python3 build.py`.

## 1. Completa `site.config.json`

| Campo | Qué poner |
| --- | --- |
| `url` | La dirección final del sitio, ya está puesta `https://www.preciazo.cl`; cámbiala si usas otra |
| `contacto` | Un correo real: aparece en Contacto y en Privacidad |
| `nombre`, `lema` | Nombre y frase que aparecen en el sitio |
| `adsense.client` | Tu ID `ca-pub-…`; déjalo vacío hasta que AdSense te lo entregue |

`python3 build.py` avisa con líneas `PENDIENTE` mientras falte alguno.

## 2. Publica con GitHub Pages (gratis)

El archivo `.github/workflows/publicar.yml` ya está preparado: publica el sitio en cada cambio y, una vez al día, vuelve a leer los precios y lo republica, sin depender de tu computador.

1. Crea una cuenta en github.com y un repositorio vacío (público).
2. En esta carpeta ejecuta, uno por uno:

   ```bash
   git init -b main
   git add .
   git commit -m "Primera versión"
   git remote add origin https://github.com/TU_USUARIO/TU_REPOSITORIO.git
   git push -u origin main
   ```

3. En el repositorio: **Settings → Pages → Source: GitHub Actions**.
4. En la pestaña **Actions** verás la publicación. Al terminar, el sitio queda en `https://TU_USUARIO.github.io/TU_REPOSITORIO/`.
5. Si tienes dominio propio: **Settings → Pages → Custom domain**, y en tu proveedor de dominio crea el registro que GitHub indica. Luego pon ese dominio en `url` y vuelve a subir.

Dos advertencias:

- No está probado que las tiendas respondan a los servidores de GitHub. Si los bloquean, el sitio se publica igual con los últimos precios guardados y la corrida muestra una advertencia. En ese caso actualiza desde tu computador (`python3 actualizar_precios.py`) y sube el cambio con `git add data/productos.json && git commit -m "Precios" && git push`.
- Cuando la actualización diaria funcione en GitHub, pausa la tarea programada de la app para que no compitan.

Alternativa sin GitHub: cualquier hosting estático (Netlify, Cloudflare Pages) acepta la carpeta `dist/` arrastrándola a su panel, pero tendrás que subirla de nuevo cada vez que cambien los precios.

## 3. Solicita AdSense

AdSense revisa el sitio ya publicado, así que el orden es: publicar → solicitar → esperar la aprobación → poner el ID.

1. Entra a adsense.google.com, agrega la URL del sitio y sigue la verificación.
2. Cuando te den el ID, ponlo en `adsense.client` y vuelve a generar: el sitio agrega el código de Google y crea `ads.txt`.
3. Con solo el ID funcionan los anuncios automáticos. Si creas bloques manuales en AdSense, pega el número de cada uno en `adsense.slots` (`superior`, `listado`, `producto`, `guia`).

Para ver dónde irían los anuncios antes de tener el ID, pon `adsense.mostrarEspacios` en `true`. No publiques con esa opción activa.

Lo que más pesa en la aprobación es el contenido propio. Hoy hay 16 guías en `data/guias.json` y cada ficha muestra su historial de precios. Aun así puede haber rechazo, porque un sitio que solo lista productos de otras tiendas suele ser rechazado por "contenido de poco valor".

## 4. Después de publicar

- Envía `https://TU_DOMINIO/sitemap.xml` en Google Search Console.
- Revisa una muestra de productos: que el modelo sea el mismo en todas las tiendas y que los enlaces abran el producto correcto.
- Las fotos se cargan desde los servidores de las tiendas. Si una tienda cambia sus direcciones o bloquea ese uso, esos productos vuelven a mostrar el ícono de la categoría.

## 5. Publicaciones para redes sociales

`python3 redes.py` elige las 3 ofertas con mayor descuento que no se hayan publicado en la última semana y deja en `redes/AAAA-MM-DD/` una imagen de 1080 × 1350 por oferta y un archivo `textos.txt`. Abre `redes/index.html` para ver las imágenes y copiar cada texto con un botón. `python3 redes.py 5` prepara cinco.

- Ejecútalo después de actualizar los precios, el mismo día en que vas a publicar: las imágenes llevan la fecha en que se vio el precio.
- Necesita Google Chrome instalado para dibujar las imágenes; sin él solo genera los textos.
- Los textos enlazan a la dirección de `url` en `site.config.json`, así que solo sirven cuando el sitio ya está publicado ahí.
- En Instagram y TikTok los enlaces del texto no se pueden abrir: pon la dirección del sitio en el perfil.
- Las fotos son las de las tiendas. No está revisado si sus condiciones permiten usarlas en publicaciones propias.
