import ParticleCanvas from './ParticleCanvas';

interface LandingPageProps {
  onEnter: () => void;
}

export default function LandingPage({ onEnter }: LandingPageProps) {
  return (
    <div className="landing">
      {/* ─── UNIFIED SCROLL-DRIVEN PARTICLE ENGINE: SLOTH → LIGHTBULB → AMBIENT ── */}
      <ParticleCanvas mode="landing" particleCount={140} className="landing-fixed-canvas" />

      {/* ─── HERO ───────────────────────────────────────────────────────── */}
      <section className="landing-hero" aria-labelledby="hero-heading">

        {/* Nav bar overlay */}
        <nav className="landing-nav" aria-label="SlothOS landing navigation">
          <div className="landing-nav-brand">
            <img
              src="/slothos-icon-sm.webp"
              alt="SlothOS icon"
              width={32}
              height={32}
              className="landing-nav-icon"
            />
            <span className="landing-nav-wordmark">SlothOS</span>
          </div>
          <button
            id="landing-enter-btn-nav"
            className="btn-cta-sm"
            onClick={onEnter}
            aria-label="Open SlothOS workspace"
          >
            Launch App
          </button>
        </nav>

        {/* Hero content */}
        <div className="landing-hero-content">
          <div className="landing-hero-eyebrow">
            <span className="eyebrow-dot" aria-hidden="true" />
            <span>100% Local · Zero Cloud · Open Weight</span>
          </div>

          <h1 id="hero-heading" className="landing-hero-title">
            Drop it.
            <br />
            <span className="landing-hero-title-grad">Forget it.</span>
            <br />
            It&apos;s handled.
          </h1>

          <p className="landing-hero-sub">
            SlothOS is the private-first AI life-admin assistant that lives on your&nbsp;Mac.
            Scan your bills, notices, and contracts — Gemma 2B extracts every deadline,
            amount, and obligation without a single byte leaving your machine.
          </p>

          <div className="landing-hero-actions">
            <button
              id="landing-enter-btn-hero"
              className="btn-cta"
              onClick={onEnter}
              aria-label="Enter SlothOS workspace"
            >
              <span>Enter SlothOS</span>
              <ArrowRight />
            </button>
            <a
              href="#how-it-works"
              className="btn-ghost"
              aria-label="Learn how SlothOS works"
            >
              See How It Works
            </a>
          </div>

          <div className="landing-hero-badges" aria-label="Key technology facts">
            <div className="hero-badge">
              <ShieldIcon />
              <span>On-Device Inference</span>
            </div>
            <div className="hero-badge">
              <ChipIcon />
              <span>Gemma 2B via Ollama</span>
            </div>
            <div className="hero-badge">
              <LockIcon />
              <span>No API Keys Required</span>
            </div>
          </div>
        </div>

        {/* Scroll cue */}
        <div className="landing-scroll-cue" aria-hidden="true">
          <div className="scroll-cue-line" />
          <span>scroll</span>
        </div>
      </section>

      {/* ─── PROBLEM ────────────────────────────────────────────────────── */}
      <section className="landing-section landing-problem" id="problem" aria-labelledby="problem-heading">
        <div className="landing-section-inner">
          <div className="section-eyebrow">The Problem</div>
          <h2 id="problem-heading" className="section-title">
            Life admin is<br />
            <span className="grad-text">silently drowning you.</span>
          </h2>

          <div className="problem-grid">
            <ProblemCard
              icon="📬"
              title="Paper avalanche"
              body="Bills, renewal notices, council letters — they pile up, get lost, and then surprise you with a £100 late-payment penalty."
            />
            <ProblemCard
              icon="☁️"
              title="Cloud privacy risk"
              body="Uploading utility bills and bank statements to third-party AI tools exposes your most sensitive personal data to unknown data policies."
            />
            <ProblemCard
              icon="🗓️"
              title="Deadline blindspot"
              body="You know roughly when the insurance is due. But exactly? On which day? With what amount? You can never be sure until it's urgent."
            />
          </div>
        </div>
      </section>

      {/* ─── HOW IT WORKS ───────────────────────────────────────────────── */}
      <section className="landing-section landing-how" id="how-it-works" aria-labelledby="how-heading">
        <div className="landing-section-inner">
          <div className="section-eyebrow">How It Works</div>
          <h2 id="how-heading" className="section-title">
            Three steps from chaos<br />
            <span className="grad-text">to clarity.</span>
          </h2>

          <div className="steps-grid">
            <StepCard
              step="01"
              icon="📥"
              title="Drop any document"
              body="Drag a PDF, photo, or text file into SlothOS. On-device OCR (Apple Vision) reads images. PDFs are parsed text-natively. Everything stays local."
            />
            <StepCard
              step="02"
              icon="🧠"
              title="Gemma extracts facts"
              body="A local Gemma 2B inference pass finds every deadline, amount, account number, and obligation — with quoted evidence from the source text."
            />
            <StepCard
              step="03"
              icon="📊"
              title="You stay in control"
              body="Review, confirm, or dismiss each extracted task. Ask follow-up questions in plain English. Cross-reference multiple documents for conflicts."
            />
          </div>
        </div>
      </section>

      {/* ─── CAPABILITIES ───────────────────────────────────────────────── */}
      <section className="landing-section landing-caps" id="capabilities" aria-labelledby="caps-heading">
        <div className="landing-section-inner">
          <div className="section-eyebrow">Capabilities</div>
          <h2 id="caps-heading" className="section-title">
            An entire admin brain,<br />
            <span className="grad-text">offline by design.</span>
          </h2>

          <div className="caps-grid">
            <CapCard
              icon="🔍"
              title="Ask SlothOS"
              body="Evidence-grounded Q&A across your entire document library. Every answer comes with quoted, verified source text."
              accent="violet"
            />
            <CapCard
              icon="🔗"
              title="Cross-Doc Intelligence"
              body="Detect conflicts, amount discrepancies, and deadline overlaps across multiple documents in a single analysis pass."
              accent="teal"
            />
            <CapCard
              icon="🌅"
              title="Daily Briefing"
              body="Wake up to a smart summary: overdue tasks, amounts due this week, and what needs your attention today."
              accent="gold"
            />
            <CapCard
              icon="📋"
              title="Task Lifecycle"
              body="Confirm, dismiss, or complete extracted tasks. Deadlines are tracked with human-readable urgency labels."
              accent="rose"
            />
            <CapCard
              icon="📸"
              title="On-Device OCR"
              body="Apple Vision Framework reads handwritten notes, photo receipts, and printed forms with no cloud round-trip."
              accent="violet"
            />
            <CapCard
              icon="🔒"
              title="Zero Telemetry"
              body="No analytics, no tracking, no server. Your data never leaves localhost:8000. Not even the LLM prompt escapes your machine."
              accent="teal"
            />
          </div>
        </div>
      </section>

      {/* ─── PRIVACY ────────────────────────────────────────────────────── */}
      <section className="landing-section landing-privacy" id="privacy" aria-labelledby="privacy-heading">
        <div className="landing-section-inner landing-privacy-inner">
          <div className="landing-privacy-text">
            <div className="section-eyebrow">Privacy Architecture</div>
            <h2 id="privacy-heading" className="section-title">
              Your documents<br />
              <span className="grad-text">never leave your machine.</span>
            </h2>
            <p className="section-body">
              SlothOS is built around a simple guarantee: every computation —
              OCR, LLM inference, vector search, and conversation storage —
              runs on your hardware. No remote API calls, no subscriptions,
              no data harvesting.
            </p>
            <ul className="privacy-list" aria-label="Privacy guarantees">
              <li><CheckIcon />SQLite on-disk storage, never synced remotely</li>
              <li><CheckIcon />Ollama local runtime — Gemma weights stay on your Mac</li>
              <li><CheckIcon />Apple Vision for OCR — processed entirely by the Neural Engine</li>
              <li><CheckIcon />SHA-256 deduplication prevents re-ingestion of identical files</li>
              <li><CheckIcon />Prompt-injection defences embedded in every LLM call</li>
            </ul>
          </div>
          <div className="landing-privacy-visual" aria-hidden="true">
            <div className="privacy-orb">
              <div className="privacy-orb-inner">
                <LockBigIcon />
                <span>Local Only</span>
              </div>
              <div className="privacy-orbit privacy-orbit-1">
                <div className="privacy-orbit-dot" style={{ '--hue': '265' } as React.CSSProperties} />
              </div>
              <div className="privacy-orbit privacy-orbit-2">
                <div className="privacy-orbit-dot" style={{ '--hue': '175' } as React.CSSProperties} />
              </div>
              <div className="privacy-orbit privacy-orbit-3">
                <div className="privacy-orbit-dot" style={{ '--hue': '310' } as React.CSSProperties} />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* ─── CTA ────────────────────────────────────────────────────────── */}
      <section className="landing-section landing-cta" id="get-started" aria-labelledby="cta-heading">
        <div className="landing-section-inner landing-cta-inner">
          <div className="cta-glow" aria-hidden="true" />
          <h2 id="cta-heading" className="section-title landing-cta-title">
            Ready to take back<br />
            <span className="grad-text">control of your admin?</span>
          </h2>
          <p className="section-body landing-cta-body">
            SlothOS is already running on your machine. No install needed.
            Just open the workspace and drop your first document.
          </p>
          <button
            id="landing-enter-btn-cta"
            className="btn-cta btn-cta-large"
            onClick={onEnter}
            aria-label="Enter SlothOS workspace now"
          >
            <span>Open SlothOS Workspace</span>
            <ArrowRight />
          </button>
          <p className="cta-footnote">
            Runs on macOS · Requires Ollama with gemma2:2b · Open source
          </p>
        </div>
      </section>

      {/* ─── FOOTER ─────────────────────────────────────────────────────── */}
      <footer className="landing-footer" aria-label="SlothOS site footer">
        <div className="landing-footer-inner">
          <div className="landing-footer-brand">
            <img
              src="/slothos-icon-sm.webp"
              alt="SlothOS icon"
              width={24}
              height={24}
            />
            <span>SlothOS</span>
          </div>
          <p className="landing-footer-copy">
            Local-First AI Life-Admin Assistant · Built for Hacktoberfest 2026
          </p>
          <button
            className="landing-footer-enter"
            onClick={onEnter}
            aria-label="Enter workspace from footer"
          >
            Launch App →
          </button>
        </div>
      </footer>
    </div>
  );
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function ProblemCard({ icon, title, body }: { icon: string; title: string; body: string }) {
  return (
    <div className="problem-card">
      <div className="problem-card-icon" aria-hidden="true">{icon}</div>
      <h3 className="problem-card-title">{title}</h3>
      <p className="problem-card-body">{body}</p>
    </div>
  );
}

function StepCard({ step, icon, title, body }: { step: string; icon: string; title: string; body: string }) {
  return (
    <div className="step-card">
      <div className="step-card-header">
        <div className="step-num" aria-hidden="true">{step}</div>
        <div className="step-icon" aria-hidden="true">{icon}</div>
      </div>
      <h3 className="step-card-title">{title}</h3>
      <p className="step-card-body">{body}</p>
    </div>
  );
}

type Accent = 'violet' | 'teal' | 'gold' | 'rose';

function CapCard({ icon, title, body, accent }: { icon: string; title: string; body: string; accent: Accent }) {
  return (
    <div className={`cap-card cap-card-${accent}`}>
      <div className="cap-card-icon" aria-hidden="true">{icon}</div>
      <h3 className="cap-card-title">{title}</h3>
      <p className="cap-card-body">{body}</p>
    </div>
  );
}

// ─── SVG Icons ────────────────────────────────────────────────────────────────

function ArrowRight() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  );
}

function ShieldIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  );
}

function ChipIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <rect x="9" y="9" width="6" height="6" rx="1" stroke="currentColor" strokeWidth="2"/>
      <path d="M9 3v2M15 3v2M9 19v2M15 19v2M3 9h2M3 15h2M19 9h2M19 15h2" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
    </svg>
  );
}

function LockIcon() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <rect x="3" y="11" width="18" height="11" rx="2" stroke="currentColor" strokeWidth="2"/>
      <path d="M7 11V7a5 5 0 0110 0v4" stroke="currentColor" strokeWidth="2" strokeLinecap="round"/>
    </svg>
  );
}

function LockBigIcon() {
  return (
    <svg width="36" height="36" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false">
      <rect x="3" y="11" width="18" height="11" rx="2" stroke="currentColor" strokeWidth="1.5"/>
      <path d="M7 11V7a5 5 0 0110 0v4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round"/>
      <circle cx="12" cy="16" r="1.5" fill="currentColor"/>
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" aria-hidden="true" focusable="false" style={{ flexShrink: 0, color: 'var(--accent-teal)' }}>
      <path d="M20 6L9 17l-5-5" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round"/>
    </svg>
  );
}
