import { ArrowRight, ArrowUpRight, Check, ChevronDown, Clock3, Copy, GitBranch, Github, Layers3, Pause, Play } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { PointerEvent } from "react";

import "@fontsource/instrument-serif/latin-400.css";
import { MeshMascot } from "@/components/MeshMascot";
import { FaqDrawer, type FaqCard } from "@/components/ui/faq-drawer";
import RidgelineDitherFooter, { RDF_BAYER, rdfDither } from "@/components/ui/ridgeline-dither-footer";
import "./landing-page.css";

const repo = "https://github.com/MDMOINAKHTARR/MemoryMesh";
const agentExamples = [
  { label: "Claude Code", icon: "claude-code" },
  { label: "Codex", icon: "codex" },
  { label: "OpenCode", icon: "opencode" },
  { label: "Gemini CLI", icon: "gemini-cli" },
  { label: "DeepSeek", icon: "deepseek", note: "via a client" },
];
const setupSteps = {
  skill: {
    label: "Install the skill",
    filename: "Terminal",
    code: `npx skills add ${repo} --skill memorymesh`,
  },
  mcp: {
    label: "Register MCP",
    filename: ".mcp.json",
    code: `{
  "mcpServers": {
    "memorymesh": {
      "command": "uv",
      "args": [
        "run", "--directory",
        "/path/to/memorymesh/backend",
        "python", "-m", "app.mcp"
      ],
      "env": {
        "MEMORYMESH_API_URL": "http://localhost:8000"
      }
    }
  }
}`,
  },
} as const;
type SetupStep = keyof typeof setupSteps;

const productLinks = [
  { label: "Timeline", detail: "See a past answer", href: "#memory-demo" },
  { label: "Decisions", detail: "See why facts change", href: "#decisions" },
  { label: "Scope", detail: "Separate environments", href: "#scope" },
  { label: "Agent skill", detail: "Install the skill", href: "#connect" },
];

const integrations = [
  { label: "REST API", detail: "Read and write claims over HTTP", example: "GET /query", href: `${repo}#integrations` },
  { label: "Python SDK", detail: "Use MemoryMesh from Python", example: "from memorymesh import Mesh", href: `${repo}/tree/main/sdk/memorymesh` },
  { label: "MCP", detail: "Connect an agent to memory tools", example: "memory_query", href: `${repo}/blob/main/docs/agent_demo.md` },
  { label: "Agent Skills", detail: "Teach an agent when to use memory", example: "npx skills add …", href: `${repo}/tree/main/skills/memorymesh` },
];

const snapshots = {
  current: {
    date: "JUL 15, 2026",
    version: "3.12",
    status: "Current",
    valid: "Jun 1, 2026 → present",
    event: "Replaced Python 3.10",
    detail: "The June deployment replaced Python 3.10. The older claim is still in the timeline.",
  },
  historical: {
    date: "MAR 15, 2026",
    version: "3.10",
    status: "Historical",
    valid: "Mar 1 → Jun 1, 2026",
    event: "Later replaced by 3.12",
    detail: "On March 15, Python 3.10 was still in use. Python 3.12 didn’t take effect until June.",
  },
};

const metrics = [
  { value: "98.1", label: "Current-answer accuracy", baseline: "53.8" },
  { value: "96.1", label: "Historical-answer accuracy", baseline: "61.9" },
  { value: "0.7", label: "Stale answers", baseline: "30.2" },
];

const faqCards: readonly FaqCard[] = [
  {
    id: "claims", tab: "Basics", q: "What does MemoryMesh remember?",
    a: "It stores structured claims with a source, scope, and validity dates. The workspace lets you inspect those claims and the decisions that changed them.",
  },
  {
    id: "history", tab: "History", q: "Can I ask what was true on an earlier date?",
    a: "Yes. Query with an as_of date to retrieve evidence that was valid then. Omit the date to see the current answer.",
  },
  {
    id: "conflicts", tab: "Review", q: "What happens when sources disagree?",
    a: "The decision engine compares the evidence and records why it kept, replaced, or set aside a claim. Uncertain updates can be held for human review.",
  },
  {
    id: "scope", tab: "Scope", q: "Can staging and production have different answers?",
    a: "Yes. Scope tags keep facts from different environments separate. Pass the relevant scope when you query to get the answer for that environment.",
  },
  {
    id: "setup", tab: "Setup", q: "Do I need both the skill and MCP?",
    a: "The skill gives your agent guidance; MCP exposes tools that can actually access memory. Start the MemoryMesh API and configure MCP in your client to let the agent read and write claims.",
  },
  {
    id: "model", tab: "Models", q: "Does MemoryMesh require an LLM provider?",
    a: "No. Local mode accepts structured claims and uses local embeddings. An optional language model can help extract facts from text and classify ambiguous relationships.",
  },
  {
    id: "storage", tab: "Storage", q: "Where is my memory stored?",
    a: "The MemoryMesh backend stores claims and their decisions in SQLite. When you run it locally, that database lives on the machine running the backend.",
  },
];

function moveGradient(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== "mouse") return;
  const { currentTarget, clientX, clientY } = event;
  const bounds = currentTarget.getBoundingClientRect();
  currentTarget.style.setProperty("--glow-x", `${clientX - bounds.left}px`);
  currentTarget.style.setProperty("--glow-y", `${clientY - bounds.top}px`);
}

function SkyBackground() {
  const stageRef = useRef<HTMLDivElement>(null);
  const sizeRef = useRef<HTMLSpanElement>(null);
  const lensRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const stage = stageRef.current;
    const size = sizeRef.current;
    const lens = lensRef.current;
    const hero = stage?.parentElement;
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!stage || !size || !lens || !hero || !canvas || !context) return;

    const sky = new Image();
    const motion = window.matchMedia("(prefers-reduced-motion: no-preference)");
    let drawnWidth = 0;
    let bounds = hero.getBoundingClientRect();
    let active = false;
    let pointerX = 0;
    let pointerY = 0;
    let targetX = 0;
    let targetY = 0;
    let x = 0;
    let y = 0;
    let animation = 0;
    let lastFrame = 0;

    function draw() {
      if (!stage || !size || !canvas || !context || !sky.naturalWidth) return;

      const width = size.getBoundingClientRect().width;
      stage.style.setProperty("--mm-dither-width", `${width}px`);
      stage.style.setProperty("--mm-dither-left", `${(stage.clientWidth - width) / 2}px`);
      restLens();
      if (!width || width === drawnWidth) return;
      drawnWidth = width;

      // Cache the full dithered plate; pointer movement only repositions the lens.
      const pixelSize = Math.max(3, Math.ceil(width / 800));
      canvas.width = Math.max(1, Math.round(width / pixelSize));
      canvas.height = Math.max(1, Math.round(canvas.width * sky.naturalHeight / sky.naturalWidth));
      context.imageSmoothingQuality = "high";
      context.drawImage(sky, 0, 0, canvas.width, canvas.height);

      // Use the footer's dot matrix on luminance so the print texture preserves the sky's colors.
      const frame = context.getImageData(0, 0, canvas.width, canvas.height);
      const levels = 12;
      for (let y = 0; y < canvas.height; y++) {
        for (let x = 0; x < canvas.width; x++) {
          const offset = (y * canvas.width + x) * 4;
          const brightness = frame.data[offset] * 0.2126 + frame.data[offset + 1] * 0.7152 + frame.data[offset + 2] * 0.0722;
          const threshold = RDF_BAYER[(y & 7) * 8 + (x & 7)];
          const level = rdfDither(brightness / 255, levels, threshold);
          const difference = (level * 255) / (levels - 1) - brightness;
          frame.data[offset] += difference;
          frame.data[offset + 1] += difference;
          frame.data[offset + 2] += difference;
        }
      }
      context.putImageData(frame, 0, 0);
      stage.dataset.pixelsReady = "true";
    }

    function placeLens() {
      lens?.style.setProperty("--mm-lens-x", `${x.toFixed(2)}px`);
      lens?.style.setProperty("--mm-lens-y", `${y.toFixed(2)}px`);
    }

    function animate(now: number) {
      animation = 0;
      if (!active) return;

      const elapsed = lastFrame ? Math.min(now - lastFrame, 32) : 16;
      const blend = 1 - Math.exp(-elapsed / 47);
      lastFrame = now;
      x += (targetX - x) * blend;
      y += (targetY - y) * blend;
      if (Math.abs(targetX - x) + Math.abs(targetY - y) < 0.25) {
        x = targetX;
        y = targetY;
        lastFrame = 0;
      } else {
        animation = requestAnimationFrame(animate);
      }
      placeLens();
    }

    function updateTarget() {
      targetX = pointerX - bounds.left;
      targetY = pointerY - bounds.top;
      if (!animation && (x !== targetX || y !== targetY)) animation = requestAnimationFrame(animate);
    }

    function onMove(event: globalThis.PointerEvent) {
      if (!motion.matches || event.pointerType === "touch" || !hero || !lens) return;
      pointerX = event.clientX;
      pointerY = event.clientY;
      if (!active) {
        bounds = hero.getBoundingClientRect();
        x = pointerX - bounds.left;
        y = pointerY - bounds.top;
        placeLens();
        lens.dataset.active = "true";
        active = true;
      }
      updateTarget();
    }

    function onLeave() {
      active = false;
      lens?.removeAttribute("data-active");
      cancelAnimationFrame(animation);
      animation = 0;
      lastFrame = 0;
      restLens();
    }

    function restLens() {
      if (active || !stage) return;
      x = stage.clientWidth / 2;
      y = stage.clientHeight / 4;
      placeLens();
    }

    function refreshBounds() {
      if (!active || !hero) return;
      bounds = hero.getBoundingClientRect();
      if (pointerX < bounds.left || pointerX >= bounds.right || pointerY < bounds.top || pointerY >= bounds.bottom) {
        onLeave();
      } else {
        updateTarget();
      }
    }

    function onMotionChange() {
      if (!motion.matches) onLeave();
    }

    sky.onload = draw;
    sky.src = "/memorymesh-sky.svg";
    const resize = new ResizeObserver(() => {
      draw();
      refreshBounds();
    });
    resize.observe(stage);
    resize.observe(size);
    hero.addEventListener("pointermove", onMove, { passive: true });
    hero.addEventListener("pointerleave", onLeave);
    window.addEventListener("scroll", refreshBounds, { passive: true });
    motion.addEventListener("change", onMotionChange);
    return () => {
      onLeave();
      sky.onload = null;
      resize.disconnect();
      hero.removeEventListener("pointermove", onMove);
      hero.removeEventListener("pointerleave", onLeave);
      window.removeEventListener("scroll", refreshBounds);
      motion.removeEventListener("change", onMotionChange);
    };
  }, []);

  return (
    <div className="mm-sky" ref={stageRef} aria-hidden="true">
      <span className="mm-sky-size" ref={sizeRef} />
      <div className="mm-sky-pixels" ref={lensRef}><canvas ref={canvasRef} /></div>
    </div>
  );
}

function SetupSnippet({ step }: { step: SetupStep }) {
  const setup = setupSteps[step];
  const [status, setStatus] = useState<"idle" | "copied" | "unavailable">("idle");
  const repoNameStart = repo.lastIndexOf("/") + 1;

  async function copyCommand() {
    try {
      await navigator.clipboard.writeText(setup.code);
      setStatus("copied");
    } catch {
      setStatus("unavailable");
    }
  }

  return (
    <div className="mm-install">
      <div className="mm-install-header">
        <span>{setup.filename}</span>
        <button type="button" onClick={copyCommand} aria-label={`${status === "copied" ? "Copied" : "Copy"} ${step === "skill" ? "install command" : "MCP configuration"}`}>
          {status === "copied" ? <Check size={14} /> : <Copy size={14} />}
          {status === "copied" ? "Copied" : "Copy"}
        </button>
      </div>
      <pre tabIndex={0} aria-label={setup.filename}>
        <code>{step === "skill" ? <>
          <span>npx skills add</span>{" "}{repo.slice(0, repoNameStart)}<wbr />{repo.slice(repoNameStart)}{" "}
          <span className="mm-code-flag">--skill memorymesh</span>
        </> : setup.code}</code>
      </pre>
      <p className={status === "unavailable" ? "mm-copy-message" : "mm-visually-hidden"} role="status">
        {status === "copied" ? "Copied to clipboard." : status === "unavailable" ? "Clipboard unavailable. Select and copy the text above." : ""}
      </p>
    </div>
  );
}

function AgentCarousel() {
  const [paused, setPaused] = useState(false);
  return (
    <div className="mm-hero-agents">
      <div className="mm-agent-carousel-heading">
        <a href="#connect">Use with an MCP-compatible agent <ArrowRight size={13} aria-hidden="true" /></a>
        <button type="button" aria-label={paused ? "Resume logo carousel" : "Pause logo carousel"} onClick={() => setPaused((value) => !value)}>
          {paused ? <Play size={13} aria-hidden="true" /> : <Pause size={13} aria-hidden="true" />}
        </button>
      </div>
      <div className="mm-agent-carousel" data-paused={paused}>
        <div className="mm-agent-carousel-track">
          {[false, true].map((duplicate) => (
            <ul key={String(duplicate)} aria-hidden={duplicate || undefined} aria-label={duplicate ? undefined : "Coding agents and model examples"}>
              {agentExamples.map(({ label, icon, note }) => (
                <li key={icon}>
                  <img src={`/agent-icons/${icon}.svg`} alt="" width="20" height="20" />
                  <span>{label}{note && <> <small>{note}</small></>}</span>
                </li>
              ))}
            </ul>
          ))}
        </div>
      </div>
    </div>
  );
}

export function LandingPage() {
  const [mode, setMode] = useState<keyof typeof snapshots>("current");
  const snapshot = snapshots[mode];

  return (
    <div className="mm-landing" id="top">
      <a className="mm-skip" href="#main-content">Skip to content</a>
      <header className="mm-nav mm-container">
        <a className="mm-brand" href="/" aria-label="MemoryMesh home">
          <img src="/mesh-mascot.svg" alt="" width="38" height="38" />
          MemoryMesh
        </a>
        <nav className="mm-nav-links" aria-label="Main navigation">
          <a href="#how-it-works">Product</a>
          <a href="#benchmark">Benchmark</a>
          <a href="#connect">Connect an agent</a>
          <a href="#faq">FAQ</a>
        </nav>
        <div className="mm-nav-actions">
          <a className="mm-header-github" href={repo} aria-label="View on GitHub">
            <Github size={20} aria-hidden="true" />
          </a>
          <a className="mm-action-button mm-action-button-small" href="/workspace" aria-label="Open Workspace">
            Workspace <span className="mm-action-icon"><ArrowUpRight size={15} aria-hidden="true" /></span>
          </a>
        </div>
      </header>

      <main id="main-content">
        <section className="mm-hero" aria-labelledby="hero-title">
          <SkyBackground />
          <div className="mm-hero-copy mm-container">
            <p className="mm-hero-mark"><img src="/mesh-mascot.svg" alt="" width="24" height="24" /> Open-source memory for AI agents</p>
            <h1 id="hero-title">Memory that knows<br /> what changed, and why.</h1>
            <p className="mm-hero-description">See what’s true now, what your agent knew before, and which evidence changed the answer.</p>
            <div className="mm-hero-actions">
              <a className="mm-action-button mm-action-button-workspace" href="/workspace">
                View Workspace <span className="mm-action-icon"><ArrowUpRight size={17} aria-hidden="true" /></span>
              </a>
              <a className="mm-action-button" href={repo}>
                View on GitHub <span className="mm-action-icon"><Github size={18} aria-hidden="true" /></span>
              </a>
            </div>
            <AgentCarousel />
          </div>
        </section>

        <nav className="mm-product-index" aria-label="Explore MemoryMesh">
          <div className="mm-hero-links">
            {productLinks.map(({ label, detail, href }, index) => (
              <a href={href} key={label}>
                <span className="mm-index-number" aria-hidden="true">0{index + 1}</span>
                <span className="mm-hero-link-copy"><strong>{label}</strong><small>{detail}</small></span>
                <ArrowRight className="mm-hero-link-arrow" size={16} aria-hidden="true" />
              </a>
            ))}
          </div>
        </nav>

        <section className="mm-section mm-section-band" id="how-it-works" aria-labelledby="how-title">
          <div className="mm-section-header">
            <p className="mm-kicker">The product</p>
            <h2 id="how-title">A memory with a paper trail</h2>
            <p>See the source behind each answer, and what happened when the evidence changed.</p>
          </div>
          <div className="mm-feature-grid">
            <article className="mm-feature">
              <div className="mm-feature-visual" aria-hidden="true">
                <div className="mm-mini-card">
                  <div><GitBranch size={14} /> Deployment update</div>
                  <p><span>Previously</span> Python 3.10</p>
                  <p><span>Current</span> Python 3.12</p>
                  <span className="mm-mini-tag"><Check size={12} /> Replaced on June 1</span>
                </div>
              </div>
              <h3>Explain the change.</h3>
              <p>When a new claim disagrees with an old one, see which record won and why.</p>
              <a href="#decisions">See a decision <span><ArrowRight size={15} /></span></a>
            </article>
            <article className="mm-feature">
              <div className="mm-feature-visual" aria-hidden="true">
                <div className="mm-mini-card mm-mini-timeline">
                  <div><Clock3 size={14} /> Snapshot date</div>
                  <p><span>Mar 15</span><strong>Python 3.10</strong></p>
                  <p><span>Jul 15</span><strong>Python 3.12</strong></p>
                </div>
              </div>
              <h3>Ask about any date.</h3>
              <p>Look up what was recorded at the time, even after the current answer changes.</p>
              <a href="#memory-demo">Try a snapshot <span><ArrowRight size={15} /></span></a>
            </article>
            <article className="mm-feature">
              <div className="mm-feature-visual mm-mini-scopes" aria-hidden="true">
                <div><Layers3 size={14} /> Staging <strong>Postgres 14</strong></div>
                <div><Layers3 size={14} /> Production <strong>Postgres 16</strong></div>
              </div>
              <h3>Keep context separate.</h3>
              <p>Let production and staging have different answers, and hold questionable updates for review.</p>
              <a href="#scope">Compare scopes <span><ArrowRight size={15} /></span></a>
            </article>
          </div>
        </section>

        <section className="mm-section mm-section-band mm-story" aria-labelledby="story-title">
          <div className="mm-section-header">
            <p className="mm-kicker">Core features</p>
            <h2 id="story-title">See what your agent knows</h2>
            <p>Look up a past answer, keep facts scoped to the right environment, and inspect decisions when sources disagree.</p>
          </div>
          <div className="mm-story-row" id="memory-demo">
            <div className="mm-demo-stage mm-grain" onPointerMove={moveGradient}>
              <div className="mm-demo-heading"><span><Clock3 size={15} /> Memory timeline</span><span>Example · Server A</span></div>
              <div className="mm-snapshot">
                <div className="mm-snapshot-result" aria-live="polite">
                  <div className="mm-snapshot-meta"><span>SNAPSHOT / {snapshot.date}</span><span className="mm-status" data-mode={mode}>{snapshot.status}</span></div>
                  <p className="mm-version">Python {snapshot.version}</p>
                  <p className="mm-snapshot-detail">{snapshot.detail}</p>
                  <dl className="mm-claim-facts">
                    <div><dt>Source</dt><dd><GitBranch size={13} /> deploy-bot</dd></div>
                    <div><dt>Validity</dt><dd>{snapshot.valid}</dd></div>
                  </dl>
                </div>
                <div className="mm-snapshot-track" data-mode={mode} aria-hidden="true">
                  <span>Mar 15</span><span>Jun 1 · Update</span><span>Jul 15</span>
                </div>
                <p className="mm-snapshot-event"><GitBranch size={13} /> {snapshot.event}</p>
                <div className="mm-snapshot-controls" role="group" aria-label="Choose a snapshot date">
                  <button type="button" aria-pressed={mode === "current"} onClick={() => setMode("current")}>Current <ArrowRight size={14} /></button>
                  <button type="button" aria-pressed={mode === "historical"} onClick={() => setMode("historical")}>As of Mar 15 <ArrowRight size={14} /></button>
                </div>
              </div>
            </div>
            <div className="mm-story-copy">
              <p className="mm-story-label">01 / Timeline</p>
              <h3>What was true<br /> on that date?</h3>
              <p>Switch dates to see which Python version Server A used in March and which version replaced it.</p>
              <div className="mm-story-proof">
                <a href="#benchmark" className="mm-story-stat">96.1% <span>historical-answer accuracy on ConflictBench-mini</span></a>
                <MeshMascot pose="inspect" className="mm-story-mascot" />
              </div>
            </div>
          </div>
          <div className="mm-story-row mm-story-reverse" id="scope">
            <div className="mm-scope-stage mm-grain">
              <div className="mm-demo-heading"><span><Layers3 size={15} /> Scoped facts</span><span>Example</span></div>
              <div className="mm-scope-card">
                <h4>PostgreSQL versions</h4>
                <p><span className="mm-claim-field">Staging <small>env=staging</small></span><strong>14</strong></p>
                <p><span className="mm-claim-field">Production <small>env=prod</small></span><strong>16</strong></p>
                <div className="mm-record-trail"><span><Check size={14} /> Both claims kept</span><span>infra-ci · Apr 15</span></div>
              </div>
            </div>
            <div className="mm-story-copy">
              <p className="mm-story-label">02 / Scope</p>
              <h3>Separate facts for<br /> separate environments</h3>
              <p>Staging and production can run different versions. MemoryMesh keeps both facts and uses the environment to pick the relevant one.</p>
              <a href={repo}>Explore the code on GitHub <span><Github size={15} aria-hidden="true" /></span></a>
            </div>
          </div>
          <div className="mm-story-row" id="decisions">
            <div className="mm-demo-stage mm-grain" onPointerMove={moveGradient}>
              <div className="mm-demo-heading"><span><GitBranch size={15} /> Decision log</span><span>Example</span></div>
              <div className="mm-scope-card mm-review-card">
                <h4>Held for review</h4>
                <p><span className="mm-claim-field">Current <small>deploy-bot · Official</small></span><b>Python 3.12</b></p>
                <p><span className="mm-claim-field">Unverified report <small>unknown-scraper · Unverified</small></span><b>Python 2.7</b></p>
                <div className="mm-record-trail"><span><Clock3 size={14} /> Waiting for review</span><span>Jun 10</span></div>
              </div>
            </div>
            <div className="mm-story-copy">
              <p className="mm-story-label">03 / Review</p>
              <h3>Know why a claim<br /> was held</h3>
              <p>An unverified report says the server uses Python 2.7. MemoryMesh keeps 3.12 as the current answer and sends the new claim to a reviewer.</p>
              <a href={`${repo}#how-the-engine-decides`}>Read how decisions work <span><ArrowRight size={15} /></span></a>
            </div>
          </div>
        </section>

        <section className="mm-section mm-section-band mm-benchmark-band" id="benchmark" aria-labelledby="benchmark-title">
          <div className="mm-section-header">
            <p className="mm-kicker">Benchmark</p>
            <h2 id="benchmark-title">How accurate are the answers?</h2>
            <p>MemoryMesh versus plain vector search on ConflictBench-mini.</p>
          </div>
          <div className="mm-metric-grid">
            {metrics.map(({ value, label, baseline }) => (
              <article className="mm-metric mm-grain" onPointerMove={moveGradient} key={label}>
                <p className="mm-metric-value">{value}<span>%</span></p>
                <h3>{label}</h3>
                <p>vs. <strong>{baseline}%</strong> for plain vector search</p>
              </article>
            ))}
          </div>
          <div className="mm-benchmark-note">
            <p>ConflictBench-mini is a small test we built: 120 scenarios and 217 questions. On a separate held-out set, current accuracy was 45.6% versus 30.0% for plain vector search.</p>
            <a href={`${repo}/blob/main/benchmarks/results/summary.md`}>Read the results <ArrowUpRight size={15} /></a>
          </div>
        </section>

        <nav className="mm-integration-strip" aria-label="Integration options">
          <div className="mm-strip-heading">
            <h2>Developer integrations</h2>
            <a href={`${repo}#integrations`}>Docs on GitHub <ArrowUpRight size={14} aria-hidden="true" /></a>
          </div>
          <ul className="mm-integrations">
            {integrations.map(({ label, detail, example, href }) => (
              <li key={label}>
                <a href={href}>
                  <span><strong>{label}</strong><small>{detail}</small></span>
                  <code aria-hidden="true">{example}</code>
                  <ArrowUpRight className="mm-integration-arrow" size={15} aria-hidden="true" />
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <section className="mm-section mm-container mm-connect-section" id="connect" aria-labelledby="connect-title">
          <div className="mm-connect">
            <header className="mm-connect-intro">
              <div>
                <p className="mm-setup-eyebrow">Quickstart</p>
                <h2 id="connect-title">Connect your agent.</h2>
              </div>
              <div className="mm-setup-prerequisite">
                <div>
                  <p>Install the skill for guidance, then connect MCP so your agent can read and write claims.</p>
                  <a href={`${repo}#quickstart`}>Run MemoryMesh locally <ArrowUpRight size={14} /></a>
                </div>
                <MeshMascot pose="wave" className="mm-setup-mascot" />
              </div>
            </header>
            <ol className="mm-setup-steps" aria-label="Agent setup steps">
              <li>
                <p className="mm-step-type">Project directory</p>
                <h3>{setupSteps.skill.label}</h3>
                <SetupSnippet step="skill" />
              </li>
              <li>
                <p className="mm-step-type">Agent configuration</p>
                <h3>{setupSteps.mcp.label}</h3>
                <p>With the API running, register the MemoryMesh server in your MCP client.</p>
                <details className="mm-setup-example">
                  <summary>Claude Code configuration <ChevronDown size={16} aria-hidden="true" /></summary>
                  <p>Save this as <code>.mcp.json</code> in your project root and replace the example backend path.</p>
                  <SetupSnippet step="mcp" />
                </details>
                <a href={`${repo}/blob/main/docs/agent_demo.md`}>Read the MCP setup guide <ArrowUpRight size={14} /></a>
              </li>
            </ol>
          </div>
        </section>

        <FaqDrawer
          id="faq"
          className="mm-container mm-faq"
          label="FAQ"
          title="Questions about MemoryMesh"
          lead="Open a card for answers about history, evidence, and setup."
          headArt={<MeshMascot pose="file" className="mm-faq-mascot" />}
          drawer="MemoryMesh / FAQ"
          cards={faqCards}
          open="1"
          finish="aluminium"
          askNote="Have a question the drawer doesn’t cover?"
          askLabel="Ask on GitHub"
          askHref={`${repo}/issues`}
        />
      </main>

      <RidgelineDitherFooter
        className="mm-dither-footer"
        name="MemoryMesh"
        brandHref="#top"
        logo={<img src="/mesh-mascot.svg" alt="" width="48" height="48" />}
        tagline="Good memory has a history. See what changed, when it changed, and why."
        columns={[
          { title: "Product", links: [
            { label: "Timeline demo", href: "#memory-demo" },
            { label: "Benchmark", href: "#benchmark" },
          ] },
          { title: "Developers", links: [
            { label: "Agent setup", href: "#connect" },
            { label: "MCP guide", href: `${repo}/blob/main/docs/agent_demo.md` },
            { label: "Python SDK", href: `${repo}/tree/main/sdk/memorymesh` },
          ] },
          { title: "Project", links: [
            { label: "GitHub", href: repo },
            { label: "Architecture", href: `${repo}/blob/main/docs/architecture.md` },
            { label: "FAQ", href: "#faq" },
            { label: "Back to top", href: "#top" },
          ] },
        ]}
        preset="night"
        palette={{
          paper: "#0d192e",
          ink: "#f5f6fa",
          muted: "#aebed5",
          line: "#355071",
          tones: ["#0d192e", "#162945", "#213a5b", "#315477", "#496e93", "#7598b7", "#adc7dc"],
        }}
        fullBleed
        framed={false}
        seed={23}
        mist={0.74}
        drift={0.72}
        maxWidth="none"
        height="clamp(18rem, 28vw, 24rem)"
        sceneMinHeight="clamp(7rem, 12vw, 10.5rem)"
        fontFamily='"Schibsted Grotesk", sans-serif'
        monoFamily='"IBM Plex Mono", monospace'
      />
    </div>
  );
}
