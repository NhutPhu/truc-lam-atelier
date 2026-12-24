(function () {
  'use strict';

  const REDUCED_MOTION = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const FINE_POINTER = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;

  function clamp(v, min, max) {
    return v < min ? min : v > max ? max : v;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function smoothstep(edge0, edge1, x) {
    const t = clamp((x - edge0) / (edge1 - edge0), 0, 1);
    return t * t * (3 - 2 * t);
  }

  /* ==========================================================================
     1. Scroll Progress Bar & Hero Subtle Parallax
     ========================================================================== */
  function initScrollProgressAndParallax() {
    if (REDUCED_MOTION) return;

    const bar = document.createElement('div');
    bar.className = 'scroll-progress';
    bar.setAttribute('aria-hidden', 'true');
    document.body.appendChild(bar);

    const heroMediaEl = document.querySelector('.hero__media img, .hero__media video');
    let ticking = false;

    function update() {
      ticking = false;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const ratio = docHeight > 0 ? clamp(window.scrollY / docHeight, 0, 1) : 0;
      bar.style.transform = 'scaleX(' + ratio.toFixed(4) + ')';

      if (heroMediaEl && window.scrollY < window.innerHeight * 1.2) {
        const shift = Math.min(window.scrollY * 0.14, 90);
        heroMediaEl.style.transform = 'translate3d(0,' + shift.toFixed(1) + 'px,0) scale(1.06)';
      }
    }

    function onScroll() {
      if (!ticking) {
        ticking = true;
        window.requestAnimationFrame(update);
      }
    }

    window.addEventListener('scroll', onScroll, { passive: true });
    window.addEventListener('resize', onScroll, { passive: true });
    update();
  }

  /* ==========================================================================
     2. Staggered Card Reveal Index Assignment
     ========================================================================== */
  function assignStaggerIndices() {
    const groups = document.querySelectorAll('.product-grid, .bento-grid, .testimonials-grid');
    groups.forEach(function (group) {
      const cards = group.querySelectorAll('.product-card, .bento-card, .testimonial-card');
      cards.forEach(function (card, idx) {
        card.style.setProperty('--stagger-i', String(idx % 8));
      });
    });
  }

  function initStaggerObserver() {
    assignStaggerIndices();
    if (!('MutationObserver' in window)) return;
    const mo = new MutationObserver(function () {
      assignStaggerIndices();
    });
    document.querySelectorAll('.product-grid, .bento-grid, .testimonials-grid').forEach(function (el) {
      mo.observe(el, { childList: true });
    });
  }

  /* ==========================================================================
     3. 3D Perspective Card Tilt + Warm Studio Glare (Desktop non-touch)
     ========================================================================== */
  function initCardTilt3D() {
    if (REDUCED_MOTION || !FINE_POINTER) return;

    const SELECTOR = '.product-card, .bento-card, .testimonial-card, .product-gallery__main';
    let activeCard = null;
    let rafId = 0;
    let targetRx = 0;
    let targetRy = 0;
    let glareX = 50;
    let glareY = 50;

    function applyTilt() {
      rafId = 0;
      if (!activeCard) return;
      activeCard.style.transform =
        'perspective(920px) rotateX(' + targetRx.toFixed(2) + 'deg) rotateY(' + targetRy.toFixed(2) + 'deg) translateZ(0)';
      activeCard.style.setProperty('--glare-x', glareX.toFixed(1) + '%');
      activeCard.style.setProperty('--glare-y', glareY.toFixed(1) + '%');
    }

    function resetCard(card) {
      if (!card) return;
      card.classList.remove('is-tilting');
      card.style.transform = '';
    }

    document.addEventListener('pointermove', function (e) {
      const card = e.target && e.target.closest ? e.target.closest(SELECTOR) : null;
      if (card !== activeCard) {
        resetCard(activeCard);
        activeCard = card;
        if (activeCard) {
          activeCard.classList.add('is-tilting');
        }
      }
      if (!activeCard) return;

      const rect = activeCard.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;

      const nx = clamp((e.clientX - rect.left) / rect.width, 0, 1);
      const ny = clamp((e.clientY - rect.top) / rect.height, 0, 1);
      const maxDeg = activeCard.classList.contains('bento-card') ? 3.5 : 4.6;

      targetRy = (nx - 0.5) * 2 * maxDeg;
      targetRx = (0.5 - ny) * 2 * maxDeg;
      glareX = nx * 100;
      glareY = ny * 100;

      if (!rafId) {
        rafId = window.requestAnimationFrame(applyTilt);
      }
    }, { passive: true });

    document.addEventListener('pointerleave', function () {
      resetCard(activeCard);
      activeCard = null;
    });

    window.addEventListener('scroll', function () {
      if (activeCard) {
        resetCard(activeCard);
        activeCard = null;
      }
    }, { passive: true });
  }

  /* ==========================================================================
     4. Micro-Interactions: Fly-to-Cart, Cart Badge Pop, Wishlist Heart Pop
     ========================================================================== */
  function pulseClass(el, className, durationMs) {
    if (!el || REDUCED_MOTION) return;
    el.classList.remove(className);
    void el.offsetWidth;
    el.classList.add(className);
    window.setTimeout(function () {
      el.classList.remove(className);
    }, durationMs);
  }

  function launchFlyToCart(triggerEl) {
    if (REDUCED_MOTION) return;
    const cartBtn = document.getElementById('open-cart');
    if (!cartBtn) return;

    const card = triggerEl.closest('.product-card, .morph-product-card, .lookbook-popover, .product-detail');
    const sourceImg = card ? card.querySelector('img') : null;
    const startRect = (sourceImg || triggerEl).getBoundingClientRect();
    const endRect = cartBtn.getBoundingClientRect();

    const dot = document.createElement(sourceImg ? 'img' : 'div');
    dot.className = 'fly-to-cart-dot';
    if (sourceImg) {
      dot.src = sourceImg.currentSrc || sourceImg.src;
      dot.alt = '';
    } else {
      dot.style.backgroundColor = '#8C5A32';
    }

    const startX = startRect.left + startRect.width * 0.5 - 22;
    const startY = startRect.top + startRect.height * 0.35 - 22;
    const dx = (endRect.left + endRect.width * 0.5 - 22) - startX;
    const dy = (endRect.top + endRect.height * 0.5 - 22) - startY;

    dot.style.left = startX + 'px';
    dot.style.top = startY + 'px';
    dot.style.transform = 'translate3d(0, 0, 0) scale(1)';
    dot.style.opacity = '0.96';
    document.body.appendChild(dot);

    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () {
        dot.style.transform = 'translate3d(' + dx.toFixed(1) + 'px,' + dy.toFixed(1) + 'px,0) scale(0.28)';
        dot.style.opacity = '0.15';
      });
    });

    window.setTimeout(function () {
      dot.remove();
      const badge = document.getElementById('cart-badge');
      pulseClass(badge, 'is-popping', 440);
    }, 600);
  }

  function initMicroInteractions() {
    document.addEventListener('click', function (e) {
      const target = e.target;
      if (!target || !target.closest) return;

      const quickAdd = target.closest('.js-quick-add, #add-to-cart-btn');
      if (quickAdd && !quickAdd.disabled) {
        launchFlyToCart(quickAdd);
        const badge = document.getElementById('cart-badge');
        pulseClass(badge, 'is-popping', 440);
        return;
      }

      const wishBtn = target.closest('.js-wishlist-toggle');
      if (wishBtn) {
        pulseClass(wishBtn, 'is-popping', 400);
        const wishBadge = document.getElementById('wishlist-badge');
        pulseClass(wishBadge, 'is-popping', 440);
      }
    });
  }

  document.addEventListener('DOMContentLoaded', function () {
    initScrollProgressAndParallax();
    initStaggerObserver();
    initCardTilt3D();
    initMicroInteractions();
  });
})();
