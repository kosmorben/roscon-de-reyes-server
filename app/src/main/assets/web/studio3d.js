(() => {
  "use strict";

  const THEME_PALETTES = {
    navidad:         { primary: 0xffd24c, secondary: 0xe63950, rim: 0xffe9a3, bgGlow: 0x26124a },
    infantil:        { primary: 0x4cc9f0, secondary: 0xffc857, rim: 0xfff3b0, bgGlow: 0x162b5c },
    ciencia:         { primary: 0x00f5d4, secondary: 0x3a86ff, rim: 0xa8ffef, bgGlow: 0x0b2545 },
    historia:        { primary: 0xffb703, secondary: 0xc1121f, rim: 0xffe5a0, bgGlow: 0x2b1220 },
    futbol:          { primary: 0x2ec4b6, secondary: 0xffd166, rim: 0xb7f7df, bgGlow: 0x0b2e26 },
    entretenimiento: { primary: 0xf72585, secondary: 0xffbe0b, rim: 0xffb3d9, bgGlow: 0x281042 }
  };

  let renderer = null;
  let scene = null;
  let camera = null;
  let canvas = null;
  let ready = false;
  let running = true;

  let rosconGroup = null;
  let rosconHalo = null;
  let beamsGroup = null;
  let beamMeshes = [];
  let activeBeam = null;
  let particles = null;
  let particleVelocities = null;
  let burstGroup = null;
  let burstParticles = [];
  let ceremonyGroup = null;
  let crownMesh = null;
  let habaMesh = null;
  let keyLight = null;
  let rimLight = null;
  let accentLight = null;

  const state = {
    screen: "screenWelcome",
    theme: "navidad",
    sprintFinal: false,
    letterAngleRad: 0,
    spinBoost: 0,
    shakeTime: 0,
    flashColor: null,
    flashIntensity: 0,
    ceremonyType: null,
    ceremonyTimer: 0,
    targetScale: 1,
    targetX: 0,
    targetY: 0,
    showRoscon: true
  };

  function createBriocheTextures() {
    const size = 512;
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = c.getContext("2d");

    // Rich golden-brown baked brioche glaze
    const grad = ctx.createLinearGradient(0, 0, 0, size);
    grad.addColorStop(0.0, "#b86119");
    grad.addColorStop(0.25, "#e08d2d");
    grad.addColorStop(0.5, "#f4af47");
    grad.addColorStop(0.75, "#d88022");
    grad.addColorStop(1.0, "#9c4b11");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    // Subtle organic baked crust variation & toasted highlights
    for (let i = 0; i < 420; i++) {
      const x = Math.random() * size;
      const y = Math.random() * size;
      const r = 6 + Math.random() * 26;
      const g = ctx.createRadialGradient(x, y, 0, x, y, r);
      const bright = Math.random() > 0.45;
      g.addColorStop(0, bright ? "rgba(255, 218, 128, 0.16)" : "rgba(112, 46, 8, 0.16)");
      g.addColorStop(1, "rgba(0,0,0,0)");
      ctx.fillStyle = g;
      ctx.beginPath();
      ctx.arc(x, y, r, 0, Math.PI * 2);
      ctx.fill();
    }

    // Subtle sugar glaze streaks
    ctx.strokeStyle = "rgba(255, 240, 195, 0.12)";
    ctx.lineWidth = 3;
    for (let i = 0; i < 65; i++) {
      ctx.beginPath();
      const sx = Math.random() * size;
      const sy = Math.random() * size;
      ctx.moveTo(sx, sy);
      ctx.quadraticCurveTo(sx + 25, sy + 12, sx + 55, sy - 6);
      ctx.stroke();
    }

    const colorTex = new THREE.CanvasTexture(c);
    colorTex.wrapS = THREE.RepeatWrapping;
    colorTex.wrapT = THREE.RepeatWrapping;
    colorTex.repeat.set(3, 1);

    // Bump canvas
    const b = document.createElement("canvas");
    b.width = 256;
    b.height = 256;
    const bctx = b.getContext("2d");
    bctx.fillStyle = "#808080";
    bctx.fillRect(0, 0, 256, 256);
    for (let i = 0; i < 550; i++) {
      const v = 95 + Math.floor(Math.random() * 75);
      bctx.fillStyle = `rgb(${v},${v},${v})`;
      bctx.beginPath();
      bctx.arc(Math.random() * 256, Math.random() * 256, 2 + Math.random() * 9, 0, Math.PI * 2);
      bctx.fill();
    }
    const bumpTex = new THREE.CanvasTexture(b);
    bumpTex.wrapS = THREE.RepeatWrapping;
    bumpTex.wrapT = THREE.RepeatWrapping;
    bumpTex.repeat.set(4, 2);

    return { colorTex, bumpTex };
  }

  function createSoftDotTexture() {
    const c = document.createElement("canvas");
    c.width = 64;
    c.height = 64;
    const ctx = c.getContext("2d");
    const g = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
    g.addColorStop(0.0, "rgba(255,255,255,1)");
    g.addColorStop(0.35, "rgba(255,244,200,0.85)");
    g.addColorStop(1.0, "rgba(255,210,90,0)");
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, 64, 64);
    return new THREE.CanvasTexture(c);
  }

  function buildRoscon3D() {
    const group = new THREE.Group();
    const { colorTex, bumpTex } = createBriocheTextures();

    // Main glazed brioche torus (Roscón de Reyes)
    const R = 1.18;
    const tube = 0.44;
    const torusGeo = new THREE.TorusGeometry(R, tube, 32, 72);
    const torusMat = new THREE.MeshStandardMaterial({
      map: colorTex,
      bumpMap: bumpTex,
      bumpScale: 0.035,
      roughness: 0.34,
      metalness: 0.06
    });
    const torus = new THREE.Mesh(torusGeo, torusMat);
    // Slightly flatten depth so it looks like an authentic artisan Roscón
    torus.scale.set(1, 1, 0.72);
    group.add(torus);

    // Subtle cream filling band peeking along the outer seam
    const creamGeo = new THREE.TorusGeometry(R, tube * 0.94, 16, 64);
    const creamMat = new THREE.MeshStandardMaterial({
      color: 0xfff8e7,
      roughness: 0.45,
      metalness: 0.02
    });
    const cream = new THREE.Mesh(creamGeo, creamMat);
    cream.scale.set(1.02, 1.02, 0.18);
    cream.position.z = -0.02;
    group.add(cream);

    // Candied fruit jewels (emerald melon, ruby cherry, amber orange)
    const fruitColors = [
      { color: 0x0fd16e, emissive: 0x053d1f }, // Emerald candied fruit
      { color: 0xe61c45, emissive: 0x4a0514 }, // Ruby candied cherry
      { color: 0xff8c00, emissive: 0x4d2200 }  // Candied orange slice
    ];
    const sliceGeo = new THREE.BoxGeometry(0.24, 0.14, 0.09);
    const cherryGeo = new THREE.SphereGeometry(0.11, 16, 12);

    const fruitCount = 16;
    for (let i = 0; i < fruitCount; i++) {
      const a = (i / fruitCount) * Math.PI * 2 + 0.12;
      const spec = fruitColors[i % fruitColors.length];
      const mat = new THREE.MeshStandardMaterial({
        color: spec.color,
        emissive: spec.emissive,
        emissiveIntensity: 0.35,
        roughness: 0.12,
        metalness: 0.18
      });
      const isCherry = (i % 3 === 1);
      const mesh = new THREE.Mesh(isCherry ? cherryGeo : sliceGeo, mat);
      const radialOffset = (i % 2 === 0 ? 0.04 : -0.05);
      const rx = (R + radialOffset) * Math.cos(a);
      const ry = (R + radialOffset) * Math.sin(a);
      mesh.position.set(rx, ry, tube * 0.67);
      mesh.rotation.z = a + (isCherry ? 0 : Math.PI * 0.5);
      mesh.rotation.x = (Math.random() - 0.5) * 0.25;
      group.add(mesh);
    }

    // Sparkling pearl sugar crystal clusters
    const sugarGeo = new THREE.DodecahedronGeometry(0.036, 0);
    const sugarMat = new THREE.MeshStandardMaterial({
      color: 0xffffff,
      emissive: 0xfff5d6,
      emissiveIntensity: 0.28,
      roughness: 0.15,
      metalness: 0.1
    });
    for (let i = 0; i < 84; i++) {
      const a = Math.random() * Math.PI * 2;
      const phi = (Math.random() - 0.5) * 1.1; // top-facing arc
      const rr = R + Math.sin(phi) * tube * 0.78;
      const zz = Math.cos(phi) * tube * 0.72 + 0.015;
      const crystal = new THREE.Mesh(sugarGeo, sugarMat);
      crystal.position.set(rr * Math.cos(a), rr * Math.sin(a), zz);
      const s = 0.65 + Math.random() * 0.9;
      crystal.scale.set(s, s * 0.85, s * 0.75);
      crystal.rotation.set(Math.random() * 3, Math.random() * 3, Math.random() * 3);
      group.add(crystal);
    }

    // Toasted sliced almonds
    const almondGeo = new THREE.CylinderGeometry(0.055, 0.045, 0.014, 8);
    const almondMat = new THREE.MeshStandardMaterial({
      color: 0xf2d29b,
      roughness: 0.55,
      metalness: 0.04
    });
    for (let i = 0; i < 34; i++) {
      const a = (i / 34) * Math.PI * 2 + Math.random() * 0.15;
      const phi = (Math.random() - 0.5) * 1.15;
      const rr = R + Math.sin(phi) * tube * 0.76;
      const zz = Math.cos(phi) * tube * 0.72 + 0.018;
      const alm = new THREE.Mesh(almondGeo, almondMat);
      alm.position.set(rr * Math.cos(a), rr * Math.sin(a), zz);
      alm.rotation.set(Math.PI * 0.5 + (Math.random() - 0.5) * 0.4, 0, a + Math.random());
      alm.scale.set(1.4, 1, 0.8);
      group.add(alm);
    }

    // Glowing golden orbital studio ring around the Roscón
    const haloGeo = new THREE.TorusGeometry(R + tube + 0.14, 0.018, 12, 72);
    const haloMat = new THREE.MeshBasicMaterial({
      color: 0xffdf70,
      transparent: true,
      opacity: 0.52,
      blending: THREE.AdditiveBlending
    });
    rosconHalo = new THREE.Mesh(haloGeo, haloMat);
    group.add(rosconHalo);

    return group;
  }

  function buildCeremony3D() {
    const group = new THREE.Group();
    group.visible = false;

    // 1. 3D Golden Royal Crown (King reveal)
    const crown = new THREE.Group();
    const goldMat = new THREE.MeshStandardMaterial({
      color: 0xffcf40,
      emissive: 0x6b4500,
      emissiveIntensity: 0.45,
      metalness: 0.88,
      roughness: 0.18
    });
    const band = new THREE.Mesh(new THREE.CylinderGeometry(0.68, 0.58, 0.34, 24, 1, true), goldMat);
    crown.add(band);

    const rimBottom = new THREE.Mesh(new THREE.TorusGeometry(0.6, 0.055, 12, 32), goldMat);
    rimBottom.rotation.x = Math.PI * 0.5;
    rimBottom.position.y = -0.17;
    crown.add(rimBottom);

    const gemColors = [0xff1e56, 0x00e676, 0x2979ff];
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * Math.PI * 2;
      const spike = new THREE.Mesh(new THREE.ConeGeometry(0.14, 0.42, 4), goldMat);
      spike.position.set(Math.cos(a) * 0.63, 0.34, Math.sin(a) * 0.63);
      crown.add(spike);

      const pearl = new THREE.Mesh(new THREE.SphereGeometry(0.065, 12, 12), goldMat);
      pearl.position.set(Math.cos(a) * 0.63, 0.56, Math.sin(a) * 0.63);
      crown.add(pearl);

      const gem = new THREE.Mesh(
        new THREE.OctahedronGeometry(0.075, 0),
        new THREE.MeshStandardMaterial({
          color: gemColors[i % gemColors.length],
          emissive: gemColors[i % gemColors.length],
          emissiveIntensity: 0.55,
          roughness: 0.1,
          metalness: 0.2
        })
      );
      gem.position.set(Math.cos(a) * 0.66, 0.0, Math.sin(a) * 0.66);
      crown.add(gem);
    }

    const crownGlowRing = new THREE.Mesh(
      new THREE.TorusGeometry(1.05, 0.03, 12, 48),
      new THREE.MeshBasicMaterial({ color: 0xffe066, transparent: true, opacity: 0.65, blending: THREE.AdditiveBlending })
    );
    crown.add(crownGlowRing);
    crownMesh = crown;
    group.add(crown);

    // 2. 3D Mahogany Haba Bean (Haba reveal)
    const haba = new THREE.Group();
    const beanMat = new THREE.MeshStandardMaterial({
      color: 0x6b2c1a,
      emissive: 0x3b0808,
      emissiveIntensity: 0.4,
      roughness: 0.25,
      metalness: 0.15
    });
    const beanBody = new THREE.Mesh(new THREE.SphereGeometry(0.55, 24, 18), beanMat);
    beanBody.scale.set(0.82, 1.25, 0.52);
    haba.add(beanBody);

    const habaRing = new THREE.Mesh(
      new THREE.TorusGeometry(0.95, 0.032, 12, 48),
      new THREE.MeshBasicMaterial({ color: 0xff3b5c, transparent: true, opacity: 0.72, blending: THREE.AdditiveBlending })
    );
    haba.add(habaRing);
    habaMesh = haba;
    group.add(haba);

    return group;
  }

  function buildSpotlights() {
    const group = new THREE.Group();
    const coneGeo = new THREE.ConeGeometry(2.6, 12, 24, 1, true);
    coneGeo.translate(0, -6, 0);

    const configs = [
      { x: -3.2, y: 5.5, z: -4.2, rotZ: -0.35, color: 0xffd24c, opacity: 0.13 },
      { x:  3.2, y: 5.5, z: -4.2, rotZ:  0.35, color: 0xe63950, opacity: 0.11 },
      { x: -1.6, y: 6.0, z: -5.0, rotZ: -0.15, color: 0xffe9a3, opacity: 0.10 },
      { x:  1.6, y: 6.0, z: -5.0, rotZ:  0.15, color: 0xffd24c, opacity: 0.10 }
    ];

    beamMeshes = configs.map((cfg) => {
      const mat = new THREE.MeshBasicMaterial({
        color: cfg.color,
        transparent: true,
        opacity: cfg.opacity,
        side: THREE.DoubleSide,
        depthWrite: false,
        blending: THREE.AdditiveBlending
      });
      const m = new THREE.Mesh(coneGeo, mat);
      m.position.set(cfg.x, cfg.y, cfg.z);
      m.rotation.z = cfg.rotZ;
      m.userData = { baseRotZ: cfg.rotZ, baseOpacity: cfg.opacity };
      group.add(m);
      return m;
    });

    // Dedicated active-letter spotlight cone radiating from center of wheel
    const activeGeo = new THREE.ConeGeometry(0.65, 3.6, 18, 1, true);
    activeGeo.translate(0, 1.8, 0);
    const activeMat = new THREE.MeshBasicMaterial({
      color: 0xffe070,
      transparent: true,
      opacity: 0.16,
      side: THREE.DoubleSide,
      depthWrite: false,
      blending: THREE.AdditiveBlending
    });
    activeBeam = new THREE.Mesh(activeGeo, activeMat);
    activeBeam.position.set(0, 0, -0.6);
    activeBeam.visible = false;
    group.add(activeBeam);

    return group;
  }

  function buildParticles() {
    const count = 135;
    const positions = new Float32Array(count * 3);
    const colors = new Float32Array(count * 3);
    particleVelocities = [];

    const cGold = new THREE.Color(0xffe17d);
    const cWhite = new THREE.Color(0xffffff);
    const cWarm = new THREE.Color(0xff9f43);

    for (let i = 0; i < count; i++) {
      positions[i * 3] = (Math.random() - 0.5) * 11;
      positions[i * 3 + 1] = (Math.random() - 0.5) * 14;
      positions[i * 3 + 2] = -4.5 + Math.random() * 5.2;
      const col = i % 3 === 0 ? cGold : (i % 3 === 1 ? cWhite : cWarm);
      colors[i * 3] = col.r;
      colors[i * 3 + 1] = col.g;
      colors[i * 3 + 2] = col.b;
      particleVelocities.push({
        vx: (Math.random() - 0.5) * 0.006,
        vy: 0.004 + Math.random() * 0.011,
        phase: Math.random() * Math.PI * 2
      });
    }

    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(positions, 3));
    geo.setAttribute("color", new THREE.BufferAttribute(colors, 3));

    const mat = new THREE.PointsMaterial({
      size: 0.16,
      map: createSoftDotTexture(),
      vertexColors: true,
      transparent: true,
      opacity: 0.72,
      depthWrite: false,
      blending: THREE.AdditiveBlending
    });

    return new THREE.Points(geo, mat);
  }

  function spawn3DBurst(colorHex, count = 26) {
    if (!ready || !burstGroup) return;
    const geo = new THREE.OctahedronGeometry(0.055, 0);
    for (let i = 0; i < count; i++) {
      const mat = new THREE.MeshBasicMaterial({
        color: colorHex,
        transparent: true,
        opacity: 1,
        blending: THREE.AdditiveBlending
      });
      const m = new THREE.Mesh(geo, mat);
      m.position.set(state.targetX, state.targetY, 0.5);
      const ang = Math.random() * Math.PI * 2;
      const spd = 0.035 + Math.random() * 0.085;
      burstGroup.add(m);
      burstParticles.push({
        mesh: m,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd,
        vz: (Math.random() - 0.3) * 0.07,
        life: 1.0
      });
    }
  }

  function syncAnchorToDom() {
    if (!camera) return;
    const w = window.innerWidth || 390;
    const h = window.innerHeight || 844;

    let anchorEl = null;
    let sizeMultiplier = 0.58;
    if (state.screen === "screenWelcome") {
      anchorEl = document.querySelector("#screenWelcome .welcome-cake");
      sizeMultiplier = 0.50;
    } else if (state.screen === "screenGame") {
      anchorEl = document.querySelector("#screenGame .wheel-cake");
      sizeMultiplier = 0.44;
    }

    if (!anchorEl) {
      state.showRoscon = false;
      return;
    }
    const rect = anchorEl.getBoundingClientRect();
    if (rect.width < 20 || rect.height < 20) {
      state.showRoscon = false;
      return;
    }

    state.showRoscon = true;
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + rect.height * 0.5;

    // Project DOM pixel center to Three.js world space at z = 0
    const dist = camera.position.z;
    const vFov = THREE.MathUtils.degToRad(camera.fov);
    const viewHeight = 2 * Math.tan(vFov / 2) * dist;
    const viewWidth = viewHeight * camera.aspect;

    state.targetX = ((cx / w) - 0.5) * viewWidth;
    state.targetY = -((cy / h) - 0.5) * viewHeight;

    // Fit 3D Roscón cleanly inside the DOM container's diameter
    const targetWorldDiameter = (rect.width / w) * viewWidth;
    // Roscón outer diameter is roughly 2 * (1.18 + 0.44) = 3.24
    state.targetScale = Math.max(0.28, (targetWorldDiameter / 3.24) * (sizeMultiplier * 2.02));
  }

  function applyThemeColors() {
    const pal = THEME_PALETTES[state.theme] || THEME_PALETTES.navidad;
    if (keyLight) keyLight.color.setHex(pal.rim);
    if (rimLight) rimLight.color.setHex(pal.primary);
    if (accentLight) accentLight.color.setHex(pal.secondary);
    if (rosconHalo) rosconHalo.material.color.setHex(pal.primary);
    if (beamMeshes.length >= 4) {
      beamMeshes[0].material.color.setHex(pal.primary);
      beamMeshes[1].material.color.setHex(pal.secondary);
      beamMeshes[2].material.color.setHex(pal.rim);
      beamMeshes[3].material.color.setHex(pal.primary);
    }
  }

  function handleResize() {
    if (!renderer || !camera) return;
    const w = window.innerWidth || 390;
    const h = window.innerHeight || 844;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h, false);
    syncAnchorToDom();
  }

  let lastTime = performance.now();
  function animate(now) {
    if (!running) return;
    requestAnimationFrame(animate);
    if (!ready) return;

    const dt = Math.min(0.05, (now - lastTime) / 1000);
    lastTime = now;
    const t = now * 0.001;

    syncAnchorToDom();

    // Sweeping studio spotlights
    for (let i = 0; i < beamMeshes.length; i++) {
      const m = beamMeshes[i];
      const swing = Math.sin(t * (0.55 + i * 0.14) + i * 1.7) * 0.24;
      m.rotation.z = m.userData.baseRotZ + swing;
      if (state.sprintFinal) {
        m.material.color.setHex(i % 2 === 0 ? 0xff2244 : 0xffd24c);
        m.material.opacity = m.userData.baseOpacity * (1.2 + Math.sin(t * 7.5 + i) * 0.7);
      } else if (state.flashIntensity > 0.02 && state.flashColor !== null) {
        m.material.color.setHex(state.flashColor);
        m.material.opacity = m.userData.baseOpacity + state.flashIntensity * 0.16;
      } else {
        m.material.opacity = m.userData.baseOpacity + Math.sin(t * 1.6 + i) * 0.02;
      }
    }

    if (state.flashIntensity > 0) {
      state.flashIntensity = Math.max(0, state.flashIntensity - dt * 1.8);
      if (state.flashIntensity <= 0.02) applyThemeColors();
    }

    // Active letter beam in game mode
    if (activeBeam) {
      activeBeam.visible = state.screen === "screenGame" && state.showRoscon;
      if (activeBeam.visible) {
        activeBeam.position.set(state.targetX, state.targetY, -0.5);
        activeBeam.rotation.z = -state.letterAngleRad;
        activeBeam.material.opacity = state.sprintFinal
          ? 0.22 + Math.sin(t * 8) * 0.08
          : 0.14 + Math.sin(t * 3.2) * 0.035;
      }
    }

    // 3D Roscón de Reyes smooth tracking, tilt & spin physics
    if (rosconGroup) {
      rosconGroup.visible = state.showRoscon;
      if (state.showRoscon) {
        let shakeX = 0;
        if (state.shakeTime > 0) {
          state.shakeTime = Math.max(0, state.shakeTime - dt);
          shakeX = Math.sin(t * 58) * 0.14 * (state.shakeTime / 0.45);
        }
        rosconGroup.position.x += (state.targetX + shakeX - rosconGroup.position.x) * 0.22;
        rosconGroup.position.y += (state.targetY - rosconGroup.position.y) * 0.22;

        const breath = 1 + Math.sin(t * 2.1) * 0.022;
        const s = state.targetScale * breath;
        rosconGroup.scale.set(s, s, s);

        const baseSpeed = state.screen === "screenWelcome" ? 0.42 : 0.26;
        state.spinBoost *= Math.pow(0.08, dt);
        rosconGroup.rotation.z -= (baseSpeed + state.spinBoost) * dt;
        rosconGroup.rotation.x = Math.sin(t * 1.15) * 0.22 + (state.screen === "screenWelcome" ? 0.16 : 0.10);
        rosconGroup.rotation.y = Math.cos(t * 0.85) * 0.24;

        if (rosconHalo) {
          rosconHalo.rotation.z = t * 0.55;
          rosconHalo.material.opacity = 0.36 + Math.sin(t * 2.8) * 0.14 + Math.min(0.4, state.spinBoost * 0.08);
        }
      }
    }

    // 3D Ceremony Crown / Haba reveal animation
    if (ceremonyGroup && state.ceremonyTimer > 0) {
      state.ceremonyTimer = Math.max(0, state.ceremonyTimer - dt);
      ceremonyGroup.visible = true;
      const prog = Math.min(1, (2.2 - state.ceremonyTimer) * 3.5);
      const easeOut = 1 - Math.pow(1 - prog, 3);
      const fadeOut = state.ceremonyTimer < 0.45 ? (state.ceremonyTimer / 0.45) : 1;
      const sc = (0.35 + easeOut * 1.15) * fadeOut;
      ceremonyGroup.scale.set(sc, sc, sc);
      ceremonyGroup.position.set(0, 0.35 + Math.sin(t * 4) * 0.08, 2.2);
      ceremonyGroup.rotation.y += dt * (state.ceremonyType === "king" ? 2.6 : 4.2);
      ceremonyGroup.rotation.x = Math.sin(t * 3.2) * 0.22;
      if (state.ceremonyTimer <= 0) {
        ceremonyGroup.visible = false;
        state.ceremonyType = null;
      }
    }

    // Depth particles drift
    if (particles && particleVelocities) {
      const pos = particles.geometry.attributes.position.array;
      for (let i = 0; i < particleVelocities.length; i++) {
        const v = particleVelocities[i];
        pos[i * 3] += v.vx + Math.sin(t * 0.9 + v.phase) * 0.0025;
        pos[i * 3 + 1] += v.vy;
        if (pos[i * 3 + 1] > 7.2) {
          pos[i * 3 + 1] = -7.2;
          pos[i * 3] = (Math.random() - 0.5) * 11;
        }
      }
      particles.geometry.attributes.position.needsUpdate = true;
    }

    // 3D Burst particles
    for (let i = burstParticles.length - 1; i >= 0; i--) {
      const bp = burstParticles[i];
      bp.mesh.position.x += bp.vx;
      bp.mesh.position.y += bp.vy;
      bp.mesh.position.z += bp.vz;
      bp.mesh.rotation.x += 0.14;
      bp.mesh.rotation.y += 0.18;
      bp.vy -= 0.0018;
      bp.life -= dt * 1.35;
      bp.mesh.material.opacity = Math.max(0, bp.life);
      if (bp.life <= 0) {
        burstGroup.remove(bp.mesh);
        bp.mesh.material.dispose();
        burstParticles.splice(i, 1);
      }
    }

    renderer.render(scene, camera);
  }

  function init() {
    if (ready || typeof window.THREE === "undefined") return false;
    canvas = document.getElementById("studio3dCanvas");
    if (!canvas) return false;

    try {
      renderer = new THREE.WebGLRenderer({
        canvas,
        alpha: true,
        antialias: true,
        powerPreference: "high-performance"
      });
    } catch (_) {
      return false;
    }

    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputEncoding = THREE.sRGBEncoding;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.18;

    scene = new THREE.Scene();
    camera = new THREE.PerspectiveCamera(44, (window.innerWidth || 390) / (window.innerHeight || 844), 0.1, 50);
    camera.position.set(0, 0, 7.6);

    // Three-point TV studio lighting
    scene.add(new THREE.AmbientLight(0xfff4df, 0.72));

    keyLight = new THREE.DirectionalLight(0xffe9a3, 1.45);
    keyLight.position.set(3.2, 4.8, 5.5);
    scene.add(keyLight);

    rimLight = new THREE.PointLight(0xffd24c, 1.65, 16);
    rimLight.position.set(-3.5, 2.2, 3.2);
    scene.add(rimLight);

    accentLight = new THREE.PointLight(0xe63950, 1.15, 14);
    accentLight.position.set(3.4, -2.6, 2.5);
    scene.add(accentLight);

    beamsGroup = buildSpotlights();
    scene.add(beamsGroup);

    particles = buildParticles();
    scene.add(particles);

    // Keep the photorealistic real Roscón de Reyes image on screen (no procedural 3D torus)
    rosconGroup = null;

    burstGroup = new THREE.Group();
    scene.add(burstGroup);

    ceremonyGroup = buildCeremony3D();
    scene.add(ceremonyGroup);

    applyThemeColors();
    handleResize();

    document.body.classList.add("studio3d-active");
    window.addEventListener("resize", handleResize);
    document.addEventListener("visibilitychange", () => {
      running = !document.hidden;
      if (running) {
        lastTime = performance.now();
        requestAnimationFrame(animate);
      }
    });

    ready = true;
    lastTime = performance.now();
    requestAnimationFrame(animate);
    return true;
  }

  window.Studio3D = {
    init,
    setScreen(screenId) {
      state.screen = screenId || "screenWelcome";
      syncAnchorToDom();
    },
    setTheme(themeId) {
      state.theme = themeId || "navidad";
      applyThemeColors();
    },
    setActiveLetter(index, total) {
      if (!total) return;
      state.letterAngleRad = (index / total) * Math.PI * 2;
    },
    setSprintFinal(active) {
      const was = state.sprintFinal;
      state.sprintFinal = !!active;
      if (was && !state.sprintFinal) applyThemeColors();
    },
    onCorrect(streak = 1) {
      state.spinBoost = Math.min(7.5, 2.4 + streak * 0.55);
      state.flashColor = 0x18e082;
      state.flashIntensity = 0.85;
      spawn3DBurst(0x25eb93, 20);
      spawn3DBurst(0xffdf6b, 12);
    },
    onWrong() {
      state.shakeTime = 0.45;
      state.flashColor = 0xff3b5c;
      state.flashIntensity = 0.9;
      spawn3DBurst(0xff4769, 14);
    },
    onCeremony(type) {
      if (!ready || !ceremonyGroup) return;
      if (type === "king") {
        state.ceremonyType = "king";
        state.ceremonyTimer = 2.2;
        state.spinBoost = 8.5;
        state.flashColor = 0xffd84d;
        state.flashIntensity = 1.0;
        if (crownMesh) crownMesh.visible = true;
        if (habaMesh) habaMesh.visible = false;
        spawn3DBurst(0xffd84d, 42);
      } else if (type === "haba") {
        state.ceremonyType = "haba";
        state.ceremonyTimer = 2.0;
        state.shakeTime = 0.55;
        state.flashColor = 0xff2b4e;
        state.flashIntensity = 1.0;
        if (crownMesh) crownMesh.visible = false;
        if (habaMesh) habaMesh.visible = true;
        spawn3DBurst(0xff3b5c, 32);
      }
    }
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
