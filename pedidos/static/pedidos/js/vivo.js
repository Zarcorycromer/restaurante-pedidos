(function () {
  const zona = document.getElementById('vivo');
  if (!zona) return;

  const objetivo = zona.dataset.sonar;
  const titulo = objetivo === 'PEN' ? '¡Pedido nuevo!' : '¡Pedido listo!';
  const accionUrl = objetivo === 'PEN' ? 'tomar' : 'entregada';
  const accionTexto = objetivo === 'PEN' ? 'Tomar pedido' : 'Entregada';
  const accionIcono = objetivo === 'PEN' ? 'bi-hand-index-thumb-fill' : 'bi-check2-circle';
  const selector = '[data-orden][data-estado="' + objetivo + '"]';
  const tituloOriginal = document.title;
  const conAlertas = zona.dataset.alertas !== '0';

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

  function repetir() {
    campanita();
    vibrar();
  }

  function dibujarAlerta() {
    if (!alertaEl) return;
    const lista = alertaEl.querySelector('.alerta-lista');
    lista.innerHTML = '';
    items.forEach(function (it) {
      const fila = document.createElement('div');
      fila.className = 'alerta-fila';
      const t = document.createElement('span');
      t.textContent = it.texto;
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'btn-papa oro';
      b.innerHTML = '<i class="bi ' + accionIcono + '"></i> ' + accionTexto;
      b.addEventListener('click', function () {
        b.disabled = true;
        ejecutar(it.id);
      });
      fila.appendChild(t);
      fila.appendChild(b);
      lista.appendChild(fila);
    });
  }

  function mostrarAlerta(lista) {
    lista.forEach(function (x) {
      if (!items.some(function (i) { return i.id === x.id; })) items.push(x);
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
      alertaEl.querySelector('.alerta-titulo').textContent = titulo;
      alertaEl.querySelector('.btn-papa.gris').addEventListener('click', cerrarAlerta);
      document.body.appendChild(alertaEl);
    }
    dibujarAlerta();

    repetir();
    if (!timerAlerta) timerAlerta = setInterval(repetir, 4000);
    if (!timerTitulo) {
      timerTitulo = setInterval(function () {
        document.title = document.title === tituloOriginal ? '🔔 ' + titulo : tituloOriginal;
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

  async function ejecutar(id) {
    try {
      const r = await fetch('/orden/' + id + '/' + accionUrl + '/', {
        method: 'POST',
        headers: { 'X-CSRFToken': csrf() },
        credentials: 'same-origin'
      });
      if (r.url.indexOf('/login') !== -1) {
        location.reload();
        return;
      }
      items = items.filter(function (x) { return x.id !== id; });
      aplicar(await r.text());
      if (!items.length) cerrarAlerta(); else dibujarAlerta();
    } catch (e) {
      location.reload();
    }
  }

  /* ---------- Actualización en vivo ---------- */
  function idsDe(raiz) {
    return new Set(
      Array.from(raiz.querySelectorAll(selector)).map(function (e) { return e.dataset.orden; })
    );
  }

  function limpio(html) {
    return html.replace(/name="csrfmiddlewaretoken" value="[^"]*"/g, '');
  }

  let vistos = idsDe(zona);

  function aplicar(texto) {
    const doc = new DOMParser().parseFromString(texto, 'text/html');
    const nueva = doc.getElementById('vivo');
    if (!nueva) return;

    const nuevos = idsDe(nueva);
    const aviso = [];
    nuevos.forEach(function (id) {
      if (!vistos.has(id)) {
        const et = nueva.querySelector(selector + '[data-orden="' + id + '"] .etiqueta');
        aviso.push({
          id: id,
          texto: '#' + id + (et ? ' · ' + et.textContent.trim().replace(/\s+/g, ' ') : '')
        });
      }
    });

    if (limpio(nueva.innerHTML) !== limpio(zona.innerHTML)) {
      zona.innerHTML = nueva.innerHTML;
    }

    const msgNuevo = doc.getElementById('mensajes');
    const msgActual = document.getElementById('mensajes');
    if (msgNuevo && msgActual && limpio(msgNuevo.innerHTML) !== limpio(msgActual.innerHTML)) {
      msgActual.innerHTML = msgNuevo.innerHTML;
    }

    vistos = nuevos;

    /* quita de la alerta lo que ya no está en este estado (otro dispositivo lo atendió) */
    if (items.length) {
      items = items.filter(function (it) { return nuevos.has(it.id); });
      if (!items.length) cerrarAlerta(); else dibujarAlerta();
    }

      if (aviso.length && conAlertas) mostrarAlerta(aviso);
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