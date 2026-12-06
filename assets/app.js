(() => {
  const $ = (s, c = document) => c.querySelector(s);
  const guardar = (k, v) => { try { localStorage.setItem(k, v); } catch (e) {} };
  const leer = k => { try { return localStorage.getItem(k); } catch (e) { return null; } };
  const raiz = document.documentElement;

  // Tema claro / oscuro
  const btnTema = $('[data-tema]');
  if (btnTema) btnTema.addEventListener('click', () => {
    const oscuro = raiz.dataset.theme
      ? raiz.dataset.theme === 'dark'
      : matchMedia('(prefers-color-scheme: dark)').matches;
    raiz.dataset.theme = oscuro ? 'light' : 'dark';
    guardar('tema', raiz.dataset.theme);
  });

  // Aviso de cookies
  const aviso = $('[data-cookies]');
  if (aviso && !leer('cookies-ok')) {
    aviso.hidden = false;
    $('button', aviso).addEventListener('click', () => { aviso.hidden = true; guardar('cookies-ok', '1'); });
  }

  // Búsqueda, filtro por tienda y orden
  const grid = $('[data-grid]');
  if (!grid) return;
  const norm = s => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();
  const cards = [...grid.querySelectorAll('.card')].map(el => ({
    el,
    nombre: norm(el.dataset.nombre),
    precio: +el.dataset.precio,
    dcto: +el.dataset.dcto,
    tiendas: el.dataset.tiendas.split(' '),
  }));
  const anuncios = [...grid.querySelectorAll('.card-ad')];
  const buscar = $('[data-buscar]'), tienda = $('[data-tienda]'), orden = $('[data-orden]');
  const cuenta = $('[data-cuenta]'), vacio = $('[data-vacio]');
  const ordenes = {
    'dcto': (a, b) => b.dcto - a.dcto,
    'precio-asc': (a, b) => a.precio - b.precio,
    'precio-desc': (a, b) => b.precio - a.precio,
  };

  function aplicar() {
    const palabras = norm(buscar.value).split(/\s+/).filter(Boolean);
    const t = tienda.value;
    const visibles = cards.filter(c => {
      const ok = palabras.every(p => c.nombre.includes(p)) && (!t || c.tiendas.includes(t));
      c.el.hidden = !ok;
      return ok;
    });
    visibles.sort(ordenes[orden.value]).forEach((c, i) => { c.el.style.order = i * 2; });
    anuncios.forEach((a, i) => {
      const pos = (i + 1) * 8;
      a.style.order = pos * 2 - 1;
      a.hidden = visibles.length <= pos;
    });
    cuenta.textContent = visibles.length + (visibles.length === 1 ? ' oferta' : ' ofertas');
    vacio.hidden = visibles.length > 0;
  }

  buscar.addEventListener('input', aplicar);
  tienda.addEventListener('change', aplicar);
  orden.addEventListener('change', aplicar);

  const hero = $('[data-hero]');
  if (hero) hero.addEventListener('submit', e => {
    e.preventDefault();
    buscar.value = hero.elements.q.value;
    aplicar();
    $('#ofertas').scrollIntoView({ behavior: 'smooth' });
  });
})();
