import { useEffect, useRef } from 'react';
import { SLOTH_PARTICLE_DATA, type SlothParticleDatum } from './slothParticleData';

// ─── Types & Constants ────────────────────────────────────────────────────────

type ShapeType = 'circle' | 'diamond' | 'triangle' | 'square' | 'hex';

const SHAPE_NAMES: ShapeType[] = ['circle', 'diamond', 'triangle', 'square', 'hex'];

interface SlothParticle {
  // Sloth normalized coords & color
  nx: number;
  ny: number;
  hue: number;
  sat: number;
  lit: number;
  // Lightbulb normalized coords & color
  bx: number;
  by: number;
  bHue: number;
  bLit: number;
  // Attributes
  radius: number;
  shape: ShapeType;
  hollow: boolean;
  delay: number;
  isPeripheral: boolean;
  isCore: boolean;
  disperseIndex: number;
  // Assembly spawn
  spawnX: number;
  spawnY: number;
  // Ambient dispersion vector for lower sections
  ambientDispX: number;
  ambientDispY: number;
  // Micro dynamics
  phase: number;
  pulseSpeed: number;
  shimmerSpeed: number;
  orbitR: number;
  targetAlpha: number;
}

interface AmbientParticle {
  x: number;
  y: number;
  vx: number;
  vy: number;
  hue: number;
  sat: number;
  lit: number;
  radius: number;
  shape: ShapeType;
  hollow: boolean;
  pulse: number;
  pulseSpeed: number;
  alpha: number;
  targetAlpha: number;
}

interface ParticleCanvasProps {
  particleCount?: number;
  className?: string;
  mode?: 'hero' | 'landing' | 'ambient-only';
}

// ─── Geometric Shape Drawing ──────────────────────────────────────────────────

function drawParticleShape(
  ctx: CanvasRenderingContext2D,
  shape: ShapeType,
  x: number,
  y: number,
  r: number,
  hollow: boolean
) {
  ctx.beginPath();
  switch (shape) {
    case 'circle':
      ctx.arc(x, y, r, 0, Math.PI * 2);
      break;
    case 'diamond': {
      const d = r * 1.25;
      ctx.moveTo(x, y - d);
      ctx.lineTo(x + d * 0.75, y);
      ctx.lineTo(x, y + d);
      ctx.lineTo(x - d * 0.75, y);
      ctx.closePath();
      break;
    }
    case 'triangle': {
      const h = r * 1.6;
      ctx.moveTo(x, y - h * 0.6);
      ctx.lineTo(x + r * 1.1, y + h * 0.5);
      ctx.lineTo(x - r * 1.1, y + h * 0.5);
      ctx.closePath();
      break;
    }
    case 'square': {
      const s = r * 1.1;
      ctx.rect(x - s * 0.5, y - s * 0.5, s, s);
      break;
    }
    case 'hex': {
      for (let i = 0; i < 6; i++) {
        const a = (i * Math.PI) / 3;
        const px = x + Math.cos(a) * r;
        const py = y + Math.sin(a) * r;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      break;
    }
  }

  if (hollow) {
    ctx.lineWidth = 1;
    ctx.stroke();
  } else {
    ctx.fill();
  }
}

// ─── Easing Helpers ───────────────────────────────────────────────────────────

function randomBetween(a: number, b: number) {
  return a + Math.random() * (b - a);
}

function easeOutCubic(t: number): number {
  return 1 - Math.pow(1 - t, 3);
}

function easeInOutQuad(t: number): number {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

// ─── Main Component ───────────────────────────────────────────────────────────

export default function ParticleCanvas({
  particleCount = 80,
  className = '',
  mode = 'hero',
}: ParticleCanvasProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const rafRef = useRef<number>(0);

  const engineRef = useRef<{
    slothParticles: SlothParticle[];
    ambientParticles: AmbientParticle[];
    width: number;
    height: number;
    cx: number;
    cy: number;
    scale: number;
    reducedMotion: boolean;
    startTime: number;
  } | null>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const renderCtx = canvas.getContext('2d');
    if (!renderCtx) return;

    const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
    let reducedMotion = mq.matches;

    // ── Create Ambient Particles ──────────────────────────────────────────────
    const AMBIENT_HUES = [265, 280, 295, 205, 180, 220, 42, 48, 0];

    function createAmbientParticle(w: number, h: number): AmbientParticle {
      const hue = AMBIENT_HUES[Math.floor(Math.random() * AMBIENT_HUES.length)];
      const sh = SHAPE_NAMES[Math.floor(Math.random() * SHAPE_NAMES.length)];
      const isWhite = hue === 0;
      return {
        x: randomBetween(0, w),
        y: randomBetween(0, h),
        vx: randomBetween(-0.28, 0.28),
        vy: randomBetween(-0.20, 0.20),
        hue: isWhite ? 260 : hue,
        sat: isWhite ? 15 : randomBetween(70, 95),
        lit: isWhite ? randomBetween(85, 98) : randomBetween(55, 78),
        radius: randomBetween(1.4, 3.6),
        shape: sh,
        hollow: Math.random() < 0.08,
        pulse: Math.random() * Math.PI * 2,
        pulseSpeed: randomBetween(0.008, 0.02),
        alpha: randomBetween(0.35, 0.80),
        targetAlpha: randomBetween(0.40, 0.85),
      };
    }

    // ── Build Dual-Target Particles ───────────────────────────────────────────
    function buildParticles(
      w: number,
      h: number,
      cx: number,
      cy: number,
      _scale: number
    ): SlothParticle[] {
      if (mode === 'ambient-only') return [];

      const particles: SlothParticle[] = [];
      let periphIdx = 0;

      for (let i = 0; i < SLOTH_PARTICLE_DATA.length; i++) {
        const [
          nx, ny, hue, sat, lit, r, shIdx, hollowNum, delay, isPeriNum, isCoreNum,
          bx, by, bHue, bLit
        ] = SLOTH_PARTICLE_DATA[i] as SlothParticleDatum;

        // Spawn position: widely scattered outside/around viewport edges
        const angle = randomBetween(0, Math.PI * 2);
        const dist = Math.max(w, h) * randomBetween(0.65, 1.25);
        const spawnX = cx + Math.cos(angle) * dist;
        const spawnY = cy + Math.sin(angle) * dist;

        // Ambient dispersion direction for lower sections: gently radiate outwards across full viewport
        const ambAngle = randomBetween(0, Math.PI * 2);
        const ambDist = Math.max(w, h) * randomBetween(0.4, 0.9);
        const ambientDispX = Math.cos(ambAngle) * ambDist;
        const ambientDispY = Math.sin(ambAngle) * ambDist;

        const isCore = isCoreNum === 1;
        const isPeripheral = isPeriNum === 1;
        const disperseIndex = isPeripheral ? periphIdx++ : 0;

        particles.push({
          nx,
          ny,
          hue,
          sat,
          lit,
          bx: bx ?? nx,
          by: by ?? ny,
          bHue: bHue ?? hue,
          bLit: bLit ?? lit,
          radius: r,
          shape: SHAPE_NAMES[shIdx] || 'circle',
          hollow: hollowNum === 1,
          delay,
          isPeripheral,
          isCore,
          disperseIndex,
          spawnX,
          spawnY,
          ambientDispX,
          ambientDispY,
          phase: randomBetween(0, Math.PI * 2),
          pulseSpeed: isCore ? randomBetween(0.4, 0.9) : randomBetween(0.8, 1.8),
          shimmerSpeed: randomBetween(1.0, 2.2),
          orbitR: isCore ? randomBetween(0.4, 0.9) : randomBetween(0.8, 1.8),
          targetAlpha: isCore ? randomBetween(0.85, 1.0) : randomBetween(0.65, 0.95),
        });
      }

      return particles;
    }

    // ── Layout Computation ────────────────────────────────────────────────────
    function computeLayout(w: number, h: number) {
      const isDesktop = w >= 992;
      const cx = isDesktop ? Math.round(w * 0.70) : Math.round(w * 0.50);
      const cy = isDesktop ? Math.round(h * 0.50) : Math.round(Math.min(h * 0.24, 185));
      const scale = isDesktop
        ? Math.min(w * 0.50, h * 0.80, 720)
        : Math.min(w * 0.52, 210);

      let ambCount = particleCount;
      if (w < 640) {
        ambCount = Math.min(particleCount, 60);
      } else if (w < 1024) {
        ambCount = Math.min(particleCount, 85);
      }

      return { isDesktop, cx, cy, scale, ambCount };
    }

    // ── Resize ────────────────────────────────────────────────────────────────
    const resize = () => {
      if (!renderCtx) return;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const w = canvas.offsetWidth || window.innerWidth;
      const h = canvas.offsetHeight || window.innerHeight;
      if (w === 0 || h === 0) return;

      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      renderCtx.setTransform(dpr, 0, 0, dpr, 0, 0);

      const layout = computeLayout(w, h);

      if (engineRef.current) {
        engineRef.current.width = w;
        engineRef.current.height = h;
        engineRef.current.cx = layout.cx;
        engineRef.current.cy = layout.cy;
        engineRef.current.scale = layout.scale;

        engineRef.current.slothParticles = buildParticles(
          w,
          h,
          layout.cx,
          layout.cy,
          layout.scale
        );

        if (engineRef.current.reducedMotion) {
          renderFrame(renderCtx, 0);
        }
      }
    };

    // ── Initial State Setup ───────────────────────────────────────────────────
    const w0 = canvas.offsetWidth || window.innerWidth;
    const h0 = canvas.offsetHeight || window.innerHeight;
    const initialLayout = computeLayout(w0, h0);

    const initialSlothParticles = buildParticles(
      w0,
      h0,
      initialLayout.cx,
      initialLayout.cy,
      initialLayout.scale
    );

    const initialAmbientParticles: AmbientParticle[] = Array.from(
      { length: initialLayout.ambCount },
      () => createAmbientParticle(w0, h0)
    );

    engineRef.current = {
      slothParticles: initialSlothParticles,
      ambientParticles: initialAmbientParticles,
      width: w0,
      height: h0,
      cx: initialLayout.cx,
      cy: initialLayout.cy,
      scale: initialLayout.scale,
      reducedMotion,
      startTime: performance.now(),
    };

    resize();

    // ── Animation Loop / Frame Renderer ───────────────────────────────────────
    const T_AMBIENT_END = 0.5;      // State A: ambient drift
    const T_ASSEMBLE_END = 3.2;     // State B: assembly finishes
    const CYCLE_LENGTH = 24.0;      // Full State C & D cycle

    function renderFrame(ctx: CanvasRenderingContext2D, elapsedSec: number) {
      const engine = engineRef.current;
      if (!engine) return;

      const { width, height, reducedMotion } = engine;

      // 1. Transparent clean buffer
      ctx.clearRect(0, 0, width, height);

      // 2. Compute scroll-driven morph & dispersion factors if in landing/hero mode
      let morphFactor = 0;       // 0 = 100% Sloth, 1 = 100% Lightbulb
      let disperseFactor = 0;    // 0 = Bulb fully assembled, 1 = Dispersed into ambient field
      let earlyScrollDisp = 0;   // Immediate dispersion onset on first scroll
      let curCx = engine.cx;
      let curCy = engine.cy;

      if ((mode === 'landing' || mode === 'hero') && typeof window !== 'undefined') {
        const scrollY = window.scrollY || 0;
        const heroH = height || window.innerHeight;

        // Locate How It Works section if present
        const howEl = document.getElementById('how-it-works');
        const howTop = howEl ? howEl.offsetTop - heroH * 0.22 : heroH * 1.35;
        const howHeight = howEl ? howEl.offsetHeight : 650;

        // Immediate scroll onset: as soon as scrollY > 0, dispersion begins
        if (scrollY > 0) {
          earlyScrollDisp = Math.min(1, scrollY / (heroH * 0.35));
        }

        if (scrollY <= 0) {
          // Pure landing top: fully assembled, dense sloth
          morphFactor = 0;
          disperseFactor = 0;
          curCx = engine.cx;
          curCy = engine.cy;
        } else if (scrollY < howTop) {
          // Continuous, deliberate morph from Sloth to Lightbulb
          const p = scrollY / howTop;
          morphFactor = easeInOutQuad(Math.max(0, Math.min(1, p)));
          disperseFactor = 0;
          // Smoothly glide center from hero position towards center
          const isDesktop = width >= 992;
          const targetCx = width * 0.50;
          const targetCy = isDesktop ? height * 0.35 : height * 0.28;
          curCx = engine.cx + (targetCx - engine.cx) * morphFactor;
          curCy = engine.cy + (targetCy - engine.cy) * morphFactor;
        } else if (scrollY <= howTop + howHeight * 0.65) {
          // Inside How It Works: 100% Lightbulb glowing
          morphFactor = 1;
          disperseFactor = 0;
          const isDesktop = width >= 992;
          curCx = width * 0.50;
          curCy = isDesktop ? height * 0.35 : height * 0.28;
        } else {
          // Lower sections (Capabilities, Privacy, CTA, Footer):
          // Lightbulb gently disperses into surrounding ambient field
          morphFactor = 1;
          const dispStart = howTop + howHeight * 0.65;
          const dispSpan = heroH * 0.85;
          const dp = (scrollY - dispStart) / dispSpan;
          disperseFactor = easeInOutQuad(Math.max(0, Math.min(1, dp)));
          const isDesktop = width >= 992;
          curCx = width * 0.50;
          curCy = isDesktop ? height * 0.35 : height * 0.28;
        }
      }

      // 3. Cosmic ambient glow behind mascot / bulb
      if ((mode === 'hero' || mode === 'landing') && engine.scale > 0 && disperseFactor < 0.95) {
        const glowAlpha = (1 - disperseFactor) * 0.12;
        const bgGlow = ctx.createRadialGradient(
          curCx,
          curCy,
          0,
          curCx,
          curCy,
          engine.scale * 0.90
        );
        // Purple-violet for sloth, warm golden amber for lightbulb
        if (morphFactor > 0.5) {
          bgGlow.addColorStop(0, `rgba(245, 158, 11, ${glowAlpha})`);
          bgGlow.addColorStop(0.65, `rgba(20, 184, 166, ${glowAlpha * 0.3})`);
        } else {
          bgGlow.addColorStop(0, `rgba(139, 92, 246, ${glowAlpha})`);
          bgGlow.addColorStop(0.65, `rgba(20, 184, 166, ${glowAlpha * 0.25})`);
        }
        bgGlow.addColorStop(1, 'rgba(3, 3, 8, 0)');
        ctx.fillStyle = bgGlow;
        ctx.fillRect(0, 0, width, height);
      }

      // 4. Update & Render Ambient Field Particles
      const amb = engine.ambientParticles;
      for (let i = 0; i < amb.length; i++) {
        const p = amb[i];

        if (!reducedMotion) {
          p.x += p.vx;
          p.y += p.vy;

          if (p.x < -20) p.x = width + 20;
          if (p.x > width + 20) p.x = -20;
          if (p.y < -20) p.y = height + 20;
          if (p.y > height + 20) p.y = -20;

          p.pulse += p.pulseSpeed;
        }

        const pulseAlpha = reducedMotion ? 0 : Math.sin(p.pulse) * 0.15;
        const currentAlpha = Math.max(0.1, Math.min(0.9, p.targetAlpha + pulseAlpha));

        ctx.fillStyle = `hsla(${p.hue}, ${p.sat}%, ${p.lit}%, ${currentAlpha})`;
        ctx.strokeStyle = `hsla(${p.hue}, ${p.sat}%, ${p.lit}%, ${currentAlpha * 0.8})`;

        if (p.radius > 2.8) {
          const glow = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.radius * 2.2);
          glow.addColorStop(0, `hsla(${p.hue}, ${p.sat}%, ${p.lit}%, ${currentAlpha * 0.35})`);
          glow.addColorStop(1, `hsla(${p.hue}, ${p.sat}%, ${p.lit}%, 0)`);
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.radius * 2.2, 0, Math.PI * 2);
          ctx.fillStyle = glow;
          ctx.fill();
        }

        ctx.fillStyle = `hsla(${p.hue}, ${p.sat}%, ${p.lit}%, ${currentAlpha})`;
        drawParticleShape(ctx, p.shape, p.x, p.y, p.radius, p.hollow);
      }

      // 5. Ambient Proximity Lines (Faint constellation mesh)
      const MAX_LINE_DIST = 85;
      for (let i = 0; i < amb.length; i += 2) {
        for (let j = i + 1; j < amb.length; j += 2) {
          const dx = amb[i].x - amb[j].x;
          const dy = amb[i].y - amb[j].y;
          const distSq = dx * dx + dy * dy;
          if (distSq < MAX_LINE_DIST * MAX_LINE_DIST) {
            const dist = Math.sqrt(distSq);
            const lineAlpha = (1 - dist / MAX_LINE_DIST) * 0.07;
            ctx.beginPath();
            ctx.moveTo(amb[i].x, amb[i].y);
            ctx.lineTo(amb[j].x, amb[j].y);
            ctx.strokeStyle = `hsla(${amb[i].hue}, 70%, 65%, ${lineAlpha})`;
            ctx.lineWidth = 0.6;
            ctx.stroke();
          }
        }
      }

      // If ambient-only mode, we are done
      if (mode === 'ambient-only') {
        return;
      }

      // 6. Update & Render Morphing Sloth / Lightbulb Particles
      const sloth = engine.slothParticles;

      // Restrained hero breathing cycle (State D): only ~3-5% of peripheral particles
      let cycleTime = (elapsedSec - T_ASSEMBLE_END) % CYCLE_LENGTH;
      if (cycleTime < 0) cycleTime = 0;

      const isDispersingPhase = cycleTime >= 15.0 && cycleTime < 18.0;
      const isReformingPhase = cycleTime >= 18.0 && cycleTime < 21.0;

      let heroDispFactor = 0;
      if (isDispersingPhase) {
        const u = (cycleTime - 15.0) / 3.0;
        heroDispFactor = easeInOutQuad(u);
      } else if (isReformingPhase) {
        const u = (cycleTime - 18.0) / 3.0;
        heroDispFactor = 1 - easeInOutQuad(u);
      }

      const isDesktop = width >= 992;
      const targetBulbScale = isDesktop
        ? Math.min(width * 0.38, height * 0.54, 460)
        : Math.min(width * 0.46, 185);
      const curScale = engine.scale * (1 - morphFactor) + targetBulbScale * morphFactor;

      for (let i = 0; i < sloth.length; i++) {
        const p = sloth[i];

        // Dual-target interpolation based on scroll morphFactor
        // Core facial landmarks remain anchored during early scroll, then smoothly transition into lightbulb targets
        const effectiveMorph = p.isCore
          ? Math.max(0, (morphFactor - 0.18) / 0.82)
          : morphFactor;

        // Target coordinates
        const interpX = p.nx * (1 - effectiveMorph) + p.bx * effectiveMorph;
        const interpY = p.ny * (1 - effectiveMorph) + p.by * effectiveMorph;

        // Base target position on screen
        const targetX = curCx + interpX * curScale;
        const targetY = curCy + interpY * curScale;

        // Color interpolation
        const pHue = p.hue * (1 - effectiveMorph) + p.bHue * effectiveMorph;
        const pSat = p.sat * (1 - effectiveMorph) + 88 * effectiveMorph;
        const pLit = p.lit * (1 - effectiveMorph) + p.bLit * effectiveMorph;

        let px = targetX;
        let py = targetY;
        let pAlpha = p.targetAlpha;

        if (reducedMotion) {
          px = targetX;
          py = targetY;
          pAlpha = p.targetAlpha;
        } else if (elapsedSec < T_AMBIENT_END) {
          // State A: Initial arrival
          px = p.spawnX;
          py = p.spawnY;
          pAlpha = 0.2;
        } else if (elapsedSec < T_ASSEMBLE_END) {
          // State B: Staggered smooth assembly into mascot
          const particleStart = T_AMBIENT_END + p.delay * 1.35;
          const travelDuration = 1.3;
          const progress = Math.max(0, Math.min(1, (elapsedSec - particleStart) / travelDuration));
          const ease = easeOutCubic(progress);

          px = p.spawnX + (targetX - p.spawnX) * ease;
          py = p.spawnY + (targetY - p.spawnY) * ease;
          pAlpha = 0.15 + ease * (p.targetAlpha - 0.15);
        } else {
          // State C: Living Constellation
          const orbitX = Math.sin(elapsedSec * p.pulseSpeed + p.phase) * p.orbitR;
          const orbitY = Math.cos(elapsedSec * p.pulseSpeed * 0.8 + p.phase) * p.orbitR;

          px = targetX + orbitX;
          py = targetY + orbitY;

          // Shimmer
          const shimmer = Math.sin(elapsedSec * p.shimmerSpeed + p.phase) * 0.10;
          pAlpha = Math.max(0.35, Math.min(1.0, p.targetAlpha + shimmer));

          // In Hero mode (morphFactor === 0 && earlyScrollDisp === 0), subtle ~2-3% peripheral breathing
          // Structural fur, crown, forehead, temples, cheeks, and core landmarks remain 100% anchored!
          if (morphFactor === 0 && earlyScrollDisp === 0 && heroDispFactor > 0) {
            const shouldDisperse = p.isPeripheral && !p.isCore && (p.disperseIndex % 28 === 0);
            if (shouldDisperse) {
              const dispAngle = Math.atan2(p.ny, p.nx) + Math.sin(p.phase) * 0.2;
              const dispDist = curScale * 0.05 * heroDispFactor;
              px += Math.cos(dispAngle) * dispDist;
              py += Math.sin(dispAngle) * dispDist;
              pAlpha = p.targetAlpha * (1 - heroDispFactor * 0.12);
            }
          }

          // Early scroll onset: outer fur particles immediately detach and drift outward
          // creating the responsive, continuous dispersion effect requested in Phase 4
          if (earlyScrollDisp > 0 && !p.isCore && morphFactor < 0.85) {
            const driftAngle = Math.atan2(p.ny, p.nx) + Math.sin(p.phase) * 0.35;
            const driftDist = curScale * 0.14 * earlyScrollDisp * (1 - morphFactor) * (1 - p.delay * 0.4);
            px += Math.cos(driftAngle) * driftDist;
            py += Math.sin(driftAngle) * driftDist;
            pAlpha = pAlpha * (1 - earlyScrollDisp * (1 - morphFactor) * 0.25);
          }

          // In Lower Sections (disperseFactor > 0), lightbulb particles disperse into ambient stardust field
          if (disperseFactor > 0) {
            px += p.ambientDispX * disperseFactor;
            py += p.ambientDispY * disperseFactor;
            // Particles fade gracefully to subtle ambient brightness so text remains crisp & readable
            let fade = 1 - disperseFactor * 0.72;
            if (Math.abs(px - width * 0.5) < width * 0.28) {
              fade *= 0.55;
            }
            pAlpha = pAlpha * fade;
          }
        }

        // Glow on luminous accent particles (outer fur, incandescent filament, lightbulb sparks)
        if (!p.isCore && p.radius >= 2.4 && pAlpha > 0.45 && disperseFactor < 0.8) {
          const glowR = p.radius * 2.2;
          const glow = ctx.createRadialGradient(px, py, 0, px, py, glowR);
          glow.addColorStop(0, `hsla(${pHue}, ${pSat}%, ${pLit}%, ${pAlpha * 0.28})`);
          glow.addColorStop(1, `hsla(${pHue}, ${pSat}%, ${pLit}%, 0)`);
          ctx.beginPath();
          ctx.arc(px, py, glowR, 0, Math.PI * 2);
          ctx.fillStyle = glow;
          ctx.fill();
        }

        // Draw crisp core particle
        ctx.fillStyle = `hsla(${pHue}, ${pSat}%, ${pLit}%, ${pAlpha})`;
        ctx.strokeStyle = `hsla(${pHue}, ${pSat}%, ${pLit}%, ${pAlpha * 0.85})`;
        drawParticleShape(ctx, p.shape, px, py, p.radius, p.hollow);
      }
    }

    // ── Animation Loop ────────────────────────────────────────────────────────
    function tick() {
      if (document.hidden || !renderCtx) return;

      const engine = engineRef.current;
      if (!engine) return;

      const now = performance.now();
      const elapsedSec = (now - engine.startTime) / 1000;

      renderFrame(renderCtx, elapsedSec);

      if (!engine.reducedMotion) {
        rafRef.current = requestAnimationFrame(tick);
      }
    }

    if (reducedMotion) {
      renderFrame(renderCtx, 0);
    } else {
      rafRef.current = requestAnimationFrame(tick);
    }

    // ── Scroll Listener for Scroll-driven Morphing ───────────────────────────
    const handleScroll = () => {
      if (reducedMotion && renderCtx) {
        renderFrame(renderCtx, 0);
      }
    };
    window.addEventListener('scroll', handleScroll, { passive: true });

    // ── Visibility & Motion Listeners ─────────────────────────────────────────
    const handleVisibilityChange = () => {
      if (document.hidden) {
        if (rafRef.current) {
          cancelAnimationFrame(rafRef.current);
          rafRef.current = 0;
        }
      } else {
        const engine = engineRef.current;
        if (!rafRef.current && engine && !engine.reducedMotion) {
          rafRef.current = requestAnimationFrame(tick);
        }
      }
    };
    document.addEventListener('visibilitychange', handleVisibilityChange);

    const handleMotionChange = (e: MediaQueryListEvent) => {
      reducedMotion = e.matches;
      if (engineRef.current) {
        engineRef.current.reducedMotion = reducedMotion;
        if (reducedMotion) {
          if (rafRef.current) {
            cancelAnimationFrame(rafRef.current);
            rafRef.current = 0;
          }
          if (renderCtx) renderFrame(renderCtx, 0);
        } else if (!rafRef.current) {
          rafRef.current = requestAnimationFrame(tick);
        }
      }
    };
    mq.addEventListener('change', handleMotionChange);

    const ro = new ResizeObserver(() => {
      resize();
    });
    ro.observe(canvas);

    return () => {
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
      }
      window.removeEventListener('scroll', handleScroll);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      mq.removeEventListener('change', handleMotionChange);
      ro.disconnect();
    };
  }, [particleCount, mode]);

  return (
    <canvas
      ref={canvasRef}
      className={`particle-canvas ${className}`}
      aria-hidden="true"
    />
  );
}
