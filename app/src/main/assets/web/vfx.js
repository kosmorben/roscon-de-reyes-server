/* ============================================================================
   ROSCÓN DE REYES — ROYAL 60FPS REAL-TIME VFX ENGINE (Canvas 2D Retina)
   Zero-video, true-alpha, hardware-accelerated AAA mobile particle & light FX
   ============================================================================ */
(function () {
  "use strict";

  const DPR = Math.min(window.devicePixelRatio || 1, 2);

  // Create two dedicated retina canvases:
  // 1) bgCanvas: behind .screen (z-index: 2) for volumetric spotlights, bokeh, streak aura
  // 2) fgCanvas: above .screen (z-index: 60) for 3D gold coins, diamond stars, confetti, shockwaves
  function createLayer(id, zIndex) {
    let cv = document.getElementById(id);
    if (!cv) {
      cv = document.createElement("canvas");
      cv.id = id;
      cv.setAttribute("aria-hidden", "true");
      cv.style.cssText =
        `position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:${zIndex};`;
      document.body.appendChild(cv);
    }
    return cv;
  }

  const bgCanvas = createLayer("royalVfxBg", 2);
  const fgCanvas = createLayer("royalVfxFg", 60);
  const bgCtx = bgCanvas.getContext("2d", { alpha: true });
  const fgCtx = fgCanvas.getContext("2d", { alpha: true });

  let W = window.innerWidth || 390;
  let H = window.innerHeight || 844;

  function resize() {
    W = window.innerWidth || 390;
    H = window.innerHeight || 844;
    for (const cv of [bgCanvas, fgCanvas]) {
      cv.width = Math.round(W * DPR);
      cv.height = Math.round(H * DPR);
    }
    bgCtx.setTransform(DPR, 0, 0, DPR, 0, 0);
    fgCtx.setTransform(DPR, 0, 0, DPR, 0, 0);
  }
  resize();
  window.addEventListener("resize", resize);

  // ==================== PRE-BAKED HD METALLIC SPRITES ====================
  // 1. Razor-sharp 24k Gold Coin Face (128x128 offscreen sprite)
  const coinSprite = document.createElement("canvas");
  coinSprite.width = 128;
  coinSprite.height = 128;
  (function bakeCoinSprite() {
    const c = coinSprite.getContext("2d");
    const cx = 64, cy = 64, r = 56;

    // Outer metallic bronze-gold rim
    const rimG = c.createLinearGradient(12, 12, 116, 116);
    rimG.addColorStop(0.0, "#fff4b8");
    rimG.addColorStop(0.25, "#f5bc2e");
    rimG.addColorStop(0.55, "#b87408");
    rimG.addColorStop(0.82, "#ffd95e");
    rimG.addColorStop(1.0, "#7c4702");
    c.beginPath();
    c.arc(cx, cy, r, 0, Math.PI * 2);
    c.fillStyle = rimG;
    c.fill();

    // Inner recessed gold face
    const faceG = c.createRadialGradient(48, 44, 6, cx, cy, r * 0.84);
    faceG.addColorStop(0.0, "#fff8d1");
    faceG.addColorStop(0.32, "#ffd24a");
    faceG.addColorStop(0.74, "#e09a12");
    faceG.addColorStop(1.0, "#a66204");
    c.beginPath();
    c.arc(cx, cy, r * 0.84, 0, Math.PI * 2);
    c.fillStyle = faceG;
    c.fill();

    // Crisp inner bevel ring
    c.beginPath();
    c.arc(cx, cy, r * 0.78, 0, Math.PI * 2);
    c.strokeStyle = "rgba(255, 248, 200, 0.72)";
    c.lineWidth = 2.4;
    c.stroke();

    c.beginPath();
    c.arc(cx, cy, r * 0.84, 0, Math.PI * 2);
    c.strokeStyle = "rgba(112, 60, 0, 0.55)";
    c.lineWidth = 2.0;
    c.stroke();

    // Raised 5-point Royal Star emblem in center
    function starPath(ctx, x, y, outerR, innerR) {
      ctx.beginPath();
      for (let i = 0; i < 10; i++) {
        const ang = (i * Math.PI) / 5 - Math.PI / 2;
        const rad = i % 2 === 0 ? outerR : innerR;
        const px = x + Math.cos(ang) * rad;
        const py = y + Math.sin(ang) * rad;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
    }
    // Star drop-shadow (emboss depth)
    c.save();
    c.translate(1.8, 2.2);
    starPath(c, cx, cy, 27, 11.5);
    c.fillStyle = "rgba(120, 62, 0, 0.55)";
    c.fill();
    c.restore();

    // Star metallic face
    const starG = c.createLinearGradient(cx - 24, cy - 26, cx + 24, cy + 26);
    starG.addColorStop(0, "#fffbe0");
    starG.addColorStop(0.45, "#ffe066");
    starG.addColorStop(1, "#c97d06");
    starPath(c, cx, cy, 27, 11.5);
    c.fillStyle = starG;
    c.fill();
    c.strokeStyle = "rgba(255, 250, 215, 0.85)";
    c.lineWidth = 1.4;
    c.stroke();

    // Subtle top specular crescent
    c.beginPath();
    c.arc(cx, cy, r * 0.92, -Math.PI * 0.82, -Math.PI * 0.18);
    c.strokeStyle = "rgba(255, 255, 240, 0.65)";
    c.lineWidth = 2.8;
    c.stroke();
  })();

  // 2. Crisp 4-Point Anamorphic Diamond Star Flare (96x96 offscreen sprite)
  const starSprite = document.createElement("canvas");
  starSprite.width = 96;
  starSprite.height = 96;
  (function bakeStarSprite() {
    const c = starSprite.getContext("2d");
    const cx = 48, cy = 48;
    // Warm outer halo
    const halo = c.createRadialGradient(cx, cy, 0, cx, cy, 44);
    halo.addColorStop(0.0, "rgba(255, 252, 232, 0.95)");
    halo.addColorStop(0.20, "rgba(255, 224, 128, 0.50)");
    halo.addColorStop(0.55, "rgba(255, 192, 64, 0.10)");
    halo.addColorStop(1.0, "rgba(255, 180, 40, 0.0)");
    c.fillStyle = halo;
    c.fillRect(0, 0, 96, 96);

    // Needle-sharp 4-point diamond spikes
    function spike(rot, len, thick, alpha) {
      c.save();
      c.translate(cx, cy);
      c.rotate(rot);
      const g = c.createLinearGradient(-len, 0, len, 0);
      g.addColorStop(0.0, "rgba(255, 248, 220, 0)");
      g.addColorStop(0.42, `rgba(255, 246, 200, ${alpha * 0.65})`);
      g.addColorStop(0.5, `rgba(255, 255, 255, ${alpha})`);
      g.addColorStop(0.58, `rgba(255, 246, 200, ${alpha * 0.65})`);
      g.addColorStop(1.0, "rgba(255, 248, 220, 0)");
      c.fillStyle = g;
      c.beginPath();
      c.moveTo(-len, 0);
      c.quadraticCurveTo(0, -thick, len, 0);
      c.quadraticCurveTo(0, thick, -len, 0);
      c.fill();
      c.restore();
    }
    spike(0, 46, 3.2, 0.96);
    spike(Math.PI / 2, 46, 3.2, 0.96);
    spike(Math.PI / 4, 24, 1.8, 0.52);
    spike(-Math.PI / 4, 24, 1.8, 0.52);
  })();

  // ==================== STATE & PARTICLE POOLS ====================
  let currentScreen = "screenIntro";
  let activeStreak = 0;
  let time = 0;
  let lastTs = performance.now();

  // Ambient floating bokeh / stardust
  const ambientMotes = [];
  for (let i = 0; i < 42; i++) {
    ambientMotes.push({
      x: Math.random(),
      y: Math.random(),
      r: 1.4 + Math.random() * 4.4,
      vy: 0.012 + Math.random() * 0.026,
      vx: (Math.random() - 0.5) * 0.008,
      phase: Math.random() * Math.PI * 2,
      kind: i % 5 === 0 ? "star" : "bokeh",
      warm: i % 3 !== 0,
    });
  }

  // Foreground dynamic FX pools
  const coins = [];
  const sparks = [];
  const stars = [];
  const confetti = [];
  const rings = [];
  const rays = []; // temporary upward volumetric light fan (King / Haba / Gift)
  const comets = []; // golden travel comets between letters on the Roscón!
  let summaryConfettiTimer = 0;

  // ==================== SPAWNERS ====================
  function spawnCoin(x, y, vx, vy, size, delay = 0) {
    coins.push({
      x, y, vx, vy,
      size,
      spin: Math.random() * Math.PI * 2,
      spinSpeed: 8 + Math.random() * 8,
      tilt: (Math.random() - 0.5) * 0.7,
      tiltSpeed: (Math.random() - 0.5) * 3.5,
      life: 0,
      maxLife: 1.55 + Math.random() * 0.85,
      delay,
      gravity: 660 + Math.random() * 240,
    });
  }

  function spawnSpark(x, y, vx, vy, color, size, maxLife, gravity = 180) {
    sparks.push({ x, y, vx, vy, color, size, life: 0, maxLife, gravity });
  }

  function spawnStar(x, y, maxSize, maxLife, delay = 0, tint = null) {
    stars.push({
      x, y, maxSize, life: 0, maxLife, delay,
      rot: Math.random() * Math.PI,
      rotSpeed: (Math.random() - 0.5) * 1.4,
      vy: -(12 + Math.random() * 26),
      tint,
    });
  }

  function spawnRing(x, y, maxR, color, lineWidth = 4, maxLife = 0.55) {
    rings.push({ x, y, maxR, color, lineWidth, life: 0, maxLife });
  }

  function spawnGodRayFan(cx, cy, palette, duration = 2.4) {
    rays.push({ cx, cy, palette, life: 0, maxLife: duration });
  }

  function spawnConfettiPiece(x, y, vx, vy) {
    const palette = [
      { front: "#ffd84d", back: "#b87708" },
      { front: "#ff4757", back: "#9e1425" },
      { front: "#2ee898", back: "#0d8a55" },
      { front: "#fff3c4", back: "#d6a938" },
      { front: "#48d1fc", back: "#167ba8" },
    ];
    const col = palette[Math.floor(Math.random() * palette.length)];
    confetti.push({
      x, y, vx, vy,
      w: 6 + Math.random() * 6,
      h: 10 + Math.random() * 8,
      rot: Math.random() * Math.PI * 2,
      rotSpeed: (Math.random() - 0.5) * 9,
      flip: Math.random() * Math.PI * 2,
      flipSpeed: 6 + Math.random() * 8,
      swayPhase: Math.random() * Math.PI * 2,
      col,
      life: 0,
      maxLife: 2.8 + Math.random() * 1.8,
    });
  }

  // ==================== HIGH-LEVEL CHOREOGRAPHIES ====================
  function onScreenChange(screenId) {
    currentScreen = screenId;
    if (screenId === "screenIntro") {
      spawnGodRayFan(W * 0.5, H * 0.44, "gold", 3.0);
      for (let i = 0; i < 18; i++) {
        spawnStar(
          W * (0.14 + Math.random() * 0.72),
          H * (0.18 + Math.random() * 0.52),
          20 + Math.random() * 26,
          1.1 + Math.random() * 0.9,
          Math.random() * 1.2
        );
      }
    } else if (screenId === "screenWelcome") {
      for (let i = 0; i < 12; i++) {
        spawnStar(
          W * (0.18 + Math.random() * 0.64),
          H * (0.16 + Math.random() * 0.40),
          18 + Math.random() * 20,
          0.9 + Math.random() * 0.7,
          Math.random() * 0.5
        );
      }
    } else if (screenId === "screenThemes") {
      spawnRing(W * 0.5, H * 0.18, Math.min(W, H) * 0.42, "rgba(255, 218, 96, 0.55)", 2.5, 0.6);
    } else if (screenId === "screenSetup") {
      spawnRing(W * 0.5, H * 0.22, Math.min(W, H) * 0.36, "rgba(255, 224, 118, 0.65)", 3, 0.55);
      for (let i = 0; i < 14; i++) {
        const ang = (Math.PI * 2 * i) / 14;
        spawnSpark(W * 0.5, H * 0.22, Math.cos(ang) * 140, Math.sin(ang) * 140, "#ffe074", 3.2, 0.55, 40);
      }
    } else if (screenId === "screenSummary") {
      onVictory();
    }
  }

  function onTapSpark(x, y, color = "#ffd95a") {
    spawnRing(x, y, 52, color, 2.5, 0.36);
    for (let i = 0; i < 12; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = 65 + Math.random() * 130;
      spawnSpark(x, y, Math.cos(ang) * spd, Math.sin(ang) * spd - 30, color, 2.2 + Math.random() * 2.2, 0.42 + Math.random() * 0.22, 220);
    }
    spawnStar(x, y, 28, 0.45, 0);
  }

  function onCorrect(x, y, streak = 1) {
    activeStreak = streak;
    const cx = x ?? W * 0.5;
    const cy = y ?? H * 0.34;
    const isFire = streak >= 5;

    // Crisp expanding emerald/gold shockwave ring
    spawnRing(cx, cy, isFire ? 115 : 82, isFire ? "#ffd84d" : "#2ee898", isFire ? 4 : 3, 0.48);

    // Spinning 3D gold coins popping right out of the answered letter!
    const coinCount = streak >= 10 ? 14 : (streak >= 5 ? 10 : 6);
    for (let i = 0; i < coinCount; i++) {
      const spread = (Math.random() - 0.5) * 260;
      const up = -(240 + Math.random() * 220);
      spawnCoin(cx, cy, spread, up, 20 + Math.random() * 10, i * 0.02);
    }

    // Fine radiant sparks
    const sparkCount = isFire ? 26 : 16;
    for (let i = 0; i < sparkCount; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = 90 + Math.random() * 210;
      const col = i % 3 === 0 ? "#ffffff" : (i % 2 === 0 ? "#ffd84d" : "#2ee898");
      spawnSpark(cx, cy, Math.cos(ang) * spd, Math.sin(ang) * spd - 50, col, 2.2 + Math.random() * 2.6, 0.55 + Math.random() * 0.35, 260);
    }

    // Crisp diamond stars
    for (let i = 0; i < (isFire ? 6 : 3); i++) {
      spawnStar(cx + (Math.random() - 0.5) * 90, cy + (Math.random() - 0.5) * 70, 22 + Math.random() * 16, 0.65, i * 0.04);
    }

    // Milestone streak celebration!
    if (streak === 5 || streak === 10 || streak === 15) {
      spawnGodRayFan(W * 0.5, H * 0.42, "gold", 1.8);
      for (let i = 0; i < 18; i++) {
        spawnConfettiPiece(W * (0.1 + Math.random() * 0.8), H * 0.12, (Math.random() - 0.5) * 140, 40 + Math.random() * 120);
      }
    }
  }

  function onWrong(x, y) {
    activeStreak = 0;
    const cx = x ?? W * 0.5;
    const cy = y ?? H * 0.34;
    spawnRing(cx, cy, 88, "#ff3b52", 3.5, 0.42);
    for (let i = 0; i < 20; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = 80 + Math.random() * 190;
      const col = i % 2 === 0 ? "#ff4757" : "#ff8c42";
      spawnSpark(cx, cy, Math.cos(ang) * spd, Math.sin(ang) * spd, col, 2.4 + Math.random() * 2.5, 0.48 + Math.random() * 0.25, 340);
    }
  }

  function onPass(x, y) {
    const cx = x ?? W * 0.5;
    const cy = y ?? H * 0.34;
    spawnRing(cx, cy, 62, "#48d1fc", 2.5, 0.38);
    for (let i = 0; i < 12; i++) {
      const ang = -Math.PI * 0.2 + Math.random() * Math.PI * 0.9;
      const spd = 85 + Math.random() * 130;
      spawnSpark(cx, cy, Math.cos(ang) * spd, Math.sin(ang) * spd - 30, i % 2 === 0 ? "#48d1fc" : "#ffd84d", 2.2 + Math.random() * 1.8, 0.45, 140);
    }
  }

  // Golden comet flying smoothly from previous letter to next active letter on the Roscón
  function onLetterTravel(x1, y1, x2, y2) {
    if (Math.hypot(x2 - x1, y2 - y1) < 10) return;
    comets.push({ x1, y1, x2, y2, life: 0, maxLife: 0.30, trail: [] });
  }

  // THE SHOWSTOPPER: Golden Fountain (inspired by 1.mp4 — crisp 3D gold coins + upward god-rays + diamond stars!)
  function onKingCeremony(originY = 0.58) {
    const cx = W * 0.5;
    const cy = H * originY;
    spawnGodRayFan(cx, cy, "gold", 2.7);
    spawnRing(cx, cy, Math.min(W, H) * 0.52, "#ffe270", 4.5, 0.62);
    spawnRing(cx, cy, Math.min(W, H) * 0.34, "#ffffff", 2.5, 0.45);

    // 44 Razor-sharp 3D-spinning Gold Coins erupting in a lush fountain!
    for (let i = 0; i < 44; i++) {
      const spread = (Math.random() - 0.5) * W * 0.92;
      const up = -(420 + Math.random() * 440);
      const sz = 22 + Math.random() * 18;
      spawnCoin(cx + (Math.random() - 0.5) * 44, cy, spread, up, sz, (i % 14) * 0.032);
    }

    // Rising vertical light streaks + golden stardust
    for (let i = 0; i < 46; i++) {
      const sx = cx + (Math.random() - 0.5) * W * 0.78;
      const sy = cy + (Math.random() - 0.5) * 60;
      spawnSpark(
        sx, sy,
        (sx - cx) * 0.35,
        -(260 + Math.random() * 380),
        i % 3 === 0 ? "#ffffff" : "#ffd84d",
        2.2 + Math.random() * 3.0,
        0.75 + Math.random() * 0.65,
        80
      );
    }

    // 26 Twinkling 4-point diamond stars
    for (let i = 0; i < 26; i++) {
      spawnStar(
        W * (0.08 + Math.random() * 0.84),
        H * (0.12 + Math.random() * 0.56),
        20 + Math.random() * 28,
        0.75 + Math.random() * 0.65,
        Math.random() * 0.95
      );
    }
  }

  function onHabaCeremony() {
    const cx = W * 0.5;
    const cy = H * 0.50;
    spawnGodRayFan(cx, cy, "crimson", 2.2);
    spawnRing(cx, cy, Math.min(W, H) * 0.54, "#ff3b4e", 5, 0.58);
    spawnRing(cx, cy, Math.min(W, H) * 0.34, "#ff9234", 3, 0.44);

    for (let i = 0; i < 52; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = 120 + Math.random() * 340;
      const col = i % 3 === 0 ? "#ffd166" : (i % 2 === 0 ? "#ff3b4e" : "#ff7b29");
      spawnSpark(cx, cy, Math.cos(ang) * spd, Math.sin(ang) * spd - 80, col, 2.5 + Math.random() * 3.4, 0.65 + Math.random() * 0.55, 280);
    }
    for (let i = 0; i < 14; i++) {
      spawnStar(
        W * (0.14 + Math.random() * 0.72),
        H * (0.20 + Math.random() * 0.50),
        18 + Math.random() * 22,
        0.7 + Math.random() * 0.5,
        Math.random() * 0.6,
        "crimson"
      );
    }
  }

  function onDailyGift() {
    onKingCeremony(0.50);
  }

  function onVictory() {
    spawnGodRayFan(W * 0.5, H * 0.34, "gold", 3.0);
    // Dual side confetti cannons!
    for (let i = 0; i < 42; i++) {
      spawnConfettiPiece(0, H * 0.78, 160 + Math.random() * 320, -(460 + Math.random() * 360));
      spawnConfettiPiece(W, H * 0.78, -(160 + Math.random() * 320), -(460 + Math.random() * 360));
    }
    // Celebratory gold coins
    for (let i = 0; i < 24; i++) {
      spawnCoin(W * 0.5, H * 0.40, (Math.random() - 0.5) * W * 0.85, -(280 + Math.random() * 340), 20 + Math.random() * 14, i * 0.03);
    }
    for (let i = 0; i < 18; i++) {
      spawnStar(W * (0.1 + Math.random() * 0.8), H * (0.1 + Math.random() * 0.45), 22 + Math.random() * 24, 0.9 + Math.random() * 0.6, Math.random() * 0.8);
    }
  }

  // ==================== RENDERING LOOP (60 FPS) ====================
  function drawAmbientBg(dt) {
    bgCtx.clearRect(0, 0, W, H);

    // 1. Volumetric TV-Studio Sweeping Spotlights (silky alpha gradients!)
    bgCtx.save();
    bgCtx.globalCompositeOperation = "screen";

    const showSpotlights =
      currentScreen === "screenIntro" ||
      currentScreen === "screenWelcome" ||
      currentScreen === "screenSummary" ||
      currentScreen === "screenSetup";

    if (showSpotlights) {
      const intensity =
        currentScreen === "screenIntro" ? 0.24 :
        currentScreen === "screenSummary" ? 0.20 :
        currentScreen === "screenWelcome" ? 0.16 : 0.11;

      const beams = [
        { ox: W * 0.12, oy: -40, angle: 0.32 + Math.sin(time * 0.65) * 0.18, spread: 0.22, col: `rgba(255, 214, 102, ${intensity})` },
        { ox: W * 0.88, oy: -40, angle: -0.32 + Math.cos(time * 0.58) * 0.18, spread: 0.22, col: `rgba(255, 234, 165, ${intensity * 0.9})` },
      ];
      if (currentScreen === "screenIntro" || currentScreen === "screenSummary") {
        beams.push({ ox: W * 0.5, oy: -50, angle: Math.sin(time * 0.42) * 0.12, spread: 0.26, col: `rgba(255, 200, 68, ${intensity * 0.85})` });
      }

      const len = H * 1.15;
      for (const b of beams) {
        const g = bgCtx.createLinearGradient(b.ox, b.oy, b.ox + Math.sin(b.angle) * len, b.oy + Math.cos(b.angle) * len);
        g.addColorStop(0.0, b.col);
        g.addColorStop(0.55, b.col.replace(/[\d.]+\)$/, (intensity * 0.32).toFixed(3) + ")"));
        g.addColorStop(1.0, "rgba(255, 210, 90, 0)");
        bgCtx.fillStyle = g;
        bgCtx.beginPath();
        bgCtx.moveTo(b.ox, b.oy);
        bgCtx.lineTo(b.ox + Math.sin(b.angle - b.spread) * len, b.oy + Math.cos(b.angle - b.spread) * len);
        bgCtx.lineTo(b.ox + Math.sin(b.angle + b.spread) * len, b.oy + Math.cos(b.angle + b.spread) * len);
        bgCtx.closePath();
        bgCtx.fill();
      }
    }

    // 2. Dynamic Fire Streak Aura on screenGame when streak >= 5
    if (currentScreen === "screenGame" && activeStreak >= 5) {
      const pulse = 0.5 + 0.5 * Math.sin(time * 4.5);
      const a = (activeStreak >= 10 ? 0.26 : 0.16) * (0.75 + 0.25 * pulse);
      const aura = bgCtx.createRadialGradient(W * 0.5, H * 0.34, W * 0.12, W * 0.5, H * 0.34, W * 0.72);
      aura.addColorStop(0, `rgba(255, 198, 56, ${a})`);
      aura.addColorStop(0.6, `rgba(255, 112, 32, ${a * 0.45})`);
      aura.addColorStop(1, "rgba(255, 80, 0, 0)");
      bgCtx.fillStyle = aura;
      bgCtx.fillRect(0, 0, W, H);
    }

    // 3. Ambient Floating Golden Bokeh & Stardust (every screen!)
    const moteAlphaBoost = currentScreen === "screenGame" ? 0.48 : 0.92;
    for (const m of ambientMotes) {
      m.y -= m.vy * dt;
      m.x += m.vx * dt + Math.sin(time * 0.9 + m.phase) * 0.00018;
      if (m.y < -0.05) { m.y = 1.05; m.x = Math.random(); }
      if (m.x < -0.05) m.x = 1.05;
      if (m.x > 1.05) m.x = -0.05;

      const px = m.x * W;
      const py = m.y * H;
      const twinkle = 0.45 + 0.55 * Math.sin(time * 2.4 + m.phase);
      const alpha = twinkle * 0.55 * moteAlphaBoost;

      if (m.kind === "star") {
        const s = m.r * (3.0 + twinkle * 2.0);
        bgCtx.globalAlpha = alpha * 0.95;
        bgCtx.drawImage(starSprite, px - s, py - s, s * 2, s * 2);
      } else {
        bgCtx.globalAlpha = alpha;
        const g = bgCtx.createRadialGradient(px, py, 0, px, py, m.r * 2.4);
        if (m.warm) {
          g.addColorStop(0, "rgba(255, 236, 165, 0.95)");
          g.addColorStop(0.5, "rgba(255, 196, 68, 0.35)");
          g.addColorStop(1, "rgba(255, 180, 40, 0)");
        } else {
          g.addColorStop(0, "rgba(220, 255, 240, 0.85)");
          g.addColorStop(0.5, "rgba(80, 232, 175, 0.22)");
          g.addColorStop(1, "rgba(40, 210, 150, 0)");
        }
        bgCtx.fillStyle = g;
        bgCtx.beginPath();
        bgCtx.arc(px, py, m.r * 2.4, 0, Math.PI * 2);
        bgCtx.fill();
      }
    }
    bgCtx.restore();
  }

  function drawForegroundFx(dt) {
    fgCtx.clearRect(0, 0, W, H);

    // Gentle continuous metallic confetti on Summary screen
    if (currentScreen === "screenSummary") {
      summaryConfettiTimer += dt;
      if (summaryConfettiTimer > 0.16 && confetti.length < 75) {
        summaryConfettiTimer = 0;
        spawnConfettiPiece(Math.random() * W, -16, (Math.random() - 0.5) * 65, 65 + Math.random() * 85);
      }
    }

    // 1. Upward Silky Volumetric God-Ray Fan (true alpha, zero hard edges!)
    for (let i = rays.length - 1; i >= 0; i--) {
      const r = rays[i];
      r.life += dt;
      if (r.life >= r.maxLife) { rays.splice(i, 1); continue; }
      const p = r.life / r.maxLife;
      const env = p < 0.14 ? (p / 0.14) : (p > 0.65 ? (1 - (p - 0.65) / 0.35) : 1.0);
      const alpha = Math.max(0, env) * 0.42;

      fgCtx.save();
      fgCtx.globalCompositeOperation = "lighter";
      const isCrimson = r.palette === "crimson";

      // Soft central base glow
      const baseG = fgCtx.createRadialGradient(r.cx, r.cy, 0, r.cx, r.cy, W * 0.55);
      baseG.addColorStop(0, isCrimson ? `rgba(255, 90, 50, ${alpha * 1.15})` : `rgba(255, 224, 110, ${alpha * 1.15})`);
      baseG.addColorStop(0.55, isCrimson ? `rgba(220, 30, 45, ${alpha * 0.35})` : `rgba(255, 178, 36, ${alpha * 0.32})`);
      baseG.addColorStop(1, "rgba(0,0,0,0)");
      fgCtx.fillStyle = baseG;
      fgCtx.fillRect(0, 0, W, H);

      // 9 Upward-flaring soft silky god-rays
      const len = H * 0.92;
      for (let k = -4; k <= 4; k++) {
        const ang = k * 0.135 + Math.sin(time * 1.4 + k) * 0.03;
        const spread = 0.055 + (Math.abs(k) % 2) * 0.02;
        const g = fgCtx.createLinearGradient(r.cx, r.cy, r.cx + Math.sin(ang) * len, r.cy - Math.cos(ang) * len);
        g.addColorStop(0.0, isCrimson ? `rgba(255, 110, 60, ${alpha * 0.72})` : `rgba(255, 232, 130, ${alpha * 0.72})`);
        g.addColorStop(0.45, isCrimson ? `rgba(255, 45, 55, ${alpha * 0.25})` : `rgba(255, 198, 60, ${alpha * 0.24})`);
        g.addColorStop(1.0, "rgba(0,0,0,0)");
        fgCtx.fillStyle = g;
        fgCtx.beginPath();
        fgCtx.moveTo(r.cx, r.cy + 10);
        fgCtx.lineTo(r.cx + Math.sin(ang - spread) * len, r.cy - Math.cos(ang - spread) * len);
        fgCtx.lineTo(r.cx + Math.sin(ang + spread) * len, r.cy - Math.cos(ang + spread) * len);
        fgCtx.closePath();
        fgCtx.fill();
      }
      fgCtx.restore();
    }

    // 2. Crisp Expanding Shockwave Rings
    for (let i = rings.length - 1; i >= 0; i--) {
      const rg = rings[i];
      rg.life += dt;
      if (rg.life >= rg.maxLife) { rings.splice(i, 1); continue; }
      const p = rg.life / rg.maxLife;
      const ease = 1 - Math.pow(1 - p, 3);
      const rad = 8 + rg.maxR * ease;
      fgCtx.save();
      fgCtx.globalAlpha = (1 - p) * 0.9;
      fgCtx.strokeStyle = rg.color;
      fgCtx.lineWidth = Math.max(0.8, rg.lineWidth * (1 - p * 0.75));
      fgCtx.beginPath();
      fgCtx.arc(rg.x, rg.y, rad, 0, Math.PI * 2);
      fgCtx.stroke();
      fgCtx.restore();
    }

    // 3. 3D Tumbling Metallic Confetti
    for (let i = confetti.length - 1; i >= 0; i--) {
      const cf = confetti[i];
      cf.life += dt;
      if (cf.life >= cf.maxLife || cf.y > H + 40) { confetti.splice(i, 1); continue; }
      cf.vy += 320 * dt;
      cf.vx *= Math.pow(0.985, dt * 60);
      cf.vy = Math.min(cf.vy, 280);
      cf.x += (cf.vx + Math.sin(time * 4 + cf.swayPhase) * 28) * dt;
      cf.y += cf.vy * dt;
      cf.rot += cf.rotSpeed * dt;
      cf.flip += cf.flipSpeed * dt;

      const fade = cf.life > cf.maxLife * 0.75 ? 1 - (cf.life - cf.maxLife * 0.75) / (cf.maxLife * 0.25) : 1;
      const cosF = Math.cos(cf.flip);
      fgCtx.save();
      fgCtx.globalAlpha = Math.max(0, fade);
      fgCtx.translate(cf.x, cf.y);
      fgCtx.rotate(cf.rot);
      fgCtx.scale(1, Math.max(0.12, Math.abs(cosF)));
      fgCtx.fillStyle = cosF >= 0 ? cf.col.front : cf.col.back;
      fgCtx.fillRect(-cf.w * 0.5, -cf.h * 0.5, cf.w, cf.h);
      if (Math.abs(cosF) > 0.85) {
        fgCtx.fillStyle = "rgba(255,255,255,0.45)";
        fgCtx.fillRect(-cf.w * 0.5, -cf.h * 0.5, cf.w, cf.h * 0.35);
      }
      fgCtx.restore();
    }

    // 4. Razor-Sharp 3D-Spinning 24k Gold Coins (with real metallic rim & specular glint!)
    for (let i = coins.length - 1; i >= 0; i--) {
      const cn = coins[i];
      if (cn.delay > 0) { cn.delay -= dt; continue; }
      cn.life += dt;
      if (cn.life >= cn.maxLife || cn.y > H + 60) { coins.splice(i, 1); continue; }
      cn.vy += cn.gravity * dt;
      cn.vx *= Math.pow(0.992, dt * 60);
      cn.x += cn.vx * dt;
      cn.y += cn.vy * dt;
      cn.spin += cn.spinSpeed * dt;
      cn.tilt += cn.tiltSpeed * dt;

      const p = cn.life / cn.maxLife;
      const pop = p < 0.08 ? (0.4 + 0.6 * (p / 0.08)) : 1.0;
      const fade = p > 0.76 ? (1 - (p - 0.76) / 0.24) : 1.0;
      const cosS = Math.cos(cn.spin);
      const sx = Math.max(0.10, Math.abs(cosS));
      const sz = cn.size * pop;

      fgCtx.save();
      fgCtx.globalAlpha = Math.max(0, fade);
      fgCtx.translate(cn.x, cn.y);
      fgCtx.rotate(cn.tilt);

      // Metallic 3D coin thickness edge (visible as it turns!)
      const edgeThick = (1 - sx) * (sz * 0.22);
      if (edgeThick > 0.6) {
        fgCtx.fillStyle = "#b36b04";
        fgCtx.beginPath();
        fgCtx.ellipse(cosS >= 0 ? -edgeThick : edgeThick, 0, sz * 0.44 * sx, sz * 0.44, 0, 0, Math.PI * 2);
        fgCtx.fill();
      }

      fgCtx.scale(sx, 1);
      fgCtx.drawImage(coinSprite, -sz * 0.5, -sz * 0.5, sz, sz);

      // Live specular metallic glint flash when facing light!
      if (sx > 0.72) {
        fgCtx.globalCompositeOperation = "lighter";
        fgCtx.globalAlpha = (sx - 0.72) * 1.4 * fade;
        fgCtx.fillStyle = "rgba(255, 252, 224, 0.75)";
        fgCtx.beginPath();
        fgCtx.ellipse(-sz * 0.12, -sz * 0.14, sz * 0.18, sz * 0.08, -0.5, 0, Math.PI * 2);
        fgCtx.fill();
      }
      fgCtx.restore();
    }

    // 5. Crisp Glowing Sparks & Velocity Streaks
    fgCtx.save();
    fgCtx.globalCompositeOperation = "lighter";
    for (let i = sparks.length - 1; i >= 0; i--) {
      const sp = sparks[i];
      sp.life += dt;
      if (sp.life >= sp.maxLife) { sparks.splice(i, 1); continue; }
      const p = sp.life / sp.maxLife;
      const ox = sp.x, oy = sp.y;
      sp.vy += sp.gravity * dt;
      sp.x += sp.vx * dt;
      sp.y += sp.vy * dt;

      fgCtx.globalAlpha = Math.max(0, 1 - p);
      fgCtx.strokeStyle = sp.color;
      fgCtx.lineWidth = Math.max(1, sp.size * (1 - p * 0.6));
      fgCtx.lineCap = "round";
      fgCtx.beginPath();
      fgCtx.moveTo(ox, oy);
      fgCtx.lineTo(sp.x, sp.y);
      fgCtx.stroke();
    }
    fgCtx.restore();

    // 6. Anamorphic 4-Point Diamond Star Flares
    fgCtx.save();
    fgCtx.globalCompositeOperation = "lighter";
    for (let i = stars.length - 1; i >= 0; i--) {
      const st = stars[i];
      if (st.delay > 0) { st.delay -= dt; continue; }
      st.life += dt;
      if (st.life >= st.maxLife) { stars.splice(i, 1); continue; }
      const p = st.life / st.maxLife;
      const bell = Math.sin(p * Math.PI);
      const s = st.maxSize * (0.25 + 0.75 * bell);
      st.y += st.vy * dt;
      st.rot += st.rotSpeed * dt;

      fgCtx.save();
      fgCtx.globalAlpha = bell;
      fgCtx.translate(st.x, st.y);
      fgCtx.rotate(st.rot);
      fgCtx.drawImage(starSprite, -s, -s, s * 2, s * 2);
      fgCtx.restore();
    }

    // 7. Silky Golden Comets travelling between letters on the Roscón
    for (let i = comets.length - 1; i >= 0; i--) {
      const cm = comets[i];
      cm.life += dt;
      if (cm.life >= cm.maxLife) {
        spawnStar(cm.x2, cm.y2, 22, 0.38, 0);
        comets.splice(i, 1);
        continue;
      }
      const p = cm.life / cm.maxLife;
      const ease = 1 - Math.pow(1 - p, 2.4);
      const mx = (cm.x1 + cm.x2) * 0.5;
      const my = (cm.y1 + cm.y2) * 0.5 - 24;
      const inv = 1 - ease;
      const cx = inv * inv * cm.x1 + 2 * inv * ease * mx + ease * ease * cm.x2;
      const cy = inv * inv * cm.y1 + 2 * inv * ease * my + ease * ease * cm.y2;
      cm.trail.push({ x: cx, y: cy });
      if (cm.trail.length > 10) cm.trail.shift();

      if (cm.trail.length > 1) {
        for (let k = 1; k < cm.trail.length; k++) {
          const frac = k / cm.trail.length;
          fgCtx.globalAlpha = frac * 0.85 * (1 - p * 0.3);
          fgCtx.strokeStyle = frac > 0.7 ? "#fff8d1" : "#ffd24a";
          fgCtx.lineWidth = 1.5 + frac * 4.0;
          fgCtx.lineCap = "round";
          fgCtx.beginPath();
          fgCtx.moveTo(cm.trail[k - 1].x, cm.trail[k - 1].y);
          fgCtx.lineTo(cm.trail[k].x, cm.trail[k].y);
          fgCtx.stroke();
        }
      }
      fgCtx.globalAlpha = 0.95;
      fgCtx.drawImage(starSprite, cx - 16, cy - 16, 32, 32);
    }
    fgCtx.restore();
  }

  function tick(ts) {
    const dt = Math.min(0.05, Math.max(0.001, (ts - lastTs) / 1000));
    lastTs = ts;
    time += dt;
    drawAmbientBg(dt);
    drawForegroundFx(dt);
    requestAnimationFrame(tick);
  }
  requestAnimationFrame(tick);

  // Global tap sparkle feedback on interactive cards & buttons across ALL screens!
  document.addEventListener("pointerdown", (e) => {
    const btn = e.target && e.target.closest && e.target.closest("button, .theme-card, .welcome-hero");
    if (!btn) return;
    const isGold = btn.classList.contains("cta-welcome") || btn.classList.contains("cta-gold") || btn.classList.contains("cta-daily") || btn.classList.contains("welcome-hero");
    onTapSpark(e.clientX, e.clientY, isGold ? "#ffe066" : "#7ce8ff");
  }, { passive: true });

  window.RoyalVFX = {
    onScreenChange,
    onTapSpark,
    onCorrect,
    onWrong,
    onPass,
    onLetterTravel,
    onKingCeremony,
    onHabaCeremony,
    onDailyGift,
    onVictory,
    setStreak(s) { activeStreak = s || 0; },
  };
})();
