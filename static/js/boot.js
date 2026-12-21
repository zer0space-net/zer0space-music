/* Applies the dashboard's look before first paint, and sets the base path.

   This app is served from the SAME ORIGIN as the dashboard (the gateway mounts
   it at /music), which is the whole trick: localStorage is shared, so the accent
   the user picked over there is readable here with no API call, no query
   parameter and no schema change. Pick a new colour in the dashboard, come back,
   and Music is already wearing it.

   Loaded first in <head>, blocking: deferred, it may run after the first paint,
   and the page would flash grey for everyone who picked the colourful style.

   Kept deliberately identical in shape to zer0space-dashboard/static/js/boot.js
   — same keys ('zs-theme' for the accent, 'zs-style' for serious/color), same
   preset names, same custom-hex handling. If that
   file changes, this one changes with it. */
(function () {
  'use strict';

  var PRESETS = ['aurora', 'cyan', 'violet', 'ember', 'mint', 'rose'];

  function apply(value) {
    if (!value) return;
    var root = document.documentElement;
    if (PRESETS.indexOf(value) !== -1) {
      root.setAttribute('data-theme', value);
      root.style.removeProperty('--accent');
    } else if (/^#[0-9a-f]{6}$/i.test(value)) {
      root.setAttribute('data-theme', 'custom');
      root.style.setProperty('--accent', value);
    }
  }

  try {
    apply(localStorage.getItem('zs-theme'));
  } catch (e) { /* storage blocked — the default accent is a fine outcome */ }

  /* Serious is the default; only an explicit "color" brings back the starfield
     and the accent. */
  var STYLE_KEY = 'zs-style';

  function currentStyle() {
    return document.documentElement.getAttribute('data-style') === 'color' ? 'color' : 'serious';
  }

  function applyStyle(value) {
    var next = value === 'color' ? 'color' : 'serious';
    var changed = next !== currentStyle();
    document.documentElement.setAttribute('data-style', next);
    var meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', next === 'color' ? '#04070e' : '#111113');
    var icon = document.querySelector('link[rel="icon"]');
    if (icon) {
      icon.setAttribute('href', icon.getAttribute('href')
        .replace(/icon(-serious)?\.svg$/, next === 'color' ? 'icon.svg' : 'icon-serious.svg'));
    }
    document.querySelectorAll('[data-style-toggle]').forEach(function (node) {
      node.setAttribute('aria-checked', String(next === 'serious'));
    });
    if (changed) window.dispatchEvent(new CustomEvent('stylechange:zs', { detail: { style: next } }));
  }

  try {
    applyStyle(localStorage.getItem(STYLE_KEY));
  } catch (e) { applyStyle('serious'); }

  document.addEventListener('DOMContentLoaded', function () { applyStyle(currentStyle()); });

  document.addEventListener('click', function (event) {
    if (!event.target.closest('[data-style-toggle]')) return;
    var next = currentStyle() === 'serious' ? 'color' : 'serious';
    try { localStorage.setItem(STYLE_KEY, next); } catch (e) { /* ignore */ }
    applyStyle(next);
  });

  /* The dashboard may be open in another tab. `storage` fires only in the tabs
     that did NOT write the value, which is exactly this one. */
  window.addEventListener('storage', function (event) {
    if (event.key === 'zs-theme') apply(event.newValue);
    if (event.key === STYLE_KEY) applyStyle(event.newValue);
  });

  /* Every fetch and every asset URL has to carry the gateway's mount prefix.
     Reading it from the served markup rather than hardcoding '/music' means the
     app still works if the dashboard ever mounts it somewhere else — and when
     it is run directly on :8000 for development, where the prefix is empty. */
  window.ZS_BASE = document.documentElement.getAttribute('data-base') || '';

  window.ZS_THEME = {
    presets: PRESETS,
    apply: apply,
    current: function () {
      try { return localStorage.getItem('zs-theme') || 'aurora'; } catch (e) { return 'aurora'; }
    }
  };
})();
