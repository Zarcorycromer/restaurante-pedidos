(function () {
  const zona = document.getElementById('vivo');
  if (!zona) return;

  const objetivo = zona.dataset.sonar;
  const esCocina = objetivo === 'PEN';
  const conAlertas = zona.dataset.alertas !== '0';
  const yo = zona.dataset.yo || '';
  const accionUrl = esCocina ? 'tomar' : 'entregada';
  const accionTexto = esCocina ? 'Tomar pedido' : 'Entregada';
  const accionIcono = esCocina ? 'bi-hand-index-thumb-fill' : 'bi-check2-circle';
  const tituloOriginal = document.title;

  let ctx = null;
  if (conAlertas) {
    try {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
    } catch (e) {}
  }

  function sonando() {
    return ctx && ctx.state === 'running';
  }

  function vibrar(patron) {
    try {
      if (navigator.vibrate) navigator.vibrate(patron || [400, 150, 400, 150, 600]);
    } catch (e) {}
  }

  function campanita() {
    if (!sonando()) return;
    const t = ctx.currentTime;
    [880, 1320, 880, 1320].forEach(function (frecuencia, i) {
      const osc = ctx.createOscillator();
      const ganancia = ctx.createGain();
      const inicio = t + i * 0.28;
      osc.type = 'sine';
      osc.frequency.value = frecuencia;
      ganancia.gain.setValueAtTime(0.0001, inicio);
      ganancia.gain.exponentialRampToValueAtTime(0.7, inicio + 0.02);
      ganancia.gain.exponentialRampToValueAtTime(0.0001, inicio + 1.0);
      osc.connect(ganancia);
      ganancia.connect(ctx.destination);
      osc.start(inicio);
      osc.stop(inicio + 1.1);
    });
  }

  function csrf() {
    const m = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  /* ---------- Mantener la pantalla encendida (solo con HTTPS) ---------- */
  let bloqueo = null;
  async function pedirPantalla() {
    try {
      if ('wakeLock' in navigator && document.visibilityState === 'visible' && !bloqueo) {
        bloqueo = await navigator.wakeLock.request('screen');
        bloqueo.addEventListener('release', function () { bloqueo = null; });
      }
    } catch (e) {
      bloqueo = null;
    }
  }
  document.addEventListener('visibilitychange', function () {
    if (document.visibilityState === 'visible') pedirPantalla();
  });
  pedirPantalla();

  /* ---------- Pantalla de arranque obligatoria ---------- */
  const gate = document.createElement('div');
  gate.className = 'gate-alertas';
  gate.innerHTML =
    '<div class="gate-caja">' +
    '<div class="medallon"><i class="bi bi-bell-fill"></i></div>' +
    '<h2 class="titulo">Alertas de pedidos</h2>' +
    '<p class="fw-bold">Toca el botón para que este dispositivo suene y vibre cuando llegue un pedido.</p>' +
    '<button type="button" class="btn-papa oro w-100"><i class="bi bi-play-circle-fill"></i> Empezar turno</button>' +
    '</div>';
  document.body.appendChild(gate);

  function revisarGate() {
    gate.style.display = (!ctx || sonando()) ? 'none' : 'flex';
  }

  gate.querySelector('button').addEventListener('click', function () {
    vibrar(80);
    pedirPantalla();
    if (ctx) {
      ctx.resume().then(function () {
        revisarGate();
        campanita();
      });
    } else {
      revisarGate();
    }
  });

  if (ctx) ctx.onstatechange = revisarGate;
  document.addEventListener('pointerdown', function () {
    if (ctx && ctx.state !== 'running') ctx.resume();
  }, { passive: true });
  revisarGate();

  /* ---------- Alerta a pantalla completa ---------- */
  let alertaEl = null;
  let timerAlerta = null;
  let timerTitulo = null;
  let items = [];

  function tituloAlerta() {
    const hayNuevo = items.some(function (i) { return i.tipo === 'nuevo'; });
    const hayCambio = items.some(function (i) { return i.tipo === 'cambio'; });
    if (hayNuevo && hayCambio) return '¡Pedidos nuevos y cambios!';
    if (hayCambio) return '¡Orden modificada!';
    return esCocina ? '¡Pedido nuevo!' : '¡Pedido listo!';
  }

  function repetir() {
    campanita();
    vibrar();
  }

  function quitar(it) {
    items = items.filter(function (x) { return x !== it; });
    if (!items.length) cerrarAlerta(); else dibujarAlerta();
  }

  function dibujarAlerta() {
    if (!alertaEl) return;
    alertaEl.querySelector('.alerta-titulo').textContent = tituloAlerta();
    const lista = alertaEl.querySelector('.alerta-lista');
    lista.innerHTML = '';
    items.forEach(function (it) {
      const fila = document.createElement('div');
      fila.className = 'alerta-fila' + (it.tipo === 'cambio' ? ' cambio' : '');

      const info = document.createElement('div');
      info.className = 'alerta-info';
      const t = document.createElement('div');
      t.textContent = it.texto;
      info.appendChild(t);
      if (it.tipo === 'cambio') {
        const d = document.createElement('div');
        d.className = 'alerta-detalle';
        d.textContent = 'MODIFICADA: ' + it.detalle;
        info.appendChild(d);
      }

      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn-papa oro';
      b.innerHTML = it.tipo === 'cambio'
        ? '<i class="bi bi-eye-fill"></i> Visto'
        : '<i class="bi ' + accionIcono + '"></i> ' + accionTexto;
      b.addEventListener('click', function () {
        if (it.tipo === 'cambio') {
          quitar(it);
        } else {
          b.disabled = true;
          ejecutar(it);
        }
      });

      fila.appendChild(info);
      fila.appendChild(b);
      lista.appendChild(fila);
    });
  }

  function mostrarAlerta(avisos) {
    avisos.forEach(function (a) {
      const existente = items.find(function (i) { return i.id === a.id && i.tipo === a.tipo; });
      if (existente) existente.detalle = a.detalle;
      else items.push(a);
    });
    if (!items.length) return;

    if (!alertaEl) {
      alertaEl = document.createElement('div');
      alertaEl.className = 'alerta-pantalla';
      alertaEl.innerHTML =
        '<div class="alerta-icono"><i class="bi bi-bell-fill"></i></div>' +
        '<div class="alerta-titulo"></div>' +
        '<div class="alerta-lista"></div>' +
        '<button type="button" class="btn-papa gris sm"><i class="bi bi-bell-slash-fill"></i> Silenciar</button>';
      alertaEl.querySelector('.btn-papa.gris').addEventListener('click', cerrarAlerta);
      document.body.appendChild(alertaEl);
    }
    dibujarAlerta();

    repetir();
    if (!timerAlerta) timerAlerta = setInterval(repetir, 4000);
    if (!timerTitulo) {
      timerTitulo = setInterval(function () {
        document.title = document.title === tituloOriginal ? '🔔 ' + tituloAlerta() : tituloOriginal;
      }, 800);
    }
  }

  function cerrarAlerta() {
    clearInterval(timerAlerta);
    clearInterval(timerTitulo);
    timerAlerta = null;
    timerTitulo = null;
    items = [];
    document.title = tituloOriginal;
    try {
      if (navigator.vibrate) navigator.vibrate(0);
    } catch (e) {}
    if (alertaEl) {
      alertaEl.remove();
      alertaEl = null;
    }
  }

  async function ejecutar(it) {
    try {
      const r = await fetch('/orden/' + it.id + '/' + accionUrl + '/', {
        method: 'POST',
        headers: { 'X-CSRFToken': csrf() },
        credentials: 'same-origin'
      });
      if (r.url.indexOf('/login') !== -1) {
        location.reload();
        return;
      }
      items = items.filter(function (x) { return x.id !== it.id; });
      aplicar(await r.text());
      if (!items.length) cerrarAlerta(); else dibujarAlerta();
    } catch (e) {
      location.reload();
    }
  }

  /* ---------- Qué le toca a este usuario ---------- */
  function leer(raiz) {
    const nuevos = new Map();
    const cambios = new Map();
    raiz.querySelectorAll('[data-orden]').forEach(function (el) {
      const id = el.dataset.orden;
      const estado = el.dataset.estado;
      const asignado = el.dataset.asignado || '';
      const n = parseInt(el.dataset.cambios, 10) || 0;
      const et = el.querySelector('.etiqueta');
      const texto = '#' + id + (et ? ' · ' + et.textContent.trim().replace(/\s+/g, ' ') : '');

      if (esCocina) {
        const mia = asignado === '' || asignado === yo;
        if (estado === 'PEN' && mia) nuevos.set(id, texto);
        if ((estado === 'PEN' && mia) || (estado === 'PRE' && asignado === yo)) {
          cambios.set(id, { n: n, texto: texto, ultimo: el.dataset.ultimo || '' });
        }
      } else if (estado === 'LIS') {
        nuevos.set(id, texto);
      }
    });
    return { nuevos: nuevos, cambios: cambios };
  }

  function limpio(html) {
    return html.replace(/name="csrfmiddlewaretoken" value="[^"]*"/g, '');
  }

  let estadoPrevio = leer(zona);

  function aplicar(texto) {
    const doc = new DOMParser().parseFromString(texto, 'text/html');
    const nueva = doc.getElementById('vivo');
    if (!nueva) return;

    const ahora = leer(nueva);
    const avisos = [];

    ahora.nuevos.forEach(function (txt, id) {
      if (!estadoPrevio.nuevos.has(id)) {
        avisos.push({ id: id, tipo: 'nuevo', texto: txt, detalle: '' });
      }
    });
    if (esCocina) {
      ahora.cambios.forEach(function (c, id) {
        const antes = estadoPrevio.cambios.get(id);
        if (antes !== undefined && c.n > antes.n) {
          avisos.push({ id: id, tipo: 'cambio', texto: c.texto, detalle: c.ultimo });
        }
      });
    }

    const enUso = document.activeElement &&
      zona.contains(document.activeElement) &&
      ['SELECT', 'INPUT', 'TEXTAREA'].indexOf(document.activeElement.tagName) !== -1;
    if (!enUso && limpio(nueva.innerHTML) !== limpio(zona.innerHTML)) {
      zona.innerHTML = nueva.innerHTML;
    }

    const msgNuevo = doc.getElementById('mensajes');
    const msgActual = document.getElementById('mensajes');
    if (msgNuevo && msgActual && limpio(msgNuevo.innerHTML) !== limpio(msgActual.innerHTML)) {
      msgActual.innerHTML = msgNuevo.innerHTML;
    }

    estadoPrevio = ahora;

    const antesDeFiltrar = items.length;
    items = items.filter(function (it) {
      return it.tipo === 'nuevo' ? ahora.nuevos.has(it.id) : ahora.cambios.has(it.id);
    });
    if (items.length !== antesDeFiltrar) {
      if (!items.length) cerrarAlerta(); else dibujarAlerta();
    }

    if (avisos.length && conAlertas) mostrarAlerta(avisos);
  }

  async function revisar() {
    try {
      const r = await fetch(location.href, { credentials: 'same-origin', cache: 'no-store' });
      if (r.redirected || !r.ok) {
        location.reload();
        return;
      }
      aplicar(await r.text());
    } catch (e) {
      /* sin conexión: reintenta en el siguiente ciclo */
    }
  }

  zona.addEventListener('submit', async function (e) {
    if (e.defaultPrevented) return;
    const form = e.target;
    if ((form.method || '').toLowerCase() !== 'post') return;
    e.preventDefault();
    try {
      const r = await fetch(form.action, {
        method: 'POST',
        body: new FormData(form),
        credentials: 'same-origin'
      });
      if (r.url.indexOf('/login') !== -1) {
        location.reload();
        return;
      }
      aplicar(await r.text());
    } catch (err) {
      location.reload();
    }
  });

  setInterval(revisar, 5000);
})();