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
    fetch('/app-api/subscribe', {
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
  var SITE = '';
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
  var SITE = '';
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

  fetch('/app-api/me', {
    method: 'GET',
    credentials: 'include'
  }).then(function(r){
    return r.status === 200 ? r.json() : null;
  }).then(function(data){
    if (!data) return; // tanınmayan — varsayılan "Giriş Yap / Abone Ol" kalır
    window.__KI_USER__ = data;
    document.dispatchEvent(new CustomEvent('ki:user-ready', {detail: data}));
    var KBD_ROLES = ['kbd', 'pro', 'editor', 'admin'];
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
  var isCompact = false;
  function applyCompact(){
    var shouldBeCompact = window.scrollY > 40;
    // Performans (owner'ın bildirdiği scroll "takılması" burada bulundu):
    // ÖNCEDEN updateStickyVars() (2x getBoundingClientRect + 2x CSS custom
    // property yazımı) HER scroll frame'inde çağrılıyordu — sticky sol/sağ
    // sütunların `top` değeri sürekli yeniden hesaplandığı için tarayıcı
    // her karede layout'u yeniden hesaplıyordu. Artık SADECE compact durumu
    // GERÇEKTEN değiştiğinde (yani masthead'in yüksekliği fiilen
    // değiştiğinde) çağrılıyor.
    if (shouldBeCompact !== isCompact) {
      isCompact = shouldBeCompact;
      header.classList.toggle('compact', isCompact);
      updateStickyVars();
    }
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

  // BULUNAN GERÇEK HATA (owner: "hâlâ yukarı sabit değil") — döviz barı ve
  // hava durumu widget'ı `fetch()` sonrası ASENKRON olarak görünür oluyor
  // (`hidden=false`), bu da header'ın yüksekliğini SAYFA YÜKLENDİKTEN
  // SONRA değiştiriyor. `updateStickyVars()` o ana kadar zaten çalışıp
  // eski (daha kısa) yüksekliği CSS değişkenine yazmış oluyordu ve bir
  // sonraki tetiklenme SADECE compact durumu değiştiğinde geliyordu — yani
  // döviz/hava durumu görünene kadar sticky sütunlar YANLIŞ (çok küçük)
  // bir `top` değeriyle konumlanıp header'ın altına/üstüne biniyordu.
  // ResizeObserver, header'ın GERÇEK yüksekliği her ne sebeple değişirse
  // değişsin (compact toggle, async widget, webfont swap, pencere yeniden
  // boyutlandırma) otomatik ve doğru şekilde günceller — ayrı ayrı her
  // olası tetikleyiciyi elle dinlemek yerine.
  if ('ResizeObserver' in window) {
    var ro = new ResizeObserver(function(){ updateStickyVars(); });
    ro.observe(header);
  } else {
    // Eski tarayıcı fallback'i.
    setTimeout(updateStickyVars, 400);
    setTimeout(updateStickyVars, 1200);
  }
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

  fetch('/app-api/public/fx', {credentials: 'omit'})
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

/* Ek talep 1 — canlı hava durumu widget */
(function(){
  var widget = document.getElementById('weather-widget');
  if (!widget) return;

  // Şehir tahmini: (1) localStorage'daki elle seçim, (2) tarayıcı saat dilimi
  // (kaba geolocation vekili), (3) varsayılan Istanbul.
  var TZ_CITY = {
    'Europe/Istanbul': 'Istanbul',
    'Europe/London': 'London',
    'Europe/Paris': 'Paris',
    'Europe/Berlin': 'Berlin',
    'Europe/Moscow': 'Moscow',
    'America/New_York': 'New York',
    'America/Los_Angeles': 'Los Angeles',
    'Asia/Tokyo': 'Tokyo',
    'Asia/Shanghai': 'Shanghai',
    'Asia/Dubai': 'Dubai'
  };

  function guessCity(){
    try {
      var saved = localStorage.getItem('ki-weather-city');
      if (saved) return saved;
    } catch(e){}
    try {
      var tz = Intl.DateTimeFormat().resolvedOptions().timeZone || '';
      if (TZ_CITY[tz]) return TZ_CITY[tz];
    } catch(e){}
    return 'Istanbul';
  }

  fetch('/app-api/public/weather?city=' + encodeURIComponent(guessCity()), {credentials: 'omit'})
    .then(function(r){ return r.ok ? r.json() : null; })
    .then(function(data){
      if (!data || !data.today) return;
      var today = data.today;
      var tomorrow = data.tomorrow;

      // Tek satır (owner talebi 2026-09-06) — döviz barıyla simetrik,
      // sağa yaslı kompakt gösterim. Yorum varsa aynı satırda devam eder.
      var html = '<span class="weather-label">☀ ' + (data.city || '') + '</span>' +
        '<span class="weather-temp-value">' + today.temp + '°C</span>' +
        '<span class="weather-desc">' + today.description + '</span>';
      if (data.comment) {
        html += '<span class="weather-comment">— ' + data.comment + '</span>';
      }
      widget.innerHTML = html;
      widget.title = tomorrow && tomorrow.temp
        ? 'Yarın: ' + tomorrow.temp + '°C, ' + tomorrow.description
        : '';
      widget.hidden = false;
    }).catch(function(){ /* sessizce gizli kalır */ });
})();

/* ===================== Rich Share (2026-09-06, owner talebi) ===================== */
(function(){
  var modal = document.getElementById('ki-share-modal');
  var closeBtn = document.getElementById('ki-share-close');
  var imgEl = document.getElementById('ki-share-image');
  var titleEl = document.getElementById('ki-share-title');
  var descEl = document.getElementById('ki-share-desc');
  var buttonsEl = document.getElementById('ki-share-buttons');
  if (!modal || !buttonsEl) return;

  function buildPlatforms(url, title, desc){
    var text = title;
    var platforms = [];

    // Mobilde OS'un kendi paylaşım sayfasını (Instagram dahil, telefonda
    // kurulu her uygulamayı) açan native seçenek — varsa EN ÖNE konur.
    if (navigator.share) {
      platforms.push({
        id: 'native', icon: '📤', label: 'Paylaş',
        action: function(){
          navigator.share({title: title, text: desc, url: url}).catch(function(){});
        }
      });
    }

    platforms.push({
      id: 'x', icon: '𝕏', label: 'X',
      action: function(){
        openShareWindow('https://twitter.com/intent/tweet?text=' + encodeURIComponent(text) + '&url=' + encodeURIComponent(url));
      }
    });
    platforms.push({
      id: 'whatsapp', icon: '💬', label: 'WhatsApp',
      action: function(){
        openShareWindow('https://wa.me/?text=' + encodeURIComponent(text + ' ' + url));
      }
    });
    platforms.push({
      id: 'facebook', icon: 'f', label: 'Facebook',
      action: function(){
        openShareWindow('https://www.facebook.com/sharer/sharer.php?u=' + encodeURIComponent(url));
      }
    });
    platforms.push({
      id: 'linkedin', icon: 'in', label: 'LinkedIn',
      action: function(){
        openShareWindow('https://www.linkedin.com/sharing/share-offsite/?url=' + encodeURIComponent(url));
      }
    });
    platforms.push({
      id: 'telegram', icon: '✈', label: 'Telegram',
      action: function(){
        openShareWindow('https://t.me/share/url?url=' + encodeURIComponent(url) + '&text=' + encodeURIComponent(text));
      }
    });
    // Instagram: resmi bir web paylaşım/deep-link uç noktası yok (platform
    // kısıtı) — mobilde zaten yukarıdaki "native" seçenek Instagram'ı OS
    // paylaşım sayfasında sunuyor; masaüstünde tek gerçekçi yol linki
    // kopyalayıp hikaye/bio'ya elle eklemek.
    platforms.push({
      id: 'instagram', icon: '📷', label: 'Instagram',
      action: function(){
        copyToClipboard(url, function(){
          showToast('Link kopyalandı — Instagram\'da hikayene/bio\'na ekleyebilirsin');
        });
      }
    });
    platforms.push({
      id: 'copy', icon: '🔗', label: 'Linki Kopyala',
      action: function(){
        copyToClipboard(url, function(){ showToast('Link kopyalandı'); });
      }
    });
    return platforms;
  }

  function openShareWindow(url){
    window.open(url, '_blank', 'noopener,noreferrer,width=600,height=500');
  }

  function copyToClipboard(text, done){
    // Fable5'in bulduğu gerçek hata: hem Clipboard API hem execCommand
    // başarısız olursa kullanıcıya HİÇBİR geri bildirim verilmiyordu
    // (sessiz başarısızlık). Artık her durumda bir toast gösteriliyor.
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(done).catch(function(){ legacyCopy(text, done); });
    } else {
      legacyCopy(text, done);
    }
  }
  function legacyCopy(text, done){
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.opacity = '0';
    document.body.appendChild(ta);
    ta.select();
    try {
      var ok = document.execCommand('copy');
      if (ok) { done(); } else { showToast('Kopyalanamadı — linki elle seç: ' + text); }
    } catch(e) {
      showToast('Kopyalanamadı — linki elle seç: ' + text);
    }
    document.body.removeChild(ta);
  }

  var toastTimer = null;
  function showToast(msg){
    var toast = document.getElementById('ki-share-toast');
    if (!toast) {
      toast = document.createElement('div');
      toast.id = 'ki-share-toast';
      toast.style.cssText = 'position:fixed;left:50%;bottom:24px;transform:translateX(-50%);' +
        'background:#1a1a1a;color:#f7f3e9;padding:10px 18px;border-radius:20px;' +
        'font-family:Inter,sans-serif;font-size:13px;z-index:2000;box-shadow:0 4px 16px rgba(0,0,0,.3)';
      document.body.appendChild(toast);
    }
    toast.textContent = msg;
    toast.style.display = 'block';
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function(){ toast.style.display = 'none'; }, 2200);
  }

  function openShareModal(data){
    titleEl.textContent = data.title || '';
    descEl.textContent = data.desc || '';
    if (data.image) {
      imgEl.src = data.image;
      imgEl.hidden = false;
    } else {
      imgEl.hidden = true;
    }
    buttonsEl.innerHTML = '';
    buildPlatforms(data.url, data.title, data.desc).forEach(function(p){
      var btn = document.createElement('button');
      btn.type = 'button';
      btn.innerHTML = '<span class="share-icon">' + p.icon + '</span><span>' + p.label + '</span>';
      btn.addEventListener('click', function(){ p.action(); });
      buttonsEl.appendChild(btn);
    });
    modal.showModal();
  }

  document.addEventListener('click', function(e){
    var trigger = e.target.closest && e.target.closest('.ki-share-trigger');
    if (!trigger) return;
    e.preventDefault();
    openShareModal({
      url: trigger.dataset.shareUrl,
      title: trigger.dataset.shareTitle,
      desc: trigger.dataset.shareDesc,
      image: trigger.dataset.shareImage
    });
  });

  if (closeBtn) closeBtn.addEventListener('click', function(){ modal.close(); });
  modal.addEventListener('click', function(e){ if (e.target === modal) modal.close(); });
})();

/* ===================== Taksonomi şeridi — katlanabilir (2026-09-06) ===================== */
(function(){
  var compass = document.getElementById('taxonomy-compass');
  var toggle = document.getElementById('compass-toggle');
  if (!compass || !toggle) return;
  var STORAGE_KEY = 'ki-compass-collapsed';

  function setCollapsed(collapsed){
    compass.classList.toggle('collapsed', collapsed);
    toggle.setAttribute('aria-expanded', collapsed ? 'false' : 'true');
    try { localStorage.setItem(STORAGE_KEY, collapsed ? '1' : '0'); } catch(e){}
  }

  var saved = null;
  try { saved = localStorage.getItem(STORAGE_KEY); } catch(e){}
  // Mobilde varsayılan katlı (ekran alanı kıymetli); masaüstünde açık —
  // kullanıcı elle değiştirirse (localStorage) o tercih her zaman kazanır.
  setCollapsed(saved !== null ? saved === '1' : window.innerWidth <= 900);

  toggle.addEventListener('click', function(){
    setCollapsed(!compass.classList.contains('collapsed'));
  });
})();

if ('serviceWorker' in navigator) {
  window.addEventListener('load', function(){
    navigator.serviceWorker.register('/sw.js').catch(function(){});
  });
}

(function(){
  var openBtn = document.getElementById('ki-push-open-btn');
  var modal = document.getElementById('ki-push-modal');
  if (!openBtn || !modal) return;
  var closeBtn = document.getElementById('ki-push-close');
  var saveBtn = document.getElementById('ki-push-save');
  var disableBtn = document.getElementById('ki-push-disable');
  var statusEl = document.getElementById('ki-push-status');
  var bolgeBox = document.getElementById('ki-push-bolgeler');
  var konuBox = document.getElementById('ki-push-konular');

  var BOLGELER = [
    ['TR','Türkiye'],['USA','Amerika'],['UK','İngiltere'],['EU','Avrupa Birliği'],
    ['DE','Almanya'],['FR','Fransa'],['MNE','Karadağ'],['RS','Sırbistan'],
    ['RU','Rusya'],['ASIA','Asya'],['UAE_MENA','BAE / MENA'],['LATAM','Güney Amerika']
  ];
  var KONULAR = [
    'Ekonomi/Finans','Teknoloji','E-Ticaret','Hukuk/Adliye',
    'Startup/Girişimcilik','Finans/Kripto Para/Borsa','Dünya/Dış Haberler',
    'Siyaset/Politika','Çevre/İklim','Savunma Sanayi/Askeri'
  ];

  function loadSaved(){
    try { return JSON.parse(localStorage.getItem('ki-push-prefs') || '{}'); } catch(e){ return {}; }
  }
  function saveLocal(p){
    try { localStorage.setItem('ki-push-prefs', JSON.stringify(p)); } catch(e){}
  }
  function renderChips(){
    var prefs = loadSaved();
    var selB = prefs.bolgeler || [];
    var selK = prefs.konular || [];
    bolgeBox.innerHTML = BOLGELER.map(function(b){
      var on = selB.indexOf(b[0]) !== -1;
      return '<label style="font-size:11.5px;border:1px solid var(--rule);padding:4px 8px;border-radius:14px;cursor:pointer;display:inline-flex;gap:4px;align-items:center">' +
        '<input type="checkbox" value="' + b[0] + '"' + (on ? ' checked' : '') + '> ' + b[1] + '</label>';
    }).join('');
    konuBox.innerHTML = KONULAR.map(function(k){
      var on = selK.indexOf(k) !== -1;
      return '<label style="font-size:11.5px;border:1px solid var(--rule);padding:4px 8px;border-radius:14px;cursor:pointer;display:inline-flex;gap:4px;align-items:center">' +
        '<input type="checkbox" value="' + k + '"' + (on ? ' checked' : '') + '> ' + k + '</label>';
    }).join('');
  }
  function urlBase64ToUint8Array(base64String) {
    var padding = '='.repeat((4 - base64String.length % 4) % 4);
    var base64 = (base64String + padding).replace(/-/g, '+').replace(/_/g, '/');
    var rawData = window.atob(base64);
    var outputArray = new Uint8Array(rawData.length);
    for (var i = 0; i < rawData.length; ++i) outputArray[i] = rawData.charCodeAt(i);
    return outputArray;
  }
  function checkedValues(el){
    return Array.prototype.slice.call(el.querySelectorAll('input:checked')).map(function(i){ return i.value; });
  }

  openBtn.addEventListener('click', function(){
    renderChips();
    statusEl.textContent = ('Notification' in window && Notification.permission === 'granted') ? 'Bildirimler bu cihazda aktif.' : '';
    if ('serviceWorker' in navigator && 'PushManager' in window) {
      navigator.serviceWorker.ready.then(function(reg){
        return reg.pushManager.getSubscription();
      }).then(function(sub){
        disableBtn.style.display = sub ? 'inline-block' : 'none';
      }).catch(function(){});
    }
    modal.showModal();
  });
  if (closeBtn) closeBtn.addEventListener('click', function(){ modal.close(); });
  modal.addEventListener('click', function(e){ if (e.target === modal) modal.close(); });

  saveBtn.addEventListener('click', function(){
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) {
      statusEl.textContent = 'Bu tarayıcı push bildirimlerini desteklemiyor (iOS için önce Ana Ekrana Ekle yapın).';
      return;
    }
    var bolgeler = checkedValues(bolgeBox);
    var konular = checkedValues(konuBox);
    statusEl.textContent = 'İzin isteniyor…';
    Notification.requestPermission().then(function(perm){
      if (perm !== 'granted') {
        statusEl.textContent = 'Bildirim izni reddedildi.';
        return;
      }
      return fetch('/app-api/push/vapid-public-key').then(function(r){ return r.json(); }).then(function(vk){
        return navigator.serviceWorker.ready.then(function(reg){
          return reg.pushManager.getSubscription().then(function(sub){
            if (sub) return sub;
            return reg.pushManager.subscribe({
              userVisibleOnly: true,
              applicationServerKey: urlBase64ToUint8Array(vk.public_key)
            });
          });
        });
      }).then(function(sub){
        var sj = sub.toJSON();
        return fetch('/app-api/push/subscribe', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({
            endpoint: sj.endpoint,
            keys: sj.keys,
            bolgeler: bolgeler,
            konular: konular
          })
        });
      }).then(function(r){
        if (!r.ok) throw new Error('HTTP ' + r.status);
        saveLocal({bolgeler: bolgeler, konular: konular});
        disableBtn.style.display = 'inline-block';
        statusEl.textContent = '✓ Kaydedildi! Seçtiğiniz bölge ve konularda anlık bildirim alacaksınız.';
      });
    }).catch(function(err){
      statusEl.textContent = 'Hata: ' + (err && err.message ? err.message : 'bağlantı hatası');
    });
  });

  disableBtn.addEventListener('click', function(){
    navigator.serviceWorker.ready.then(function(reg){
      return reg.pushManager.getSubscription();
    }).then(function(sub){
      if (!sub) return;
      var ep = sub.endpoint;
      return sub.unsubscribe().then(function(){
        return fetch('/app-api/push/unsubscribe', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({endpoint: ep})
        });
      });
    }).then(function(){
      disableBtn.style.display = 'none';
      statusEl.textContent = 'Bildirimler kapatıldı.';
    }).catch(function(){});
  });
})();

/* === Özelleştirilebilir Haber Filtresi (Ücretsiz Tekil + Pro Çoklu/Anahtar Kelime) & Pro Talep === */
(function(){
  var proModal = document.getElementById('ki-pro-modal');
  var proModalClose = document.getElementById('ki-pro-modal-close');
  var proModalReason = document.getElementById('ki-pro-modal-reason');

  function openProModal(reasonText) {
    if (!proModal) { window.location.href = '/pro'; return; }
    if (proModalReason && reasonText) {
      proModalReason.textContent = reasonText + ' Pro Destekçi (100 ₺/ay) planına özeldir.';
    }
    if (typeof proModal.showModal === 'function') proModal.showModal();
  }
  if (proModalClose && proModal) {
    proModalClose.addEventListener('click', function(){ proModal.close(); });
    proModal.addEventListener('click', function(e){ if (e.target === proModal) proModal.close(); });
  }

  function bindProRequestForm(formId, msgId) {
    var form = document.getElementById(formId);
    var msg = document.getElementById(msgId);
    if (!form || !msg) return;
    form.addEventListener('submit', function(e){
      e.preventDefault();
      var fd = new FormData(form);
      var email = String(fd.get('email') || '').trim();
      var note = String(fd.get('note') || '').trim();
      var btn = form.querySelector('button[type="submit"]');
      if (btn) btn.disabled = true;
      msg.textContent = 'Gönderiliyor...';
      fetch('/app-api/pro/request', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        credentials: 'include',
        body: JSON.stringify({email: email, note: note || null})
      }).then(function(r){ return r.json().then(function(d){ return {ok: r.ok, data: d}; }); })
        .then(function(res){
          msg.textContent = res.ok
            ? (res.data.message || 'Talebiniz alındı.')
            : (res.data.detail || 'Bir hata oluştu.');
          if (res.ok) form.reset();
        }).catch(function(){
          msg.textContent = 'Bağlantı hatası, lütfen tekrar deneyin.';
        }).finally(function(){
          if (btn) btn.disabled = false;
        });
    });
  }
  bindProRequestForm('ki-pro-modal-form', 'ki-pro-modal-msg');
  bindProRequestForm('ki-pro-page-form', 'ki-pro-page-msg');

  var filterBar = document.getElementById('ki-filter-bar');
  if (!filterBar) return;

  var regSel = document.getElementById('ki-filter-region');
  var topSel = document.getElementById('ki-filter-topic');
  var multiBtn = document.getElementById('ki-filter-multi-btn');
  var clearBtn = document.getElementById('ki-filter-clear');
  var countEl = document.getElementById('ki-filter-count');
  var proPanel = document.getElementById('ki-filter-pro-panel');
  var kwInput = document.getElementById('ki-filter-kw');
  var exclInput = document.getElementById('ki-filter-excl');
  var saveBtn = document.getElementById('ki-filter-save-btn');
  var presetsSel = document.getElementById('ki-filter-presets');
  var chipsBox = document.getElementById('ki-filter-multi-chips');
  var emptyBox = document.getElementById('ki-filter-empty');
  var emptyReset = document.getElementById('ki-filter-empty-reset');

  var multiMode = false;
  var multiRegions = {};
  var multiTopics = {};

  function isProUser() {
    var u = window.__KI_USER__;
    return Boolean(u && (u.is_pro || u.role === 'pro' || u.role === 'editor' || u.role === 'admin'));
  }

  function syncProLockUI() {
    var pro = isProUser();
    if (proPanel) proPanel.classList.toggle('pro-locked', !pro);
    if (presetsSel) {
      var list = (window.__KI_USER__ && window.__KI_USER__.saved_filters) || [];
      presetsSel.style.display = pro ? '' : 'none';
      if (pro) {
        presetsSel.innerHTML = '<option value="">Kayıtlı Profil Seç...</option>' +
          list.map(function(p, idx){
            return '<option value="' + idx + '">' + String(p.name || ('Profil ' + (idx + 1))).replace(/</g, '&lt;') + '</option>';
          }).join('');
      }
    }
  }

  function applyFilter() {
    var pro = isProUser();
    var rVal = regSel ? regSel.value : '';
    var tVal = topSel ? topSel.value : '';
    var activeRegs = (pro && multiMode) ? Object.keys(multiRegions).filter(function(k){ return multiRegions[k]; }) : (rVal ? [rVal] : []);
    var activeTops = (pro && multiMode) ? Object.keys(multiTopics).filter(function(k){ return multiTopics[k]; }) : (tVal ? [tVal] : []);
    var kws = (pro && kwInput && kwInput.value.trim()) ? kwInput.value.toLowerCase().split(',').map(function(s){ return s.trim(); }).filter(Boolean) : [];
    var excls = (pro && exclInput && exclInput.value.trim()) ? exclInput.value.toLowerCase().split(',').map(function(s){ return s.trim(); }).filter(Boolean) : [];

    var cards = document.querySelectorAll('.front-main .lead[data-bolge], .front-main article.brief[data-bolge]');
    var shown = 0;
    var visibleBySection = {};
    cards.forEach(function(el){
      var b = el.dataset.bolge || '';
      var t = el.dataset.topic || '';
      var hay = el.dataset.search || '';
      var ok = true;
      if (activeRegs.length && activeRegs.indexOf(b) === -1) ok = false;
      if (ok && activeTops.length && activeTops.indexOf(t) === -1) ok = false;
      if (ok && kws.length && !kws.some(function(w){ return hay.indexOf(w) !== -1; })) ok = false;
      if (ok && excls.length && excls.some(function(w){ return hay.indexOf(w) !== -1; })) ok = false;
      el.style.display = ok ? '' : 'none';
      if (ok) {
        shown++;
        visibleBySection[b] = (visibleBySection[b] || 0) + 1;
      }
    });

    document.querySelectorAll('[data-section-bolge]').forEach(function(secEl){
      var key = secEl.getAttribute('data-section-bolge');
      secEl.style.display = visibleBySection[key] ? '' : 'none';
    });

    var hasAny = Boolean(activeRegs.length || activeTops.length || kws.length || excls.length);
    if (clearBtn) clearBtn.hidden = !hasAny;
    if (countEl) countEl.textContent = hasAny ? (shown + ' haber gösteriliyor') : '';
    if (emptyBox) emptyBox.hidden = !(hasAny && shown === 0);
  }

  function resetAllFilters() {
    if (regSel) regSel.value = '';
    if (topSel) topSel.value = '';
    if (kwInput) kwInput.value = '';
    if (exclInput) exclInput.value = '';
    multiRegions = {};
    multiTopics = {};
    if (chipsBox) chipsBox.querySelectorAll('.ki-chip').forEach(function(c){ c.classList.remove('active'); });
    applyFilter();
  }

  function renderMultiChips() {
    if (!chipsBox || chipsBox.dataset.built) return;
    chipsBox.dataset.built = '1';
    var html = '';
    if (regSel) {
      Array.prototype.slice.call(regSel.options).forEach(function(opt){
        if (!opt.value) return;
        html += '<button type="button" class="ki-chip" data-kind="region" data-val="' + opt.value + '">' + opt.textContent + '</button>';
      });
    }
    if (topSel) {
      Array.prototype.slice.call(topSel.options).forEach(function(opt){
        if (!opt.value) return;
        html += '<button type="button" class="ki-chip" data-kind="topic" data-val="' + opt.value.replace(/"/g, '&quot;') + '">' + opt.textContent + '</button>';
      });
    }
    chipsBox.innerHTML = html;
    chipsBox.addEventListener('click', function(e){
      var btn = e.target.closest('.ki-chip');
      if (!btn) return;
      var kind = btn.dataset.kind;
      var val = btn.dataset.val;
      var map = kind === 'region' ? multiRegions : multiTopics;
      map[val] = !map[val];
      btn.classList.toggle('active', Boolean(map[val]));
      applyFilter();
    });
  }

  if (regSel) regSel.addEventListener('change', applyFilter);
  if (topSel) topSel.addEventListener('change', applyFilter);
  if (clearBtn) clearBtn.addEventListener('click', resetAllFilters);
  if (emptyReset) emptyReset.addEventListener('click', resetAllFilters);

  if (multiBtn) {
    multiBtn.addEventListener('click', function(){
      if (!isProUser()) { openProModal('Çoklu bölge ve çoklu konu kombinasyon filtresi'); return; }
      multiMode = !multiMode;
      renderMultiChips();
      if (chipsBox) chipsBox.hidden = !multiMode;
      multiBtn.classList.toggle('active', multiMode);
      applyFilter();
    });
  }

  [kwInput, exclInput].forEach(function(inp){
    if (!inp) return;
    inp.addEventListener('focus', function(){
      if (!isProUser()) { inp.blur(); openProModal(inp.dataset.proFeature || 'Gelişmiş anahtar kelime filtresi'); }
    });
    inp.addEventListener('input', function(){
      if (isProUser()) applyFilter();
    });
  });

  if (saveBtn) {
    saveBtn.addEventListener('click', function(){
      if (!isProUser()) { openProModal('Kayıtlı filtre profilleri'); return; }
      var name = window.prompt('Bu filtre profiline bir ad verin:');
      if (!name || !name.trim()) return;
      var existing = (window.__KI_USER__ && window.__KI_USER__.saved_filters) ? window.__KI_USER__.saved_filters.slice() : [];
      var preset = {
        name: name.trim(),
        regions: multiMode ? Object.keys(multiRegions).filter(function(k){ return multiRegions[k]; }) : (regSel && regSel.value ? [regSel.value] : []),
        topics: multiMode ? Object.keys(multiTopics).filter(function(k){ return multiTopics[k]; }) : (topSel && topSel.value ? [topSel.value] : []),
        keywords: kwInput && kwInput.value.trim() ? kwInput.value.split(',').map(function(s){ return s.trim(); }).filter(Boolean) : [],
        exclude_keywords: exclInput && exclInput.value.trim() ? exclInput.value.split(',').map(function(s){ return s.trim(); }).filter(Boolean) : []
      };
      existing.unshift(preset);
      fetch('/app-api/me/filters', {
        method: 'PUT',
        headers: {'Content-Type': 'application/json'},
        credentials: 'include',
        body: JSON.stringify({filters: existing.slice(0, 10)})
      }).then(function(r){ return r.json().then(function(d){ return {ok: r.ok, data: d}; }); })
        .then(function(res){
          if (!res.ok) { openProModal(res.data.detail || 'Profil kaydetme'); return; }
          if (window.__KI_USER__) window.__KI_USER__.saved_filters = res.data.filters || [];
          syncProLockUI();
        }).catch(function(){});
    });
  }

  if (presetsSel) {
    presetsSel.addEventListener('change', function(){
      var idx = parseInt(presetsSel.value, 10);
      var list = (window.__KI_USER__ && window.__KI_USER__.saved_filters) || [];
      var p = list[idx];
      if (!p) return;
      multiMode = true;
      renderMultiChips();
      if (chipsBox) chipsBox.hidden = false;
      multiRegions = {};
      multiTopics = {};
      (p.regions || []).forEach(function(r){ multiRegions[r] = true; });
      (p.topics || []).forEach(function(t){ multiTopics[t] = true; });
      if (chipsBox) {
        chipsBox.querySelectorAll('.ki-chip').forEach(function(c){
          var map = c.dataset.kind === 'region' ? multiRegions : multiTopics;
          c.classList.toggle('active', Boolean(map[c.dataset.val]));
        });
      }
      if (kwInput) kwInput.value = (p.keywords || []).join(', ');
      if (exclInput) exclInput.value = (p.exclude_keywords || []).join(', ');
      applyFilter();
    });
  }

  document.addEventListener('ki:user-ready', syncProLockUI);
  syncProLockUI();
})();
