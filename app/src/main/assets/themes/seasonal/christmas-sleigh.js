/**
 * Un Passo Alla Volta — Easter Egg Natalizio «Slitta di Babbo Natale»
 * Modulo isolato e reversibile (nessuna dipendenza esterna).
 *
 * Comportamento:
 * - Visibile ESCLUSIVAMENTE nei temi «Il Faro» e «Le Stagioni» (mai in «La Radice»).
 * - Attivo automaticamente ogni anno nella finestra locale:
 *     24 dicembre dalle 18:00:00 (incluso) al 25 dicembre alle 06:00:00 (escluso).
 * - Gestisce nativamente il passaggio della mezzanotte tra il 24 e il 25 dicembre.
 * - Fuori finestra rimuove completamente l'elemento DOM e scarica la risorsa (0 residui).
 */
(function (root, factory) {
  const api = factory(root);
  if (typeof module === 'object' && module.exports) {
    module.exports = api;
  }
  if (root) {
    root.ChristmasSleighEasterEgg = api;
  }
})(typeof globalThis !== 'undefined' ? globalThis : (typeof window !== 'undefined' ? window : this), function () {
  'use strict';

  const ASSET_PATH = 'themes/seasonal/christmas-sleigh.png';
  const ASSET_WIDTH = 1080;
  const ASSET_HEIGHT = 284;
  const SUPPORTED_THEMES = Object.freeze({ faro: true, stagioni: true });

  // Finestra ricorrente annuale in ora locale: 24 dic 18:00 -> 25 dic 06:00
  const WINDOW_MONTH_INDEX = 11; // Dicembre (0-based)
  const WINDOW_START_DAY = 24;
  const WINDOW_START_HOUR = 18;
  const WINDOW_END_DAY = 25;
  const WINDOW_END_HOUR = 6;

  // Override opzionale riservato esclusivamente ai test automatici (null in produzione)
  let testDateOverride = null;

  function toValidDate(input) {
    if (input instanceof Date) {
      return Number.isFinite(input.getTime()) ? new Date(input.getTime()) : null;
    }
    if (typeof input === 'number' && Number.isFinite(input)) {
      const d = new Date(input);
      return Number.isFinite(d.getTime()) ? d : null;
    }
    if (typeof input === 'string' && input.trim() !== '') {
      const d = new Date(input);
      return Number.isFinite(d.getTime()) ? d : null;
    }
    return null;
  }

  function resolveLocalDate(dateInput) {
    if (dateInput !== undefined && dateInput !== null) {
      return toValidDate(dateInput);
    }
    if (testDateOverride instanceof Date && Number.isFinite(testDateOverride.getTime())) {
      return new Date(testDateOverride.getTime());
    }
    return new Date();
  }

  function isActiveAt(dateInput) {
    const d = resolveLocalDate(dateInput);
    if (!d) return false;
    const month = d.getMonth();
    const day = d.getDate();
    const hour = d.getHours();
    if (month !== WINDOW_MONTH_INDEX) return false;
    if (day === WINDOW_START_DAY && hour >= WINDOW_START_HOUR) return true;
    if (day === WINDOW_END_DAY && hour < WINDOW_END_HOUR) return true;
    return false;
  }

  function isThemeSupported(themeId) {
    return Boolean(typeof themeId === 'string' && SUPPORTED_THEMES[themeId]);
  }

  function shouldShowForTheme(themeId, dateInput) {
    return isThemeSupported(themeId) && isActiveAt(dateInput);
  }

  function removeSleigh(doc, elementId) {
    if (!doc || typeof doc.getElementById !== 'function' || !elementId) return false;
    const existing = doc.getElementById(elementId);
    if (!existing) return false;
    try {
      if (typeof existing.removeAttribute === 'function') {
        existing.removeAttribute('src');
      }
    } catch (_) {}
    try {
      if (typeof existing.remove === 'function') {
        existing.remove();
      } else if (existing.parentNode && typeof existing.parentNode.removeChild === 'function') {
        existing.parentNode.removeChild(existing);
      }
    } catch (_) {}
    return true;
  }

  function syncSleigh(options) {
    const opts = (options && typeof options === 'object') ? options : {};
    const doc = opts.doc || (typeof document !== 'undefined' ? document : null);
    const container = opts.container || null;
    const themeId = opts.themeId || '';
    const elementId = opts.elementId || (themeId ? `${themeId}-christmas-sleigh` : '');
    const skyPhase = typeof opts.skyPhase === 'string' && opts.skyPhase ? opts.skyPhase : 'night';
    const active = shouldShowForTheme(themeId, opts.date);

    if (!active || !doc || !container) {
      removeSleigh(doc, elementId);
      return { active: false, visible: false, mounted: false, themeId, elementId };
    }

    // Compatibilità con DOM mock minimali dei test unitari Node.js
    if (typeof doc.createElement !== 'function' || typeof container.appendChild !== 'function') {
      return { active: true, visible: false, mounted: false, themeId, elementId };
    }

    let img = typeof doc.getElementById === 'function' ? doc.getElementById(elementId) : null;
    if (!img) {
      img = doc.createElement('img');
      img.id = elementId;
      img.className = `christmas-sleigh-el christmas-sleigh-${themeId}`;
      img.alt = '';
      img.setAttribute('aria-hidden', 'true');
      img.setAttribute('decoding', 'async');
      img.setAttribute('draggable', 'false');
      img.setAttribute('width', String(ASSET_WIDTH));
      img.setAttribute('height', String(ASSET_HEIGHT));
      img.setAttribute('data-christmas-sleigh', 'active');
      if (typeof img.addEventListener === 'function') {
        img.addEventListener('error', function () {
          img.style.visibility = 'hidden';
        });
        img.addEventListener('load', function () {
          img.style.visibility = 'visible';
        });
      }
      img.setAttribute('src', ASSET_PATH);
      container.appendChild(img);
    } else {
      if (img.parentNode !== container) {
        container.appendChild(img);
      }
      if (typeof img.getAttribute === 'function' && img.getAttribute('src') !== ASSET_PATH) {
        img.setAttribute('src', ASSET_PATH);
      }
    }

    img.setAttribute('data-sky-phase', skyPhase);
    return { active: true, visible: true, mounted: true, themeId, elementId, asset: ASSET_PATH };
  }

  function setTestDate(dateOrNull) {
    if (dateOrNull === null || dateOrNull === undefined) {
      testDateOverride = null;
      return null;
    }
    const parsed = toValidDate(dateOrNull);
    testDateOverride = parsed;
    return parsed ? new Date(parsed.getTime()) : null;
  }

  function getTestDate() {
    return testDateOverride ? new Date(testDateOverride.getTime()) : null;
  }

  return Object.freeze({
    ASSET_PATH,
    ASSET_WIDTH,
    ASSET_HEIGHT,
    WINDOW_MONTH_INDEX,
    WINDOW_START_DAY,
    WINDOW_START_HOUR,
    WINDOW_END_DAY,
    WINDOW_END_HOUR,
    resolveLocalDate,
    isActiveAt,
    isThemeSupported,
    shouldShowForTheme,
    syncSleigh,
    removeSleigh,
    setTestDate,
    getTestDate
  });
});
