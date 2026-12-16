(function () {
  const scene = document.querySelector('.main-scene');
  if (!scene) return;
  const orbitRing = scene.querySelector('.main-orbit');
  const orbitItems = Array.from(scene.querySelectorAll('.orbit-item'));
  const reducedMotion =
    window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const ORBIT_STEP = (Math.PI * 2) / 5;
  const ORBIT_PERIOD_MS = 48000;
  const ORBIT_RING_RX = 0.468;
  const ORBIT_RING_RY = 0.392;
  const ORBIT_SCALE_MIN = 0.7;
  const ORBIT_SCALE_MAX = 1.3;
  const INTRO_SCALE = 2.6;
  const INTRO_OBJECT_BY_KIND = {
    quiz_board: 'black_hole',
    multi_choice3: 'lava',
    free_text: 'blue',
    video_question: 'ocean',
    single_choice: 'violet'
  };
  const audioObject = INTRO_OBJECT_BY_KIND[document.body.dataset.audioKind];
  let orbitFrame = 0;

  function orbitGeometry() {
    if (!orbitRing) return null;
    const sceneRect = scene.getBoundingClientRect();
    const ringRect = orbitRing.getBoundingClientRect();
    return {
      cx: ringRect.left - sceneRect.left + ringRect.width / 2,
      cy: ringRect.top - sceneRect.top + ringRect.height / 2,
      rx: ringRect.width * ORBIT_RING_RX,
      ry: ringRect.height * ORBIT_RING_RY
    };
  }

  function renderOrbit(now) {
    if (!orbitRing || !orbitItems.length) return;
    const geometry = orbitGeometry();
    if (!geometry) return;
    const base = reducedMotion || audioObject
      ? Math.PI / 2
      : ((now % ORBIT_PERIOD_MS) / ORBIT_PERIOD_MS) * Math.PI * 2;
    orbitItems.forEach((item, index) => {
      const theta = base + index * ORBIT_STEP;
      const depth = (Math.sin(theta) + 1) / 2;
      let scale = ORBIT_SCALE_MIN + (ORBIT_SCALE_MAX - ORBIT_SCALE_MIN) * depth;
      let front = Math.sin(theta) > 0;
      if (audioObject && item.dataset.object === audioObject) {
        scale = INTRO_SCALE;
        front = true;
      }
      item.classList.toggle('is-near', front);
      const x = geometry.cx + geometry.rx * Math.cos(theta);
      const y = geometry.cy + geometry.ry * Math.sin(theta);
      item.style.transform =
        'translate(' + x + 'px,' + y + 'px) translate(-50%, -50%) scale(' + scale + ')';
      item.style.zIndex = front ? '4' : '3';
    });
  }

  function tick(now) {
    orbitFrame = 0;
    renderOrbit(now);
    orbitFrame = requestAnimationFrame(tick);
  }

  window.addEventListener('resize', () => renderOrbit(performance.now()));
  if (orbitRing) {
    orbitRing.addEventListener('load', () => renderOrbit(performance.now()));
  }

  renderOrbit(performance.now());
  if (!reducedMotion && !audioObject) orbitFrame = requestAnimationFrame(tick);
})();
