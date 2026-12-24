// HorizonX Drops: this engine is copied unchanged from the HorizonX editor
// (horizonx-frontend src/lib/tools/elasticMesh.engine.js at 00b7cec).
// Licensed under the MIT License below.
// Do not edit here: change it in horizonx-frontend and run scripts/sync-from-horizonx.mjs.
// --- end of HorizonX Drops banner ---
// Original HorizonX implementation. A damped height field, not a port of React Bits.
// MIT License — Copyright (c) 2026 HorizonX
// Permission is hereby granted, free of charge, to any person obtaining a copy
// of this software and associated documentation files (the "Software"), to deal
// in the Software without restriction, including without limitation the rights
// to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
// copies of the Software, and to permit persons to whom the Software is
// furnished to do so, subject to the following conditions:
// The above copyright notice and this permission notice shall be included in
// all copies or substantial portions of the Software.
// THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
// IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
// FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
// AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
// LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
// OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
// THE SOFTWARE.
// The boundary is pinned; the pointer excites a Gaussian patch. Neighbor springs
// carry the wave, while a small slope-dependent in-plane displacement gathers it.
export function createElasticField(size, width, height) {
  const count = size * size;
  const displacement = new Float32Array(count);
  const velocity = new Float32Array(count);
  const nextVelocity = new Float32Array(count);
  const positions = new Float32Array(count * 3);
  let energy = 0;
  function commit() {
    energy = 0;
    for (let row = 0; row < size; row++) {
      for (let col = 0; col < size; col++) {
        const index = row * size + col;
        const x = (col / (size - 1) - 0.5) * width;
        const y = (0.5 - row / (size - 1)) * height;
        const left = displacement[index - (col > 0 ? 1 : 0)];
        const right = displacement[index + (col < size - 1 ? 1 : 0)];
        const above = displacement[index - (row > 0 ? size : 0)];
        const below = displacement[index + (row < size - 1 ? size : 0)];
        positions[index * 3] = x + (right - left) * 0.28;
        positions[index * 3 + 1] = y + (above - below) * 0.28;
        positions[index * 3 + 2] = displacement[index];
        energy = Math.max(energy, Math.abs(displacement[index]), Math.abs(velocity[index]));
      }
    }
  }
  function step(dt, pointer, config) {
    // A fixed 120 Hz step bounds numerical stability across display refresh rates.
    dt = Math.min(Math.max(dt, 0), 1 / 120);
    const spring = 25 + config.stiffness * 300;
    const friction = Math.exp(-(2 + config.damping * 24) * dt);
    const coupling = 6 + config.wobble * 3;
    const radius = height * (0.08 + config.grabRadius * 0.42);
    for (let row = 1; row < size - 1; row++) {
      for (let col = 1; col < size - 1; col++) {
        const index = row * size + col;
        const z = displacement[index];
        const laplacian = displacement[index - 1] + displacement[index + 1] + displacement[index - size] + displacement[index + size] - 4 * z;
        const x = (col / (size - 1) - 0.5) * width;
        const y = (0.5 - row / (size - 1)) * height;
        const distance = ((pointer.x - x) ** 2 + (pointer.y - y) ** 2) / (radius * radius);
        const edge = Math.min(1, Math.min(col, row, size - 1 - col, size - 1 - row) / 3);
        const force = pointer.active ? Math.exp(-distance * 2) * config.pull * 120 * edge : 0;
        nextVelocity[index] = (velocity[index] + (force + coupling * laplacian - spring * z) * dt) * friction;
      }
    }
    for (let index = 0; index < count; index++) {
      velocity[index] = nextVelocity[index];
      const z = displacement[index] + velocity[index] * dt;
      displacement[index] = Math.max(-0.6, Math.min(0.6, z));
      if (z > 0.6 || z < -0.6) velocity[index] = 0;
    }
    commit();
  }
  function reset() {
    displacement.fill(0);
    velocity.fill(0);
    nextVelocity.fill(0);
    commit();
  }
  reset();
  return { positions, step, reset, get energy() { return energy; } };
}

export function createElasticMesh(container, initial) {
  let config = { ...initial };
  let disposed = false;
  let renderer, mesh, geometry, material, texture, field;
  let raf = 0;
  let last = 0;
  let accumulated = 0;
  let visible = true;
  let imageVersion = 0;
  let imageSource;
  let renderFrame = () => {};
  let sync = () => {};
  const pointer = { x: 0, y: 0, active: false };
  let captured = null;
  const motion = window.matchMedia('(prefers-reduced-motion: reduce)');
  const status = container.querySelector('.elm-status');
  const listeners = [];
  function listen(target, name, handler, options) {
    target.addEventListener(name, handler, options);
    listeners.push(() => target.removeEventListener(name, handler, options));
  }
  function wake() {
    if (!raf && renderer && visible && !disposed && !document.hidden) {
      last = performance.now();
      raf = requestAnimationFrame(renderFrame);
    }
  }
  function release() {
    pointer.active = false;
    container.dataset.grabbing = 'false';
    if (captured !== null && container.hasPointerCapture?.(captured)) container.releasePointerCapture(captured);
    captured = null;
    wake();
  }
  function reduced() {
    release();
    field?.reset();
    wake();
  }
  listen(motion, 'change', reduced);
  listen(document, 'visibilitychange', () => {
    if (document.hidden) { release(); cancelAnimationFrame(raf); raf = 0; }
    else wake();
  });
  const visibility = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) wake();
    else { release(); cancelAnimationFrame(raf); raf = 0; }
  });
  visibility.observe(container);
  let resize = () => {};
  const observer = new ResizeObserver(() => resize());
  observer.observe(container);

  const ready = import('three').then((THREE) => {
    if (disposed) return;
    renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(0x000000, 0);
    renderer.domElement.setAttribute('aria-hidden', 'true');
    container.appendChild(renderer.domElement);
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    const sheetWidth = 3.6;
    const sheetHeight = 2.4;
    let sheetPixels = [1, 1];
    material = new THREE.ShaderMaterial({
      transparent: true, side: THREE.DoubleSide,
      uniforms: {
        topColor: { value: new THREE.Color() }, bottomColor: { value: new THREE.Color() },
        gridColor: { value: new THREE.Color() }, highlight: { value: new THREE.Color() },
        imageMap: { value: null }, hasImage: { value: 0 }, imageScale: { value: new THREE.Vector2(1, 1) },
        gridDensity: { value: 20 }, gridAlpha: { value: 0.28 }, lighting: { value: 0.5 },
        radius: { value: 0 }, sheetPixels: { value: new THREE.Vector2(1, 1) }
      },
      vertexShader: `
        varying vec2 surfaceUv;
        varying vec3 surfaceNormal;
        void main() {
          surfaceUv = uv;
          surfaceNormal = normalize(normalMatrix * normal);
          gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        }
      `,
      fragmentShader: `
        varying vec2 surfaceUv;
        varying vec3 surfaceNormal;
        uniform vec3 topColor, bottomColor, gridColor, highlight;
        uniform sampler2D imageMap;
        uniform vec2 imageScale, sheetPixels;
        uniform float hasImage, gridDensity, gridAlpha, lighting, radius;
        void main() {
          vec2 photoUv = (surfaceUv - 0.5) * imageScale + 0.5;
          vec3 color = mix(bottomColor, topColor, surfaceUv.y);
          if (hasImage > 0.5) color = texture2D(imageMap, photoUv).rgb;
          vec3 n = normalize(surfaceNormal);
          float light = dot(n, normalize(vec3(-0.6, 0.8, 1.8)));
          float sheen = pow(max(0.0, dot(n, normalize(vec3(0.3, -0.4, 1.0)))), 40.0);
          color *= mix(1.0, 0.65 + 0.4 * max(light, 0.0), lighting);
          color += highlight * sheen * lighting * 0.16;
          vec2 cells = surfaceUv * vec2(gridDensity, gridDensity / 1.5);
          vec2 edge = min(fract(cells), 1.0 - fract(cells));
          vec2 lineWidth = max(fwidth(cells), vec2(0.0001));
          float lattice = 1.0 - min(smoothstep(0.0, lineWidth.x, edge.x), smoothstep(0.0, lineWidth.y, edge.y));
          color = mix(color, gridColor, lattice * gridAlpha);
          vec2 distanceToEdge = min(surfaceUv, 1.0 - surfaceUv) * sheetPixels;
          float r = min(radius, min(sheetPixels.x, sheetPixels.y) * 0.5);
          vec2 corner = max(vec2(r) - distanceToEdge, 0.0);
          float mask = 1.0 - smoothstep(r - 1.0, r + 1.0, length(corner));
          gl_FragColor = vec4(color, r < 1.0 ? 1.0 : mask);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }
      `
    });
    mesh = new THREE.Mesh(undefined, material);
    mesh.frustumCulled = false;
    scene.add(mesh);

    function rebuildField() {
      geometry?.dispose();
      geometry = new THREE.PlaneGeometry(sheetWidth, sheetHeight, config.resolution - 1, config.resolution - 1);
      field = createElasticField(config.resolution, sheetWidth, sheetHeight);
      geometry.attributes.position.setUsage(THREE.DynamicDrawUsage);
      mesh.geometry = geometry;
    }
    rebuildField();

    const raycaster = new THREE.Raycaster();
    const plane = new THREE.Plane();
    const worldNormal = new THREE.Vector3();
    const hit = new THREE.Vector3();
    const coordinates = new THREE.Vector2();
    function locate(event) {
      const rect = container.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      coordinates.set((event.clientX - rect.left) / rect.width * 2 - 1, 1 - (event.clientY - rect.top) / rect.height * 2);
      mesh.updateMatrixWorld();
      worldNormal.set(0, 0, 1).applyQuaternion(mesh.quaternion);
      plane.setFromNormalAndCoplanarPoint(worldNormal, mesh.position);
      raycaster.setFromCamera(coordinates, camera);
      if (raycaster.ray.intersectPlane(plane, hit)) {
        mesh.worldToLocal(hit);
        pointer.x = Math.max(-sheetWidth / 2, Math.min(sheetWidth / 2, hit.x));
        pointer.y = Math.max(-sheetHeight / 2, Math.min(sheetHeight / 2, hit.y));
      }
    }
    const canInteract = () => config.enabled && !motion.matches;
    listen(container, 'pointermove', (event) => {
      if (!canInteract()) return;
      locate(event);
      if (config.interaction === 'hover' && event.pointerType !== 'touch') pointer.active = true;
      wake();
    });
    listen(container, 'pointerdown', (event) => {
      if (!canInteract() || (event.button !== 0 && event.pointerType === 'mouse')) return;
      locate(event);
      pointer.active = true;
      captured = event.pointerId;
      container.setPointerCapture(captured);
      container.dataset.grabbing = 'true';
      wake();
    });
    listen(container, 'pointerup', release);
    listen(container, 'pointercancel', release);
    listen(container, 'lostpointercapture', release);
    listen(container, 'pointerleave', () => { if (captured === null) release(); });
    listen(container, 'blur', release);
    listen(container, 'keydown', (event) => {
      if (event.key === 'Escape') { release(); return; }
      if (!canInteract()) return;
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        pointer.active = !pointer.active;
        container.dataset.grabbing = String(pointer.active);
      } else if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(event.key)) {
        event.preventDefault();
        pointer.x = Math.max(-1.6, Math.min(1.6, pointer.x + (event.key === 'ArrowRight' ? 0.15 : event.key === 'ArrowLeft' ? -0.15 : 0)));
        pointer.y = Math.max(-1, Math.min(1, pointer.y + (event.key === 'ArrowUp' ? 0.15 : event.key === 'ArrowDown' ? -0.15 : 0)));
        pointer.active = true;
      }
      wake();
    });
    listen(renderer.domElement, 'webglcontextlost', (event) => {
      event.preventDefault();
      cancelAnimationFrame(raf);
      raf = 0;
      status.textContent = 'Graphics paused. Reload this preview to restore the surface.';
    });
    listen(renderer.domElement, 'webglcontextrestored', () => { status.textContent = ''; wake(); });

    function loadImage(source) {
      imageSource = source;
      const version = ++imageVersion;
      material.uniforms.hasImage.value = 0;
      texture?.dispose();
      texture = null;
      material.uniforms.imageMap.value = null;
      status.textContent = '';
      if (!source) return;
      const pending = new THREE.TextureLoader().load(source, (loaded) => {
        if (disposed || version !== imageVersion) { loaded.dispose(); return; }
        texture = loaded;
        texture.colorSpace = THREE.SRGBColorSpace;
        material.uniforms.imageMap.value = texture;
        material.uniforms.hasImage.value = 1;
        const ratio = texture.image.width / texture.image.height;
        material.uniforms.imageScale.value.set(Math.min(1, 1.5 / ratio), Math.min(1, ratio / 1.5));
        wake();
      }, undefined, () => {
        pending.dispose();
        if (disposed || version !== imageVersion) return;
        status.textContent = 'Image unavailable. Showing the gradient; choose another image.';
        wake();
      });
      texture = pending;
    }
    resize = () => {
      if (disposed) return;
      const width = Math.max(1, container.clientWidth);
      const height = Math.max(1, container.clientHeight);
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      // Fit the deformed volume, not only its flat rectangle. Camera distance
      // includes the maximum height and tilt, retaining breathing room on mobile.
      const tangent = Math.tan(THREE.MathUtils.degToRad(camera.fov / 2));
      camera.position.z = Math.max(sheetWidth / (2 * tangent * camera.aspect), (sheetHeight + 0.6) / (2 * tangent)) / 0.8 + 0.6;
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld();
      const pixelScale = height / (2 * tangent * camera.position.z);
      sheetPixels = [sheetWidth * pixelScale, sheetHeight * pixelScale];
      material.uniforms.sheetPixels.value.set(...sheetPixels);
      wake();
    };
    sync = (previous = {}) => {
      if (previous.resolution !== config.resolution && previous.resolution !== undefined) rebuildField();
      for (const [uniform, key] of [['topColor', 'color1'], ['bottomColor', 'color2'], ['highlight', 'highlight'], ['gridColor', 'gridColor']]) material.uniforms[uniform].value.set(config[key]);
      material.uniforms.gridDensity.value = config.gridDensity;
      material.uniforms.gridAlpha.value = config.showGrid ? config.gridOpacity : 0;
      material.uniforms.lighting.value = config.shading;
      material.uniforms.radius.value = config.borderRadius;
      mesh.rotation.x = THREE.MathUtils.degToRad(config.tilt);
      container.dataset.interaction = config.interaction;
      container.setAttribute('aria-disabled', String(!config.enabled));
      if (!config.enabled || previous.interaction !== config.interaction) release();
      if (config.image !== imageSource) loadImage(config.image);
      wake();
    };
    renderFrame = (now) => {
      raf = 0;
      if (disposed || !visible || document.hidden) return;
      accumulated += Math.min((now - last) / 1000, 1 / 30);
      last = now;
      if (motion.matches) { field.reset(); accumulated = 0; }
      else {
        while (accumulated >= 1 / 120) {
          field.step(1 / 120, pointer, config);
          accumulated -= 1 / 120;
        }
      }
      geometry.attributes.position.array.set(field.positions);
      geometry.attributes.position.needsUpdate = true;
      geometry.computeVertexNormals();
      renderer.render(scene, camera);
      if (pointer.active || field.energy > 0.0005) raf = requestAnimationFrame(renderFrame);
    };
    sync();
    resize();
  }).catch(() => {
    if (!disposed) {
      renderer?.dispose();
      renderer?.domElement.remove();
      renderer = null;
      container.style.background = `linear-gradient(${config.color1},${config.color2})`;
      status.textContent = 'Interactive graphics are unavailable in this browser. Showing a static gradient.';
    }
  });

  return {
    ready,
    update(next) {
      const previous = config;
      config = { ...next };
      sync(previous);
    },
    destroy() {
      disposed = true;
      imageVersion++;
      cancelAnimationFrame(raf);
      observer.disconnect();
      visibility.disconnect();
      listeners.forEach((remove) => remove());
      geometry?.dispose();
      material?.dispose();
      texture?.dispose();
      renderer?.dispose();
      renderer?.forceContextLoss();
      renderer?.domElement.remove();
    }
  };
}
