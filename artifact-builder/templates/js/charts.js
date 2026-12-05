/* Small SVG helpers. Prefer authored SVG markup for static charts. */
(function () {
  'use strict';

  function setText(node, value) {
    if (node) node.textContent = String(value);
  }

  function updateBarChart(container, values) {
    if (!container || !Array.isArray(values)) return;
    const bars = container.querySelectorAll('[data-chart-bar]');
    values.forEach(function (item, index) {
      const bar = bars[index];
      if (!bar) return;
      const value = Math.max(0, Math.min(100, Number(item.value) || 0));
      bar.setAttribute('width', String(value) + '%');
      bar.setAttribute('aria-valuenow', String(value));
      bar.setAttribute('aria-label', (item.label || 'Value') + ': ' + value + '%');
    });
  }

  document.querySelectorAll('[data-chart-summary]').forEach(function (node) {
    const target = node.getAttribute('data-chart-summary');
    const source = target && document.getElementById(target);
    if (source && !node.textContent.trim()) setText(node, source.getAttribute('aria-label') || 'Chart summary unavailable');
  });

  window.ArtifactCharts = Object.freeze({ updateBarChart: updateBarChart });
})();
