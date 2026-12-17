// Kawaii 2D Vector Cat Engine for OLED Lockscreen (Zero Dependencies)
// Unified organic bezier silhouette (Neko Atsume / Mofusand / Poko aesthetic),
// real feline behaviors: butt-wiggle pounce, graceful trot, loaf, curl-sleep, face-wash groom,
// knead, stretch, wave, meow bubble, bottom peek, liquid-cat dangle, laser chase & firefly hunt.
(function () {
  const CAT_W = 84, CAT_H = 84;
  const HIT_HW = 20, HIT_HH = 20;

  function getCoat(skin) {
    if (skin === "orange") {
      // Warm cream-ginger tabby (soft pastel-warm kawaii palette, pops beautifully on pure black OLED)
      return {
        fur: "#f7b267", furHi: "#fbd097", shade: "#e09145", stripe: "#c4682b",
        belly: "#fffaf0", earIn: "#f9b4b8", blush: "#f99ba5", nose: "#f28492",
        outline: "#2b1d1a", eye: "#231719", iris: "#5c3b2e", eyeGlow: null,
        isTabby: true, isTux: false,
      };
    }
    if (skin === "black") {
      // Sleek OLED Black Kitten with luminous lime-gold eyes & soft charcoal rim
      return {
        fur: "#23252f", furHi: "#323644", shade: "#181a22", stripe: "#2f3340",
        belly: "#333746", earIn: "#f48fb1", blush: "#f472b6", nose: "#f472b6",
        outline: "#6b7388", eye: "#c8ff2e", iris: "#84cc16", eyeGlow: "rgba(200,255,46,0.28)",
        isTabby: false, isTux: false,
      };
    }
    if (skin === "accent") {
      const ac = (getComputedStyle(document.documentElement).getPropertyValue("--red") || "#c8ff2e").trim() || "#c8ff2e";
      return {
        fur: ac, furHi: "#ffffff", shade: "#1b1f29", stripe: "#181b24",
        belly: "#ffffff", earIn: "#fda4af", blush: "#fb7185", nose: "#fb7185",
        outline: "#191720", eye: "#18151d", iris: "#3f3b4a", eyeGlow: null,
        isTabby: true, isTux: false,
      };
    }
    // Classic Tuxedo Kitten (rich slate-black coat + snow-white bib, muzzle & paws)
    return {
      fur: "#343948", furHi: "#464d61", shade: "#252936", stripe: "#1f222d",
      belly: "#fffdf9", earIn: "#f8b4be", blush: "#f99aa8", nose: "#f28492",
      outline: "#17171f", eye: "#1e161d", iris: "#4a3f55", eyeGlow: null,
      isTabby: false, isTux: true,
    };
  }

  let canvas = null, ctx = null;
  let enabled = true, skin = "orange", active = false, rafId = 0;
  let lastTs = 0, viewW = 393, viewH = 852;

  const cat = {
    x: 140, y: 260,
    vx: 0, vy: 0,
    tx: 140, ty: 260,
    facing: 1,
    // States: sit | loaf | sleep | perch_sit | perch_walk | perch_loaf | perch_sleep |
    // walk | wiggle | jump | land | scratch | groom | knead | yawn | stretch | wave | meow |
    // purr | startle | happy | peek | dangle | chase_laser | chase_fly
    state: "sit",
    timer: 2.2,
    animT: 0,
    stridePhase: 0,
    pawDist: 0,
    perched: false,
    perchKind: null,
    pendingGoal: null,
    pendingPerch: null,
    jumpStart: null,
    jumpEnd: null,
    jumpT: 0,
    jumpDur: 0.48,
    queuedJump: null,
    scratchTarget: null,
    speech: null,
    emote: null,
    lookX: 0, lookY: 0,
    dangleSwing: 0,
    squishX: 1, squishY: 1,
    peekSide: "left", // left | right | bottom | top
    peekPos: 180,
    peekProg: 0,
  };

  const particles = [];
  let lastClockText = "";

  const ptr = {
    down: false,
    startX: 0, startY: 0,
    x: 0, y: 0,
    prevX: 0, prevY: 0,
    downAt: 0,
    dragging: false,
    grabbingCat: false,
    dangling: false,
  };
  const laser = { active: false, x: 0, y: 0 };
  const firefly = { active: false, x: 0, y: 0, cx: 0, cy: 0, t: 0, life: 0, maxLife: 8.5, phase: 0 };
  const MEOWS = ["meow~", "nyaa~", "mrrp!", "prrr..."];

  function nudgeEl(id, cls) {
    const el = document.getElementById(id);
    if (!el) return;
    el.classList.remove("cat-bounce", "cat-nudge-l", "cat-nudge-r");
    void el.offsetWidth;
    el.classList.add(cls);
  }

  function showSpeech(text, dur) {
    cat.speech = { text, life: 0, maxLife: dur || 1.8 };
    cat.emote = null;
  }

  function showEmote(type, dur) {
    if (cat.speech) return;
    cat.emote = { type, life: 0, maxLife: dur || 1.1 };
  }

  function isOnCat(x, y, rad) {
    return Math.hypot(x - cat.x, y - cat.y) <= (rad || 42);
  }

  function getTightTextRect(el) {
    if (!el || !el.textContent || !el.textContent.trim()) return null;
    try {
      const r = document.createRange();
      r.selectNodeContents(el);
      const rect = r.getBoundingClientRect();
      if (rect && rect.width > 4 && rect.height > 4) return rect;
    } catch (_) { }
    const b = el.getBoundingClientRect();
    return (b && b.width > 4 && b.height > 4) ? b : null;
  }

  function getClockRect() {
    const tEl = document.getElementById("pcLockTime");
    const dEl = document.getElementById("pcLockDate");
    const inEl = document.getElementById("pcLockInner");
    const tr = tEl ? tEl.getBoundingClientRect() : null;
    const dr = getTightTextRect(dEl);
    const ir = inEl ? inEl.getBoundingClientRect() : null;
    const raw = (tr && tr.width > 10) ? tr : ir;
    if (!raw || raw.width < 10 || raw.height < 10) return null;

    const trimY = Math.min(26, raw.height * 0.11);
    const trimL = Math.min(10, raw.width * 0.02);
    const trimR = Math.min(18, raw.width * 0.045);
    const base = {
      left: raw.left + trimL,
      right: raw.right - trimR,
      top: raw.top + trimY,
      bottom: raw.bottom - trimY,
    };
    base.width = Math.max(20, base.right - base.left);
    base.height = Math.max(20, base.bottom - base.top);

    const hasDate = !!(dr && dr.width > 4 && dr.height > 4);
    const padX = 2, padY = 2;

    const perches = [];
    const clockTopY = Math.max(CAT_H * 0.42, base.top - CAT_H * 0.34);
    if (hasDate) {
      const leftMin = base.left + 14;
      const leftMax = dr.left - CAT_W * 0.36 - 4;
      if (leftMax - leftMin >= 14) {
        perches.push({ kind: "clock_l", minX: leftMin, maxX: leftMax, y: clockTopY });
      }
      const rightMin = dr.right + CAT_W * 0.36 + 4;
      const rightMax = base.right - 14;
      if (rightMax - rightMin >= 14) {
        perches.push({ kind: "clock_r", minX: rightMin, maxX: rightMax, y: clockTopY });
      }
      const dateTopY = dr.top - CAT_H * 0.38 - 2;
      if (dateTopY >= CAT_H * 0.40) {
        perches.push({ kind: "date_top", minX: dr.left + 4, maxX: dr.right - 4, y: dateTopY });
      }
    } else if (clockTopY >= CAT_H * 0.40) {
      perches.push({ kind: "clock_top", minX: base.left + 16, maxX: base.right - 16, y: clockTopY });
    }

    return {
      time: { left: base.left - padX, right: base.right + padX, top: base.top - padY, bottom: base.bottom + padY },
      date: hasDate ? { left: dr.left - 2, right: dr.right + 2, top: dr.top - 2, bottom: dr.bottom + 2 } : null,
      left: (hasDate ? Math.min(dr.left, base.left) : base.left) - padX,
      right: (hasDate ? Math.max(dr.right, base.right) : base.right) + padX,
      top: (hasDate ? Math.min(dr.top, base.top) : base.top) - padY,
      bottom: base.bottom + padY,
      cx: (base.left + base.right) * 0.5,
      cy: (base.top + base.bottom) * 0.5,
      w: base.width,
      h: base.height,
      perches,
    };
  }

  function pickPerch(cr, preferX) {
    if (!cr || !cr.perches || !cr.perches.length) return null;
    if (typeof preferX === "number") {
      let best = cr.perches[0], bestD = Infinity;
      for (const p of cr.perches) {
        const cx = (p.minX + p.maxX) * 0.5;
        const d = Math.abs(preferX - cx);
        if (d < bestD) { bestD = d; best = p; }
      }
      return { ...best, x: Math.max(best.minX, Math.min(best.maxX, preferX)) };
    }
    const p = cr.perches[Math.floor(Math.random() * cr.perches.length)];
    return { ...p, x: p.minX + Math.random() * Math.max(0, p.maxX - p.minX) };
  }

  function canPerchAbove(cr) {
    return !!(cr && cr.perches && cr.perches.length > 0);
  }

  function resizeCanvas() {
    if (!canvas) return;
    const dpr = Math.min(3, window.devicePixelRatio || 1);
    viewW = window.innerWidth || 393;
    viewH = window.innerHeight || 852;
    canvas.width = Math.round(viewW * dpr);
    canvas.height = Math.round(viewH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.imageSmoothingEnabled = true;
  }

  function clampToScreen(x, y) {
    const mx = CAT_W * 0.48 + 8;
    const myTop = CAT_H * 0.48 + 10;
    const myBot = CAT_H * 0.46 + 10;
    return [
      Math.max(mx, Math.min(viewW - mx, x)),
      Math.max(myTop, Math.min(viewH - myBot, y)),
    ];
  }

  function hitsBox(x, y, box) {
    if (!box) return false;
    return (x + HIT_HW > box.left && x - HIT_HW < box.right && y + HIT_HH > box.top && y - HIT_HH < box.bottom);
  }

  function hitsClock(x, y, cr) {
    if (!cr) return false;
    return hitsBox(x, y, cr.time) || hitsBox(x, y, cr.date);
  }

  function pushOutOfClock(x, y, cr) {
    if (!cr) return [x, y];
    let nx = x, ny = y;
    const hw = HIT_HW + 1, hh = HIT_HH + 1;
    for (let pass = 0; pass < 2; pass++) {
      let moved = false;
      for (const box of [cr.date, cr.time]) {
        if (!box || !hitsBox(nx, ny, box)) continue;
        const dL = Math.abs((nx + hw) - box.left);
        const dR = Math.abs(box.right - (nx - hw));
        const dT = Math.abs((ny + hh) - box.top);
        const dB = Math.abs(box.bottom - (ny - hh));
        const m = Math.min(dL, dR, dT, dB);
        if (m === dT && box.top - hh >= CAT_H * 0.36) ny = box.top - hh;
        else if (m === dB) ny = box.bottom + hh;
        else if (m === dL) nx = box.left - hw;
        else nx = box.right + hw;
        moved = true;
      }
      if (!moved) break;
    }
    return [nx, ny];
  }

  function spawnParticle(type, x, y, txt) {
    particles.push({
      type, x, y,
      vx: type === "zzz" ? (7 + Math.random() * 8) : (type === "heart" ? (Math.random() - 0.5) * 18 : (type === "pawprint" || type === "paw" ? 0 : (Math.random() - 0.5) * 32)),
      vy: type === "zzz" ? -18 : (type === "heart" ? -28 : (type === "pawprint" || type === "paw" ? 0 : -24)),
      life: 0,
      maxLife: type === "zzz" ? 2.1 : (type === "pawprint" ? 1.8 : (type === "heart" ? 1.2 : (type === "paw" ? 0.7 : 0.6))),
      txt: txt || "",
      phase: Math.random() * Math.PI * 2,
    });
  }

  function spawnFirefly(cr) {
    for (let i = 0; i < 16; i++) {
      const [fx, fy] = clampToScreen(
        54 + Math.random() * Math.max(60, viewW - 108),
        54 + Math.random() * Math.max(60, viewH - 108)
      );
      if (!hitsClock(fx, fy, cr) && Math.hypot(fx - cat.x, fy - cat.y) > 80) {
        firefly.active = true;
        firefly.x = fx; firefly.y = fy;
        firefly.cx = fx; firefly.cy = fy;
        firefly.t = 0; firefly.life = 0;
        firefly.maxLife = 7.5 + Math.random() * 3.0;
        firefly.phase = Math.random() * Math.PI * 2;
        return true;
      }
    }
    return false;
  }

  // Real cat butt-wiggle anticipation before leaping!
  function queueJump(ex, ey, nextState, isPerch, quick) {
    cat.state = "wiggle";
    cat.timer = quick ? 0.22 : 0.42;
    cat.vx = 0; cat.vy = 0;
    cat.facing = ex >= cat.x ? 1 : -1;
    cat.queuedJump = { ex, ey, nextState, isPerch: !!isPerch };
  }

  function launchQueuedJump() {
    const q = cat.queuedJump;
    if (!q) return;
    cat.queuedJump = null;
    cat.state = "jump";
    cat.jumpStart = { x: cat.x, y: cat.y };
    cat.jumpEnd = { x: q.ex, y: q.ey };
    cat.jumpT = 0;
    cat.jumpDur = 0.48;
    cat.facing = q.ex >= cat.x ? 1 : -1;
    cat._afterJump = q.nextState;
    cat.perched = q.isPerch;
  }

  function pickNextAction() {
    const cr = getClockRect();

    if (cat.perched && cr) {
      const curP = cr.perches.find(p => p.kind === cat.perchKind) || cr.perches[0];
      if (!curP) {
        const downY = Math.min(viewH - CAT_H * 0.55, cr.bottom + CAT_H * 0.58);
        const [jx, jy] = clampToScreen(cr.cx, downY);
        queueJump(jx, jy, "sit", false, true);
        return;
      }
      const r = Math.random();
      if (r < 0.24) { cat.state = "perch_loaf"; cat.timer = 3.2 + Math.random() * 3.4; return; }
      if (r < 0.44) { cat.state = "yawn"; cat._afterYawn = "perch_sleep"; cat.timer = 1.1; return; }
      if (r < 0.60 && (curP.maxX - curP.minX) > 16) {
        cat.state = "perch_walk";
        cat.tx = curP.minX + Math.random() * (curP.maxX - curP.minX);
        cat.ty = curP.y;
        cat.timer = 3.5;
        return;
      }
      if (r < 0.74 && (curP.kind === "clock_l" || curP.kind === "clock_r") && cr.date) {
        cat.facing = curP.kind === "clock_l" ? 1 : -1;
        cat.scratchTarget = "date";
        cat.state = "scratch";
        cat.timer = 1.5 + Math.random() * 1.1;
        return;
      }
      if (r < 0.85 && cr.perches.length > 1) {
        const others = cr.perches.filter(p => p.kind !== curP.kind);
        const np = others[Math.floor(Math.random() * others.length)];
        const nx = np.minX + Math.random() * Math.max(0, np.maxX - np.minX);
        cat.perchKind = np.kind;
        queueJump(nx, np.y, "perch_sit", true);
        return;
      }
      const downY = Math.min(viewH - CAT_H * 0.58, cr.bottom + CAT_H * 0.58 + Math.random() * 34);
      const [jx, jy] = clampToScreen(cr.cx + (Math.random() - 0.5) * (cr.w * 0.8), downY);
      queueJump(jx, jy, "sit", false);
      return;
    }

    const r = Math.random();
    if (r < 0.14) { cat.state = "loaf"; cat.timer = 3.2 + Math.random() * 3.0; return; }
    if (r < 0.24) { cat.state = "knead"; cat.timer = 2.6 + Math.random() * 1.6; showEmote("note", 1.2); return; }
    if (r < 0.34) { cat.state = "yawn"; cat._afterYawn = "sleep"; cat.timer = 1.1; return; }
    if (r < 0.44) { cat.state = "groom"; cat.timer = 2.5 + Math.random() * 1.6; return; }
    if (r < 0.51) {
      cat.state = Math.random() < 0.5 ? "wave" : "meow";
      cat.timer = 1.75;
      if (cat.state === "meow") showSpeech(MEOWS[Math.floor(Math.random() * MEOWS.length)], 1.6);
      else showEmote("heart", 1.1);
      return;
    }
    if (r < 0.59 && !firefly.active && !laser.active && spawnFirefly(cr)) {
      cat.state = "chase_fly";
      cat.timer = 8.0;
      showEmote("?", 0.9);
      return;
    }
    if (r < 0.73 && canPerchAbove(cr)) {
      const targetP = pickPerch(cr);
      const approachY = Math.min(viewH - CAT_H * 0.52, cr.bottom + CAT_H * 0.54);
      const [ax, ay] = clampToScreen(targetP.x, approachY);
      cat.tx = ax; cat.ty = ay;
      cat.pendingGoal = "perch";
      cat.pendingPerch = targetP;
      cat.state = "walk";
      cat.timer = 6.5;
      return;
    }
    if (r < 0.80 && cr) {
      const canLeft = cr.left > CAT_W * 0.72;
      const canRight = (viewW - cr.right) > CAT_W * 0.72;
      if (canLeft || canRight) {
        const sideLeft = canLeft && (!canRight || Math.random() < 0.5);
        const sx = sideLeft ? (cr.left - HIT_HW - 6) : (cr.right + HIT_HW + 6);
        const sy = cr.cy + (Math.random() - 0.5) * (cr.h * 0.35);
        const [ax, ay] = clampToScreen(sx, sy);
        cat.tx = ax; cat.ty = ay;
        cat.pendingGoal = sideLeft ? "scratch_l" : "scratch_r";
        cat.state = "walk";
        cat.timer = 6.5;
        return;
      }
    }
    if (r < 0.94) {
      // Walk off a screen edge to hide, then peek back in from left / right / bottom / top!
      const sides = ["left", "right", "bottom", "left", "right", "top"];
      const side = sides[Math.floor(Math.random() * sides.length)];
      cat.peekSide = side;
      if (side === "left" || side === "right") {
        cat.peekPos = Math.max(76, Math.min(viewH - 76, 76 + Math.random() * Math.max(20, viewH - 152)));
        cat.tx = side === "left" ? -48 : (viewW + 48);
        cat.ty = cat.peekPos;
      } else {
        // Avoid top center Dynamic Island/notch when peeking from top
        const safeX = side === "top"
          ? (Math.random() < 0.5 ? (70 + Math.random() * Math.max(10, viewW * 0.25 - 60)) : (viewW * 0.75 + Math.random() * Math.max(10, viewW * 0.25 - 70)))
          : (70 + Math.random() * Math.max(20, viewW - 140));
        cat.peekPos = Math.max(66, Math.min(viewW - 66, safeX));
        cat.tx = cat.peekPos;
        cat.ty = side === "top" ? -48 : (viewH + 48);
      }
      cat.state = "hide_walk";
      cat.timer = 6.0;
      return;
    }

    for (let tries = 0; tries < 14; tries++) {
      const [rx, ry] = clampToScreen(
        42 + Math.random() * Math.max(40, viewW - 84),
        42 + Math.random() * Math.max(40, viewH - 84)
      );
      if (!hitsClock(rx, ry, cr)) {
        cat.tx = rx; cat.ty = ry;
        cat.pendingGoal = null;
        cat.state = "walk";
        cat.timer = 6.5;
        return;
      }
    }
    cat.state = "sit";
    cat.timer = 2.0;
  }

  function getPeekCoords() {
    const s = cat.peekSide;
    const ease = 1 - Math.pow(1 - Math.max(0, Math.min(1, cat.peekProg)), 3);
    const depth = -24 + ease * 31;
    if (s === "left") return [depth, cat.peekPos];
    if (s === "right") return [viewW - depth, cat.peekPos];
    if (s === "top") return [cat.peekPos, depth];
    return [cat.peekPos, viewH - depth];
  }

  function exitPeekTo(tx, ty, nextState) {
    const cr = getClockRect();
    let [gx, gy] = [tx, ty];
    if (typeof gx !== "number" || typeof gy !== "number") {
      if (cat.peekSide === "left") { gx = 72; gy = cat.peekPos; }
      else if (cat.peekSide === "right") { gx = viewW - 72; gy = cat.peekPos; }
      else if (cat.peekSide === "top") { gx = cat.peekPos; gy = 76; }
      else { gx = cat.peekPos; gy = viewH - 86; }
    }
    [gx, gy] = pushOutOfClock(...clampToScreen(gx, gy), cr);
    queueJump(gx, gy, nextState || "happy", false, true);
  }

  function stepMove(dt, maxSpeed, allowOffscreen) {
    const dx = cat.tx - cat.x;
    const dy = cat.ty - cat.y;
    const dist = Math.hypot(dx, dy);
    if (dist < 8) {
      cat.vx *= 0.6; cat.vy *= 0.6;
      return true;
    }
    const slowFactor = dist < 50 ? Math.max(0.34, dist / 50) : 1;
    const desiredSpeed = maxSpeed * slowFactor;
    const ux = dx / dist, uy = dy / dist;

    const accel = Math.min(1, dt * 8.5);
    cat.vx += (ux * desiredSpeed - cat.vx) * accel;
    cat.vy += (uy * desiredSpeed - cat.vy) * accel;

    let nx = cat.x + cat.vx * dt;
    let ny = cat.y + cat.vy * dt;
    if (!allowOffscreen) [nx, ny] = clampToScreen(nx, ny);
    const moved = Math.hypot(nx - cat.x, ny - cat.y);
    cat.stridePhase += moved * 0.135;
    cat.pawDist += moved;
    if (!allowOffscreen && cat.pawDist >= 30) {
      cat.pawDist = 0;
      spawnParticle("pawprint", cat.x + (Math.random() - 0.5) * 6, cat.y + 24);
    }
    cat.x = nx; cat.y = ny;
    if (Math.abs(cat.vx) > 14) cat.facing = cat.vx >= 0 ? 1 : -1;
    return false;
  }

  function update(dt) {
    cat.animT += dt;
    cat.timer -= dt;
    const cr = getClockRect();

    cat.squishX += (1 - cat.squishX) * Math.min(1, dt * 12);
    cat.squishY += (1 - cat.squishY) * Math.min(1, dt * 12);

    if (cat.speech) {
      cat.speech.life += dt;
      if (cat.speech.life >= cat.speech.maxLife) cat.speech = null;
    }
    if (cat.emote) {
      cat.emote.life += dt;
      if (cat.emote.life >= cat.emote.maxLife) cat.emote = null;
    }

    // Natural eye tracking
    let lookTx = cat.x + cat.facing * 45, lookTy = cat.y;
    if (laser.active) { lookTx = laser.x; lookTy = laser.y; }
    else if (firefly.active) { lookTx = firefly.x; lookTy = firefly.y; }
    else if (ptr.down) { lookTx = ptr.x; lookTy = ptr.y; }
    else if (cr && (cat.state === "sit" || cat.state === "loaf")) { lookTx = cr.cx; lookTy = cr.cy; }
    const ldx = lookTx - cat.x, ldy = lookTy - cat.y;
    const ldist = Math.hypot(ldx, ldy) || 1;
    cat.lookX += ((ldx / ldist) * 2.2 - cat.lookX) * Math.min(1, dt * 9);
    cat.lookY += ((ldy / ldist) * 1.5 - cat.lookY) * Math.min(1, dt * 9);

    // Hold empty space >= 180ms -> red laser dot
    if (ptr.down && !ptr.grabbingCat && !laser.active && (performance.now() - ptr.downAt) >= 180) {
      laser.active = true;
      laser.x = ptr.x; laser.y = ptr.y;
      firefly.active = false;
      if (cat.perched) {
        const landY = cr ? Math.min(viewH - CAT_H * 0.55, cr.bottom + CAT_H * 0.55) : laser.y;
        queueJump(cat.x, landY, "chase_laser", false, true);
      } else if (cat.state !== "jump" && cat.state !== "wiggle") {
        cat.state = "chase_laser";
        showEmote("!", 0.7);
      }
    }

    // Minute-change reaction
    const tEl = document.getElementById("pcLockTime");
    const curClockText = tEl ? tEl.textContent : "";
    if (curClockText) {
      if (lastClockText && curClockText !== lastClockText) {
        if (cr) cat.facing = cr.cx >= cat.x ? 1 : -1;
        if (cat.perched && (cat.state === "perch_sit" || cat.state === "perch_loaf" || cat.state === "perch_sleep")) {
          cat.state = "startle";
          cat.timer = 0.42;
          showEmote("!", 0.9);
          nudgeEl(cat.perchKind === "date_top" ? "pcLockDate" : "pcLockTime", "cat-bounce");
        } else if (cat.state === "sit" || cat.state === "loaf" || cat.state === "groom" || cat.state === "sleep") {
          showEmote("?", 1.15);
        }
      }
      lastClockText = curClockText;
    }

    if (firefly.active) {
      firefly.t += dt;
      firefly.life += dt;
      const fx = firefly.cx + Math.sin(firefly.t * 2.2 + firefly.phase) * 46;
      const fy = firefly.cy + Math.cos(firefly.t * 1.7 + firefly.phase) * 28;
      const [cfx, cfy] = pushOutOfClock(...clampToScreen(fx, fy), cr);
      firefly.x = cfx; firefly.y = cfy;
      if (firefly.life >= firefly.maxLife) {
        firefly.active = false;
        if (cat.state === "chase_fly") { cat.state = "sit"; cat.timer = 1.4; }
      }
    }

    for (let i = particles.length - 1; i >= 0; i--) {
      const p = particles[i];
      p.life += dt;
      if (p.type === "zzz" || p.type === "heart") {
        p.x += (p.vx + Math.sin(p.life * 4 + p.phase) * 9) * dt;
        p.y += p.vy * dt;
      } else {
        p.x += p.vx * dt;
        p.y += p.vy * dt;
      }
      if (p.life >= p.maxLife) particles.splice(i, 1);
    }

    if (cat.state === "dangle") {
      cat.dangleSwing *= Math.pow(0.06, dt);
      return;
    }

    if (cat.perched && cr && cat.state !== "jump" && cat.state !== "wiggle") {
      const curP = cr.perches.find(p => p.kind === cat.perchKind) || cr.perches[0];
      if (curP) {
        cat.y = curP.y;
        cat.x = Math.max(curP.minX, Math.min(curP.maxX, cat.x));
      }
    }

    if (cat.state === "hide_walk") {
      const arrived = stepMove(dt, 118, true);
      if (arrived || cat.timer <= 0) {
        cat.vx = 0; cat.vy = 0;
        cat.state = "hide_wait";
        cat.timer = 0.55 + Math.random() * 0.65;
      }
      return;
    }

    if (cat.state === "hide_wait") {
      if (cat.timer <= 0) {
        // Optionally surprise-switch to the opposite side edge!
        if (Math.random() < 0.35) {
          if (cat.peekSide === "left") cat.peekSide = "right";
          else if (cat.peekSide === "right") cat.peekSide = "left";
        }
        cat.peekProg = 0;
        cat.state = "peek";
        cat.timer = 2.6 + Math.random() * 1.8;
        if (Math.random() < 0.45) showSpeech("psst...", 1.3);
        else showEmote("?", 1.1);
      }
      return;
    }

    if (cat.state === "peek") {
      cat.peekProg = Math.min(1, cat.peekProg + dt * 2.4);
      const [px, py] = getPeekCoords();
      cat.x = px; cat.y = py;
      if (cat.timer <= 0) {
        exitPeekTo(null, null, "happy");
      }
      return;
    }

    if (cat.state === "land" || cat.state === "startle" || cat.state === "happy" || cat.state === "purr" || cat.state === "wave" || cat.state === "meow") {
      if (cat.timer <= 0) {
        cat.state = cat.perched ? "perch_sit" : "sit";
        cat.timer = 1.5 + Math.random() * 1.6;
      }
      return;
    }

    if (cat.state === "yawn") {
      if (cat.timer <= 0) {
        cat.state = cat._afterYawn || "sleep";
        cat._afterYawn = null;
        cat.timer = 4.6 + Math.random() * 4.4;
      }
      return;
    }

    if (cat.state === "stretch") {
      if (cat.timer <= 0) pickNextAction();
      return;
    }

    if (cat.state === "wiggle") {
      if (cat.timer <= 0) launchQueuedJump();
      return;
    }

    if (cat.state === "jump") {
      cat.jumpT += dt / cat.jumpDur;
      const t = Math.min(1, cat.jumpT);
      const ease = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      const arc = Math.sin(t * Math.PI) * 46;
      cat.x = cat.jumpStart.x + (cat.jumpEnd.x - cat.jumpStart.x) * ease;
      cat.y = cat.jumpStart.y + (cat.jumpEnd.y - cat.jumpStart.y) * ease - arc;
      if (t >= 1) {
        cat.x = cat.jumpEnd.x;
        cat.y = cat.jumpEnd.y;
        cat.vx = 0; cat.vy = 0;
        cat.squishX = 1.18; cat.squishY = 0.84;
        cat.state = cat._afterJump || "sit";
        cat.timer = 1.8 + Math.random() * 2.4;
        if (cat.perched) {
          nudgeEl(cat.perchKind === "date_top" ? "pcLockDate" : "pcLockTime", "cat-bounce");
        }
      }
      return;
    }

    if (cat.state === "chase_laser") {
      if (!laser.active) {
        if (cr && hitsClock(cat.x, cat.y, cr)) {
          const [cx, cy] = pushOutOfClock(...clampToScreen(cat.x, cat.y), cr);
          cat.tx = cx; cat.ty = cy;
          cat.state = "walk";
          cat.timer = 2.5;
        } else {
          cat.state = "sit";
          cat.timer = 1.2 + Math.random() * 1.4;
        }
        return;
      }
      const [lx, ly] = clampToScreen(laser.x, laser.y);
      cat.tx = lx; cat.ty = ly;
      const dist = Math.hypot(lx - cat.x, ly - cat.y);
      cat.facing = lx >= cat.x ? 1 : -1;
      if (dist < 26) {
        cat.vx *= 0.5; cat.vy *= 0.5;
        if (Math.floor(cat.animT * 5) !== Math.floor((cat.animT - dt) * 5)) {
          spawnParticle("spark", lx, ly);
        }
      } else {
        stepMove(dt, 200);
      }
      return;
    }

    if (cat.state === "chase_fly") {
      if (!firefly.active || cat.timer <= 0) {
        firefly.active = false;
        cat.state = "sit";
        cat.timer = 1.5;
        return;
      }
      cat.tx = firefly.x; cat.ty = firefly.y;
      if (Math.hypot(firefly.x - cat.x, firefly.y - cat.y) < 30) {
        for (let k = 0; k < 7; k++) spawnParticle("spark", firefly.x, firefly.y);
        firefly.active = false;
        showSpeech("gotcha!", 1.3);
        cat.squishX = 0.88; cat.squishY = 1.14;
        cat.state = "happy";
        cat.timer = 0.9;
        return;
      }
      stepMove(dt, 128);
      return;
    }

    if (cat.state === "perch_walk") {
      const dx = cat.tx - cat.x;
      if (Math.abs(dx) < 5 || cat.timer <= 0) {
        cat.vx = 0;
        cat.state = "perch_sit";
        cat.timer = 1.6 + Math.random() * 2.2;
      } else {
        const slow = Math.abs(dx) < 34 ? Math.max(0.35, Math.abs(dx) / 34) : 1;
        const spd = 56 * slow;
        cat.facing = dx >= 0 ? 1 : -1;
        const step = Math.sign(dx) * Math.min(Math.abs(dx), spd * dt);
        cat.x += step;
        cat.stridePhase += Math.abs(step) * 0.135;
      }
      return;
    }

    if (cat.state === "walk") {
      const maxSpd = cat._running ? 172 : 76;
      const arrived = stepMove(dt, maxSpd);
      if (arrived || cat.timer <= 0) {
        cat._running = false;
        cat.vx = 0; cat.vy = 0;
        const goal = cat.pendingGoal;
        cat.pendingGoal = null;
        if (goal === "perch" && canPerchAbove(cr)) {
          const tp = cat.pendingPerch || pickPerch(cr, cat.x);
          cat.pendingPerch = null;
          if (tp) {
            cat.perchKind = tp.kind;
            queueJump(tp.x, tp.y, "perch_sit", true);
          } else {
            cat.state = "sit"; cat.timer = 1.6;
          }
        } else if (goal === "scratch_l" || goal === "scratch_r") {
          cat.facing = goal === "scratch_l" ? 1 : -1;
          cat.scratchTarget = "time";
          cat.state = "scratch";
          cat.timer = 1.8 + Math.random() * 1.2;
        } else {
          cat.state = "sit";
          cat.timer = 1.6 + Math.random() * 2.4;
        }
      }
      return;
    }

    if (cat.state === "scratch") {
      if (Math.floor(cat.animT * 5) !== Math.floor((cat.animT - dt) * 5)) {
        spawnParticle("spark", cat.x + cat.facing * 26, cat.y - 2);
      }
      if (Math.floor(cat.animT * 2.6) !== Math.floor((cat.animT - dt) * 2.6)) {
        const targetId = cat.scratchTarget === "date" ? "pcLockDate" : "pcLockTime";
        nudgeEl(targetId, cat.facing > 0 ? "cat-nudge-r" : "cat-nudge-l");
      }
      if (cat.timer <= 0) {
        cat.scratchTarget = null;
        cat.state = cat.perched ? "perch_sit" : "sit";
        cat.timer = 1.4 + Math.random() * 1.6;
      }
      return;
    }

    if (cat.state === "sleep" || cat.state === "perch_sleep") {
      if (Math.floor(cat.animT * 0.8) !== Math.floor((cat.animT - dt) * 0.8)) {
        spawnParticle("zzz", cat.x + 15, cat.y - 16, Math.random() < 0.5 ? "z" : "Z");
      }
      if (cat.timer <= 0) {
        cat.state = "stretch";
        cat.timer = 1.2;
        showEmote("note", 1.0);
      }
      return;
    }

    if (cat.timer <= 0) pickNextAction();
  }

  // =========================================================================
  // KAWAII 2D VECTOR FELINE ILLUSTRATOR (Unified Organic Silhouettes)
  // =========================================================================
  function sf(fill, stroke, lw) {
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = lw || 2.5; ctx.stroke(); }
  }

  // Soft S-curved fluffy feline tail with rounded tip & white dip
  function drawFluffyTail(coat, bx, by, sway, mode) {
    ctx.save();
    ctx.translate(bx, by);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    let c1x, c1y, c2x, c2y, tx, ty;
    if (mode === "wrap") {
      c1x = 16; c1y = 6; c2x = 22; c2y = -6; tx = 13; ty = -10 + Math.sin(sway) * 2;
    } else if (mode === "high") {
      // Classic happy '?' upright cat tail while walking
      const w = Math.sin(sway) * 5;
      c1x = -10; c1y = -4; c2x = -16 + w * 0.5; c2y = -22; tx = -6 + w; ty = -25;
    } else if (mode === "twitch") {
      const w = Math.sin(sway) * 8;
      c1x = -12; c1y = 2; c2x = -20; c2y = -8 + w * 0.4; tx = -14 + w; ty = -14;
    } else {
      // Lazy side curl with flicking tip
      const w = Math.sin(sway) * 5;
      c1x = 15; c1y = 3; c2x = 22; c2y = -11; tx = 15 + w; ty = -17 + Math.cos(sway) * 2.5;
    }

    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.bezierCurveTo(c1x, c1y, c2x, c2y, tx, ty);
    ctx.strokeStyle = coat.outline;
    ctx.lineWidth = 11.2;
    ctx.stroke();

    ctx.strokeStyle = coat.fur;
    ctx.lineWidth = 6.6;
    ctx.stroke();

    // Soft white tail tip
    ctx.beginPath();
    ctx.arc(tx, ty, 3.2, 0, Math.PI * 2);
    ctx.fillStyle = coat.belly;
    ctx.fill();

    // Cute tabby ring on tail
    if (coat.isTabby && mode !== "wrap") {
      const mx = (c1x + c2x + tx) / 3;
      const my = (c1y + c2y + ty) / 3;
      ctx.beginPath();
      ctx.arc(mx, my, 2.3, 0, Math.PI * 2);
      ctx.fillStyle = coat.stripe;
      ctx.fill();
    }
    ctx.restore();
  }

  // Cute organic feline paw (soft rounded mitten + 3 subtle toe curves, optional pink paw bean!)
  function drawMittenPaw(coat, px, py, rot, showBean) {
    ctx.save();
    ctx.translate(px, py);
    if (rot) ctx.rotate(rot);
    ctx.beginPath();
    ctx.ellipse(0, 0, 5.2, 4.0, 0, 0, Math.PI * 2);
    sf(coat.belly, coat.outline, 2.2);
    if (showBean) {
      ctx.fillStyle = coat.blush;
      ctx.beginPath();
      ctx.arc(0, 0.6, 1.8, 0, Math.PI * 2);
      ctx.arc(-2.1, -1.3, 0.85, 0, Math.PI * 2);
      ctx.arc(0, -1.9, 0.85, 0, Math.PI * 2);
      ctx.arc(2.1, -1.3, 0.85, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.strokeStyle = coat.outline;
      ctx.lineWidth = 1.2;
      ctx.lineCap = "round";
      ctx.beginPath();
      ctx.moveTo(-1.3, 1.8); ctx.lineTo(-1.3, 3.5);
      ctx.moveTo(1.3, 1.8); ctx.lineTo(1.3, 3.5);
      ctx.stroke();
    }
    ctx.restore();
  }

  // Graceful tapered feline leg (wider soft thigh/shoulder tapering to a white sock paw)
  function drawCatLeg(coat, hx, hy, len, ang, isFar, showBean) {
    ctx.save();
    ctx.translate(hx, hy);
    ctx.rotate(ang || 0);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    const topW = 5.2, botW = 3.8;
    ctx.beginPath();
    ctx.moveTo(-topW, -1);
    ctx.quadraticCurveTo(-topW * 0.95, len * 0.55, -botW, len - 2);
    ctx.quadraticCurveTo(0, len + 3.2, botW, len - 2);
    ctx.quadraticCurveTo(topW * 0.95, len * 0.55, topW, -1);
    ctx.closePath();

    // Fill fur
    ctx.fillStyle = isFar ? coat.shade : coat.fur;
    ctx.fill();

    // White sock at bottom 36%
    ctx.save();
    ctx.clip();
    ctx.fillStyle = coat.belly;
    ctx.fillRect(-topW - 2, len * 0.62, topW * 2 + 4, len * 0.6);
    ctx.restore();

    // Crisp outline (open slightly at top if near-side so it blends softly into body)
    ctx.beginPath();
    ctx.moveTo(-topW, 1);
    ctx.quadraticCurveTo(-topW * 0.95, len * 0.55, -botW, len - 2);
    ctx.quadraticCurveTo(0, len + 3.2, botW, len - 2);
    ctx.quadraticCurveTo(topW * 0.95, len * 0.55, topW, 1);
    ctx.strokeStyle = coat.outline;
    ctx.lineWidth = 2.3;
    ctx.stroke();

    if (showBean) {
      ctx.fillStyle = coat.blush;
      ctx.beginPath();
      ctx.arc(0, len - 1.2, 1.7, 0, Math.PI * 2);
      ctx.fill();
    } else {
      ctx.strokeStyle = coat.outline;
      ctx.lineWidth = 1.2;
      ctx.beginPath();
      ctx.moveTo(-1.1, len - 0.8); ctx.lineTo(-1.1, len + 0.9);
      ctx.moveTo(1.1, len - 0.8); ctx.lineTo(1.1, len + 0.9);
      ctx.stroke();
    }
    ctx.restore();
  }

  // UNIFIED KAWAII CAT HEAD: ears flow organically out of the mochi-soft head silhouette!
  function drawKawaiiHead(coat, hx, hy, tilt, mood, isBlink) {
    ctx.save();
    ctx.translate(hx, hy);
    ctx.rotate(tilt || 0);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";

    const earDrop = (mood === "wiggle" || mood === "crouch") ? 2.5 : 0;

    // 1. Unified single-path head + organic flowing ears (NO pasted triangles!)
    ctx.beginPath();
    ctx.moveTo(-8, -14);
    // Left ear flowing smoothly up from crown
    ctx.quadraticCurveTo(-15, -26 + earDrop, -18.5, -21 + earDrop);
    ctx.quadraticCurveTo(-20.5, -15, -19.5, -6);
    // Soft mochi left cheek
    ctx.bezierCurveTo(-22.5, 2, -20, 12.5, -10.5, 14.8);
    // Chin
    ctx.quadraticCurveTo(0, 16.4, 10.5, 14.8);
    // Soft mochi right cheek
    ctx.bezierCurveTo(20, 12.5, 22.5, 2, 19.5, -6);
    // Right ear flowing smoothly up
    ctx.quadraticCurveTo(20.5, -15, 18.5, -21 + earDrop);
    ctx.quadraticCurveTo(15, -26 + earDrop, 8, -14);
    // Crown curve between ears
    ctx.quadraticCurveTo(0, -15.8, -8, -14);
    ctx.closePath();
    sf(coat.fur, coat.outline, 2.5);

    // 2. Soft inner ear blush triangles (nestled gently inside ears)
    ctx.fillStyle = coat.earIn;
    ctx.beginPath();
    ctx.moveTo(-11, -13.5);
    ctx.quadraticCurveTo(-15, -20.5 + earDrop, -16.8, -17.5 + earDrop);
    ctx.quadraticCurveTo(-17.8, -13.5, -16.5, -9.5);
    ctx.closePath();
    ctx.fill();

    ctx.beginPath();
    ctx.moveTo(11, -13.5);
    ctx.quadraticCurveTo(15, -20.5 + earDrop, 16.8, -17.5 + earDrop);
    ctx.quadraticCurveTo(17.8, -13.5, 16.5, -9.5);
    ctx.closePath();
    ctx.fill();

    // 3. Tuxedo white cheek-muzzle mask OR soft cream chin highlight
    if (coat.isTux) {
      ctx.fillStyle = coat.belly;
      ctx.beginPath();
      ctx.moveTo(0, 1.5);
      ctx.quadraticCurveTo(-6, 4.5, -13.5, 7);
      ctx.quadraticCurveTo(-12, 14.5, 0, 14.8);
      ctx.quadraticCurveTo(12, 14.5, 13.5, 7);
      ctx.quadraticCurveTo(6, 4.5, 0, 1.5);
      ctx.closePath();
      ctx.fill();
    } else if (coat.isTabby) {
      // Soft cream lower muzzle blush
      ctx.fillStyle = coat.belly;
      ctx.globalAlpha = 0.85;
      ctx.beginPath();
      ctx.ellipse(0, 9.2, 8.8, 4.8, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
    }

    // 4. Tabby forehead 3 soft stripes + tiny cheek marks
    if (coat.isTabby) {
      ctx.strokeStyle = coat.stripe;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.moveTo(0, -14.2); ctx.lineTo(0, -8.5);
      ctx.moveTo(-4.8, -13.2); ctx.lineTo(-4.0, -9.0);
      ctx.moveTo(4.8, -13.2); ctx.lineTo(4.0, -9.0);
      ctx.stroke();
      ctx.lineWidth = 1.6;
      ctx.beginPath();
      ctx.moveTo(-18.5, 1.2); ctx.lineTo(-14.8, 1.8);
      ctx.moveTo(18.5, 1.2); ctx.lineTo(14.8, 1.8);
      ctx.stroke();
    }

    // 5. Soft rosy oval cheek blushes (placed low & wide!)
    ctx.fillStyle = coat.blush;
    ctx.globalAlpha = 0.55;
    ctx.beginPath();
    ctx.ellipse(-13.2, 7.0, 3.6, 2.0, 0, 0, Math.PI * 2);
    ctx.ellipse(13.2, 7.0, 3.6, 2.0, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.globalAlpha = 1;

    // 6. KAWAII WIDE-SET LOW EYES (Golden ratio: eyes at y=2.5, wide at ±9.0!)
    const eyeY = 2.4;
    if (mood === "sleep" || mood === "yawn") {
      ctx.strokeStyle = coat.outline;
      ctx.lineWidth = 2.2;
      ctx.beginPath();
      ctx.arc(-8.8, eyeY + 0.5, 3.4, 0.12 * Math.PI, 0.88 * Math.PI);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(8.8, eyeY + 0.5, 3.4, 0.12 * Math.PI, 0.88 * Math.PI);
      ctx.stroke();
    } else if (mood === "happy" || mood === "purr" || mood === "knead" || mood === "groom" || mood === "stretch") {
      // Adorable happy curved ^ ^ eyes
      ctx.strokeStyle = coat.outline;
      ctx.lineWidth = 2.3;
      ctx.beginPath();
      ctx.arc(-8.8, eyeY + 2.2, 3.6, 1.15 * Math.PI, 1.85 * Math.PI);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(8.8, eyeY + 2.2, 3.6, 1.15 * Math.PI, 1.85 * Math.PI);
      ctx.stroke();
    } else if (isBlink) {
      ctx.strokeStyle = coat.outline;
      ctx.lineWidth = 2.1;
      ctx.beginPath();
      ctx.moveTo(-12, eyeY + 0.8); ctx.lineTo(-5.6, eyeY + 0.8);
      ctx.moveTo(5.6, eyeY + 0.8); ctx.lineTo(12, eyeY + 0.8);
      ctx.stroke();
    } else {
      // Big glossy kawaii cat eyes with subtle iris crescent + dual white sparkles!
      const dilated = (mood === "wiggle" || mood === "startle" || mood === "peek" || mood === "dangle" || mood === "chase_laser");
      const er = dilated ? 4.8 : 4.2;
      const ox = Math.max(-1.4, Math.min(1.4, cat.lookX * 0.6));
      const oy = Math.max(-1.0, Math.min(1.0, cat.lookY * 0.6));
      for (const ex of [-8.8, 8.8]) {
        if (coat.eyeGlow) {
          ctx.fillStyle = coat.eyeGlow;
          ctx.beginPath();
          ctx.arc(ex + ox, eyeY + oy, er + 2.2, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.fillStyle = coat.eye;
        ctx.beginPath();
        ctx.arc(ex + ox, eyeY + oy, er, 0, Math.PI * 2);
        ctx.fill();
        // Warm lower iris tint
        ctx.fillStyle = coat.iris;
        ctx.beginPath();
        ctx.arc(ex + ox, eyeY + oy + 1.4, er * 0.56, 0.1 * Math.PI, 0.9 * Math.PI);
        ctx.fill();
        // Large upper-left sparkle
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.arc(ex + ox - 1.5, eyeY + oy - 1.5, 1.75, 0, Math.PI * 2);
        ctx.fill();
        // Tiny lower-right sparkle
        ctx.beginPath();
        ctx.arc(ex + ox + 1.5, eyeY + oy + 1.4, 0.85, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // 7. Tiny pink button nose RIGHT BETWEEN the lower half of the eyes!
    ctx.fillStyle = coat.nose;
    ctx.beginPath();
    ctx.moveTo(-1.8, 4.4);
    ctx.lineTo(1.8, 4.4);
    ctx.quadraticCurveTo(0, 6.7, -1.8, 4.4);
    ctx.fill();

    // 8. Adorable petite 'ω' cat mouth right under nose (or open pink mouth for meow/yawn)
    ctx.strokeStyle = coat.outline;
    ctx.lineWidth = 1.75;
    if (mood === "yawn" || mood === "meow") {
      ctx.beginPath();
      ctx.ellipse(0, 9.2, mood === "yawn" ? 3.5 : 2.5, mood === "yawn" ? 4.0 : 2.8, 0, 0, Math.PI * 2);
      sf("#f472b6", coat.outline, 1.7);
    } else {
      ctx.beginPath();
      ctx.moveTo(-3.4, 8.0);
      ctx.quadraticCurveTo(-1.7, 9.9, 0, 7.6);
      ctx.quadraticCurveTo(1.7, 9.9, 3.4, 8.0);
      ctx.stroke();
    }

    // 9. Delicate slightly-curved cat whiskers
    ctx.strokeStyle = coat.outline;
    ctx.lineWidth = 1.35;
    ctx.globalAlpha = 0.72;
    ctx.beginPath();
    ctx.moveTo(-17.5, 4.2); ctx.quadraticCurveTo(-21, 3.4, -24.5, 3.0);
    ctx.moveTo(-17.5, 7.0); ctx.quadraticCurveTo(-21, 7.3, -24, 8.2);
    ctx.moveTo(17.5, 4.2); ctx.quadraticCurveTo(21, 3.4, 24.5, 3.0);
    ctx.moveTo(17.5, 7.0); ctx.quadraticCurveTo(21, 7.3, 24, 8.2);
    ctx.stroke();
    ctx.globalAlpha = 1;

    ctx.restore();
  }

  function drawKawaiiCat(cx, cy) {
    const coat = getCoat(skin);
    const st = cat.state;
    const t = cat.animT;
    const isBlink = (t % 4.3) > 4.14;
    const breath = Math.sin(t * 2.6) * 0.028;

    // 0. HIDDEN OFF-SCREEN (suspense pause before peeking!)
    if (st === "hide_wait") return;

    // 1. PEEKING from left, right, bottom, or top screen edge!
    if (st === "peek") {
      const [px, py] = getPeekCoords();
      const rot = cat.peekSide === "left" ? Math.PI * 0.5
        : (cat.peekSide === "right" ? -Math.PI * 0.5
        : (cat.peekSide === "top" ? Math.PI : 0));
      ctx.save();
      ctx.translate(px, py);
      ctx.rotate(rot);
      drawKawaiiHead(coat, 0, 2, Math.sin(t * 2.2) * 0.04, "peek", isBlink);
      drawMittenPaw(coat, -14, 5, -0.18, false);
      drawMittenPaw(coat, 14, 5, 0.18, false);
      ctx.restore();
      return;
    }

    // 2. CURLED SLEEPING CINNAMON-ROLL
    if (st === "sleep" || st === "perch_sleep") {
      ctx.save();
      ctx.translate(cx, cy + 12);
      ctx.scale(1 + breath, 1 - breath * 0.9);
      drawFluffyTail(coat, 14, 4, t * 1.1, "wrap");
      ctx.beginPath();
      ctx.ellipse(2, 2, 22, 13.5, 0, 0, Math.PI * 2);
      sf(coat.fur, coat.outline, 2.5);
      if (coat.isTabby) {
        ctx.strokeStyle = coat.stripe;
        ctx.lineWidth = 2.4;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(5, -9.5); ctx.lineTo(7, -3);
        ctx.moveTo(12, -7.5); ctx.lineTo(13, -1.5);
        ctx.stroke();
      }
      drawKawaiiHead(coat, -8, -4, -0.12, "sleep", false);
      drawMittenPaw(coat, -14, 10.5, 0.1, false);
      ctx.restore();
      return;
    }

    // 3. COZY CAT LOAF
    if (st === "loaf" || st === "perch_loaf") {
      ctx.save();
      ctx.translate(cx, cy + 8);
      ctx.scale(cat.squishX * (1 + breath), cat.squishY * (1 - breath));
      drawFluffyTail(coat, 16, 9, t * 1.8, "wrap");
      // Soft rounded bread-loaf torso
      ctx.beginPath();
      ctx.moveTo(-20, 12);
      ctx.bezierCurveTo(-22, -4, -12, -10, 0, -10);
      ctx.bezierCurveTo(12, -10, 22, -4, 20, 12);
      ctx.quadraticCurveTo(0, 17.5, -20, 12);
      ctx.closePath();
      sf(coat.fur, coat.outline, 2.5);
      // White fluffy chest
      ctx.beginPath();
      ctx.ellipse(0, 9, 9, 6.5, 0, 0, Math.PI * 2);
      ctx.fillStyle = coat.belly;
      ctx.fill();
      drawMittenPaw(coat, -8, 14.5, 0.12, false);
      drawMittenPaw(coat, 8, 14.5, -0.12, false);
      drawKawaiiHead(coat, 0, -11, Math.sin(t * 1.3) * 0.03, "sit", isBlink);
      ctx.restore();
      return;
    }

    // 4. LIQUID-CAT DANGLE (picked up by user!)
    if (st === "dangle") {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(Math.max(-0.42, Math.min(0.42, cat.dangleSwing)));
      drawFluffyTail(coat, 9, 25, t * 8, "idle");
      // Long liquid stretched cat torso
      ctx.beginPath();
      ctx.roundRect(-12, -4, 24, 34, 12);
      sf(coat.fur, coat.outline, 2.5);
      ctx.beginPath();
      ctx.ellipse(0, 13, 7.5, 13, 0, 0, Math.PI * 2);
      ctx.fillStyle = coat.belly;
      ctx.fill();
      const sw = Math.sin(t * 10) * 0.2;
      drawCatLeg(coat, -9.5, 2, 16, 0.25 + sw, false, true);
      drawCatLeg(coat, 9.5, 2, 16, -0.25 + sw, false, true);
      drawCatLeg(coat, -6.5, 26, 17, 0.12 + sw, true, true);
      drawCatLeg(coat, 6.5, 26, 17, -0.12 + sw, true, true);
      drawKawaiiHead(coat, 0, -14, -cat.dangleSwing * 0.35, "dangle", false);
      ctx.restore();
      return;
    }

    // 5. REAL FELINE YOGA STRETCH (butt high, front paws extended far forward!)
    if (st === "stretch") {
      ctx.save();
      ctx.translate(cx, cy + 4);
      ctx.scale(cat.facing, 1);
      drawFluffyTail(coat, -18, -5, t * 4, "high");
      drawCatLeg(coat, -14, 4, 17, 0.1, true, false);
      // Graceful scooped cat spine
      ctx.beginPath();
      ctx.moveTo(-18, -4);
      ctx.bezierCurveTo(-10, -12, 2, 0, 14, 6);
      ctx.quadraticCurveTo(10, 15, -13, 12);
      ctx.closePath();
      sf(coat.fur, coat.outline, 2.5);
      drawCatLeg(coat, -10, 5, 17, 0.02, false, false);
      drawCatLeg(coat, 13, 10, 18, -1.28, false, false);
      drawKawaiiHead(coat, 14, -2, 0.14, "stretch", false);
      ctx.restore();
      return;
    }

    // 6. REAL CAT BUTT-WIGGLE BEFORE POUNCE (front low, butt high wiggling!)
    if (st === "wiggle") {
      const wig = Math.sin(t * 34) * 2.8;
      ctx.save();
      ctx.translate(cx, cy + 6);
      ctx.scale(cat.facing, 1);
      drawFluffyTail(coat, -18, 0 + wig * 0.5, t * 18, "twitch");
      drawCatLeg(coat, -12, 6 + wig * 0.3, 14, 0.25, true, false);
      ctx.beginPath();
      ctx.moveTo(-19, -2 + wig * 0.3);
      ctx.bezierCurveTo(-10, -10 + wig * 0.3, 4, -2, 15, 5);
      ctx.quadraticCurveTo(10, 15, -14, 13);
      ctx.closePath();
      sf(coat.fur, coat.outline, 2.5);
      drawCatLeg(coat, -8, 7 + wig * 0.3, 14, 0.18, false, false);
      drawCatLeg(coat, 11, 9, 12, -0.5, false, false);
      drawKawaiiHead(coat, 14, -2, 0.06, "wiggle", false);
      ctx.restore();
      return;
    }

    // 7. SIDE-VIEW FELINE TROT / JUMP / SCRATCH (organic bean body + graceful striding legs + upright '?' tail!)
    const isMoving = st === "walk" || st === "hide_walk" || st === "perch_walk" || st === "chase_laser" || st === "chase_fly";
    if (isMoving || st === "jump" || st === "scratch") {
      const bob = isMoving ? -Math.abs(Math.sin(cat.stridePhase * Math.PI * 0.5)) * 3.0 : 0;
      const swing = isMoving ? Math.sin(cat.stridePhase * Math.PI * 0.5) * 0.50 : 0;
      const legLen = st === "jump" ? 17 : 16;

      ctx.save();
      ctx.translate(cx, cy + 1 + bob);
      ctx.scale(cat.facing * (st === "jump" ? 0.94 : cat.squishX), st === "jump" ? 1.08 : cat.squishY);

      // Happy upright '?' cat tail
      drawFluffyTail(coat, -16, 1, t * (st === "chase_laser" ? 10 : 4.5), st === "chase_laser" ? "twitch" : "high");

      // Far-side legs (darker shade for clean 3D depth)
      drawCatLeg(coat, -11, 9, legLen, st === "jump" ? 0.72 : -swing, true, false);
      drawCatLeg(coat, 8, 9, legLen, st === "jump" ? -0.78 : swing, true, false);

      // Organic feline bean torso (smooth chest + soft curved spine + tucked belly)
      ctx.beginPath();
      ctx.moveTo(-16, 2);
      ctx.bezierCurveTo(-16, -8, -4, -9, 10, -5);
      ctx.bezierCurveTo(18, -2, 18, 10, 10, 14);
      ctx.bezierCurveTo(0, 16.5, -12, 15.5, -16, 10);
      ctx.closePath();
      sf(coat.fur, coat.outline, 2.5);

      // Soft cream tummy
      ctx.beginPath();
      ctx.ellipse(1, 11.5, 10.5, 4.2, 0, 0, Math.PI * 2);
      ctx.fillStyle = coat.belly;
      ctx.fill();

      // Back tabby stripes
      if (coat.isTabby) {
        ctx.strokeStyle = coat.stripe;
        ctx.lineWidth = 2.3;
        ctx.lineCap = "round";
        ctx.beginPath();
        ctx.moveTo(-7, -7); ctx.lineTo(-6, -1);
        ctx.moveTo(-1, -7.5); ctx.lineTo(0, -1.5);
        ctx.stroke();
      }

      // Near-side legs (graceful stride, or swiping paw when scratching/laser!)
      drawCatLeg(coat, -7, 9, legLen, st === "jump" ? 0.56 : swing, false, false);
      if (st === "scratch" || (st === "chase_laser" && Math.hypot(cat.tx - cat.x, cat.ty - cat.y) < 28)) {
        const swipe = Math.sin(t * 22) * 0.35;
        drawCatLeg(coat, 13, 5, 16, -1.25 + swipe, false, true);
      } else {
        drawCatLeg(coat, 11, 9, legLen, st === "jump" ? -0.88 : -swing, false, false);
      }

      drawKawaiiHead(coat, 12, -10, st === "jump" ? -0.1 : 0.04, st === "chase_laser" ? "chase_laser" : "sit", isBlink);
      ctx.restore();
      return;
    }

    // 8. CLASSIC CUTE SITTING CAT (sit, perch_sit, purr, knead, groom, yawn, wave, meow, startle, happy, land)
    const purrVib = st === "purr" ? Math.sin(t * 42) * 1.0 : 0;
    const hopY = (st === "startle" || st === "happy")
      ? -Math.abs(Math.sin(t * (st === "startle" ? 10 : 8))) * (st === "startle" ? 16 : 9)
      : 0;

    ctx.save();
    ctx.translate(cx + purrVib, cy + 2 + hopY);
    ctx.scale(cat.squishX * (1 + breath), cat.squishY * (1 - breath));

    // Tail curving gracefully around the side
    drawFluffyTail(coat, 13, 14, t * (st === "purr" || st === "happy" ? 6.5 : 2.5), "idle");

    // Soft teardrop feline sitting body (narrower shoulders, plump rounded haunches!)
    ctx.beginPath();
    ctx.moveTo(-11, -3);
    ctx.bezierCurveTo(-18, 6, -19, 20, -10, 22);
    ctx.quadraticCurveTo(0, 24.5, 10, 22);
    ctx.bezierCurveTo(19, 20, 18, 6, 11, -3);
    ctx.closePath();
    sf(coat.fur, coat.outline, 2.5);

    // Warm cream chest fluff bib
    ctx.beginPath();
    ctx.ellipse(0, 10, 8.8, 10.5, 0, 0, Math.PI * 2);
    ctx.fillStyle = coat.belly;
    ctx.fill();

    // Cute tucked hind paws peeking at bottom sides
    drawMittenPaw(coat, -13, 21.5, 0.22, false);
    drawMittenPaw(coat, 13, 21.5, -0.22, false);

    // Graceful slender front legs planted neatly together
    if (st === "knead") {
      const k1 = Math.sin(t * 10) * 2.8;
      drawCatLeg(coat, -5.8, 8 + k1, 15.5, 0.05, false, false);
      drawCatLeg(coat, 5.8, 8 - k1, 15.5, -0.05, false, false);
    } else if (st === "wave") {
      drawCatLeg(coat, -5.8, 8, 16, 0.04, false, false);
      const wv = Math.sin(t * 14) * 0.26;
      drawCatLeg(coat, 10, 5, 15, -2.35 + wv, false, true);
    } else if (st === "groom") {
      drawCatLeg(coat, -5.8, 8, 16, 0.04, false, false);
      const gr = Math.sin(t * 10) * 0.22;
      drawCatLeg(coat, 7.5, 7, 14, -2.65 + gr, false, true);
    } else {
      drawCatLeg(coat, -5.8, 8, 16, 0.04, false, false);
      drawCatLeg(coat, 5.8, 8, 16, -0.04, false, false);
    }

    const headTilt = st === "groom" ? 0.14 : (st === "purr" || st === "happy" ? Math.sin(t * 5) * 0.08 : Math.sin(t * 1.4) * 0.03);
    drawKawaiiHead(coat, 0, -11, headTilt, st, isBlink);
    ctx.restore();
  }

  function drawHeart(x, y, size, color) {
    ctx.save();
    ctx.translate(x, y);
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(0, size * 0.35);
    ctx.bezierCurveTo(-size, -size * 0.35, -size * 0.55, -size * 1.1, 0, -size * 0.45);
    ctx.bezierCurveTo(size * 0.55, -size * 1.1, size, -size * 0.35, 0, size * 0.35);
    ctx.fill();
    ctx.restore();
  }

  function drawSpeechBubble(x, y, text, alpha) {
    ctx.save();
    ctx.globalAlpha = alpha;
    ctx.font = "800 11px -apple-system, BlinkMacSystemFont, 'SF Pro Rounded', sans-serif";
    const tw = ctx.measureText(text).width;
    const bw = Math.max(40, tw + 16), bh = 22;
    const bx = Math.max(10, Math.min(viewW - bw - 10, x - bw * 0.5));
    const by = Math.max(10, y - bh);

    ctx.beginPath();
    ctx.roundRect(bx, by, bw, bh, 11);
    sf("#fffdf6", "#2b1d1a", 2.2);

    ctx.fillStyle = "#2b1d1a";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, bx + bw * 0.5, by + bh * 0.52);
    ctx.restore();
  }

  function draw() {
    if (!ctx) return;
    ctx.clearRect(0, 0, viewW, viewH);

    const ac = (getComputedStyle(document.documentElement).getPropertyValue("--red") || "#c8ff2e").trim() || "#c8ff2e";

    for (const p of particles) {
      const a = Math.max(0, 1 - p.life / p.maxLife);
      ctx.save();
      ctx.globalAlpha = a;
      if (p.type === "pawprint") {
        ctx.globalAlpha = a * 0.18;
        ctx.fillStyle = "#e2e8f0";
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.4, 0, Math.PI * 2);
        ctx.arc(p.x - 2.6, p.y - 2.8, 1.2, 0, Math.PI * 2);
        ctx.arc(p.x + 2.6, p.y - 2.8, 1.2, 0, Math.PI * 2);
        ctx.fill();
      } else if (p.type === "heart") {
        drawHeart(p.x, p.y, 6.5, "#fb7185");
      } else if (p.type === "paw") {
        ctx.strokeStyle = ac;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(p.x, p.y, 7 + (p.life / p.maxLife) * 18, 0, Math.PI * 2);
        ctx.stroke();
      } else if (p.type === "zzz") {
        ctx.fillStyle = "#94a3b8";
        ctx.font = "900 13px -apple-system, sans-serif";
        ctx.fillText(p.txt || "z", p.x, p.y);
      } else if (p.type === "spark") {
        ctx.fillStyle = ac;
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    if (firefly.active) {
      const glow = 0.55 + 0.45 * Math.sin(firefly.t * 10);
      ctx.save();
      ctx.globalAlpha = 0.3 * glow;
      ctx.fillStyle = "#fef08a";
      ctx.beginPath();
      ctx.arc(firefly.x, firefly.y, 8, 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#fef08a";
      ctx.beginPath();
      ctx.arc(firefly.x, firefly.y, 3, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    if (laser.active) {
      const pulse = 1 + 0.25 * Math.sin(cat.animT * 18);
      ctx.save();
      ctx.globalAlpha = 0.35;
      ctx.fillStyle = "#ff2a4b";
      ctx.beginPath();
      ctx.arc(laser.x, laser.y, 9 * pulse, 0, Math.PI * 2);
      ctx.fill();
      ctx.globalAlpha = 1;
      ctx.fillStyle = "#ff2a4b";
      ctx.beginPath();
      ctx.arc(laser.x, laser.y, 3.6, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(laser.x, laser.y, 1.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    if (cat.state !== "peek" && cat.state !== "hide_wait" && cat.state !== "dangle") {
      const jumpScale = cat.state === "jump" ? (1 - Math.sin(Math.min(1, cat.jumpT) * Math.PI) * 0.48) : 1;
      ctx.save();
      ctx.fillStyle = "rgba(255, 255, 255, 0.08)";
      ctx.beginPath();
      ctx.ellipse(cat.x, cat.y + 27, 19 * jumpScale, 4.5 * jumpScale, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    drawKawaiiCat(cat.x, cat.y);

    if (cat.speech) {
      const fade = Math.min(1, cat.speech.life / 0.14, (cat.speech.maxLife - cat.speech.life) / 0.25);
      drawSpeechBubble(cat.x, cat.y - 36, cat.speech.text, Math.max(0, fade));
    } else if (cat.emote) {
      const fade = Math.min(1, cat.emote.life / 0.14, (cat.emote.maxLife - cat.emote.life) / 0.25);
      const ey = cat.y - 40 - Math.min(1, cat.emote.life / 0.18) * 5;
      ctx.save();
      ctx.globalAlpha = Math.max(0, fade);
      if (cat.emote.type === "heart") {
        drawHeart(cat.x, ey, 7.5, "#fb7185");
      } else {
        const sym = cat.emote.type === "note" ? "♪" : cat.emote.type;
        ctx.font = "900 16px -apple-system, sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillStyle = cat.emote.type === "note" ? "#38bdf8" : ac;
        ctx.fillText(sym, cat.x, ey);
      }
      ctx.restore();
    }
  }

  function loop(ts) {
    if (!active || !enabled) { rafId = 0; return; }
    if (!lastTs) lastTs = ts;
    const dt = Math.min(0.05, (ts - lastTs) / 1000);
    lastTs = ts;
    update(dt);
    draw();
    rafId = requestAnimationFrame(loop);
  }

  function ensureInit() {
    if (canvas) return true;
    canvas = document.getElementById("pcLockCatCanvas");
    if (!canvas) return false;
    ctx = canvas.getContext("2d");
    resizeCanvas();
    window.addEventListener("resize", () => {
      resizeCanvas();
      const cr = getClockRect();
      if (!cat.perched) {
        [cat.x, cat.y] = pushOutOfClock(...clampToScreen(cat.x, cat.y), cr);
      } else if (!canPerchAbove(cr)) {
        cat.perched = false;
        [cat.x, cat.y] = pushOutOfClock(...clampToScreen(cat.x, viewH * 0.8), cr);
      }
    });
    const cr = getClockRect();
    const startY = cr ? Math.min(viewH - 48, cr.bottom + 50) : viewH * 0.8;
    [cat.x, cat.y] = clampToScreen(viewW * 0.36, startY);
    cat.tx = cat.x; cat.ty = cat.y;
    return true;
  }

  function syncLoop() {
    if (!ensureInit()) return;
    canvas.style.display = enabled ? "block" : "none";
    if (active && enabled) {
      resizeCanvas();
      const cr = getClockRect();
      if (!cat.perched) [cat.x, cat.y] = pushOutOfClock(...clampToScreen(cat.x, cat.y), cr);
      if (!rafId) { lastTs = 0; rafId = requestAnimationFrame(loop); }
    } else if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
  }

  function handleTap(x, y) {
    if (!active || !enabled || !ensureInit()) return;
    const cr = getClockRect();

    if (cat.state === "peek" || cat.state === "hide_wait" || cat.state === "hide_walk") {
      if (cat.state === "peek" && isOnCat(x, y, 52)) {
        showEmote("!", 0.9);
        exitPeekTo(null, null, "happy");
        return;
      }
      spawnParticle("paw", x, y);
      let [tx, ty] = pushOutOfClock(...clampToScreen(x, y), cr);
      cat._running = true;
      cat.tx = tx; cat.ty = ty;
      exitPeekTo(tx, ty, "walk");
      return;
    }

    if (isOnCat(x, y)) {
      if (cat.state === "sleep" || cat.state === "perch_sleep") {
        cat.state = "startle";
        cat.timer = 0.42;
        showEmote("!", 0.9);
      } else {
        cat.state = "purr";
        cat.timer = 1.8;
        cat.squishX = 1.12; cat.squishY = 0.9;
        if (Math.random() < 0.38) showSpeech("prrr~", 1.3);
        else showEmote("heart", 1.2);
        spawnParticle("heart", cat.x + (Math.random() - 0.5) * 16, cat.y - 26);
      }
      return;
    }

    spawnParticle("paw", x, y);

    if (cr && x >= cr.left - 14 && x <= cr.right + 14 && y >= cr.top - 36 && y <= cr.bottom + 14 && canPerchAbove(cr)) {
      const tp = pickPerch(cr, x);
      if (tp) {
        if (cat.perched && cat.perchKind === tp.kind) {
          cat.tx = tp.x;
          cat.state = "perch_walk";
          cat.timer = 3.5;
        } else {
          cat.perchKind = tp.kind;
          queueJump(tp.x, tp.y, "perch_sit", true);
        }
        return;
      }
    }

    let [tx, ty] = clampToScreen(x, y);
    [tx, ty] = pushOutOfClock(tx, ty, cr);
    cat.pendingGoal = null;
    cat.pendingPerch = null;
    cat._running = true;
    cat.tx = tx; cat.ty = ty;
    if (cat.perched) {
      const landY = cr ? Math.min(viewH - CAT_H * 0.55, cr.bottom + CAT_H * 0.55) : ty;
      queueJump(cat.x, landY, "walk", false, true);
    } else {
      cat.state = "walk";
      cat.timer = 6.5;
      showEmote("!", 0.65);
    }
  }

  window.LockCat = {
    setActive(on) {
      active = !!on;
      if (!active) { laser.active = false; ptr.down = false; firefly.active = false; }
      syncLoop();
    },
    setConfig(cfg) {
      if (!cfg) return;
      if (typeof cfg.enabled === "boolean") enabled = cfg.enabled;
      if (cfg.skin) skin = String(cfg.skin);
      syncLoop();
    },
    onPointerDown(x, y) {
      if (!active || !enabled || !ensureInit()) return;
      ptr.down = true;
      ptr.startX = x; ptr.startY = y;
      ptr.x = x; ptr.y = y;
      ptr.prevX = x; ptr.prevY = y;
      ptr.downAt = performance.now();
      ptr.dragging = false;
      ptr.grabbingCat = isOnCat(x, y);
      ptr.dangling = false;
    },
    onPointerMove(x, y) {
      if (!ptr.down || !active || !enabled) return;
      const dx = x - ptr.prevX;
      ptr.prevX = x; ptr.prevY = y;
      ptr.x = x; ptr.y = y;

      if (ptr.grabbingCat) {
        if (!ptr.dangling && Math.hypot(x - ptr.startX, y - ptr.startY) > 10) {
          ptr.dangling = true;
          cat.perched = false;
          cat.state = "dangle";
          cat.vx = 0; cat.vy = 0;
          showEmote("!", 0.7);
        }
        if (ptr.dangling) {
          const [cx, cy] = clampToScreen(x, y);
          cat.x = cx; cat.y = cy;
          cat.dangleSwing = Math.max(-0.42, Math.min(0.42, cat.dangleSwing * 0.72 + dx * 0.025));
        }
        return;
      }

      if (!ptr.dragging && Math.hypot(x - ptr.startX, y - ptr.startY) > 12) {
        ptr.dragging = true;
        laser.active = true;
        firefly.active = false;
        const cr = getClockRect();
        if (cat.perched) {
          const landY = cr ? Math.min(viewH - CAT_H * 0.55, cr.bottom + CAT_H * 0.55) : y;
          queueJump(cat.x, landY, "chase_laser", false, true);
        } else if (cat.state !== "jump" && cat.state !== "wiggle") {
          cat.state = "chase_laser";
          showEmote("!", 0.7);
        }
      }
      if (laser.active) { laser.x = x; laser.y = y; }
    },
    onPointerUp() {
      if (!ptr.down) return;
      const wasDangling = ptr.dangling;
      const wasTap = !ptr.dragging && !laser.active && !wasDangling;
      const tx = ptr.x, ty = ptr.y;
      ptr.down = false;
      ptr.dragging = false;
      ptr.grabbingCat = false;
      ptr.dangling = false;
      laser.active = false;

      if (wasDangling) {
        const cr = getClockRect();
        if (cr && canPerchAbove(cr) && ty <= cr.top + 36 && tx >= cr.left - 24 && tx <= cr.right + 24) {
          const tp = pickPerch(cr, tx);
          if (tp) {
            cat.perchKind = tp.kind;
            cat.perched = true;
            cat.x = tp.x; cat.y = tp.y;
            cat.squishX = 1.2; cat.squishY = 0.82;
            cat.state = "land";
            cat.timer = 0.35;
            nudgeEl(tp.kind === "date_top" ? "pcLockDate" : "pcLockTime", "cat-bounce");
            return;
          }
        }
        const [lx, ly] = pushOutOfClock(...clampToScreen(cat.x, cat.y), cr);
        cat.x = lx; cat.y = ly;
        cat.squishX = 1.2; cat.squishY = 0.82;
        cat.state = "land";
        cat.timer = 0.35;
        return;
      }

      if (wasTap) handleTap(tx, ty);
    },
    onTap: handleTap,
  };
})();
