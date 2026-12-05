/* Shared artifact helpers. No external dependencies. */
(function () {
  'use strict';

  const root = document.querySelector('.artifact') || document;

  function formatNumber(value, options) {
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return new Intl.NumberFormat(undefined, options || {}).format(number);
  }

  function formatCompact(value, maximumFractionDigits) {
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return new Intl.NumberFormat(undefined, {
      notation: 'compact',
      maximumFractionDigits: maximumFractionDigits == null ? 1 : maximumFractionDigits
    }).format(number);
  }

  function formatPercent(value, maximumFractionDigits) {
    const number = Number(value);
    if (!Number.isFinite(number)) return String(value);
    return new Intl.NumberFormat(undefined, {
      style: 'percent',
      maximumFractionDigits: maximumFractionDigits == null ? 1 : maximumFractionDigits
    }).format(number);
  }

  function announce(message) {
    let region = document.getElementById('artifact-announcer');
    if (!region) {
      region = document.createElement('div');
      region.id = 'artifact-announcer';
      region.className = 'sr-only';
      region.setAttribute('aria-live', 'polite');
      region.setAttribute('aria-atomic', 'true');
      document.body.appendChild(region);
    }
    region.textContent = '';
    window.requestAnimationFrame(function () { region.textContent = message; });
  }

  window.Artifact = Object.freeze({
    data: window.ARTIFACT_DATA || null,
    formatNumber: formatNumber,
    formatCompact: formatCompact,
    formatPercent: formatPercent,
    announce: announce,
    root: root
  });
})();
