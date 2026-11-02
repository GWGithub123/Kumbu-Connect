(function () {
  'use strict';

  /* ── Info tips ─────────────────────────────────────────────── */
  var openTip = null;
  var hoverTip = null;

  function bubbleFor(tip) {
    if (tip._kumbuBubble && tip._kumbuBubble.isConnected) {
      return tip._kumbuBubble;
    }
    var bubble = tip.querySelector('.info-tip__bubble');
    if (bubble) {
      tip._kumbuBubble = bubble;
      bubble._kumbuTip = tip;
    }
    return bubble;
  }

  function parkBubble(tip) {
    var bubble = tip._kumbuBubble;
    if (!bubble) {
      return;
    }
    bubble.classList.remove('is-floating', 'is-below');
    bubble.style.left = '';
    bubble.style.top = '';
    bubble.style.removeProperty('--arrow-left');
    if (bubble.parentElement !== tip) {
      tip.appendChild(bubble);
    }
  }

  function placeTip(tip) {
    var bubble = bubbleFor(tip);
    var trigger = tip.querySelector('.info-tip__trigger');
    if (!bubble || !trigger) {
      return;
    }
    if (bubble.parentElement !== document.body) {
      document.body.appendChild(bubble);
    }
    bubble.classList.add('is-floating');
    bubble.classList.remove('is-below');
    bubble.style.left = '0px';
    bubble.style.top = '0px';
    var bounds = bubble.getBoundingClientRect();
    var anchor = trigger.getBoundingClientRect();
    var margin = 10;
    var gap = 8;
    var spaceAbove = anchor.top - margin;
    var spaceBelow = window.innerHeight - anchor.bottom - margin;
    var below = spaceAbove < bounds.height + gap && spaceBelow > spaceAbove;
    var top = below ? anchor.bottom + gap : anchor.top - bounds.height - gap;
    var maxTop = window.innerHeight - margin - Math.min(bounds.height, window.innerHeight - margin * 2);
    if (top < margin) {
      top = margin;
    }
    if (top > maxTop) {
      top = Math.max(margin, maxTop);
    }
    var left = anchor.left + (anchor.width / 2) - (bounds.width / 2);
    var maxLeft = window.innerWidth - margin - bounds.width;
    if (left < margin) {
      left = margin;
    }
    if (left > maxLeft) {
      left = Math.max(margin, maxLeft);
    }
    bubble.style.left = Math.round(left) + 'px';
    bubble.style.top = Math.round(top) + 'px';
    var arrow = (anchor.left + anchor.width / 2) - left;
    arrow = Math.max(14, Math.min(arrow, Math.max(14, bounds.width - 14)));
    bubble.style.setProperty('--arrow-left', arrow + 'px');
    bubble.classList.toggle('is-below', below);
  }

  function closeTip(tip) {
    if (!tip) {
      return;
    }
    tip.classList.remove('is-open');
    var trigger = tip.querySelector('.info-tip__trigger');
    if (trigger) {
      trigger.setAttribute('aria-expanded', 'false');
    }
    parkBubble(tip);
    if (openTip === tip) {
      openTip = null;
    }
    if (hoverTip === tip) {
      hoverTip = null;
    }
  }

  function openTipFor(tip) {
    if (openTip && openTip !== tip) {
      closeTip(openTip);
    }
    tip.classList.add('is-open');
    var trigger = tip.querySelector('.info-tip__trigger');
    if (trigger) {
      trigger.setAttribute('aria-expanded', 'true');
    }
    openTip = tip;
    placeTip(tip);
  }

  document.addEventListener('click', function (event) {
    var trigger = event.target.closest ? event.target.closest('.info-tip__trigger') : null;
    if (trigger) {
      event.preventDefault();
      event.stopPropagation();
      var tip = trigger.closest('[data-info-tip]');
      if (tip.classList.contains('is-open')) {
        closeTip(tip);
      } else {
        openTipFor(tip);
      }
      return;
    }
    if (openTip && !(event.target.closest && event.target.closest('[data-info-tip]'))) {
      closeTip(openTip);
    }
  }, true);

  document.addEventListener('mouseover', function (event) {
    if (!window.matchMedia('(hover: hover)').matches) {
      return;
    }
    var tip = event.target.closest ? event.target.closest('[data-info-tip]') : null;
    if (!tip) {
      return;
    }
    if (hoverTip && hoverTip !== tip && !hoverTip.classList.contains('is-open')) {
      parkBubble(hoverTip);
    }
    hoverTip = tip;
    placeTip(tip);
  });

  document.addEventListener('mouseout', function (event) {
    var tip = event.target.closest ? event.target.closest('[data-info-tip]') : null;
    if (!tip) {
      return;
    }
    var next = event.relatedTarget;
    if (next && tip.contains(next)) {
      return;
    }
    if (hoverTip === tip) {
      hoverTip = null;
    }
    if (!tip.classList.contains('is-open')) {
      parkBubble(tip);
    }
  });

  document.addEventListener('focusin', function (event) {
    var tip = event.target.closest ? event.target.closest('[data-info-tip]') : null;
    if (tip) {
      placeTip(tip);
    }
  });

  document.addEventListener('focusout', function (event) {
    var tip = event.target.closest ? event.target.closest('[data-info-tip]') : null;
    if (!tip || tip.classList.contains('is-open')) {
      return;
    }
    var next = event.relatedTarget;
    if (next && tip.contains(next)) {
      return;
    }
    parkBubble(tip);
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && openTip) {
      var trigger = openTip.querySelector('.info-tip__trigger');
      closeTip(openTip);
      if (trigger) {
        trigger.focus();
      }
    }
  });

  function dismissTips() {
    if (hoverTip && hoverTip !== openTip) {
      parkBubble(hoverTip);
      hoverTip = null;
    }
    if (openTip) {
      closeTip(openTip);
    }
  }

  document.addEventListener('click', function (event) {
    var sourceButton = event.target.closest ? event.target.closest('[data-source-toggle]') : null;
    if (sourceButton) {
      var section = sourceButton.closest('.public-sources-section');
      var panel = sourceButton.parentElement.querySelector('[data-source-facts]');
      if (section && panel) {
        var willOpen = panel.hidden;
        section.querySelectorAll('[data-source-facts]').forEach(function (item) {
          item.hidden = true;
        });
        section.querySelectorAll('[data-source-toggle]').forEach(function (item) {
          item.classList.remove('is-active');
        });
        if (willOpen) {
          panel.hidden = false;
          sourceButton.classList.add('is-active');
        }
      }
    }
  });

  document.addEventListener('click', function (event) {
    var button = event.target.closest ? event.target.closest('[data-feed-carousel-prev], [data-feed-carousel-next]') : null;
    if (!button) {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
    var root = button.closest('[data-feed-carousel]');
    if (!root) {
      return;
    }
    var slides = Array.prototype.slice.call(root.querySelectorAll('[data-feed-slide]'));
    if (slides.length < 2) {
      return;
    }
    var current = 0;
    slides.forEach(function (slide, index) {
      if (!slide.hidden) {
        current = index;
      }
    });
    var direction = button.hasAttribute('data-feed-carousel-next') ? 1 : -1;
    var next = (current + direction + slides.length) % slides.length;
    slides[current].hidden = true;
    slides[next].hidden = false;
    var count = root.querySelector('[data-feed-carousel-count]');
    if (count) {
      count.textContent = (next + 1) + ' / ' + slides.length;
    }
  });

  window.addEventListener('scroll', dismissTips, true);
  window.addEventListener('resize', function () {
    if (openTip) {
      placeTip(openTip);
    } else if (hoverTip) {
      placeTip(hoverTip);
    }
  });

  window.kumbuAttachOverview = function (mainMap, anchor) {
    if (!mainMap || !anchor || !anchor.parentElement || !window.google || !google.maps) {
      return;
    }
    var inset = document.createElement('div');
    inset.className = 'map-overview';
    inset.setAttribute('aria-hidden', 'true');
    anchor.parentElement.appendChild(inset);
    var overview = new google.maps.Map(inset, {
      center: { lat: 0.23, lng: 37.9 },
      zoom: 5,
      mapTypeId: 'hybrid',
      disableDefaultUI: true,
      gestureHandling: 'none',
      clickableIcons: false,
      keyboardShortcuts: false,
      draggable: false,
      scrollwheel: false,
      disableDoubleClickZoom: true,
    });
    var kenya = new google.maps.LatLngBounds(
      { lat: -4.72, lng: 33.91 },
      { lat: 5.06, lng: 41.91 }
    );
    var dot = new google.maps.Marker({
      map: overview,
      clickable: false,
      icon: {
        path: google.maps.SymbolPath.CIRCLE,
        scale: 6,
        fillColor: '#ff3b30',
        fillOpacity: 1,
        strokeColor: '#ffffff',
        strokeWeight: 2,
      },
    });
    var framed = false;
    var frame = 0;

    function frameKenya() {
      google.maps.event.trigger(overview, 'resize');
      overview.fitBounds(kenya, 2);
      framed = true;
    }

    function sync() {
      if (frame) {
        return;
      }
      frame = window.requestAnimationFrame(function () {
        frame = 0;
        var zoom = mainMap.getZoom() || 6;
        var center = mainMap.getCenter();
        var open = zoom >= 10 && !!center;
        inset.classList.toggle('is-open', open);
        inset.setAttribute('aria-hidden', open ? 'false' : 'true');
        if (!open || !center) {
          return;
        }
        if (!framed) {
          frameKenya();
        }
        dot.setPosition(center);
      });
    }

    mainMap.addListener('bounds_changed', sync);
  };

  var mapFlight = 0;

  window.kumbuFlyMap = function (map, position, zoom) {
    if (!map || !position) {
      return;
    }
    var token = ++mapFlight;
    var center = typeof map.getCenter === 'function' ? map.getCenter() : null;
    var fromLat = center ? center.lat() : (typeof position.lat === 'function' ? position.lat() : position.lat);
    var fromLng = center ? center.lng() : (typeof position.lng === 'function' ? position.lng() : position.lng);
    var toLat = typeof position.lat === 'function' ? position.lat() : position.lat;
    var toLng = typeof position.lng === 'function' ? position.lng() : position.lng;
    var startZoom = (typeof map.getZoom === 'function' ? map.getZoom() : 6) || 6;
    var targetZoom = zoom || 16;
    var lngDelta = toLng - fromLng;
    while (lngDelta > 180) lngDelta -= 360;
    while (lngDelta < -180) lngDelta += 360;
    var distance = Math.hypot(toLat - fromLat, lngDelta);
    var duration = distance < 0.2 ? 1400 : 2400;
    var started = performance.now();

    function smoother(amount) {
      var t = Math.max(0, Math.min(1, amount));
      return t * t * t * (t * (t * 6 - 15) + 10);
    }

    function place(progress) {
      var ease = smoother(progress);
      var zoom = startZoom + (targetZoom - startZoom) * ease;
      var remain = (1 - ease) * Math.pow(2, startZoom - zoom);
      return {
        center: {
          lat: toLat - (toLat - fromLat) * remain,
          lng: (fromLng + lngDelta) - lngDelta * remain,
        },
        zoom: zoom,
      };
    }

    function tick(now) {
      if (token !== mapFlight) {
        return;
      }
      var progress = Math.min(1, (now - started) / duration);
      var camera = progress >= 1
        ? { center: { lat: toLat, lng: toLng }, zoom: targetZoom }
        : place(progress);
      if (typeof map.moveCamera === 'function') {
        map.moveCamera(camera);
      } else {
        map.setCenter(camera.center);
        map.setZoom(camera.zoom);
      }
      if (progress < 1) {
        window.requestAnimationFrame(tick);
      }
    }

    window.requestAnimationFrame(tick);
  };

  /* ── Interface translation ─────────────────────────────────── */
  var root = document.documentElement;
  var seedNode = document.getElementById('kumbu-i18n-seed');
  var seed = null;
  try {
    seed = seedNode ? JSON.parse(seedNode.textContent || '{}') : null;
  } catch (error) {
    seed = null;
  }

  function reveal() {
    root.removeAttribute('data-i18n-pending');
  }

  var lang = (seed && seed.lang) || '';
  if (!lang || lang === 'en') {
    reveal();
    try {
      localStorage.setItem('kumbu.lang', 'en');
    } catch (error) { /* storage unavailable */ }
    return;
  }

  try {
    localStorage.setItem('kumbu.lang', lang);
  } catch (error) { /* storage unavailable */ }

  var STORAGE_KEY = 'kumbu.i18n.' + lang;
  var dictionary = {};
  try {
    dictionary = JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') || {};
  } catch (error) {
    dictionary = {};
  }
  var seedMap = (seed && seed.map) || {};
  Object.keys(seedMap).forEach(function (key) {
    dictionary[key] = seedMap[key];
  });
  var outputs = new Set(Object.keys(dictionary).map(function (key) { return dictionary[key]; }));

  var SKIP_TAGS = { SCRIPT: 1, STYLE: 1, NOSCRIPT: 1, TEXTAREA: 1, CODE: 1, PRE: 1, svg: 1, SVG: 1, IFRAME: 1, CANVAS: 1 };
  var ATTRIBUTES = ['placeholder', 'title', 'aria-label', 'alt', 'data-unsaved-label', 'data-saved-label', 'data-confirm'];
  var HAS_LETTER = /[A-Za-z]/;
  var URLISH = /^(https?:\/\/|www\.|[\w.+-]+@[\w-]+\.[\w.]+$)/i;
  var pending = new Map();
  var requested = new Set();
  var flushTimer = null;

  function normalize(value) {
    return String(value || '').replace(/\s+/g, ' ').trim();
  }

  function translatable(text) {
    return text && text.length <= 1500 && HAS_LETTER.test(text) && !URLISH.test(text);
  }

  function excluded(element) {
    for (var node = element; node && node.nodeType === 1; node = node.parentNode) {
      if (SKIP_TAGS[node.tagName]) {
        return true;
      }
      if (node.getAttribute('translate') === 'no' || (node.classList && node.classList.contains('notranslate'))) {
        return true;
      }
      if (node.isContentEditable) {
        return true;
      }
    }
    return false;
  }

  function queue(text, apply) {
    if (!pending.has(text)) {
      pending.set(text, []);
    }
    pending.get(text).push(apply);
  }

  function handleText(node) {
    var raw = node.nodeValue;
    var text = normalize(raw);
    if (!translatable(text) || outputs.has(text)) {
      return;
    }
    var apply = function (translated) {
      if (!translated || node.nodeValue !== raw) {
        return;
      }
      var lead = raw.match(/^\s*/)[0];
      var tail = raw.match(/\s*$/)[0];
      node.nodeValue = lead + translated + tail;
    };
    if (dictionary[text]) {
      apply(dictionary[text]);
    } else {
      queue(text, apply);
    }
  }

  function handleAttributes(element) {
    ATTRIBUTES.forEach(function (name) {
      if (!element.hasAttribute(name)) {
        return;
      }
      var raw = element.getAttribute(name);
      var text = normalize(raw);
      if (!translatable(text) || outputs.has(text)) {
        return;
      }
      var apply = function (translated) {
        if (translated && element.getAttribute(name) === raw) {
          element.setAttribute(name, translated);
        }
      };
      if (dictionary[text]) {
        apply(dictionary[text]);
      } else {
        queue(text, apply);
      }
    });
    if (element.tagName === 'INPUT' && /^(button|submit|reset)$/i.test(element.type) && element.value) {
      var rawValue = element.value;
      var valueText = normalize(rawValue);
      if (translatable(valueText) && !outputs.has(valueText)) {
        var applyValue = function (translated) {
          if (translated && element.value === rawValue) {
            element.value = translated;
          }
        };
        if (dictionary[valueText]) {
          applyValue(dictionary[valueText]);
        } else {
          queue(valueText, applyValue);
        }
      }
    }
  }

  function walk(start) {
    if (!start) {
      return;
    }
    if (start.nodeType === 3) {
      if (start.parentNode && !excluded(start.parentNode)) {
        handleText(start);
      }
      return;
    }
    if (start.nodeType !== 1 || excluded(start)) {
      return;
    }
    handleAttributes(start);
    var walker = document.createTreeWalker(start, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT, {
      acceptNode: function (node) {
        if (node.nodeType === 1) {
          return excluded(node) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
        }
        return NodeFilter.FILTER_ACCEPT;
      },
    });
    var node = walker.nextNode();
    while (node) {
      if (node.nodeType === 3) {
        handleText(node);
      } else {
        handleAttributes(node);
      }
      node = walker.nextNode();
    }
  }

  function persist() {
    try {
      var keys = Object.keys(dictionary);
      if (keys.length > 4000) {
        var trimmed = {};
        keys.slice(keys.length - 4000).forEach(function (key) { trimmed[key] = dictionary[key]; });
        dictionary = trimmed;
      }
      localStorage.setItem(STORAGE_KEY, JSON.stringify(dictionary));
    } catch (error) { /* storage full or unavailable */ }
  }

  function learn(map) {
    Object.keys(map || {}).forEach(function (source) {
      var translated = map[source];
      if (!translated) {
        return;
      }
      dictionary[source] = translated;
      outputs.add(translated);
      var appliers = pending.get(source);
      if (appliers) {
        observer.disconnect();
        appliers.forEach(function (apply) { apply(translated); });
        observe();
        pending.delete(source);
      }
    });
    persist();
  }

  function flush() {
    flushTimer = null;
    var batch = [];
    pending.forEach(function (_, text) {
      if (!requested.has(text) && batch.length < 60) {
        batch.push(text);
      }
    });
    if (!batch.length || !navigator.onLine) {
      return;
    }
    batch.forEach(function (text) { requested.add(text); });
    fetch('/i18n/translate', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ lang: lang, texts: batch }),
    }).then(function (response) {
      return response.ok ? response.json() : { translations: {} };
    }).then(function (data) {
      learn(data.translations || {});
      batch.forEach(function (text) {
        if (!dictionary[text]) {
          pending.delete(text);
        }
      });
      if (pending.size) {
        scheduleFlush();
      }
    }).catch(function () {
      batch.forEach(function (text) { requested.delete(text); });
    });
  }

  function scheduleFlush() {
    if (!flushTimer) {
      flushTimer = setTimeout(flush, 120);
    }
  }

  var observer = new MutationObserver(function (mutations) {
    observer.disconnect();
    mutations.forEach(function (mutation) {
      if (mutation.type === 'characterData') {
        walk(mutation.target);
      } else if (mutation.type === 'attributes') {
        if (!excluded(mutation.target)) {
          handleAttributes(mutation.target);
        }
      } else {
        mutation.addedNodes.forEach(walk);
      }
    });
    observe();
    if (pending.size) {
      scheduleFlush();
    }
  });

  function observe() {
    observer.observe(document.body, {
      childList: true,
      subtree: true,
      characterData: true,
      attributes: true,
      attributeFilter: ATTRIBUTES,
    });
  }

  function start() {
    walk(document.body);
    reveal();
    observe();
    if (pending.size) {
      scheduleFlush();
    }
    window.addEventListener('online', scheduleFlush);
  }

  if (document.body) {
    start();
  } else {
    document.addEventListener('DOMContentLoaded', start);
  }
})();
