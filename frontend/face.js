// NovaTIC's 3D robot face. Uses the bundled Three.js (vendor/three.min.js,
// r149, exposes a global THREE) so it works fully offline on the kiosk.
//
// Public API (window.NovaFace):
//   setState("idle" | "listening" | "thinking" | "speaking")
//   setLevel(0..1)  - how open the mouth is while speaking (driven by the
//                     real loudness of the voice). Pass null to fall back to
//                     a procedural talking motion.
//
// If WebGL isn't available, window.NovaFace stays null and the page keeps
// showing the original glowing orb instead, so the kiosk never shows a
// blank screen.
(function () {
  "use strict";

  const container = document.getElementById("face");
  if (!container || typeof THREE === "undefined") {
    window.NovaFace = null;
    return;
  }

  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  } catch (err) {
    console.warn("[NovaFace] WebGL unavailable, keeping the fallback orb:", err);
    window.NovaFace = null;
    return;
  }
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  container.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(32, 1, 0.1, 60);
  const FOV_TAN = Math.tan(THREE.MathUtils.degToRad(32 / 2));

  // ---- Lighting -----------------------------------------------------------
  scene.add(new THREE.HemisphereLight(0x9fc6ff, 0x0a1230, 0.85));
  const key = new THREE.DirectionalLight(0xffffff, 0.9);
  key.position.set(2.5, 3, 5);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x00b2d8, 1.4); // iNovaTIC cyan rim light
  rim.position.set(-4, 1.5, -2);
  scene.add(rim);

  // ---- Helpers ------------------------------------------------------------
  const CYAN = 0x00b2d8;
  const accent = new THREE.Color(CYAN);       // current (animated) accent colour
  const accentTarget = new THREE.Color(CYAN); // where it is heading
  const accentMats = [];                      // every material that glows in the accent colour

  function glowMaterial(opacity) {
    const c = document.createElement("canvas");
    c.width = c.height = 128;
    const g = c.getContext("2d");
    const grad = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grad.addColorStop(0, "rgba(255,255,255,1)");
    grad.addColorStop(0.35, "rgba(255,255,255,0.35)");
    grad.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = grad;
    g.fillRect(0, 0, 128, 128);
    const m = new THREE.SpriteMaterial({
      map: new THREE.CanvasTexture(c), color: CYAN, transparent: true,
      blending: THREE.AdditiveBlending, depthWrite: false, depthTest: false, opacity,
    });
    accentMats.push(m);
    return m;
  }

  function basic(opacity) {
    const m = new THREE.MeshBasicMaterial({ color: CYAN, transparent: opacity != null, opacity: opacity == null ? 1 : opacity });
    accentMats.push(m);
    return m;
  }

  // ---- Head ---------------------------------------------------------------
  const root = new THREE.Group();
  scene.add(root);
  const headGroup = new THREE.Group();
  root.add(headGroup);

  const head = new THREE.Mesh(
    new THREE.SphereGeometry(1, 64, 48),
    new THREE.MeshStandardMaterial({ color: 0x1a3a7c, metalness: 0.45, roughness: 0.4 })
  );
  head.scale.set(1.28, 1.08, 1.0);
  headGroup.add(head);

  // Dark glossy visor that bulges slightly out of the front of the head.
  const visor = new THREE.Mesh(
    new THREE.SphereGeometry(1, 64, 48),
    new THREE.MeshStandardMaterial({ color: 0x02040c, metalness: 0.25, roughness: 0.55 })
  );
  visor.scale.set(1.02, 0.78, 0.55);
  visor.position.z = 0.55;
  headGroup.add(visor);

  // z of the visor's surface at (x, y), so features sit on it, not inside it.
  const visorZ = (x, y) =>
    0.55 + 0.55 * Math.sqrt(Math.max(0, 1 - (x / 1.02) ** 2 - (y / 0.78) ** 2));

  // ---- Eyes ---------------------------------------------------------------
  const eyeGeo = new THREE.CapsuleGeometry(0.12, 0.16, 8, 16);
  const eyeGlow = glowMaterial(0.55);
  const eyeMat = basic();
  const eyes = [-1, 1].map((side) => {
    const g = new THREE.Group();
    const m = new THREE.Mesh(eyeGeo, eyeMat);
    m.scale.z = 0.35; // keep the eyes flat against the visor
    g.add(m);
    const glow = new THREE.Sprite(eyeGlow);
    glow.scale.set(0.8, 0.8, 1);
    glow.position.z = 0.02;
    g.add(glow);
    g.userData = { bx: side * 0.44, by: 0.14 };
    headGroup.add(g);
    return g;
  });

  // ---- Mouth: a row of LED bars that also curve into a smile --------------
  const MOUTH_N = 9;
  const MOUTH_Y = -0.34;
  const mouthMat = basic();
  const barGeo = new THREE.CapsuleGeometry(0.034, 0.03, 6, 10);
  const mouthBars = [];
  for (let i = 0; i < MOUTH_N; i++) {
    const m = new THREE.Mesh(barGeo, mouthMat);
    m.scale.z = 0.5;
    m.userData = { x: (i - (MOUTH_N - 1) / 2) * 0.105, i };
    headGroup.add(m);
    mouthBars.push(m);
  }

  // ---- Antenna and ear sensors -------------------------------------------
  const metal = new THREE.MeshStandardMaterial({ color: 0x0f2555, metalness: 0.7, roughness: 0.35 });
  const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.04, 0.42, 12), metal);
  stem.position.y = 1.2;
  headGroup.add(stem);
  const tip = new THREE.Mesh(new THREE.SphereGeometry(0.085, 20, 16), basic());
  tip.position.y = 1.47;
  headGroup.add(tip);
  const tipGlow = new THREE.Sprite(glowMaterial(0.8));
  tipGlow.scale.set(0.6, 0.6, 1);
  tipGlow.position.copy(tip.position);
  headGroup.add(tipGlow);

  const earRingMat = basic();
  [-1, 1].forEach((side) => {
    const ear = new THREE.Group();
    const pod = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 0.16, 32), metal);
    pod.rotation.z = Math.PI / 2;
    ear.add(pod);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.2, 0.022, 10, 40), earRingMat);
    ring.rotation.y = Math.PI / 2;
    ring.position.x = side * 0.09;
    ear.add(ring);
    ear.position.set(side * 1.3, -0.02, 0);
    headGroup.add(ear);
  });

  // ---- Halo rings behind the head + soft glow underneath -----------------
  const ring1 = new THREE.Mesh(new THREE.TorusGeometry(1.95, 0.012, 8, 160), basic(0.35));
  ring1.position.z = -0.8;
  root.add(ring1);
  const ring2 = new THREE.Mesh(new THREE.TorusGeometry(2.15, 0.03, 8, 120, Math.PI * 0.7), basic(0.5));
  ring2.position.z = -0.85;
  root.add(ring2);
  const floor = new THREE.Sprite(glowMaterial(0.3));
  floor.scale.set(3.6, 0.7, 1);
  floor.position.set(0, -1.75, -0.2);
  root.add(floor);

  // ---- State targets ------------------------------------------------------
  const STATES = {
    idle:      { accent: 0x00b2d8, eyeX: 1.00, eyeY: 1.00, gx: 0,    gy: 0,    scan: 0, pitch: 0,     roll: 0,    lean: 0,    smile: 1.0, spin: 0.25, ringOp: 0.35, glow: 0.55, bob: 1.0 },
    listening: { accent: 0x5ff0ff, eyeX: 1.12, eyeY: 1.30, gx: 0,    gy: 0.02, scan: 0, pitch: -0.06, roll: 0,    lean: 0.30, smile: 0.9, spin: 0.9,  ringOp: 0.7,  glow: 0.9,  bob: 0.5 },
    thinking:  { accent: 0xffb84d, eyeX: 1.00, eyeY: 0.62, gx: 0.10, gy: 0.11, scan: 1, pitch: 0.05,  roll: 0.10, lean: 0,    smile: 0.0, spin: 3.2,  ringOp: 0.9,  glow: 0.8,  bob: 0.4 },
    speaking:  { accent: 0x00d4ff, eyeX: 1.00, eyeY: 0.90, gx: 0,    gy: 0,    scan: 0, pitch: 0,     roll: 0,    lean: 0.10, smile: 0.3, spin: 0.6,  ringOp: 0.5,  glow: 0.7,  bob: 0.6 },
  };
  const NUM_KEYS = ["eyeX", "eyeY", "gx", "gy", "scan", "pitch", "roll", "lean", "smile", "spin", "ringOp", "glow", "bob"];
  const cur = {};
  NUM_KEYS.forEach((k) => (cur[k] = STATES.idle[k]));

  let state = "idle";
  let levelTarget = 0;
  let levelProcedural = false;
  let mouthLevel = 0;
  let nextBlink = 2;
  let blinkStart = -10;

  // ---- Layout -------------------------------------------------------------
  function resize() {
    const w = container.clientWidth || window.innerWidth;
    const h = container.clientHeight || window.innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // Make sure the head + rings always fit, in landscape or portrait.
    const needH = 5.5;
    const needW = 5.0;
    const dist = Math.max(needH / (2 * FOV_TAN), needW / camera.aspect / (2 * FOV_TAN));
    camera.position.set(0, 0, dist);
    camera.lookAt(0, 0, 0);
    camera.updateProjectionMatrix();
  }
  window.addEventListener("resize", resize);
  resize();

  // ---- Animation loop -----------------------------------------------------
  const clock = new THREE.Clock();
  const damp = (rate, dt) => 1 - Math.exp(-rate * dt);

  function frame() {
    requestAnimationFrame(frame);
    const dt = Math.min(clock.getDelta(), 0.05);
    const t = clock.elapsedTime;
    const target = STATES[state];

    NUM_KEYS.forEach((k) => (cur[k] += (target[k] - cur[k]) * damp(5, dt)));
    accent.lerp(accentTarget, damp(6, dt));
    accentMats.forEach((m) => m.color.copy(accent));

    // Mouth level: real voice loudness if we have it, else a talking motion.
    let lt = state === "speaking" ? levelTarget : 0;
    if (state === "speaking" && levelProcedural) {
      lt = 0.3 + 0.55 * Math.abs(Math.sin(t * 8.3)) * (0.5 + 0.5 * Math.sin(t * 3.1));
    }
    mouthLevel += (lt - mouthLevel) * damp(24, dt);

    // Head motion
    root.position.y = 0.12 + Math.sin(t * 1.4) * 0.05 * cur.bob;
    root.position.z = cur.lean;
    headGroup.rotation.y = Math.sin(t * 0.6) * 0.1 * cur.bob + cur.gx * 0.5;
    headGroup.rotation.x = cur.pitch + (mouthLevel - 0.25) * 0.05;
    headGroup.rotation.z = cur.roll;

    // Blinking
    if (t > nextBlink) {
      blinkStart = t;
      nextBlink = t + 2.2 + Math.random() * 3.5;
    }
    const bt = (t - blinkStart) / 0.16;
    const blink = bt >= 0 && bt <= 1 ? Math.sin(bt * Math.PI) : 0;

    // Eyes (thinking makes them scan side to side)
    const scanX = Math.sin(t * 2.4) * 0.14 * cur.scan;
    eyes.forEach((e) => {
      const x = e.userData.bx + (cur.gx + scanX) * 0.12;
      const y = e.userData.by + cur.gy * 0.12;
      e.position.set(x, y, visorZ(x, y) + 0.02);
      e.scale.set(cur.eyeX, Math.max(0.06, cur.eyeY * (1 - 0.92 * blink)), 1);
    });

    // Mouth: smile curve when calm, straight equaliser bars when talking
    const mid = (MOUTH_N - 1) / 2;
    mouthBars.forEach((b) => {
      const { x, i } = b.userData;
      const bell = 1 - (Math.abs(i - mid) / mid) * 0.5;
      const wiggle = 0.55 + 0.45 * Math.sin(t * (9 + i * 1.3) + i * 1.9);
      b.scale.y = 1 + mouthLevel * bell * wiggle * 4.0;
      const y = MOUTH_Y + cur.smile * 1.1 * x * x;
      b.position.set(x, y, visorZ(x, y) + 0.015);
    });

    // Glow and pulses
    const pulse = state === "listening" ? 5 : 3;
    const glowLevel = 0.35 + 0.35 * cur.glow + 0.08 * Math.sin(t * pulse);
    eyeGlow.opacity = glowLevel;
    tip.scale.setScalar(1 + 0.25 * Math.sin(t * pulse * 1.3));
    ring1.rotation.z += dt * cur.spin * 0.2;
    ring2.rotation.z -= dt * cur.spin;
    ring1.material.opacity = cur.ringOp * 0.7;
    ring2.material.opacity = cur.ringOp;

    renderer.render(scene, camera);
  }
  frame();

  document.body.classList.add("has-face");

  window.NovaFace = {
    setState(name) {
      state = STATES[name] ? name : "idle";
      accentTarget.setHex(STATES[state].accent);
    },
    setLevel(v) {
      if (v == null) {
        levelProcedural = true;
      } else {
        levelProcedural = false;
        levelTarget = Math.max(0, Math.min(1, v));
      }
    },
  };
})();
