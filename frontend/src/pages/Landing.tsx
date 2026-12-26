import { Link } from 'react-router-dom';
import {
  Shield, Radar, MessagesSquare, FileSearch, Link2, ChartNoAxesGantt, FileText,
  Upload, ScanSearch, Search, ArrowRight, Lock, EyeOff, CheckCircle2,
} from 'lucide-react';

const features = [
  { icon: Upload, title: 'Multi-input Investigation', text: 'Bring in WhatsApp or Telegram exports, screenshots, URLs and raw text — one workspace for every clue.' },
  { icon: MessagesSquare, title: 'Crowd Signal Detection', text: 'Surface near-identical promotional messages and testimonial templates posted across participants.' },
  { icon: FileSearch, title: 'Investment Claim Analysis', text: 'Track recurring claims like guaranteed returns and risk-free investing as they circulate and reappear.' },
  { icon: Link2, title: 'URL Investigation', text: 'Spot repeated links and suspicious destinations shared inside promotional bursts.' },
  { icon: ChartNoAxesGantt, title: 'Behavioural Timeline', text: 'Replay message activity over time and pinpoint unusual bursts with minute-level precision.' },
  { icon: FileText, title: 'Evidence-based Reports', text: 'Export a structured, evidence-linked investigation report with explainable indicators.' },
];

const steps = [
  { icon: Upload, title: 'Upload suspicious information', text: 'Chat exports, screenshots, links or pasted text. The platform accepts all of it.' },
  { icon: ScanSearch, title: 'Analyse group-level patterns', text: 'The engine looks for repetition, synchronised bursts and templated claims — not keywords alone.' },
  { icon: Search, title: 'Investigate supporting evidence', text: 'Drill from every indicator into the underlying messages, timings and participants involved.' },
  { icon: FileText, title: 'Generate a report', text: 'Compile findings into a downloadable forensic report with limitations and disclaimers included.' },
];

export default function Landing() {
  return (
    <div>
      {/* Hero */}
      <section className="bg-hero-grid">
        <div className="mx-auto max-w-7xl px-4 pb-20 pt-16 text-center sm:px-6 sm:pt-24 lg:pb-28">
          <span className="mock-banner mx-auto">Demonstration build · synthetic data</span>
          <h1 className="mx-auto mt-6 max-w-4xl text-4xl font-bold tracking-tight sm:text-5xl lg:text-6xl">
            See Beyond the Messages.{' '}
            <span className="bg-gradient-to-r from-primary-400 via-electric to-accent-400 bg-clip-text text-transparent">
              Detect the Patterns.
            </span>
          </h1>
          <p className="mx-auto mt-6 max-w-2xl text-base leading-relaxed text-slate-400 sm:text-lg">
            An AI-powered investigation platform uncovering suspicious investment promotions, manufactured social proof
            and coordinated group behaviour.
          </p>
          <div className="mt-9 flex flex-col items-center justify-center gap-3 sm:flex-row">
            <Link to="/investigation" className="btn-primary px-6 py-3 text-base">
              <Radar className="h-5 w-5" /> Start Investigation
            </Link>
            <a href="#features" className="btn-ghost px-6 py-3 text-base">
              Explore Features <ArrowRight className="h-4 w-4" />
            </a>
          </div>

          {/* Dashboard preview strip */}
          <div className="card mx-auto mt-16 max-w-4xl p-6 text-left sm:p-8">
            <div className="flex items-center justify-between border-b border-navy-700/60 pb-4">
              <div className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full bg-danger-400/70" />
                <span className="h-2.5 w-2.5 rounded-full bg-warning-400/70" />
                <span className="h-2.5 w-2.5 rounded-full bg-success-500/70" />
              </div>
              <span className="font-mono text-xs text-slate-500">crowd-signal / overview</span>
            </div>
            <div className="mt-6 grid gap-4 sm:grid-cols-3">
              {[
                { k: 'Similar promotional messages', v: '34', tone: 'text-danger-300' },
                { k: 'Activity bursts detected', v: '2', tone: 'text-warning-400' },
                { k: 'Recurring investment claims', v: '4', tone: 'text-primary-300' },
              ].map((s) => (
                <div key={s.k} className="rounded-xl border border-navy-700/70 bg-navy-850/70 p-4">
                  <p className="text-xs uppercase tracking-wider text-slate-500">{s.k}</p>
                  <p className={`mt-1 font-display text-3xl font-semibold ${s.tone}`}>{s.v}</p>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* Features */}
      <section id="features" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-16 sm:px-6 lg:py-24">
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="text-3xl font-bold sm:text-4xl">Built for pattern investigation</h2>
          <p className="mt-4 text-slate-400">
            Group-level behavioural analysis instead of simple scam-keyword matching. Every indicator links back to
            observable evidence.
          </p>
        </div>
        <div className="mt-12 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {features.map((f) => (
            <div key={f.title} className="card card-pad transition-all duration-200 hover:-translate-y-1 hover:border-primary-500/40 hover:shadow-glow">
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-primary-600/30 to-accent-500/20 text-primary-300">
                <f.icon className="h-5 w-5" />
              </span>
              <h3 className="mt-4 text-base font-semibold">{f.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-400">{f.text}</p>
            </div>
          ))}
        </div>
      </section>

      {/* How it works */}
      <section id="how-it-works" className="scroll-mt-20 border-y border-navy-700/60 bg-navy-900/40 py-16 lg:py-24">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="mx-auto max-w-2xl text-center">
            <h2 className="text-3xl font-bold sm:text-4xl">How it works</h2>
            <p className="mt-4 text-slate-400">Four steps from raw messages to an evidence-based report.</p>
          </div>
          <ol className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((s, i) => (
              <li key={s.title} className="relative card card-pad">
                <span className="font-mono text-xs text-primary-400">STEP {i + 1}</span>
                <span className="mt-3 flex h-10 w-10 items-center justify-center rounded-xl bg-primary-600/20 text-primary-300">
                  <s.icon className="h-5 w-5" />
                </span>
                <h3 className="mt-3 text-base font-semibold">{s.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* Privacy */}
      <section id="about" className="mx-auto max-w-7xl scroll-mt-20 px-4 py-16 sm:px-6 lg:py-24">
        <div className="grid items-center gap-10 lg:grid-cols-2">
          <div>
            <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-success-500/15 text-success-400">
              <Lock className="h-6 w-6" />
            </span>
            <h2 className="mt-5 text-3xl font-bold sm:text-4xl">Privacy-conscious by design</h2>
            <p className="mt-4 leading-relaxed text-slate-400">
              Investigations should never require exposing the people behind the messages. Participants are reduced to
              anonymised labels, raw content stays local wherever possible, and every finding is explained through
              observable behaviour — never through unverifiable identity claims.
            </p>
            <ul className="mt-6 space-y-3">
              {[
                'Participants shown as placeholder labels, never as identities.',
                'No findings label a person as a scammer.',
                'No findings declare a group fraudulent — only indicators are presented.',
                'Every visualisation links back to the underlying evidence.',
              ].map((p) => (
                <li key={p} className="flex items-start gap-2.5 text-sm text-slate-300">
                  <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success-400" /> {p}
                </li>
              ))}
            </ul>
          </div>
          <div className="card card-pad">
            <div className="flex items-center gap-3 border-b border-navy-700/60 pb-4">
              <EyeOff className="h-5 w-5 text-primary-300" />
              <h3 className="text-base font-semibold">Responsible analysis principles</h3>
            </div>
            <dl className="mt-5 space-y-4 text-sm">
              {[
                ['Explainable indicators', 'Each risk score is a composite of named, inspectable behaviours — burst volume, message similarity, claim repetition — not a black-box verdict.'],
                ['Evidence first', 'Findings link to timestamps, participants and message references so a human reviewer can verify everything.'],
                ['Human judgement', 'The platform prepares evidence for an investigator; conclusions remain with the investigator.'],
              ].map(([t, d]) => (
                <div key={t} className="rounded-xl border border-navy-700/70 bg-navy-850/60 p-4">
                  <dt className="font-semibold text-white">{t}</dt>
                  <dd className="mt-1 leading-relaxed text-slate-400">{d}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>
      </section>

      {/* CTA */}
      <section className="border-t border-navy-700/60 bg-hero-grid py-16 lg:py-20">
        <div className="mx-auto max-w-3xl px-4 text-center sm:px-6">
          <Shield className="mx-auto h-10 w-10 text-primary-400" />
          <h2 className="mt-4 text-3xl font-bold sm:text-4xl">Ready to look closer?</h2>
          <p className="mt-3 text-slate-400">Open the investigation workspace and explore the full demonstration with synthetic data.</p>
          <Link to="/investigation" className="btn-primary mt-7 px-6 py-3 text-base">
            <Radar className="h-5 w-5" /> Start Investigation
          </Link>
        </div>
      </section>
    </div>
  );
}
