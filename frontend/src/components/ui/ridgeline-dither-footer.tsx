"use client";

import * as React from "react";
import { Github, Heart, Instagram, Linkedin, Youtube } from "lucide-react";

export interface RidgelinePalette {
  paper: string;
  ink: string;
  muted: string;
  line: string;
  heart: string;
  tones: string[];
}

export type RidgelineTheme = "evergreen" | "glacier" | "dusk" | "sepia" | "night";
export type RidgelinePreset = "auto" | RidgelineTheme;
export type RidgelineSocialIcon = "x" | "instagram" | "linkedin" | "github" | "youtube";

export interface RidgelineLink {
  label: string;
  href?: string;
  badge?: string;
}

export interface RidgelineColumn {
  title: string;
  links: RidgelineLink[];
}

export interface RidgelineSocial {
  icon: RidgelineSocialIcon;
  href?: string;
  label?: string;
}

export interface RidgelineDitherFooterProps {
  name?: string;
  brandHref?: string;
  logo?: React.ReactNode;
  tagline?: string;
  columns?: RidgelineColumn[];
  socials?: RidgelineSocial[];
  copyright?: string;
  credit?: { label: string; href?: string } | null;
  preset?: RidgelinePreset;
  palette?: Partial<RidgelinePalette>;
  seed?: number;
  ridges?: number;
  pixel?: number;
  mist?: number;
  drift?: number;
  radius?: number;
  interactive?: boolean;
  altimeter?: boolean;
  fullBleed?: boolean;
  framed?: boolean;
  maxWidth?: string;
  fontFamily?: string;
  monoFamily?: string;
  height?: string;
  sceneMinHeight?: string;
  className?: string;
}

const PRESETS: Record<RidgelineTheme, RidgelinePalette> = {
  evergreen: { paper: "#f3f8f5", ink: "#14211a", muted: "#53685a", line: "#dce8e1", heart: "#e5484d", tones: ["#f3f8f5", "#d4ecdf", "#a5d7bb", "#69b38a", "#2e7c52", "#145131", "#0a2d1a"] },
  glacier: { paper: "#f2f6fa", ink: "#121b26", muted: "#506176", line: "#dae3ed", heart: "#e5484d", tones: ["#f2f6fa", "#d6e6f4", "#a8cae7", "#6b9ecc", "#34679a", "#1a3e66", "#0b2140"] },
  dusk: { paper: "#f8f4f7", ink: "#21151f", muted: "#6f5b6b", line: "#ecdfe8", heart: "#e5484d", tones: ["#f8f4f7", "#efdbe7", "#d9b2cb", "#b1789f", "#7a4975", "#4a2750", "#25102c"] },
  sepia: { paper: "#f7f2ea", ink: "#231a10", muted: "#6b5b49", line: "#e9dfcf", heart: "#d6452f", tones: ["#f7f2ea", "#efdfc6", "#ddbb8d", "#bb8a55", "#8a5a2e", "#5a3518", "#2f1a0b"] },
  night: { paper: "#08100c", ink: "#e2eee7", muted: "#9aafa2", line: "#18271f", heart: "#ff6369", tones: ["#08100c", "#0c1c14", "#123224", "#1a4b33", "#256a48", "#3a8c63", "#62b388"] },
};

const SOCIAL_NAMES: Record<RidgelineSocialIcon, string> = { x: "X", instagram: "Instagram", linkedin: "LinkedIn", github: "GitHub", youtube: "YouTube" };
const SOCIAL_ICONS = { github: Github, instagram: Instagram, linkedin: Linkedin, youtube: Youtube };

export function rdfHex(hex: string) {
  const match = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(hex.trim());
  if (!match) return null;
  const value = match[1].length === 3 ? [...match[1]].map((c) => c + c).join("") : match[1];
  return [0, 2, 4].map((index) => parseInt(value.slice(index, index + 2), 16));
}

export function rdfPack(rgb: number[]) {
  return ((255 << 24) | (rgb[2] << 16) | (rgb[1] << 8) | rgb[0]) >>> 0;
}

export const RDF_BAYER = [
  0, 32, 8, 40, 2, 34, 10, 42, 48, 16, 56, 24, 50, 18, 58, 26,
  12, 44, 4, 36, 14, 46, 6, 38, 60, 28, 52, 20, 62, 30, 54, 22,
  3, 35, 11, 43, 1, 33, 9, 41, 51, 19, 59, 27, 49, 17, 57, 25,
  15, 47, 7, 39, 13, 45, 5, 37, 63, 31, 55, 23, 61, 29, 53, 21,
].map((value) => (value + 0.5) / 64);

const clamp = (value: number, low = 0, high = 1) => Math.min(high, Math.max(low, value));

export function rdfDither(tone: number, count: number, threshold: number) {
  return Math.min(count - 1, Math.floor(clamp(tone) * (count - 1) + threshold));
}

export function rdfHash(x: number, y: number, seed: number) {
  let hash = Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263) + Math.imul(seed | 0, 1442695041);
  hash = Math.imul(hash ^ (hash >>> 13), 1274126177);
  return ((hash ^ (hash >>> 16)) >>> 0) / 4294967296;
}

export function rdfNoise(x: number, y: number, seed: number) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = x - xi;
  const yf = y - yi;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const a = rdfHash(xi, yi, seed);
  const b = rdfHash(xi + 1, yi, seed);
  const c = rdfHash(xi, yi + 1, seed);
  const d = rdfHash(xi + 1, yi + 1, seed);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}

export function rdfFbm(x: number, y: number, seed: number, octaves: number) {
  let sum = 0;
  let amplitude = 0.5;
  let totalAmplitude = 0;
  for (let octave = 0; octave < octaves; octave++) {
    sum += rdfNoise(x, y, seed + octave * 31) * amplitude;
    totalAmplitude += amplitude;
    x *= 2.03;
    y *= 2.05;
    amplitude *= 0.5;
  }
  return totalAmplitude ? sum / totalAmplitude : 0;
}

export function rdfSmooth(start: number, end: number, value: number) {
  const t = start === end ? Number(value >= start) : clamp((value - start) / (end - start));
  return t * t * (3 - 2 * t);
}

export function rdfEase(value: number) {
  return 1 - (1 - clamp(value)) ** 3;
}

export function rdfRidgeline(cols: number, rows: number, layer: number, layers: number, seed: number, margin: number) {
  const depth = layer / Math.max(1, layers - 1);
  const crest = new Float32Array(cols + margin * 2);
  const base = rows * (0.38 + 0.66 * depth ** 1.4);
  const amplitude = rows * (0.2 + 0.24 * depth);
  const frequency = 6 - 3.8 * depth;
  const flank = rows * 0.5 * depth ** 3;
  const left = flank * (0.55 + 0.6 * rdfHash(layer, 11, seed));
  const right = flank * (0.55 + 0.6 * rdfHash(layer, 13, seed));
  const tilt = (rdfHash(layer, 7, seed) - 0.5) * rows * 0.34 * (0.4 + depth);
  const ridgeSeed = seed * 13 + layer * 101;
  for (let x = 0; x < crest.length; x++) {
    const u = (x - margin) / cols;
    const peak = 1 - Math.abs(rdfNoise(u * frequency + layer * 3.7, 0.5, ridgeSeed) * 2 - 1);
    const spur = 1 - Math.abs(rdfNoise(u * frequency * 2.3, 3.5, ridgeSeed + 1) * 2 - 1);
    const texture = rdfFbm(u * frequency * 4.1, 9.5, ridgeSeed + 2, 3);
    const edge = Math.min(1.2, Math.abs(u * 2 - 1));
    crest[x] = base - (peak ** 2 * 0.62 + spur * 0.24 + texture * 0.14) * amplitude
      + tilt * (u - 0.5) * 2 - (u < 0.5 ? left : right) * edge ** 2.5;
  }
  return crest;
}

export function rdfElevation(crest: number, rows: number, layer: number, layers: number) {
  return Math.round(420 + (1 - clamp(crest / Math.max(1, rows))) * 2600 + (layers - 1 - layer) * 140);
}

const RDF_CSS = `
.rdf-root { position:relative; display:grid; isolation:isolate; background:var(--rdf-paper); color:var(--rdf-ink); font-family:var(--rdf-sans); --rdf-pad:clamp(16px,3.2vw,30px); }
.rdf-frame { position:relative; display:grid; grid-template-rows:auto auto minmax(var(--rdf-scene-min),1fr); width:100%; max-width:var(--rdf-max); margin:0 auto; }
.rdf-full-bleed .rdf-frame { max-width:none; }
.rdf-full-bleed .rdf-top,.rdf-full-bleed .rdf-bar { width:100%; max-width:var(--rdf-max); margin-inline:auto; }
.rdf-full-bleed .rdf-bar { border-top:0; }
.rdf-full-bleed .rdf-top { border-bottom:1px solid var(--rdf-line); }
.rdf-root.rdf-unframed .rdf-frame::before,.rdf-root.rdf-unframed .rdf-frame::after { content:none; }
.rdf-root.rdf-unframed .rdf-top,.rdf-root.rdf-unframed .rdf-bar { border:0; }
.rdf-frame::before,.rdf-frame::after { content:""; position:absolute; z-index:3; inset:0 auto 0 0; width:1px; pointer-events:none; background:var(--rdf-line); transform:scaleY(0); transform-origin:top; transition:transform 1.35s cubic-bezier(.2,.7,.1,1); }
.rdf-frame::after { inset-inline: auto 0; transition-delay:.08s; }
.rdf-full-bleed .rdf-frame::before,.rdf-full-bleed .rdf-frame::after { bottom:auto; height:100%; max-height:16rem; }
.rdf-full-bleed .rdf-frame::before { left:max(0px,(100% - var(--rdf-max)) / 2); }
.rdf-full-bleed .rdf-frame::after { right:max(0px,(100% - var(--rdf-max)) / 2); }
.rdf-in .rdf-frame::before,.rdf-in .rdf-frame::after { transform:scaleY(1); }
.rdf-r { opacity:0; translate:0 10px; filter:blur(4px); transition:opacity .75s ease,translate .9s cubic-bezier(.2,.7,.1,1),filter .75s ease; transition-delay:calc(var(--d,0) * 1ms); }
.rdf-in .rdf-r,.rdf-root:focus-within .rdf-r { opacity:1; translate:none; filter:none; }
.rdf-root:focus-within .rdf-r { transition-delay:0ms; }
.rdf-top { z-index:2; display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1.6fr); gap:28px; padding:clamp(36px,6vw,74px) var(--rdf-pad) clamp(28px,4vw,48px); }
.rdf-top:has(> :only-child) { grid-template-columns:1fr; }
.rdf-navigation { display:grid; grid-template-columns:repeat(var(--rdf-columns),minmax(0,1fr)); gap:inherit; }
.rdf-brand { display:flex; flex-direction:column; align-items:flex-start; gap:15px; }
.rdf-logo { display:inline-flex; align-items:center; gap:8px; font-size:24px; letter-spacing:-.045em; line-height:1; }
.rdf-mark { width:30px; height:22px; }
.rdf-tag { max-width:34ch; margin:0; color:var(--rdf-muted); font-size:14px; line-height:1.55; }
.rdf-col h3 { margin:5px 0 13px; color:var(--rdf-muted); font:500 11px/1.5 var(--rdf-mono); letter-spacing:.1em; text-transform:uppercase; }
.rdf-col ul,.rdf-social { list-style:none; margin:0; padding:0; }
.rdf-col ul { display:grid; gap:9px; }
.rdf-link { position:relative; display:inline-flex; align-items:center; gap:6px; color:var(--rdf-ink); font-size:14px; line-height:1.5; }
.rdf-link[href]:hover,.rdf-credit[href]:hover { color:var(--rdf-accent); text-decoration:underline; text-underline-offset:.24em; }
.rdf-badge { padding:3px 5px; border-radius:20px; background:color-mix(in srgb,var(--rdf-accent) 10%,transparent); color:var(--rdf-accent); font:500 9px/1 var(--rdf-mono); }
.rdf-social { display:flex; gap:6px; }
.rdf-social a { display:grid; place-items:center; width:32px; height:32px; border:1px solid var(--rdf-line); border-radius:7px; }
.rdf-social a:hover { color:var(--rdf-accent); }
.rdf-bar { z-index:2; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px 16px; padding:10px var(--rdf-pad); border-top:1px solid var(--rdf-line); color:var(--rdf-muted); font-size:12px; }
.rdf-credit { display:inline-flex; align-items:center; gap:4px; }
.rdf-heart { color:var(--rdf-heart); }
.rdf-scene { position:relative; z-index:1; overflow:hidden; }
.rdf-scene canvas { position:absolute; inset:auto auto 0 0; max-width:none; image-rendering:pixelated; }
.rdf-alt { position:absolute; top:0; left:0; z-index:2; pointer-events:none; opacity:0; color:var(--rdf-ink); font:500 10px/1 var(--rdf-mono); transition:opacity .2s ease; }
.rdf-alt i { position:absolute; left:-3px; top:-3px; width:6px; height:6px; border-radius:50%; background:var(--rdf-accent); box-shadow:0 0 0 2px var(--rdf-paper); }
.rdf-alt b { position:absolute; left:0; bottom:6px; width:1px; height:20px; background:currentColor; }
.rdf-alt span { position:absolute; left:0; bottom:26px; transform:translateX(-50%); white-space:nowrap; padding:5px; border:1px solid var(--rdf-line); border-radius:4px; background:var(--rdf-paper); }
@media (max-width:760px) {
  .rdf-top { grid-template-columns:1fr; gap:22px 14px; }
  .rdf-navigation { grid-template-columns:repeat(2,minmax(0,1fr)); }
}
@media (prefers-reduced-motion:reduce) {
  .rdf-root .rdf-r,.rdf-root .rdf-frame::before,.rdf-root .rdf-frame::after { opacity:1; translate:none; filter:none; transform:none; transition:none; }
}
`;

export default function RidgelineDitherFooter({
  name = "Ridgeline",
  brandHref = "#",
  logo,
  tagline,
  columns = [],
  socials = [],
  copyright,
  credit = null,
  preset = "auto",
  palette,
  seed = 7,
  ridges = 6,
  pixel = 2,
  mist = 0.8,
  drift = 1,
  radius = 130,
  interactive = true,
  altimeter = true,
  fullBleed = false,
  framed = true,
  maxWidth = "1120px",
  fontFamily = "system-ui, sans-serif",
  monoFamily = "ui-monospace, monospace",
  height = "680px",
  sceneMinHeight = "260px",
  className = "",
}: RidgelineDitherFooterProps) {
  const rootRef = React.useRef<HTMLElement>(null);
  const sceneRef = React.useRef<HTMLDivElement>(null);
  const canvasRef = React.useRef<HTMLCanvasElement>(null);
  const altRef = React.useRef<HTMLDivElement>(null);
  const altTextRef = React.useRef<HTMLSpanElement>(null);
  const [revealed, setRevealed] = React.useState(false);
  const [dark, setDark] = React.useState(false);

  React.useEffect(() => {
    if (preset !== "auto") return;
    const root = rootRef.current;
    const read = () => setDark(Boolean(root?.closest(".dark")));
    const observer = new MutationObserver(read);
    read();
    for (let node = root?.parentElement; node; node = node.parentElement) {
      observer.observe(node, { attributes: true, attributeFilter: ["class"] });
    }
    return () => observer.disconnect();
  }, [preset]);

  const base = PRESETS[preset === "auto" ? (dark ? "night" : "evergreen") : preset];
  const colors = { ...base, ...palette };
  const tones = colors.tones.length >= 2 ? colors.tones : base.tones;
  const toneKey = [colors.paper, ...tones.slice(1)].join(",");
  const layers = clamp(Math.round(ridges), 2, 9);

  React.useEffect(() => {
    const root = rootRef.current;
    const scene = sceneRef.current;
    const canvas = canvasRef.current;
    const alt = altRef.current;
    const altText = altTextRef.current;
    if (!root || !scene || !canvas || !alt || !altText) return;

    const ctx = canvas.getContext("2d");
    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");
    const ditherColors = toneKey.split(",").map((tone) => rdfPack(rdfHex(tone) ?? [128, 128, 128]));
    const depth = Array.from({ length: layers }, (_, index) => index / (layers - 1));
    let cols = 1, rows = 1, margin = 4, scale = 2, fogWidth = 1;
    let image: ImageData | undefined;
    let buffer: Uint32Array;
    let crests: Float32Array[] = [];
    let mistDepths: Float32Array[] = [];
    let shifted = new Float32Array();
    let reveal = new Float32Array();
    let fog = new Float32Array();
    let revealAt: number | undefined;
    let visible = false;
    let frame = 0;
    let lastTick = performance.now();
    let lastDraw = 0;
    let targetX = 0, targetY = 0, pointerX = 0, pointerY = 0;
    let targetTilt = 0, tilt = 0, clearing = 0, wind = 0, fogOffset = 0, gustDelta = 0;
    let inside = false;

    function layout() {
      if (!ctx || !scene || !canvas) return;
      const { width, height } = scene.getBoundingClientRect();
      // Cap the backing buffer on ultrawide screens while keeping the crisp CSS pixels.
      scale = Math.max(1, Math.round(pixel), Math.ceil(width / 800), Math.ceil(height / 340));
      cols = Math.max(8, Math.ceil(width / scale));
      rows = Math.max(8, Math.ceil(height / scale));
      canvas.width = cols;
      canvas.height = rows;
      canvas.style.width = `${cols * scale}px`;
      canvas.style.height = `${rows * scale}px`;
      image = ctx.createImageData(cols, rows);
      buffer = new Uint32Array(image.data.buffer);
      margin = Math.ceil(cols * 0.045) + 3;
      const ceiling = rows * 0.19;
      crests = depth.map((_, i) => rdfRidgeline(cols, rows, i, layers, seed, margin)
        .map((value) => value < ceiling ? ceiling + (value - ceiling) * 0.2 : value));
      mistDepths = depth.map((k, i) => crests[i].map((_, x) => rows * (0.08 + 0.42 * k)
        * (0.45 + 1.1 * rdfFbm((x - margin) / cols * 4, i * 5.3, seed + 9, 2))));
      fogWidth = (cols >> 1) + 2;
      fog = new Float32Array(fogWidth * ((rows >> 1) + 2));
      shifted = new Float32Array(layers * cols);
      reveal = new Float32Array(layers);
    }

    function draw(now: number) {
      if (!ctx || !image || !alt || !altText || revealAt === undefined) return;
      const reduced = motion.matches;
      const age = reduced ? Infinity : now - revealAt;
      const elapsed = clamp(now - lastTick, 0, 64);
      lastTick = now;
      const ease = 1 - 0.82 ** (elapsed / 16.7);
      const slow = 1 - 0.93 ** (elapsed / 16.7);
      const active = inside && interactive && !reduced;
      pointerX += (targetX - pointerX) * ease;
      pointerY += (targetY - pointerY) * ease;
      clearing += (Number(active) - clearing) * slow;
      tilt += ((interactive && !reduced ? targetTilt : 0) - tilt) * slow;
      wind *= 0.965 ** (elapsed / 16.7);
      gustDelta += wind * elapsed / 1000;
      if (!reduced) fogOffset += elapsed * Math.max(0, drift) * 0.000045;
      const fogTime = reduced ? 0 : fogOffset + gustDelta;

      for (let index = 0; index < fog.length; index++) {
        const nx = (index % fogWidth) * 9 / cols + fogTime;
        const ny = Math.floor(index / fogWidth) * 4.4 / rows;
        const warp = rdfNoise(nx * 0.45 - fogTime * 0.6, ny * 0.8, 77) * 0.6;
        fog[index] = rdfSmooth(0.3, 0.74, rdfFbm(nx + warp, ny + warp * 0.4, 31, 3));
      }
      const shifts = depth.map((k, i) => {
        reveal[i] = rdfEase((age - 350 - i * 170) / 1220);
        const shift = Math.round(tilt * (0.25 + k) * 0.75 * (margin - 3));
        for (let x = 0; x < cols; x++) {
          shifted[i * cols + x] = crests[i][x + margin + shift] + (1 - reveal[i]) * rows * 0.09;
        }
        return shift;
      });

      const lift = 1 - rdfEase((age - 850) / 1700);
      const mistStrength = clamp(mist);
      const radiusSquared = Math.max(1, radius / scale) ** 2;
      for (let y = 0; y < rows; y++) {
        const fade = rdfSmooth(0, rows * 0.33, y);
        const fogRow = (y >> 1) * fogWidth;
        const ditherRow = (y & 7) * 8;
        const verticalDistance = (y - pointerY) * 1.5;
        for (let x = 0; x < cols; x++) {
          let layer = layers - 1;
          while (layer >= 0 && y < shifted[layer * cols + x]) layer--;
          let tone = 0.04 * rdfSmooth(rows * 0.15, rows * 0.6, y);
          let fogFactor = 0.3;
          if (layer >= 0) {
            const k = depth[layer];
            const crest = shifted[layer * cols + x];
            const at = x + margin + shifts[layer];
            const distance = y - crest;
            const pool = mistDepths[layer][at];
            const slope = crests[layer][at + 2] - crests[layer][at - 2];
            tone = (0.16 + 0.76 * k ** 1.6) * (1 - rdfSmooth(0, pool, distance) * (0.88 - 0.45 * k));
            tone += clamp(slope * 0.06, -0.2, 0.2) * (1 - rdfSmooth(0, pool * 0.5, distance));
            tone += (rdfHash(x + Math.round(crest * 7), distance | 0, layer) - 0.5) * 0.07 * k;
            tone *= reveal[layer];
            fogFactor = 0.95 - 0.5 * k;
          }
          let haze = fog[fogRow + (x >> 1)] * mistStrength * fogFactor;
          if (!reduced && clearing > 0.01) {
            const distance = ((x - pointerX) ** 2 + verticalDistance ** 2) / radiusSquared;
            if (distance < 4) {
              const clear = clearing * Math.exp(-distance);
              haze *= 1 - clear * 0.92;
              if (layer >= 0) tone += clear * 0.16 * reveal[layer];
            }
          }
          haze = clamp(haze + lift * 0.55);
          tone = (Math.min(0.93, tone) * (1 - haze) + 0.09 * haze * (1 - lift)) * fade;
          buffer[y * cols + x] = ditherColors[rdfDither(tone, ditherColors.length, RDF_BAYER[ditherRow + (x & 7)])];
        }
      }
      ctx.putImageData(image, 0, 0);

      let showAltitude = false;
      if (altimeter && inside && !reduced && age > 1500) {
        const x = Math.round(clamp(pointerX, 0, cols - 1));
        for (let i = layers - 1; i >= 0; i--) {
          const crest = shifted[i * cols + x];
          if (pointerY < crest - 6) continue;
          alt.style.transform = `translate(${clamp(x * scale, 36, (cols - 1) * scale - 36)}px,${crest * scale}px)`;
          const label = `${rdfElevation(crest, rows, i, layers).toLocaleString("en-US")} m`;
          if (label !== altText.textContent) altText.textContent = label;
          showAltitude = true;
          break;
        }
      }
      alt.style.opacity = showAltitude ? "1" : "0";
    }

    function tick(now: number) {
      frame = 0;
      if (!visible || revealAt === undefined) return;
      const reduced = motion.matches;
      const animating = now - revealAt < 3100 || inside || Math.abs(wind) > 0.01 || clearing > 0.01 || Math.abs(tilt - targetTilt) > 0.005;
      if (reduced || animating || now - lastDraw > 33) {
        draw(now);
        lastDraw = now;
      }
      if (!reduced && (animating || drift > 0)) wake();
    }

    function wake() {
      if (ctx && !frame && visible && revealAt !== undefined) frame = requestAnimationFrame(tick);
    }

    function onMove(event: PointerEvent) {
      if ((!interactive && !altimeter) || motion.matches || !scene || event.pointerType === "touch") return;
      const bounds = scene.getBoundingClientRect();
      targetX = (event.clientX - bounds.left) / scale;
      targetY = (event.clientY - bounds.top) / scale;
      targetTilt = interactive ? clamp(targetX / cols * 2 - 1, -1, 1) : 0;
      if (!inside) {
        pointerX = targetX;
        pointerY = targetY;
        lastTick = performance.now();
      }
      inside = true;
      wake();
    }

    function onLeave() {
      targetTilt = 0;
      inside = false;
      wake();
    }

    function onClick(event: MouseEvent) {
      if (!interactive || motion.matches || !scene) return;
      wind += event.clientX < scene.getBoundingClientRect().left + cols * scale / 2 ? 1.4 : -1.4;
      wake();
    }

    function onMotionChange() {
      onLeave();
      wind = 0;
      tilt = 0;
      clearing = 0;
      if (visible) draw(performance.now());
      wake();
    }

    layout();
    const intersection = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) {
        lastTick = performance.now();
        revealAt ??= lastTick;
        setRevealed(true);
        wake();
      } else {
        cancelAnimationFrame(frame);
        frame = 0;
      }
    });
    // Observe the landscape, not the link columns: on a small screen the artwork can be below the fold.
    const revealObserver = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        setRevealed(true);
        revealObserver.disconnect();
      }
    });
    intersection.observe(scene);
    revealObserver.observe(root);
    const resize = new ResizeObserver(() => {
      layout();
      if (visible) draw(performance.now());
      wake();
    });
    resize.observe(scene);
    scene.addEventListener("pointermove", onMove);
    scene.addEventListener("pointerleave", onLeave);
    scene.addEventListener("click", onClick);
    motion.addEventListener("change", onMotionChange);

    return () => {
      cancelAnimationFrame(frame);
      intersection.disconnect();
      revealObserver.disconnect();
      resize.disconnect();
      scene.removeEventListener("pointermove", onMove);
      scene.removeEventListener("pointerleave", onLeave);
      scene.removeEventListener("click", onClick);
      motion.removeEventListener("change", onMotionChange);
    };
  }, [altimeter, drift, interactive, layers, mist, pixel, radius, seed, toneKey]);

  return (
    <footer ref={rootRef} className={`rdf-root ${revealed ? "rdf-in" : ""} ${fullBleed ? "rdf-full-bleed" : ""} ${framed ? "" : "rdf-unframed"} ${className}`} style={{
      minHeight: height,
      "--rdf-scene-min": sceneMinHeight,
      "--rdf-paper": colors.paper,
      "--rdf-ink": colors.ink,
      "--rdf-muted": colors.muted,
      "--rdf-line": colors.line,
      "--rdf-heart": colors.heart,
      "--rdf-accent": tones[Math.max(1, tones.length - 2)],
      "--rdf-columns": columns.length,
      "--rdf-max": maxWidth,
      "--rdf-sans": fontFamily,
      "--rdf-mono": monoFamily,
    } as React.CSSProperties}>
      <style>{RDF_CSS}</style>
      <div className="rdf-frame">
        <div className="rdf-top">
          <div className="rdf-brand">
            <a className="rdf-logo rdf-r" style={delay(140)} href={brandHref}>
              {logo ?? <svg className="rdf-mark" viewBox="0 0 30 21" aria-hidden="true"><path fill="currentColor" d="M0 21 10.5 3 16 12.2 20.5 6.5 30 21Z" /></svg>}
              <span>{name}</span>
            </a>
            {tagline && <p className="rdf-tag rdf-r" style={delay(230)}>{tagline}</p>}
            {socials.length > 0 && <ul className="rdf-social">
              {socials.map(({ icon, href, label }, index) => {
                if (!href) return null;
                const Icon = icon === "x" ? null : SOCIAL_ICONS[icon];
                return <li className="rdf-r" key={icon} style={delay(320 + index * 60)}>
                  <a href={href} aria-label={label ?? SOCIAL_NAMES[icon]}>{Icon ? <Icon size={15} aria-hidden="true" /> : <span aria-hidden="true">𝕏</span>}</a>
                </li>;
              })}
            </ul>}
          </div>
          {columns.length > 0 && (
            <div className="rdf-navigation">
              {columns.map(({ title, links }, index) => (
                <nav className="rdf-col" aria-label={title} key={title}>
                  <h3 className="rdf-r" style={delay(260 + index * 100)}>{title}</h3>
                  <ul>{links.map(({ label, href, badge }, linkIndex) => {
                    const content = <>{label}{badge && <span className="rdf-badge">{badge}</span>}</>;
                    return <li className="rdf-r" key={label} style={delay(330 + index * 100 + linkIndex * 50)}>
                      {href ? <a className="rdf-link" href={href}>{content}</a> : <span className="rdf-link">{content}</span>}
                    </li>;
                  })}</ul>
                </nav>
              ))}
            </div>
          )}
        </div>
        <div className="rdf-bar rdf-r" style={delay(780)}>
          <p>{copyright ?? `© ${new Date().getFullYear()} ${name}`}</p>
          {credit && <a className="rdf-credit" href={credit.href}>Made with <Heart className="rdf-heart" size={11} aria-label="love" /> by {credit.label}</a>}
        </div>
        <div className="rdf-scene" ref={sceneRef} aria-hidden="true">
          <canvas ref={canvasRef} />
          <div className="rdf-alt" ref={altRef}><b /><i /><span ref={altTextRef} /></div>
        </div>
      </div>
    </footer>
  );
}

function delay(ms: number) {
  return { "--d": ms } as React.CSSProperties;
}
