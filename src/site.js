// L'Espiral d'Osona · menú del mòbil, capçalera amb ombra, aparició suau dels blocs i vídeos que es carreguen en clicar
(function () {
  window.espiralMoviment = true;

  var bar = document.querySelector('.topbar');
  var btn = document.querySelector('.menu-btn');
  if (bar) {
    var onScroll = function () { bar.classList.toggle('is-scrolled', window.scrollY > 8); };
    onScroll();
    window.addEventListener('scroll', onScroll, { passive: true });
  }
  if (bar && btn) {
    btn.addEventListener('click', function () {
      var open = bar.classList.toggle('is-open');
      btn.setAttribute('aria-expanded', open ? 'true' : 'false');
      btn.setAttribute('aria-label', open ? btn.getAttribute('data-label-close') : btn.getAttribute('data-label-open'));
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && bar.classList.contains('is-open')) { btn.click(); btn.focus(); }
    });
  }

  // Els blocs apareixen suaument quan arriben a la pantalla (amb «reduir moviment», ja hi són)
  var els = document.querySelectorAll('.reveal');
  var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if (reduce || !('IntersectionObserver' in window)) {
    Array.prototype.forEach.call(els, function (el) { el.classList.add('is-in'); });
  } else {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('is-in'); io.unobserve(e.target); } });
    }, { threshold: 0.06, rootMargin: '0px 0px -30px 0px' });
    Array.prototype.forEach.call(els, function (el) { io.observe(el); });
  }

  // Mapes de Google: el mapa no es carrega fins que la persona hi fa clic («Mostra el mapa»)
  Array.prototype.forEach.call(document.querySelectorAll('[data-map-show]'), function (b) {
    b.addEventListener('click', function () {
      var box = b.closest('.map');
      if (!box) return;
      var f = document.createElement('iframe');
      f.title = box.getAttribute('data-map-title') || 'Mapa';
      f.referrerPolicy = 'no-referrer-when-downgrade';
      f.src = box.getAttribute('data-map-src');
      box.textContent = '';
      box.classList.remove('map--ask');
      box.appendChild(f);
    });
  });

  // Vídeos de YouTube: la imatge es canvia pel vídeo en clicar (la pàgina no carrega YouTube fins aleshores)
  Array.prototype.forEach.call(document.querySelectorAll('[data-yt]'), function (a) {
    a.addEventListener('click', function (e) {
      e.preventDefault();
      var f = document.createElement('iframe');
      f.src = 'https://www.youtube-nocookie.com/embed/' + a.getAttribute('data-yt') + '?autoplay=1&rel=0';
      f.title = a.getAttribute('aria-label') || 'Vídeo';
      f.allow = 'autoplay; encrypted-media; picture-in-picture';
      f.allowFullscreen = true;
      a.replaceWith(f);
    });
  });
  // Formulari de contacte: envia al servei (Google Apps Script) i només diu que ha anat bé si respon {ok:true}. No desa res al navegador.
  var loadedAt = Date.now();
  Array.prototype.forEach.call(document.querySelectorAll('[data-contact-form]'), function (form) {
    var send = form.querySelector('.cform__send');
    var status = form.querySelector('.cform__status');
    var done = form.parentNode.querySelector('.cform__done');
    var d = form.dataset;
    var label = send.textContent;
    var busy = false;
    send.disabled = false;
    var texts = {
      dades: 'Revisa els camps marcats.',
      privacitat: 'Marca la casella de privacitat per poder enviar.',
      limit: 'Hem rebut massa enviaments seguits. Torna-ho a provar d\u2019aquí a una estona o truca\u2019ns al ' + d.phone + '.',
      altres: 'Ara mateix no hem pogut enviar el missatge. El teu text continua aquí. Truca\u2019ns al ' + d.phone + ' o escriu-nos a ' + d.email + '.'
    };
    var fields = ['nom', 'email', 'telefon', 'missatge', 'privacitat'];
    function valid(el) {
      if (el.type === 'checkbox') return el.checked;
      var v = el.value.trim();
      if (el.type === 'email') return /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(v);
      // Telèfon: de 9 a 15 xifres; s'hi admeten espais, +, guions, punts, barres i parèntesis
      if (el.type === 'tel') { var n = v.replace(/\D/g, '').length; return /^[+\d\s().\/-]+$/.test(v) && n >= 9 && n <= 15; }
      return v !== '';
    }
    function mark(el, ok) {
      var e = form.querySelector('#' + el.id + '-error');
      if (ok) { el.removeAttribute('aria-invalid'); e.hidden = true; e.textContent = ''; }
      else { el.setAttribute('aria-invalid', 'true'); e.textContent = (el.value.trim() && e.getAttribute('data-msg-invalid')) || e.getAttribute('data-msg'); e.hidden = false; }
    }
    fields.forEach(function (n) {
      var el = form.elements[n];
      el.addEventListener(el.type === 'checkbox' ? 'change' : 'input', function () {
        if (el.getAttribute('aria-invalid') && valid(el)) mark(el, true);
      });
    });
    function fail(code) {
      busy = false;
      send.disabled = false;
      send.textContent = label;
      status.textContent = texts[code] || texts.altres;
    }
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (busy) return;
      status.textContent = '';
      var first = null;
      fields.forEach(function (n) {
        var el = form.elements[n], ok = valid(el);
        mark(el, ok);
        if (!ok && !first) first = el;
      });
      if (first) {
        status.textContent = first.name === 'privacitat' ? texts.privacitat : texts.dades;
        first.focus();
        return;
      }
      busy = true;
      send.disabled = true;
      send.textContent = 'Enviant…';
      // El servei ignora els enviaments fets abans de 3 segons: s'espera fins llavors
      setTimeout(function () {
        var body = new URLSearchParams(new FormData(form));
        body.set('web', d.web);
        body.set('lang', 'ca');
        body.set('pagina', d.pagina);
        body.set('t', String(Math.floor((Date.now() - loadedAt) / 1000)));
        var mail = form.elements.email.value.trim();
        var stop = window.AbortController ? new AbortController() : null;
        var timer = stop ? setTimeout(function () { stop.abort(); }, 30000) : null;
        fetch(d.endpoint, { method: 'POST', body: body, signal: stop ? stop.signal : undefined })
          .then(function (r) { return r.json(); })
          .then(function (res) {
            clearTimeout(timer);
            if (!res || res.ok !== true) { fail(res && res.error); return; }
            form.hidden = true;
            done.textContent = 'Missatge enviat. T\u2019hem enviat un correu de confirmació a ' + mail + '. Si no el veus, mira la carpeta de correu brossa.';
            done.hidden = false;
            done.focus();
          })
          .catch(function () { clearTimeout(timer); fail('altres'); });
      }, Math.max(0, 3000 - (Date.now() - loadedAt)));
    });
  });

  // Carrusel de la targeta «Grup especial» (mòbil): només marca el puntet del pas visible; els textos ja són a l'HTML
  Array.prototype.forEach.call(document.querySelectorAll('.igr'), function (list) {
    var dots = list.parentNode.querySelectorAll('.igdots i');
    var items = list.children;
    if (!dots.length || !items.length) return;
    var tick = false;
    function mark() {
      tick = false;
      var max = list.scrollWidth - list.clientWidth;
      var idx = 0;
      if (max > 0 && list.scrollLeft >= max - 4) { idx = items.length - 1; }
      else {
        var best = Infinity;
        for (var i = 0; i < items.length; i++) {
          var d = Math.abs(items[i].offsetLeft - list.scrollLeft - (parseFloat(getComputedStyle(list).paddingLeft) || 0));
          if (d < best) { best = d; idx = i; }
        }
      }
      for (var k = 0; k < dots.length; k++) dots[k].classList.toggle('on', k === idx);
    }
    list.addEventListener('scroll', function () { if (!tick) { tick = true; requestAnimationFrame(mark); } }, { passive: true });
    // Teclat: amb el carrusel enfocat, les fletxes (i Inici/Fi) passen d'un pas a l'altre
    list.addEventListener('keydown', function (e) {
      var dir = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : e.key === 'Home' ? -99 : e.key === 'End' ? 99 : 0;
      if (!dir || list.scrollWidth <= list.clientWidth) return;
      var cur = 0;
      for (var k = 0; k < dots.length; k++) if (dots[k].classList.contains('on')) cur = k;
      var to = Math.max(0, Math.min(items.length - 1, cur + dir));
      e.preventDefault();
      var reduce = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      list.scrollTo({ left: items[to].offsetLeft - (parseFloat(getComputedStyle(list).paddingLeft) || 0), behavior: reduce ? 'auto' : 'smooth' });
    });
    // Només és una zona enfocable quan els passos es poden llisquejar (mòbil); a escriptori no és una parada més del tabulador
    function focusable() {
      if (list.scrollWidth > list.clientWidth + 1) list.setAttribute('tabindex', '0'); else list.removeAttribute('tabindex');
    }
    focusable();
    window.addEventListener('resize', function () { focusable(); mark(); });
  });
  // Carrusel d'articles: les fletxes desplacen les targetes; sense JavaScript es pot lliscar igualment
  Array.prototype.forEach.call(document.querySelectorAll('[data-carousel]'), function (c) {
    var tr = c.querySelector('.carousel__track');
    var prev = c.querySelector('[data-carousel-prev]');
    var next = c.querySelector('[data-carousel-next]');
    if (!tr || !prev || !next) return;
    var upd = function () {
      var max = tr.scrollWidth - tr.clientWidth;
      c.classList.toggle('carousel--fits', max <= 4);
      prev.disabled = tr.scrollLeft <= 4;
      next.disabled = tr.scrollLeft >= max - 4;
    };
    var step = function (d) {
      var it = tr.querySelector('.carousel__item');
      var w = it ? it.getBoundingClientRect().width + 24 : tr.clientWidth;
      var n = Math.max(1, Math.floor(tr.clientWidth / w));
      tr.scrollBy({ left: d * w * n, behavior: 'smooth' });
    };
    prev.addEventListener('click', function () { step(-1); });
    next.addEventListener('click', function () { step(1); });
    tr.addEventListener('scroll', upd, { passive: true });
    window.addEventListener('resize', upd);
    upd();
  });
})();
