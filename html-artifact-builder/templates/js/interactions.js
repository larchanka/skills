/* Progressive-enhancement interactions for documented data attributes. */
(function () {
  'use strict';

  function activateTab(tab) {
    const list = tab.closest('[data-tabs]');
    if (!list) return;
    const tabs = Array.from(list.querySelectorAll('[role="tab"]')).filter(function (item) {
      return item.closest('[data-tabs]') === list;
    });
    const panels = Array.from(list.querySelectorAll('[role="tabpanel"]')).filter(function (panel) {
      return panel.closest('[data-tabs]') === list;
    });
    const panelId = tab.getAttribute('aria-controls');
    tabs.forEach(function (item) {
      const active = item === tab;
      item.setAttribute('aria-selected', active ? 'true' : 'false');
      item.tabIndex = active ? 0 : -1;
    });
    panels.forEach(function (panel) {
      panel.hidden = panel.id !== panelId;
    });
  }

  function getSlides(deck) {
    return Array.from(deck.querySelectorAll('[data-presentation-slide]'));
  }

  function currentSlideIndex(deck) {
    return getSlides(deck).findIndex(function (slide) { return !slide.hidden; });
  }

  document.addEventListener('click', function (event) {
    if (!event.target || !event.target.closest) return;

    const tab = event.target.closest('[role="tab"]');
    if (tab) activateTab(tab);

    const toggle = event.target.closest('[data-accordion-trigger]');
    if (toggle) {
      const panelId = toggle.getAttribute('aria-controls');
      const panel = panelId && document.getElementById(panelId);
      if (panel) {
        const expanded = toggle.getAttribute('aria-expanded') === 'true';
        toggle.setAttribute('aria-expanded', expanded ? 'false' : 'true');
        panel.hidden = expanded;
      }
    }

    const slideButton = event.target.closest('[data-slide]');
    if (slideButton) {
      const deck = slideButton.closest('[data-presentation]');
      if (deck) showSlide(deck, Number(slideButton.getAttribute('data-slide')));
    }

    const prevButton = event.target.closest('[data-prev]');
    if (prevButton) {
      const deck = prevButton.closest('[data-presentation]');
      if (deck) showSlide(deck, currentSlideIndex(deck) - 1);
    }

    const nextButton = event.target.closest('[data-next]');
    if (nextButton) {
      const deck = nextButton.closest('[data-presentation]');
      if (deck) showSlide(deck, currentSlideIndex(deck) + 1);
    }
  });

  document.addEventListener('keydown', function (event) {
    if (!event.target || !event.target.closest) return;

    const tab = event.target.closest('[role="tab"]');
    if (tab) {
      const list = tab.closest('[data-tabs]');
      const tabs = list
        ? Array.from(list.querySelectorAll('[role="tab"]')).filter(function (item) {
            return item.closest('[data-tabs]') === list;
          })
        : [];
      if (!tabs.length) return;
      const index = tabs.indexOf(tab);
      let next = index;
      if (event.key === 'ArrowRight' || event.key === 'ArrowDown') next = (index + 1) % tabs.length;
      else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') next = (index - 1 + tabs.length) % tabs.length;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = tabs.length - 1;
      else return;
      event.preventDefault();
      if (tabs[next]) { activateTab(tabs[next]); tabs[next].focus(); }
      return;
    }

    if (event.target.closest('input, textarea, select, [contenteditable="true"]')) return;

    const deck = event.target.closest('[data-presentation]') || document.querySelector('[data-presentation]');
    if (deck && (event.key === 'ArrowRight' || event.key === 'ArrowLeft')) {
      const current = currentSlideIndex(deck);
      if (current >= 0) {
        event.preventDefault();
        showSlide(deck, current + (event.key === 'ArrowRight' ? 1 : -1));
      }
    }
  });

  function showSlide(deck, index) {
    const slides = getSlides(deck);
    if (!slides.length) return;
    const safeIndex = Math.max(0, Math.min(slides.length - 1, index));
    slides.forEach(function (slide, i) { slide.hidden = i !== safeIndex; });
    deck.querySelectorAll('[data-slide]').forEach(function (button) {
      const active = Number(button.getAttribute('data-slide')) === safeIndex;
      button.setAttribute('aria-current', active ? 'step' : 'false');
    });
    const counter = deck.querySelector('[data-slide-counter]');
    if (counter) counter.textContent = (safeIndex + 1) + ' / ' + slides.length;
    const progress = deck.querySelector('[data-progress]');
    if (progress) progress.style.width = (((safeIndex + 1) / slides.length) * 100) + '%';
    const prevButton = deck.querySelector('[data-prev]');
    if (prevButton) prevButton.disabled = safeIndex === 0;
    const nextButton = deck.querySelector('[data-next]');
    if (nextButton) nextButton.disabled = safeIndex === slides.length - 1;
    if (window.Artifact && window.Artifact.announce) {
      window.Artifact.announce('Slide ' + (safeIndex + 1) + ' of ' + slides.length);
    }
  }

  document.querySelectorAll('[data-tabs]').forEach(function (list) {
    const selected = list.querySelector('[role="tab"][aria-selected="true"]') || list.querySelector('[role="tab"]');
    if (selected) activateTab(selected);
  });

  document.querySelectorAll('[data-accordion-trigger]').forEach(function (button) {
    const panelId = button.getAttribute('aria-controls');
    const panel = panelId && document.getElementById(panelId);
    if (panel && button.getAttribute('aria-expanded') !== 'true') panel.hidden = true;
  });

  document.querySelectorAll('[data-presentation]').forEach(function (deck) {
    const slides = Array.from(deck.querySelectorAll('[data-presentation-slide]'));
    if (slides.length) showSlide(deck, 0);
  });
})();
