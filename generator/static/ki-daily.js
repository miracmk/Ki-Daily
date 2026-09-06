/* Ki Business Daily — site geneli JS (base.html'den Dalga 1'de çıkarıldı).
   Tema/yazı boyutu init'i FOUC'u önlemek için base.html'de inline kalmaya
   devam ediyor; geri kalan her şey burada. */
(function(){
  if (new URLSearchParams(location.search).get('embed')) {
    document.documentElement.classList.add('embedded');
  }
  var modal = document.getElementById('ki-daily-modal');
  var frame = document.getElementById('ki-daily-modal-frame');
  var closeBtn = document.getElementById('ki-daily-modal-close');
  if (modal && frame) {
    document.querySelectorAll('a.clip-link').forEach(function(a){
      a.addEventListener('click', function(e){
        e.preventDefault();
        frame.src = a.getAttribute('href') + '?embed=1';
        modal.showModal();
        // Track click via beacon (Dalga B)
        navigator.sendBeacon('/app-api/t?web=1');
      });
    });
    function closeModal(){ modal.close(); frame.src = 'about:blank'; }
    if (closeBtn) closeBtn.addEventListener('click', closeModal);
    modal.addEventListener('click', function(e){ if (e.target === modal) closeModal(); });
    modal.addEventListener('close', function(){ frame.src = 'about:blank'; });
  }
})();
(function(){
  var form = document.getElementById('ki-daily-subscribe-form');
  var msg = document.getElementById('ki-daily-subscribe-msg');
  if(!form) return;
  form.addEventListener('submit', function(e){
    e.preventDefault();
    if (!form.consent.checked) {
      msg.textContent = 'Lütfen rıza verin.';
      return;
    }
    var email = form.email.value.trim();
    if (!email) {
      msg.textContent = 'E-posta zorunludur.';
      return;
    }
    msg.textContent = 'Gönderiliyor…';
    // Referral tracking (Dalga G)
    var ref = new URLSearchParams(location.search).get('ref');
    var body = {email: email};
    if (ref) body.ref = ref;
    fetch('https://daily.kibusiness.co/app-api/subscribe', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    }).then(function(r){
      if(r.ok){
        msg.textContent = 'Teşekkürler! Abone oldun. Hoş geldin e-postasını kontrol et.';
        form.reset();
      } else {
        msg.textContent = 'Bir şeyler ters gitti, tekrar dener misin?';
      }
    }).catch(function(){
      msg.textContent = 'Bağlantı hatası, tekrar dener misin?';
    });
  });
})();
(function(){
  // D4 — Makale "Kaydet" butonu (yalnızca oturum açıksa görünür)
  var saveBtn = document.getElementById('save-article-btn');
  if (!saveBtn) return;
  var SITE = 'https://daily.kibusiness.co';
  var slug = saveBtn.dataset.slug;
  function setSaveState(saved){
    saveBtn.textContent = saved ? '★ Kaydedildi' : '☆ Kaydet';
    saveBtn.setAttribute('aria-pressed', String(saved));
  }
  fetch(SITE + '/app-api/me', {credentials: 'include'}).then(function(r){
    if (r.status !== 200) return null;
    saveBtn.style.display = 'inline-block';
    return fetch(SITE + '/app-api/me/saved', {credentials: 'include'})
      .then(function(r2){ return r2.ok ? r2.json() : {items: []}; });
  }).then(function(data){
    if (!data) return;
    var saved = (data.items || []).some(function(it){ return it.article_slug === slug; });
    setSaveState(saved);
    saveBtn.addEventListener('click', function(){
      var isSaved = saveBtn.getAttribute('aria-pressed') === 'true';
      if (isSaved) {
        fetch(SITE + '/app-api/me/saved/' + encodeURIComponent(slug), {
          method: 'DELETE', credentials: 'include'
        }).then(function(){ setSaveState(false); }).catch(function(){});
      } else {
        fetch(SITE + '/app-api/me/saved', {
          method: 'POST', credentials: 'include',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            article_slug: slug,
            edition_issue: parseInt(saveBtn.dataset.issue, 10) || null,
            headline: saveBtn.dataset.headline,
            bolge: saveBtn.dataset.bolge || null
          })
        }).then(function(){ setSaveState(true); }).catch(function(){});
      }
    });
  }).catch(function(){});
})();
(function(){
  // Scroll UX — başa dön butonu (abone-ol kısayolu artık tek akıllı FAB'ın
  // menüsünde, aşağıdaki ayrı bloğa taşındı).
  var topFab = document.getElementById('kid-top-fab');
  if (topFab) {
    topFab.addEventListener('click', function(){
      window.scrollTo({top: 0, behavior: 'smooth'});
    });
    window.addEventListener('scroll', function(){
      topFab.style.display = window.scrollY > 600 ? 'block' : 'none';
    }, {passive: true});
  }
})();
(function(){
  // D7 (madde 19) — Tarayıcı-yerel sesli okuma (SpeechSynthesis). Sunucu tarafı
  // TTS YOK — yeni dış bağımlılık/maliyet/depolama sıfır. Ki Play müziğine
  // dokunmaz, sadece konuşma sırasında duraklatıp bitince devam ettirir.
  var ttsBtn = document.getElementById('tts-btn');
  var articleBody = document.querySelector('.article-body');
  if (ttsBtn && articleBody && 'speechSynthesis' in window) {
    ttsBtn.style.display = 'inline-block';
    var speaking = false;
    var kiPlayer = document.getElementById('ki-player');

    function chunk(text, size){
      var parts = [];
      for (var i = 0; i < text.length; i += size) parts.push(text.slice(i, i + size));
      return parts;
    }
    function stopSpeaking(){
      window.speechSynthesis.cancel();
      speaking = false;
      ttsBtn.textContent = '🔊 Dinle';
      ttsBtn.setAttribute('aria-pressed', 'false');
    }
    ttsBtn.addEventListener('click', function(){
      if (speaking) { stopSpeaking(); return; }
      var text = articleBody.textContent.trim();
      if (!text) return;
      // Ki Play çalıyorsa duraklat (müzik state machine'ine dokunmadan pause() ile)
      var wasPlaying = kiPlayer && kiPlayer.getAttribute('data-state') !== 'off';
      if (wasPlaying) {
        document.getElementById('ki-player-audio-play').pause();
        document.getElementById('ki-player-audio-radio').pause();
      }
      var parts = chunk(text, 4000); // Chrome'un uzun utterance kesme hatası için
      var idx = 0;
      speaking = true;
      ttsBtn.textContent = '⏹ Durdur';
      ttsBtn.setAttribute('aria-pressed', 'true');
      function speakNext(){
        if (idx >= parts.length || !speaking) {
          stopSpeaking();
          if (wasPlaying && kiPlayer) {
            var state = kiPlayer.getAttribute('data-state');
            var audio = document.getElementById(state === 'radio' ? 'ki-player-audio-radio' : 'ki-player-audio-play');
            audio.play().catch(function(){});
          }
          return;
        }
        var u = new SpeechSynthesisUtterance(parts[idx]);
        u.lang = 'tr-TR';
        u.onend = function(){ idx++; speakNext(); };
        u.onerror = function(){ stopSpeaking(); };
        window.speechSynthesis.speak(u);
      }
      speakNext();
    });
  }
})();
(function(){
  // D6 — Tepki butonları
  var rx = document.getElementById('reactions');
  if (!rx) return;
  var SITE = 'https://daily.kibusiness.co';
  var slug = rx.dataset.slug;
  var issue = parseInt(rx.dataset.issue, 10) || null;
  var STORAGE_KEY = 'ki-reactions-' + slug;

  function loadCounts(){
    fetch(SITE + '/app-api/reactions?article_slug=' + encodeURIComponent(slug))
      .then(function(r){ return r.ok ? r.json() : {counts:{}}; })
      .then(function(data){
        var counts = data.counts || {};
        rx.querySelectorAll('.rx-count').forEach(function(el){
          el.textContent = counts[el.dataset.r] || 0;
        });
      }).catch(function(){});
  }
  function getVoted(){
    try { return localStorage.getItem(STORAGE_KEY) || ''; } catch(e){ return ''; }
  }
  function setVoted(reaction){
    try { localStorage.setItem(STORAGE_KEY, reaction); } catch(e){}
  }
  var voted = getVoted();
  rx.querySelectorAll('button').forEach(function(btn){
    if (btn.dataset.reaction === voted) btn.setAttribute('aria-pressed', 'true');
    btn.addEventListener('click', function(){
      if (getVoted()) return; // ziyaretçi başına en fazla bir oy (yerel)
      var reaction = btn.dataset.reaction;
      fetch(SITE + '/app-api/reactions', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, credentials: 'include',
        body: JSON.stringify({article_slug: slug, edition_issue: issue, reaction: reaction})
      }).then(function(){
        setVoted(reaction);
        btn.setAttribute('aria-pressed', 'true');
        loadCounts();
      }).catch(function(){});
    });
  });
  loadCounts();
})();
(function(){
  // D0 — Tema/yazı boyutu kontrolleri
  var FONT_SIZES = ['sm', 'md', 'lg'];
  var root = document.documentElement;
  var controls = document.getElementById('reader-controls');
  if (!controls) return;
  function currentFontIdx(){
    var idx = FONT_SIZES.indexOf(root.getAttribute('data-fontsize') || 'md');
    return idx === -1 ? 1 : idx;
  }
  function setTheme(theme){
    root.setAttribute('data-theme', theme);
    try { localStorage.setItem('ki-theme', theme); } catch(e){}
  }
  function setFontsize(size){
    root.setAttribute('data-fontsize', size);
    try { localStorage.setItem('ki-fontsize', size); } catch(e){}
  }
  controls.querySelectorAll('button').forEach(function(btn){
    btn.addEventListener('click', function(){
      var action = btn.getAttribute('data-action');
      if (action === 'theme') {
        setTheme(root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark');
      } else if (action === 'fontsize-inc') {
        setFontsize(FONT_SIZES[Math.min(currentFontIdx() + 1, FONT_SIZES.length - 1)]);
      } else if (action === 'fontsize-dec') {
        setFontsize(FONT_SIZES[Math.max(currentFontIdx() - 1, 0)]);
      }
    });
  });
})();
(function(){
  // Tek akıllı FAB — durum: tanınmayan ziyaretçi / newsletter abonesi / KBD+.
  // JS off veya hata varsa varsayılan "Giriş Yap / Abone Ol" haliyle kalır —
  // site bozulmaz, sadece daha az akıllı davranır.
  var mainBtn = document.getElementById('kid-fab-main');
  var menu = document.getElementById('kid-fab-menu');
  var wrap = document.getElementById('kid-fab-wrap');
  if (!mainBtn || !menu || !wrap) return;

  var subscribeLink = document.getElementById('kid-fab-subscribe-link');
  if (subscribeLink) {
    subscribeLink.addEventListener('click', function(e){
      var target = document.getElementById('footer-subscribe');
      if (target) {
        e.preventDefault();
        menu.hidden = true;
        target.scrollIntoView({behavior: 'smooth', block: 'center'});
      }
    });
  }

  mainBtn.addEventListener('click', function(){
    if (wrap.dataset.state === 'anon') {
      menu.hidden = !menu.hidden;
    } else {
      window.location.href = '/hesap';
    }
  });
  document.addEventListener('click', function(e){
    if (!wrap.contains(e.target)) menu.hidden = true;
  });

  fetch('https://daily.kibusiness.co/app-api/me', {
    method: 'GET',
    credentials: 'include'
  }).then(function(r){
    return r.status === 200 ? r.json() : null;
  }).then(function(data){
    if (!data) return; // tanınmayan — varsayılan "Giriş Yap / Abone Ol" kalır
    var KBD_ROLES = ['kbd', 'editor', 'admin'];
    if (KBD_ROLES.indexOf(data.role) !== -1) {
      wrap.dataset.state = 'kbd';
      mainBtn.textContent = 'Hesabım';
    } else {
      wrap.dataset.state = 'newsletter';
      mainBtn.textContent = 'KBD Abonesi Ol';
    }
    menu.hidden = true;
  }).catch(function(){
    // Hata varsa tanınmayan varsayılanında kalır
  });
})();
(function(){
  var root = document.getElementById('ki-player');
  if (!root) return;
  var playBtn = root.querySelector('[data-mode="play"]');
  var radioBtn = root.querySelector('[data-mode="radio"]');
  var audioPlay = document.getElementById('ki-player-audio-play');
  var audioRadio = document.getElementById('ki-player-audio-radio');
  var volume = document.getElementById('ki-player-volume');

  // Ki Play — royalty-free (Pixabay License, atıf gerekmez) çalma listesi.
  // Tek 40 saniyelik loop yerine 6 parçalık, ~3-4 dk'lık gerçek bir playlist.
  var KI_PLAY_TRACKS = [
    {src: '/static/ki-play-1-reading.mp3', title: 'Reading — leberch'},
    {src: '/static/ki-play-2-reading-books.mp3', title: 'Reading Books — leberch'},
    {src: '/static/ki-play-3-classical-warm.mp3', title: 'Classical Piano — KonstantinPazuzuStudio'},
    {src: '/static/ki-play-4-blue-hour.mp3', title: 'Blue Hour Archive — The217AMLibrary'},
    {src: '/static/ki-play-5-neoclassical.mp3', title: 'Neoclassical Piano & Strings — MindfulLiving'},
    {src: '/static/ki-play-6-ashveil.mp3', title: 'Ashveil — The217AMLibrary'}
  ];
  // Sayfa her açıldığında karışık ama sabit bir sıra (aynı oturumda tutarlı).
  var kiPlayOrder = KI_PLAY_TRACKS.map(function(_, i){ return i; });
  for (var i = kiPlayOrder.length - 1; i > 0; i--) {
    var j = Math.floor(Math.random() * (i + 1));
    var tmp = kiPlayOrder[i]; kiPlayOrder[i] = kiPlayOrder[j]; kiPlayOrder[j] = tmp;
  }
  var kiPlayPos = 0;

  function loadKiPlayTrack(pos){
    var track = KI_PLAY_TRACKS[kiPlayOrder[pos % kiPlayOrder.length]];
    audioPlay.src = track.src;
    playBtn.title = 'Ki Play — ' + track.title;
  }
  audioPlay.addEventListener('ended', function(){
    kiPlayPos = (kiPlayPos + 1) % kiPlayOrder.length;
    loadKiPlayTrack(kiPlayPos);
    audioPlay.play().catch(function(){});
  });
  loadKiPlayTrack(kiPlayPos);

  var savedVol = parseInt(localStorage.getItem('ki-player-volume') || '35', 10);
  if (isNaN(savedVol) || savedVol < 0 || savedVol > 100) savedVol = 35;
  volume.value = savedVol;
  audioPlay.volume = savedVol / 100;
  audioRadio.volume = savedVol / 100;

  function setState(state){
    root.setAttribute('data-state', state);
    playBtn.setAttribute('aria-pressed', String(state === 'play'));
    radioBtn.setAttribute('aria-pressed', String(state === 'radio'));
    audioPlay.pause();
    audioRadio.pause();
    if (state === 'play') audioPlay.play().catch(function(){});
    if (state === 'radio') audioRadio.play().catch(function(){});
  }

  playBtn.addEventListener('click', function(){
    setState(root.getAttribute('data-state') === 'play' ? 'off' : 'play');
  });
  radioBtn.addEventListener('click', function(){
    setState(root.getAttribute('data-state') === 'radio' ? 'off' : 'radio');
  });
  volume.addEventListener('input', function(){
    var v = parseInt(volume.value, 10);
    audioPlay.volume = v / 100;
    audioRadio.volume = v / 100;
    try { localStorage.setItem('ki-player-volume', String(v)); } catch (e) {}
  });
})();

/* ===================== Dalga 1 — yeni ekler ===================== */
(function(){
  // Madde 27 — sticky mini masthead: header + bölge nav yüksekliklerini
  // gerçek zamanlı ölçüp CSS değişkenlerine yazar (sabit piksel varsayımı
  // yerine — header scroll'da küçüldüğünde/genişlik değiştiğinde otomatik
  // doğru kalır). Aynı zamanda kategori barının sticky "top" konumunu ve
  // başlıkların scroll-margin-top'unu besler.
  var header = document.querySelector('header.masthead');
  var bolgeNav = document.querySelector('.bolge-nav-vertical');
  var root = document.documentElement;
  if (!header) return;

  // header zaten position:sticky — IntersectionObserver'ın sticky
  // elemanlarla etkileşimi güvenilmez olduğundan (sentinel sticky header'ın
  // ARKASINDA görünmez hale gelir ama viewport'tan hâlâ "kesişiyor" sayılır),
  // basit bir scroll eşiği kullanılıyor — kod tabanındaki #kid-top-fab
  // deseniyle tutarlı.
  var ticking = false;
  function applyCompact(){
    header.classList.toggle('compact', window.scrollY > 40);
    updateStickyVars();
    ticking = false;
  }
  function onScroll(){
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(applyCompact);
    }
  }

  function updateStickyVars(){
    var mh = header.getBoundingClientRect().height + 3; // +3: read-progress çubuğu payı
    root.style.setProperty('--masthead-h', mh + 'px');
    var bh = bolgeNav ? bolgeNav.getBoundingClientRect().height : 0;
    root.style.setProperty('--sticky-h', (mh + bh) + 'px');
  }

  window.addEventListener('scroll', onScroll, {passive: true});
  window.addEventListener('resize', updateStickyVars, {passive: true});
  updateStickyVars();
  // Font/layout geç yüklenip yükseklik değişebiliyor (webfont swap vb.)
  setTimeout(updateStickyVars, 400);
})();

(function(){
  // Madde 28 — Editoryal bölüm navigasyonu: aktif bölgeyi scroll konumuna
  // göre vurgular (scrollspy).
  //
  // İlk sürüm IntersectionObserver + dar bir rootMargin bandı (viewport'un
  // sadece orta ~%5'i) kullanıyordu — başlıklar bu dar bandı çoğu zaman hiç
  // kesmediği için "aktif" durumu neredeyse hiç tetiklenmiyordu (Chrome'da
  // gerçek scroll testiyle bulundu). Basit, öngörülebilir bir scroll-hesaplı
  // yaklaşıma geçildi: viewport'un üst %30'unu geçmiş EN SONraki başlık aktif.
  var nav = document.querySelector('.bolge-nav-vertical');
  if (!nav) return;
  var links = Array.prototype.slice.call(nav.querySelectorAll('a[href^="#bolge-"]'));
  if (!links.length) return;
  var targets = links.map(function(a){
    return document.getElementById(a.getAttribute('href').slice(1));
  }).filter(Boolean);
  if (!targets.length) return;

  var current = null;
  function setActive(id){
    if (id === current) return;
    current = id;
    links.forEach(function(a){
      a.classList.toggle('active', a.getAttribute('href') === '#' + id);
    });
  }
  var ticking = false;
  function computeActive(){
    var threshold = window.innerHeight * 0.3;
    var activeId = targets[0].id;
    for (var i = 0; i < targets.length; i++) {
      if (targets[i].getBoundingClientRect().top <= threshold) activeId = targets[i].id;
    }
    setActive(activeId);
    ticking = false;
  }
  window.addEventListener('scroll', function(){
    if (!ticking) { ticking = true; window.requestAnimationFrame(computeActive); }
  }, {passive: true});
  computeActive();
})();

(function(){
  // Madde 21 tamamlama — "Sayı'nın %N'i" ilerleme etiketi. Var olan
  // #read-progress genişlik mantığına (base.html inline script) dokunmadan,
  // aynı yüzdeyi ayrıca küçük bir etiket olarak gösterir.
  var bar = document.getElementById('read-progress');
  if (!bar) return;
  var label = document.createElement('div');
  label.id = 'read-progress-label';
  document.body.appendChild(label);
  var mo = new MutationObserver(function(){
    var pct = parseInt(bar.style.width, 10) || 0;
    label.textContent = "Sayı'nın %" + pct + "'i";
    label.classList.toggle('visible', pct > 2 && pct < 100);
  });
  mo.observe(bar, {attributes: true, attributeFilter: ['style']});
})();

/* ===================== Scroll-depth / Dwell-time tracking (Dalga E/11) ===================== */
(function() {
  'use strict';

  // Configuration
  var SITE_BASE = 'https://daily.kibusiness.co';
  var MAX_SCROLL_DEPTH = 0;
  var DWELL_START = Date.now();
  var BEACON_SENT = false;
  var PROGRESS_BAR = document.getElementById('read-progress'); // D0

  // Get article slug/issue from page (if available)
  var articleSlug = null;
  var articleTopic = null;
  var editionIssue = null;

  // Try to extract from window object or data attributes
  if (window.articleSlug) articleSlug = window.articleSlug;
  if (window.articleTopic) articleTopic = window.articleTopic;
  if (window.editionIssue) editionIssue = window.editionIssue;

  // Scroll depth tracking
  function calculateScrollDepth() {
    var windowHeight = window.innerHeight;
    var documentHeight = document.documentElement.scrollHeight;
    var scrollTop = window.pageYOffset || document.documentElement.scrollTop;

    if (documentHeight <= windowHeight) return 100; // Page fits in viewport

    var scrolled = scrollTop + windowHeight;
    var depth = Math.round((scrolled / documentHeight) * 100);
    return Math.min(depth, 100);
  }

  // Send beacon to server
  function sendBeacon(metric, value) {
    if (BEACON_SENT) return;
    BEACON_SENT = true;

    var payload = {
      metric: metric,
      value: value,
      issue: editionIssue,
      slug: articleSlug,
      topic: articleTopic
    };

    if (navigator.sendBeacon) {
      // Preferred: sendBeacon doesn't block navigation
      navigator.sendBeacon(
        SITE_BASE + '/app-api/e',
        new Blob([JSON.stringify(payload)], { type: 'application/json' })
      );
    } else {
      // Fallback: fetch with keepalive
      fetch(SITE_BASE + '/app-api/e', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
        keepalive: true
      }).catch(function(e) { console.debug('Engagement beacon failed:', e); });
    }
  }

  // Track scroll depth on scroll (D0: aynı listener ilerleme çubuğunu da besler)
  function updateProgressBar(depth) {
    if (PROGRESS_BAR) PROGRESS_BAR.style.width = depth + '%';
  }
  window.addEventListener('scroll', function() {
    var currentDepth = calculateScrollDepth();
    if (currentDepth > MAX_SCROLL_DEPTH) {
      MAX_SCROLL_DEPTH = currentDepth;
    }
    updateProgressBar(currentDepth);
  }, false);
  updateProgressBar(calculateScrollDepth());

  // Send dwell time on page unload
  window.addEventListener('beforeunload', function() {
    var dwellTime = Date.now() - DWELL_START;
    if (dwellTime > 1000) { // Only if spent > 1 second
      sendBeacon('dwell_time', dwellTime);
    }
  }, false);

  // Also send on visibility change (user tabs away)
  document.addEventListener('visibilitychange', function() {
    if (document.hidden) {
      var dwellTime = Date.now() - DWELL_START;
      if (dwellTime > 1000) {
        sendBeacon('dwell_time', dwellTime);
      }
    }
  }, false);

  // Send scroll depth periodically (every 30s)
  setInterval(function() {
    if (MAX_SCROLL_DEPTH > 0) {
      sendBeacon('scroll_depth', MAX_SCROLL_DEPTH);
      BEACON_SENT = false; // Reset for next period
    }
  }, 30000);
})();

/* ===================== Ek talep 1 — canlı döviz barı ===================== */
(function(){
  var bar = document.getElementById('fx-bar');
  if (!bar) return;

  // Referans döviz tahmini: (1) localStorage'daki elle seçim, (2) tarayıcı
  // saat dilimi (kaba ama izinsiz/sürtünmesiz bir geolocation vekili —
  // navigator.geolocation izin pop-up'ı ziyaretçide sürtünme yaratacağı için
  // bilinçli olarak KULLANILMIYOR), (3) varsayılan TRY.
  // NOT: RUB/AED, ECB referans listesinde olmadığı için frankfurter.dev
  // desteklemiyor (backend doğruladı) — bu yüzden Rusya/BAE saat dilimleri
  // burada eşlenmiyor; guessCurrency() sonunda TRY'ye düşer, bar yine de
  // USD/EUR/GBP/CNY gösterir (boş kalmaz).
  var TZ_CURRENCY = {
    'Europe/London': 'GBP',
    'Asia/Shanghai': 'CNY', 'Asia/Chongqing': 'CNY', 'Asia/Urumqi': 'CNY'
  };
  function guessCurrency(){
    try {
      var saved = localStorage.getItem('ki-fx-base');
      if (saved) return saved;
    } catch(e){}
    try {
      var tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
      // Türkiye Euro Bölgesi'nde DEĞİL — jenerik "Europe/* → EUR" kuralına
      // düşmeden önce açıkça TRY'ye eşlenmeli (asıl hedef kitle burada,
      // yanlış eşleme en çok ziyaretçiyi etkilerdi).
      if (tz === 'Europe/Istanbul') return 'TRY';
      if (TZ_CURRENCY[tz]) return TZ_CURRENCY[tz];
      if (tz.indexOf('Europe/') === 0) return 'EUR';
      if (tz.indexOf('America/') === 0) return 'USD';
    } catch(e){}
    return 'TRY';
  }

  var LABELS = {USD: 'USD', EUR: 'EUR', GBP: 'GBP', CNY: 'CNY'};

  fetch('https://daily.kibusiness.co/app-api/public/fx', {credentials: 'omit'})
    .then(function(r){ return r.ok ? r.json() : null; })
    .then(function(data){
      if (!data || !data.rates || !Object.keys(data.rates).length) return;
      var primary = guessCurrency();
      var order = Object.keys(data.rates);
      if (primary !== data.base && order.indexOf(primary) !== -1) {
        order = [primary].concat(order.filter(function(c){ return c !== primary; }));
      }
      var html = order.slice(0, 4).map(function(code){
        var rate = data.rates[code];
        var isPrimary = code === primary;
        return '<span class="fx-pair' + (isPrimary ? ' fx-primary' : '') + '">' +
          '1 ' + LABELS[code] + ' = <strong>' + rate.toFixed(2) + '</strong> ' + data.base +
          '</span>';
      }).join('');
      if (data.stale) html += '<span class="fx-stale">(gecikmeli)</span>';
      bar.innerHTML = html;
      bar.hidden = false;
    }).catch(function(){ /* sessizce gizli kalır */ });
})();
