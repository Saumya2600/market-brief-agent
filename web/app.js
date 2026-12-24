// Sam's Market Research Agent — landing page motion.
// GSAP for guided reveals and feedback. Three.js for a calm hero field.
// Respects prefers-reduced-motion and pauses when the tab or hero is hidden.

const REDUCED = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

/* ---------------- Copy URL ---------------- */
const MCP_URL = 'https://market-brief-agent.onrender.com/mcp';

async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (_) { /* fall through */ }
  }
  const area = document.createElement('textarea');
  area.value = text;
  area.setAttribute('readonly', '');
  area.style.position = 'fixed';
  area.style.opacity = '0';
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try { ok = document.execCommand('copy'); } catch (_) { ok = false; }
  area.remove();
  return ok;
}

function flashButton(button) {
  const label = button.querySelector('[data-copy-label]');
  const old = label ? label.textContent : null;
  button.classList.add('is-copied');
  if (label) label.textContent = 'Copied';
  if (window.gsap && !REDUCED) {
    window.gsap.fromTo(button, { scale: 0.94 }, { scale: 1, duration: 0.32, ease: 'power3.out', overwrite: true });
  }
  window.setTimeout(() => {
    button.classList.remove('is-copied');
    if (label) label.textContent = old;
  }, 1800);
}

document.querySelectorAll('[data-copy-url]').forEach((button) => {
  button.addEventListener('click', async () => {
    const ok = await copyText(MCP_URL);
    const scope = button.closest('section, header');
    const status = scope ? scope.querySelector('[data-copy-status]') : null;
    if (ok) {
      flashButton(button);
      if (status) status.textContent = 'URL copied. Paste it into your MCP client.';
    } else if (status) {
      status.textContent = 'Copy failed. Select the URL and copy it by hand.';
    }
  });
});

/* ---------------- Navigation chrome ---------------- */
const nav = document.querySelector('[data-nav]');
if (nav) {
  const onScroll = () => nav.classList.toggle('is-scrolled', window.scrollY > 24);
  onScroll();
  window.addEventListener('scroll', onScroll, { passive: true });
}

/* ---------------- GSAP ---------------- */
if (window.gsap) {
  const gsap = window.gsap;
  const hasScrollTrigger = Boolean(window.ScrollTrigger);
  if (hasScrollTrigger) gsap.registerPlugin(window.ScrollTrigger);

  if (!REDUCED) {
    // Hero intro: one calm, critically damped rise.
    const heroItems = gsap.utils.toArray('[data-hero]');
    if (heroItems.length) {
      gsap.set(heroItems, { opacity: 0, y: 22 });
      const tl = gsap.timeline({ defaults: { ease: 'power3.out' } });
      tl.to(heroItems, { opacity: 1, y: 0, duration: 0.85, stagger: 0.075, clearProps: 'transform' });
    }
    if (nav) {
      gsap.from(nav, { y: -18, opacity: 0, duration: 0.6, ease: 'power3.out', clearProps: 'all' });
    }

    // Section reveals on scroll.
    const reveals = gsap.utils.toArray('.reveal');
    if (reveals.length && hasScrollTrigger) {
      gsap.set(reveals, { opacity: 0, y: 24 });
      window.ScrollTrigger.batch('.reveal', {
        start: 'top 90%',
        once: true,
        onEnter: (batch) => gsap.to(batch, {
          opacity: 1,
          y: 0,
          duration: 0.72,
          ease: 'power3.out',
          stagger: 0.07,
          clearProps: 'transform',
          overwrite: true,
        }),
      });
    }

    // Risk gauge bars grow when the card arrives.
    const bars = gsap.utils.toArray('.risk-card .bar span');
    if (bars.length && hasScrollTrigger) {
      gsap.set(bars, { scaleX: 0 });
      window.ScrollTrigger.create({
        trigger: '.risk-card',
        start: 'top 78%',
        once: true,
        onEnter: () => gsap.to(bars, { scaleX: 1, duration: 0.9, ease: 'power3.out', stagger: 0.12, clearProps: 'transform' }),
      });
    }
  }
}

/* ---------------- Three.js hero field ---------------- */
async function initHero() {
  const canvas = document.getElementById('hero-canvas');
  if (!canvas) return;

  let THREE;
  try {
    THREE = await import('./vendor/three.module.min.js');
  } catch (_) {
    canvas.style.display = 'none';
    return;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' });
  } catch (_) {
    canvas.style.display = 'none';
    return;
  }

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, 1, 0.1, 100);
  camera.position.set(0, 0.4, 9.2);

  const group = new THREE.Group();
  group.rotation.set(-0.28, 0.2, 0.06);
  scene.add(group);

  const mobile = window.matchMedia('(max-width: 720px)').matches;
  const COLS = mobile ? 13 : 24;
  const ROWS = mobile ? 8 : 14;
  const WIDTH = mobile ? 8.4 : 12.8;
  const DEPTH = mobile ? 5.6 : 7.6;

  const positions = [];
  const colors = [];
  const gridIndex = [];
  const cGreen = new THREE.Color('#30d158');
  const cBlue = new THREE.Color('#64d2ff');
  const cSoft = new THREE.Color('#e8e8ee');

  const heightAt = (x, z, t) =>
    Math.sin(x * 0.62 + t * 0.55) * 0.34 +
    Math.cos(z * 0.72 - t * 0.42) * 0.3 +
    Math.sin((x + z) * 0.34 + t * 0.3) * 0.22;

  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      const x = (c / (COLS - 1) - 0.5) * WIDTH + (Math.random() - 0.5) * 0.12;
      const z = (r / (ROWS - 1) - 0.5) * DEPTH + (Math.random() - 0.5) * 0.12;
      const y = heightAt(x, z, 0);
      positions.push(x, y, z);

      const mix = (x / WIDTH + 0.5) * 0.55 + (z / DEPTH + 0.5) * 0.2 + Math.random() * 0.12;
      const col = cSoft.clone().lerp(cBlue, Math.min(1, Math.max(0, mix)));
      if (Math.random() > 0.72) col.lerp(cGreen, 0.75);
      const shade = 0.45 + Math.random() * 0.45;
      colors.push(col.r * shade, col.g * shade, col.b * shade);
    }
  }

  // Connect each point to its right and lower neighbour for a soft lattice.
  for (let r = 0; r < ROWS; r++) {
    for (let c = 0; c < COLS; c++) {
      const i = r * COLS + c;
      if (c < COLS - 1) gridIndex.push(i, i + 1);
      if (r < ROWS - 1) gridIndex.push(i, i + COLS);
    }
  }

  const pointGeo = new THREE.BufferGeometry();
  pointGeo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  pointGeo.setAttribute('color', new THREE.Float32BufferAttribute(colors, 3));

  const pointMat = new THREE.PointsMaterial({
    size: mobile ? 0.1 : 0.085,
    vertexColors: true,
    transparent: true,
    opacity: 0.95,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    sizeAttenuation: true,
  });
  const points = new THREE.Points(pointGeo, pointMat);
  group.add(points);

  const lineGeo = new THREE.BufferGeometry();
  lineGeo.setAttribute('position', pointGeo.getAttribute('position').clone());
  const lineMat = new THREE.LineBasicMaterial({
    color: new THREE.Color('#8fa8c8'),
    transparent: true,
    opacity: 0.17,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
  });
  const lines = new THREE.LineSegments(lineGeo, lineMat);
  group.add(lines);

  // A single soft accent ring echoes the "market cycle" without distraction.
  const ringGeo = new THREE.RingGeometry(3.9, 3.92, 96);
  const ringMat = new THREE.MeshBasicMaterial({
    color: new THREE.Color('#30d158'),
    transparent: true,
    opacity: 0.1,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const ring = new THREE.Mesh(ringGeo, ringMat);
  ring.rotation.x = Math.PI / 2;
  ring.position.y = -1.35;
  group.add(ring);

  const base = Float32Array.from(positions);
  const posAttr = pointGeo.getAttribute('position');
  const lineAttr = lineGeo.getAttribute('position');

  function resize() {
    const w = canvas.clientWidth || window.innerWidth;
    const h = canvas.clientHeight || window.innerHeight;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  resize();
  window.addEventListener('resize', resize, { passive: true });

  const pointer = { x: 0, y: 0, tx: 0, ty: 0 };
  if (!REDUCED && window.matchMedia('(pointer: fine)').matches) {
    window.addEventListener('pointermove', (e) => {
      pointer.tx = (e.clientX / window.innerWidth - 0.5) * 2;
      pointer.ty = (e.clientY / window.innerHeight - 0.5) * 2;
    }, { passive: true });
  }

  function updateWave(t) {
    for (let i = 0; i < posAttr.count; i++) {
      const x = base[i * 3];
      const z = base[i * 3 + 2];
      posAttr.array[i * 3 + 1] = heightAt(x, z, t);
    }
    posAttr.needsUpdate = true;
    lineAttr.array.set(posAttr.array);
    lineAttr.needsUpdate = true;
  }

  let visible = true;
  let inView = true;
  let rafId = 0;
  let last = 0;
  const clock = new THREE.Clock();

  function draw(now) {
    rafId = 0;
    if (!visible || !inView) return;
    const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
    last = now;
    const t = clock.getElapsedTime();

    updateWave(t);

    pointer.x += (pointer.tx - pointer.x) * Math.min(1, dt * 3.2);
    pointer.y += (pointer.ty - pointer.y) * Math.min(1, dt * 3.2);
    group.rotation.y = 0.2 + pointer.x * 0.08 + Math.sin(t * 0.11) * 0.045;
    group.rotation.x = -0.28 + pointer.y * 0.05 + Math.cos(t * 0.09) * 0.02;
    camera.position.x = pointer.x * 0.18;
    camera.position.y = 0.4 - pointer.y * 0.12;
    camera.lookAt(0, 0, 0);

    renderer.render(scene, camera);

    if (!REDUCED) rafId = requestAnimationFrame(draw);
  }

  updateWave(0);
  renderer.render(scene, camera);

  if (!REDUCED) {
    rafId = requestAnimationFrame(draw);
    document.addEventListener('visibilitychange', () => {
      visible = !document.hidden;
      if (visible && inView && !rafId) {
        last = 0;
        rafId = requestAnimationFrame(draw);
      }
    });
    if ('IntersectionObserver' in window) {
      const io = new IntersectionObserver((entries) => {
        inView = entries[0].isIntersecting;
        if (inView && visible && !rafId) {
          last = 0;
          rafId = requestAnimationFrame(draw);
        }
      }, { threshold: 0.01 });
      io.observe(canvas);
    }
    window.addEventListener('resize', () => {
      updateWave(clock.getElapsedTime());
      renderer.render(scene, camera);
    }, { passive: true });
  }
  // With reduced motion the single static frame above stays as it is.
  canvas.classList.add('is-ready');
}

initHero();
