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

    const heroMediaImg = document.querySelector('.hero__media img');
    let ticking = false;

    function update() {
      ticking = false;
      const docHeight = document.documentElement.scrollHeight - window.innerHeight;
      const ratio = docHeight > 0 ? clamp(window.scrollY / docHeight, 0, 1) : 0;
      bar.style.transform = 'scaleX(' + ratio.toFixed(4) + ')';

      if (heroMediaImg && window.scrollY < window.innerHeight * 1.2) {
        const shift = Math.min(window.scrollY * 0.14, 90);
        heroMediaImg.style.transform = 'translate3d(0,' + shift.toFixed(1) + 'px,0) scale(1.06)';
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

  /* ==========================================================================
     5. Homepage Scroll-Driven 3D Bamboo-to-Product Morph Engine
     Pure HTML5 Canvas 3D perspective projection (0 KB external libraries)
     ========================================================================== */
  function initBambooMorph3D() {
    const section = document.getElementById('bamboo-morph');
    const canvas = document.getElementById('bamboo-morph-canvas');
    if (!section || !canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    const progressFill = document.getElementById('morph-progress-fill');
    const percentLabel = document.getElementById('morph-percent');
    const stageLabel = document.getElementById('morph-stage-label');
    const productCard = document.getElementById('morph-product-card');
    const stepButtons = Array.prototype.slice.call(document.querySelectorAll('#morph-steps .morph-step'));
    const rangeInput = document.getElementById('morph-range');

    const NUM_RIBS = 28;
    const SEGMENTS = 24;
    const NUM_HOOPS = 10;
    const HOOP_SEGMENTS = 30;
    const TWO_PI = Math.PI * 2;

    // Ambient floating dust motes in 3D space
    const particles = [];
    for (let i = 0; i < 24; i++) {
      particles.push({
        angle: (i / 24) * TWO_PI * 2.3,
        radius: 0.75 + (i % 5) * 0.28,
        y: -1.15 + ((i * 37) % 100) / 100 * 2.3,
        speed: 0.14 + (i % 4) * 0.05,
        size: 1.2 + (i % 3) * 0.7
      });
    }

    let width = 640;
    let height = 520;
    let dpr = Math.min(window.devicePixelRatio || 1, 2);

    let targetProgress = REDUCED_MOTION ? 0.96 : 0;
    let currentProgress = REDUCED_MOTION ? 0.96 : 0;
    let manualMobileOverride = false;

    // Interactive 360-degree drag rotation state
    let dragYaw = 0;
    let dragPitch = 0;
    let dragVelYaw = 0;
    let isDragging = false;
    let lastPointerX = 0;
    let lastPointerY = 0;

    let isVisible = true;
    let rafId = 0;
    let startTime = performance.now();

    function resizeCanvas() {
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      width = rect.width;
      height = rect.height;
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function computeScrollProgress() {
      if (REDUCED_MOTION) return 0.96;
      const isCompact = window.innerWidth <= 1024;
      if (isCompact && manualMobileOverride && rangeInput) {
        return clamp(parseFloat(rangeInput.value) / 100, 0, 1);
      }

      const rect = section.getBoundingClientRect();
      const headerH = 76;
      const scrollable = section.offsetHeight - (window.innerHeight - headerH);
      if (scrollable <= 60) {
        // Compact non-sticky fallback: map viewport passage
        const total = window.innerHeight + rect.height;
        return clamp((window.innerHeight - rect.top) / Math.max(total * 0.72, 1), 0, 1);
      }
      const passed = headerH - rect.top;
      return clamp(passed / scrollable, 0, 1);
    }

    function syncUI(p) {
      const pct = Math.round(p * 100);
      if (progressFill) {
        progressFill.style.transform = 'scaleX(' + p.toFixed(4) + ')';
      }
      if (percentLabel) {
        percentLabel.textContent = pct + '%';
      }
      if (rangeInput && !manualMobileOverride) {
        rangeInput.value = String(pct);
      }

      const glow = smoothstep(0.62, 0.96, p);
      section.style.setProperty('--morph-glow', glow.toFixed(3));

      let activeIdx = 0;
      if (p >= 0.72) {
        activeIdx = 2;
      } else if (p >= 0.28) {
        activeIdx = 1;
      }

      stepButtons.forEach(function (btn, idx) {
        btn.classList.toggle('is-active', idx === activeIdx);
      });

      if (stageLabel) {
        if (isDragging) {
          stageLabel.textContent = 'Đang xoay góc nhìn 3D';
        } else if (activeIdx === 0) {
          stageLabel.textContent = 'Nếp tre vót nan · Kéo để xoay 360 độ';
        } else if (activeIdx === 1) {
          stageLabel.textContent = 'Uốn xoắn và khóa vòng mây · Kéo để xoay';
        } else {
          stageLabel.textContent = 'Đèn Vân Mây 2700K · Kéo để xoay 360 độ';
        }
      }

      if (productCard) {
        productCard.classList.toggle('is-revealed', p >= 0.78);
      }
    }

    function rotate3D(x, y, z, yaw, pitch) {
      const cy = Math.cos(yaw);
      const sy = Math.sin(yaw);
      const x1 = x * cy - z * sy;
      const z1 = x * sy + z * cy;

      const cp = Math.cos(pitch);
      const sp = Math.sin(pitch);
      const y2 = y * cp - z1 * sp;
      const z2 = y * sp + z1 * cp;

      return { x: x1, y: y2, z: z2 };
    }

    function project(pt, cx, cy, focal, camDist) {
      const depth = camDist - pt.z;
      const scale = focal / Math.max(depth, 0.5);
      return {
        sx: cx + pt.x * scale,
        sy: cy + pt.y * scale,
        scale: scale,
        z: pt.z
      };
    }

    function lampProfileRadius(t) {
      // Sculptural Vân Mây cloud-bell pendant silhouette
      const bell = Math.sin(Math.pow(t, 0.76) * Math.PI * 0.91);
      const cloudWave = 0.08 * Math.sin(t * Math.PI * 3.0 - 0.4);
      return 0.21 + 0.91 * bell + cloudWave;
    }

    function getRibPoint(i, t, p, timeSec, yLift) {
      // Stagger each rib slightly so strips spiral in like a wave
      const normI = i / (NUM_RIBS - 1);
      const centerDist = Math.abs(normI - 0.5) * 2;
      const stagger = centerDist * 0.14;
      const m = smoothstep(0.06 + stagger, 0.68 + stagger * 0.4, p);

      // State A: Raw parallel bamboo strips ("nếp tre") floating in a subtle organic wave
      const rawX = (normI - 0.5) * 3.15;
      const rawY = -1.12 + t * 2.24 + Math.sin(timeSec * 1.1 + i * 0.35) * 0.03 * (1 - m);
      const rawZ = Math.sin(normI * Math.PI * 2.2 + timeSec * 0.45) * 0.26 + Math.cos(t * Math.PI * 2) * 0.05;

      // State B/C: Helical woven Vân Mây lamp rib
      const baseAngle = (i / NUM_RIBS) * TWO_PI;
      const twistProgress = smoothstep(0.14, 0.74, p);
      const theta = baseAngle + twistProgress * (t * 1.48 * Math.PI) + 0.06 * Math.sin(t * TWO_PI + i);
      const r = lampProfileRadius(t);
      const lampX = Math.cos(theta) * r;
      const lampZ = Math.sin(theta) * r;
      const lampY = -1.04 + t * 1.98 + yLift;

      // Intermediate swirl arc lift so strips curve gracefully through 3D space instead of straight lines
      const midArc = Math.sin(m * Math.PI);
      const swirlAngle = baseAngle + midArc * 0.8;
      const swirlOffsetX = Math.cos(swirlAngle) * 0.22 * midArc;
      const swirlOffsetZ = Math.sin(swirlAngle) * 0.22 * midArc;

      return {
        x: lerp(rawX, lampX, m) + swirlOffsetX,
        y: lerp(rawY, lampY, m),
        z: lerp(rawZ, lampZ, m) + swirlOffsetZ,
        m: m
      };
    }

    function renderFrame(now) {
      const timeSec = (now - startTime) * 0.001;

      if (!REDUCED_MOTION) {
        targetProgress = computeScrollProgress();
        currentProgress = lerp(currentProgress, targetProgress, 0.12);
        if (Math.abs(currentProgress - targetProgress) < 0.0005) {
          currentProgress = targetProgress;
        }
        if (!isDragging) {
          dragYaw += dragVelYaw;
          dragVelYaw *= 0.92;
        }
      }

      const p = currentProgress;
      syncUI(p);

      ctx.clearRect(0, 0, width, height);

      const glow = smoothstep(0.64, 0.96, p);
      const revealShift = smoothstep(0.76, 0.96, p);
      const yLift = -revealShift * 0.26;
      const cx = width * 0.5;
      const cy = height * (0.49 - revealShift * 0.05);
      const focal = Math.min(width, height) * 1.16;
      const camDist = 5.35;

      const idleDrift = REDUCED_MOTION ? 0.35 : timeSec * 0.16;
      const yaw = p * Math.PI * 1.25 + idleDrift + dragYaw;
      const pitch = clamp(0.14 + p * 0.14 + dragPitch, -0.65, 0.72);

      // Subtle floor/pedestal shadow ellipse
      const shadowGrad = ctx.createRadialGradient(cx, cy + focal * 0.25, 10, cx, cy + focal * 0.25, focal * 0.34);
      shadowGrad.addColorStop(0, 'rgba(222, 162, 86,' + (0.06 + glow * 0.18).toFixed(3) + ')');
      shadowGrad.addColorStop(1, 'rgba(222, 162, 86, 0)');
      ctx.fillStyle = shadowGrad;
      ctx.beginPath();
      ctx.ellipse(cx, cy + focal * 0.25, focal * 0.34, focal * 0.1, 0, 0, TWO_PI);
      ctx.fill();

      // Collect all 3D primitives for Z-sorted painter's rendering
      const queue = [];

      // A. Top suspension cord & wooden canopy (enters p = 0.48 -> 0.78)
      const canopyAlpha = smoothstep(0.46, 0.78, p);
      if (canopyAlpha > 0.01) {
        const neckTop = rotate3D(0, -1.06 + yLift - (1 - canopyAlpha) * 0.5, 0, yaw, pitch);
        const cordTop = rotate3D(0, -2.4 + yLift, 0, yaw, pitch);
        const pNeck = project(neckTop, cx, cy, focal, camDist);
        const pCord = project(cordTop, cx, cy, focal, camDist);
        queue.push({
          type: 'cord',
          z: neckTop.z - 0.05,
          p1: pCord,
          p2: pNeck,
          alpha: canopyAlpha
        });
      }

      // B. Inner 2700K LED filament core at center z = 0 (sandwiched between back ribs and front ribs!)
      if (glow > 0.01) {
        const coreWorld = rotate3D(0, -0.14 + yLift, 0, yaw, pitch);
        const coreProj = project(coreWorld, cx, cy, focal, camDist);
        queue.push({
          type: 'bulb',
          z: coreWorld.z,
          proj: coreProj,
          glow: glow
        });
      }

      // C. 28 Bamboo Strips / Ribs
      for (let i = 0; i < NUM_RIBS; i++) {
        const hueShift = (i % 3) * 6;
        let prevWorld = null;
        let prevProj = null;

        for (let s = 0; s <= SEGMENTS; s++) {
          const t = s / SEGMENTS;
          const pt = getRibPoint(i, t, p, timeSec, yLift);
          const world = rotate3D(pt.x, pt.y, pt.z, yaw, pitch);
          const proj = project(world, cx, cy, focal, camDist);

          if (prevWorld && prevProj) {
            const avgZ = (prevWorld.z + world.z) * 0.5;
            // Bamboo node ring visibility (strongest in raw slat stage)
            const isNode = (s === 6 || s === 13 || s === 19) && pt.m < 0.75;
            queue.push({
              type: 'rib',
              z: avgZ,
              p1: prevProj,
              p2: proj,
              t: t,
              m: pt.m,
              hueShift: hueShift,
              isNode: isNode,
              glow: glow
            });
          }
          prevWorld = world;
          prevProj = proj;
        }
      }

      // D. 10 Horizontal Woven Rattan Hoops (progressively lock the frame p = 0.38 -> 0.78)
      const hoopGlobal = smoothstep(0.36, 0.76, p);
      if (hoopGlobal > 0.01) {
        for (let h = 0; h < NUM_HOOPS; h++) {
          const t = 0.06 + (h / (NUM_HOOPS - 1)) * 0.89;
          const hoopProgress = smoothstep(0.36 + h * 0.032, 0.54 + h * 0.032, p);
          if (hoopProgress <= 0.01) continue;

          const r = lampProfileRadius(t) * 1.012;
          const y = -1.04 + t * 1.98 + yLift;
          const activeSteps = Math.max(1, Math.floor(HOOP_SEGMENTS * hoopProgress));

          let prevWorld = null;
          let prevProj = null;
          for (let k = 0; k <= activeSteps; k++) {
            const ang = (k / HOOP_SEGMENTS) * TWO_PI;
            const wx = Math.cos(ang) * r;
            const wz = Math.sin(ang) * r;
            const world = rotate3D(wx, y, wz, yaw, pitch);
            const proj = project(world, cx, cy, focal, camDist);

            if (prevWorld && prevProj) {
              queue.push({
                type: 'hoop',
                z: (prevWorld.z + world.z) * 0.5,
                p1: prevProj,
                p2: proj,
                alpha: hoopProgress,
                glow: glow
              });
            }
            prevWorld = world;
            prevProj = proj;
          }
        }
      }

      // E. Ambient floating bamboo dust motes
      for (let d = 0; d < particles.length; d++) {
        const pt = particles[d];
        const a = pt.angle + timeSec * pt.speed;
        const px = Math.cos(a) * pt.radius;
        const pz = Math.sin(a) * pt.radius;
        const py = pt.y + Math.sin(timeSec * 0.8 + d) * 0.08 + yLift * 0.5;
        const world = rotate3D(px, py, pz, yaw * 0.5, pitch);
        const proj = project(world, cx, cy, focal, camDist);
        queue.push({
          type: 'dust',
          z: world.z,
          proj: proj,
          size: pt.size,
          glow: glow
        });
      }

      // Sort back-to-front (smaller z is further away)
      queue.sort(function (a, b) {
        return a.z - b.z;
      });

      // Draw queue
      ctx.lineCap = 'round';
      for (let q = 0; q < queue.length; q++) {
        const item = queue[q];

        if (item.type === 'dust') {
          const depthFactor = clamp((item.z + 1.8) / 3.6, 0.15, 1);
          ctx.fillStyle = 'rgba(239, 206, 152,' + ((0.14 + item.glow * 0.24) * depthFactor).toFixed(3) + ')';
          ctx.beginPath();
          ctx.arc(item.proj.sx, item.proj.sy, item.size * (0.7 + depthFactor * 0.5), 0, TWO_PI);
          ctx.fill();
          continue;
        }

        if (item.type === 'cord') {
          ctx.strokeStyle = 'rgba(214, 185, 142,' + (0.55 * item.alpha).toFixed(3) + ')';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(item.p1.sx, item.p1.sy);
          ctx.lineTo(item.p2.sx, item.p2.sy);
          ctx.stroke();

          // Matte bronze canopy cap
          ctx.fillStyle = 'rgba(169, 116, 66,' + (0.95 * item.alpha).toFixed(3) + ')';
          ctx.beginPath();
          ctx.ellipse(item.p2.sx, item.p2.sy, 22 * (item.p2.scale / (focal / camDist)), 7.5 * (item.p2.scale / (focal / camDist)), 0, 0, TWO_PI);
          ctx.fill();
          continue;
        }

        if (item.type === 'bulb') {
          const radiusOuter = focal * (0.28 + item.glow * 0.22);
          const gOuter = ctx.createRadialGradient(
            item.proj.sx, item.proj.sy, 4,
            item.proj.sx, item.proj.sy, radiusOuter
          );
          gOuter.addColorStop(0, 'rgba(255, 240, 198,' + (0.88 * item.glow).toFixed(3) + ')');
          gOuter.addColorStop(0.24, 'rgba(246, 186, 98,' + (0.52 * item.glow).toFixed(3) + ')');
          gOuter.addColorStop(0.62, 'rgba(182, 108, 42,' + (0.18 * item.glow).toFixed(3) + ')');
          gOuter.addColorStop(1, 'rgba(182, 108, 42, 0)');
          ctx.fillStyle = gOuter;
          ctx.beginPath();
          ctx.arc(item.proj.sx, item.proj.sy, radiusOuter, 0, TWO_PI);
          ctx.fill();

          // Warm filament glass core
          ctx.fillStyle = 'rgba(255, 248, 226,' + (0.92 * item.glow).toFixed(3) + ')';
          ctx.beginPath();
          ctx.ellipse(item.proj.sx, item.proj.sy, 11, 16, 0, 0, TWO_PI);
          ctx.fill();
          continue;
        }

        if (item.type === 'hoop') {
          const depthNorm = clamp((item.z + 1.35) / 2.7, 0, 1);
          const light = 32 + depthNorm * 36 + item.glow * (1 - depthNorm * 0.4) * 18;
          ctx.strokeStyle = 'hsla(33, 48%, ' + light.toFixed(1) + '%, ' + (0.35 + depthNorm * 0.55) * item.alpha + ')';
          ctx.lineWidth = (1.1 + depthNorm * 1.45) * (item.p1.scale / (focal / camDist));
          ctx.beginPath();
          ctx.moveTo(item.p1.sx, item.p1.sy);
          ctx.lineTo(item.p2.sx, item.p2.sy);
          ctx.stroke();
          continue;
        }

        if (item.type === 'rib') {
          const depthNorm = clamp((item.z + 1.4) / 2.8, 0, 1);
          // Bamboo strip width tapers slightly when woven into fine ribs
          const baseWidth = lerp(4.6, 3.1, item.m);
          const strokeW = Math.max(1.1, baseWidth * (0.68 + depthNorm * 0.55) * (item.p1.scale / (focal / camDist)));

          // Lighting: front strips warm sunlit honey, back strips deep smoked bamboo, lit inside when lamp turns on
          const innerLightBoost = item.glow * (1 - Math.abs(item.t - 0.52) * 1.4) * 20;
          const lightness = clamp(24 + depthNorm * 45 + Math.max(0, innerLightBoost), 20, 82);
          const sat = 42 + item.glow * 18;
          const hue = 33 + item.hueShift * 0.4 - (1 - depthNorm) * 4;
          const alpha = 0.42 + depthNorm * 0.58;

          ctx.strokeStyle = 'hsla(' + hue.toFixed(1) + ',' + sat.toFixed(0) + '%,' + lightness.toFixed(1) + '%,' + alpha.toFixed(3) + ')';
          ctx.lineWidth = strokeW;
          ctx.beginPath();
          ctx.moveTo(item.p1.sx, item.p1.sy);
          ctx.lineTo(item.p2.sx, item.p2.sy);
          ctx.stroke();

          // Subtle specular highlight along front bamboo fibers
          if (depthNorm > 0.58) {
            ctx.strokeStyle = 'rgba(255, 241, 214,' + ((depthNorm - 0.55) * (0.35 + item.glow * 0.3)).toFixed(3) + ')';
            ctx.lineWidth = Math.max(0.6, strokeW * 0.28);
            ctx.beginPath();
            ctx.moveTo(item.p1.sx - 0.6, item.p1.sy);
            ctx.lineTo(item.p2.sx - 0.6, item.p2.sy);
            ctx.stroke();
          }

          // Bamboo node joint ring ("đốt tre") during raw slat stage
          if (item.isNode) {
            const nodeAlpha = (1 - item.m / 0.75) * (0.45 + depthNorm * 0.45);
            ctx.strokeStyle = 'rgba(92, 57, 29,' + nodeAlpha.toFixed(3) + ')';
            ctx.lineWidth = strokeW * 1.35;
            ctx.beginPath();
            ctx.moveTo(item.p1.sx, item.p1.sy);
            ctx.lineTo(lerp(item.p1.sx, item.p2.sx, 0.22), lerp(item.p1.sy, item.p2.sy, 0.22));
            ctx.stroke();
          }
        }
      }

      if (isVisible && !REDUCED_MOTION) {
        rafId = window.requestAnimationFrame(renderFrame);
      } else {
        rafId = 0;
      }
    }

    function ensureLoop() {
      if (!rafId && isVisible && !REDUCED_MOTION) {
        rafId = window.requestAnimationFrame(renderFrame);
      }
    }

    // Pointer drag to rotate 360 degrees
    canvas.addEventListener('pointerdown', function (e) {
      isDragging = true;
      lastPointerX = e.clientX;
      lastPointerY = e.clientY;
      dragVelYaw = 0;
      if (canvas.setPointerCapture) {
        try { canvas.setPointerCapture(e.pointerId); } catch (_) { /* ignore */ }
      }
      if (REDUCED_MOTION) {
        renderFrame(performance.now());
      }
    });

    canvas.addEventListener('pointermove', function (e) {
      if (!isDragging) return;
      const dx = e.clientX - lastPointerX;
      const dy = e.clientY - lastPointerY;
      lastPointerX = e.clientX;
      lastPointerY = e.clientY;
      dragYaw += dx * 0.0085;
      dragPitch = clamp(dragPitch + dy * 0.005, -0.55, 0.55);
      dragVelYaw = dx * 0.003;
      if (REDUCED_MOTION) {
        renderFrame(performance.now());
      }
    });

    function endDrag(e) {
      if (!isDragging) return;
      isDragging = false;
      if (canvas.releasePointerCapture && e && e.pointerId !== undefined) {
        try { canvas.releasePointerCapture(e.pointerId); } catch (_) { /* ignore */ }
      }
    }

    canvas.addEventListener('pointerup', endDrag);
    canvas.addEventListener('pointercancel', endDrag);

    // Click stage step cards to smoothly jump to that morph progress
    stepButtons.forEach(function (btn) {
      btn.addEventListener('click', function () {
        const target = clamp(parseFloat(btn.getAttribute('data-morph-target') || '0'), 0, 1);
        const isCompact = window.innerWidth <= 1024;
        if (isCompact) {
          manualMobileOverride = true;
          if (rangeInput) rangeInput.value = String(Math.round(target * 100));
          targetProgress = target;
          if (REDUCED_MOTION) {
            currentProgress = target;
            renderFrame(performance.now());
          }
          return;
        }

        const headerH = 76;
        const scrollable = section.offsetHeight - (window.innerHeight - headerH);
        const sectionTop = section.getBoundingClientRect().top + window.scrollY;
        const destY = sectionTop - headerH + scrollable * target;
        window.scrollTo({ top: Math.max(0, destY), behavior: REDUCED_MOTION ? 'auto' : 'smooth' });
      });
    });

    if (rangeInput) {
      rangeInput.addEventListener('input', function () {
        manualMobileOverride = true;
        const val = clamp(parseFloat(rangeInput.value) / 100, 0, 1);
        targetProgress = val;
        if (REDUCED_MOTION) {
          currentProgress = val;
          renderFrame(performance.now());
        } else {
          ensureLoop();
        }
      });
    }

    // Pause animation loop when scrolled off-screen for zero idle CPU
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver(function (entries) {
        entries.forEach(function (entry) {
          isVisible = entry.isIntersecting;
          if (isVisible) {
            ensureLoop();
          } else if (rafId) {
            window.cancelAnimationFrame(rafId);
            rafId = 0;
          }
        });
      }, { rootMargin: '120px 0px' });
      io.observe(section);
    }

    window.addEventListener('resize', function () {
      resizeCanvas();
      renderFrame(performance.now());
    }, { passive: true });

    resizeCanvas();
    renderFrame(performance.now());
    ensureLoop();
  }

  document.addEventListener('DOMContentLoaded', function () {
    initScrollProgressAndParallax();
    initStaggerObserver();
    initCardTilt3D();
    initMicroInteractions();
    initBambooMorph3D();
  });
})();
