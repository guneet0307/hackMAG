import jsPDF from 'jspdf';
import { ArrowLeft, Download, Printer, FileText, ShieldAlert } from 'lucide-react';
import { Link } from 'react-router-dom';
import PageHeader from '@/components/navigation/PageHeader';
import { formatDateTime, riskStyles } from '@/utils/format';
import {
  activityBursts, evidenceRecords, investmentClaims,
  riskOverview, sharedUrls, similarityGroups,
} from '@/data/mockData';
import EmptyState from '@/components/common/EmptyState';
import { useInvestigation } from '@/context/InvestigationContext';
import { isBackendAnalysisResponse, type BackendAnalysisResponse, type EvidenceRecord } from '@/types/investigation';

function Section({ id, title, children }: { id: string; title: string; children: React.ReactNode }) {
  return (
    <section id={id} className="card card-pad" aria-labelledby={`${id}-h`}>
      <h2 id={`${id}-h`} className="mb-3 text-lg font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function EvidenceTable({ records }: { records: EvidenceRecord[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-navy-700/70">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead>
          <tr className="border-b border-navy-700/70 bg-navy-850 text-xs uppercase tracking-wider text-slate-500">
            <th scope="col" className="px-4 py-3 font-medium">Evidence ID</th>
            <th scope="col" className="px-4 py-3 font-medium">Category</th>
            <th scope="col" className="px-4 py-3 font-medium">Timestamp</th>
            <th scope="col" className="px-4 py-3 font-medium">Description</th>
            <th scope="col" className="px-4 py-3 font-medium">Message ref.</th>
          </tr>
        </thead>
        <tbody>
          {records.map((r) => (
            <tr key={r.id} className="border-b border-navy-800 last:border-0 hover:bg-navy-850/50">
              <td className="px-4 py-3 font-mono text-xs text-primary-300">{r.id}</td>
              <td className="px-4 py-3 text-xs text-slate-300">{r.category}</td>
              <td className="px-4 py-3 text-xs text-slate-400">{formatDateTime(r.timestamp)}</td>
              <td className="px-4 py-3 text-xs leading-relaxed text-slate-300">{r.description}</td>
              <td className="px-4 py-3 font-mono text-xs text-slate-400">{r.messageRef}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function formatBackendValue(value: unknown): string {
  if (typeof value === 'string') return value;
  const formatted = JSON.stringify(value, null, 2);
  return formatted ?? String(value);
}

function generateBackendPdf(response: BackendAnalysisResponse) {
  const doc = new jsPDF({ unit: 'pt', format: 'a4' });
  const margin = 48;
  const width = doc.internal.pageSize.getWidth() - margin * 2;
  let y = margin;

  const line = (text: string, size = 10, style: 'normal' | 'bold' = 'normal', gap = 6) => {
    doc.setFont('helvetica', style);
    doc.setFontSize(size);
    doc.setTextColor('#1a2233');
    const lines = doc.splitTextToSize(text, width);
    lines.forEach((wrappedLine: string) => {
      if (y > doc.internal.pageSize.getHeight() - margin) {
        doc.addPage();
        y = margin;
      }
      doc.text(wrappedLine, margin, y);
      y += size + 2;
    });
    y += gap;
  };

  line('Investment Group Forensics', 18, 'bold', 2);
  line('Backend analysis result — generated from the selected response', 11, 'normal', 14);
  line(`Filename: ${response.filename}`, 10, 'bold');
  line(`Platform: ${response.platform}`, 10);
  line(`Format: ${response.format}`, 10);
  line(`Total messages: ${response.total_messages}`, 10);
  line(`Overall score: ${response.overall_score} / ${response.max_possible_score}`, 10);
  line(`Risk level: ${response.risk_level}`, 10, 'bold', 14);
  line('Explanation', 13, 'bold', 4);
  line(response.explanation, 10, 'normal', 12);

  const optionalFields: Array<[string, unknown]> = [
    ['Parse summary', response.parse_summary],
    ['Categories', response.categories],
    ['Missing categories', response.missing_categories],
    ['Top suspicious senders', response.top_suspicious_senders],
    ['Weights used', response.weights_used],
    ['Thresholds used', response.thresholds_used],
    ['Semantic analysis', response.semantic_analysis],
    ['ML analysis', response.ml_analysis],
    ['Message grades', response.message_grades],
  ];
  optionalFields.forEach(([label, value]) => {
    if (value === undefined || value === null) return;
    line(label, 13, 'bold', 4);
    line(formatBackendValue(value), 9, 'normal', 10);
  });

  line('Disclaimer', 13, 'bold', 4);
  line(response.disclaimer, 10, 'normal', 0);

  const safeFilename = response.filename.replace(/[^a-zA-Z0-9_-]+/g, '-');
  doc.save(`analysis-result-${safeFilename}.pdf`);
}

export default function Report() {
  const { investigation } = useInvestigation();
  const backendResponse = investigation && isBackendAnalysisResponse(investigation) ? investigation : null;

  if (!investigation) {
    return (
      <div className="mx-auto max-w-5xl">
        <PageHeader
          title="Investigation Report"
          subtitle="A report is available after selecting an investigation result."
          breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Investigation Report' }]}
        />
        <EmptyState
          title="No investigation selected"
          description="Start a chat-file analysis or select an investigation before viewing or exporting a report."
          action={<Link to="/investigation" className="btn-primary mt-2"><FileText className="h-4 w-4" /> Start Investigation</Link>}
        />
      </div>
    );
  }

  if (backendResponse) {
    return (
      <div className="mx-auto max-w-5xl">
        <PageHeader
          title="Backend Analysis Result"
          subtitle={`Analysis response for ${backendResponse.filename}`}
          breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Analysis Result' }]}
          actions={
            <>
              <span className="provenance-badge provenance-backend">Backend analysis result</span>
              <button onClick={() => generateBackendPdf(backendResponse)} className="btn-primary">
                <Download className="h-4 w-4" /> Download PDF
              </button>
              <button onClick={() => window.print()} className="btn-ghost">
                <Printer className="h-4 w-4" /> Print Result
              </button>
              <Link to="/dashboard" className="btn-ghost">
                <ArrowLeft className="h-4 w-4" /> Back to Dashboard
              </Link>
            </>
          }
        />
        <section className="card card-pad" aria-label="Backend analysis response">
          <dl className="grid gap-4 sm:grid-cols-2">
            <div><dt className="text-xs text-slate-500">Platform</dt><dd className="mt-1 text-sm text-slate-200">{backendResponse.platform}</dd></div>
            <div><dt className="text-xs text-slate-500">Format</dt><dd className="mt-1 text-sm text-slate-200">{backendResponse.format}</dd></div>
            <div><dt className="text-xs text-slate-500">Total messages</dt><dd className="mt-1 text-sm text-slate-200">{backendResponse.total_messages}</dd></div>
            <div><dt className="text-xs text-slate-500">Risk level</dt><dd className="mt-1 text-sm text-slate-200">{backendResponse.risk_level}</dd></div>
            <div><dt className="text-xs text-slate-500">Overall score</dt><dd className="mt-1 text-sm text-slate-200">{backendResponse.overall_score} / {backendResponse.max_possible_score}</dd></div>
          </dl>
          <h2 className="mt-6 text-base font-semibold">Explanation</h2>
          <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-slate-300">{backendResponse.explanation}</p>
          {[
            ['Parse summary', backendResponse.parse_summary],
            ['Categories', backendResponse.categories],
            ['Missing categories', backendResponse.missing_categories],
            ['Top suspicious senders', backendResponse.top_suspicious_senders],
            ['Weights used', backendResponse.weights_used],
            ['Thresholds used', backendResponse.thresholds_used],
            ['Semantic analysis', backendResponse.semantic_analysis],
            ['ML analysis', backendResponse.ml_analysis],
            ['Message grades', backendResponse.message_grades],
          ].map(([label, value]) => value !== null && value !== undefined && (
            <div key={label as string} className="mt-5">
              <h2 className="text-base font-semibold">{label as string}</h2>
              <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-xl border border-navy-700 bg-navy-950/70 p-3 text-xs leading-relaxed text-slate-300">{formatBackendValue(value)}</pre>
            </div>
          ))}
          <p className="mt-5 border-t border-navy-700 pt-4 text-xs leading-relaxed text-slate-400">{backendResponse.disclaimer}</p>
        </section>
      </div>
    );
  }

  const demoInvestigation = 'source' in investigation ? investigation : null;
  if (!demoInvestigation || demoInvestigation.source !== 'synthetic-demo') {
    return (
      <div className="mx-auto max-w-5xl">
        <PageHeader
          title="Investigation Report"
          subtitle="A report cannot be generated from this result shape without additional confirmed report data."
          breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Investigation Report' }]}
          actions={<span className="provenance-badge provenance-backend">Backend analysis result</span>}
        />
        <EmptyState
          title="Report data unavailable"
          description="No report export is available for this result. Synthetic sample findings are not substituted."
          action={<Link to="/dashboard" className="btn-ghost mt-2"><ArrowLeft className="h-4 w-4" /> Back to Dashboard</Link>}
        />
      </div>
    );
  }

  const caseId = demoInvestigation.investigationId;

  const generatePdf = () => {
    const doc = new jsPDF({ unit: 'pt', format: 'a4' });
    const margin = 48;
    const width = doc.internal.pageSize.getWidth() - margin * 2;
    let y = margin;

    const line = (text: string, size = 10, style: 'normal' | 'bold' = 'normal', color = '#1a2233', gap = 6) => {
      doc.setFont('helvetica', style);
      doc.setFontSize(size);
      doc.setTextColor(color);
      const lines = doc.splitTextToSize(text, width);
      lines.forEach((l: string) => {
        if (y > doc.internal.pageSize.getHeight() - margin) {
          doc.addPage();
          y = margin;
        }
        doc.text(l, margin, y);
        y += size + 2;
      });
      y += gap;
    };

    line('Investment Group Forensics', 18, 'bold', '#312e81', 2);
    line('Synthetic demonstration report for the selected demo investigation', 11, 'normal', '#475569', 14);

    line(`Sample case ID: ${caseId}`, 10, 'bold');
    line(`Generated: ${new Date().toLocaleString()}`, 10);
    line('Data source: Synthetic demonstration sample', 10, 'normal', '#b45309', 14);

    line('1. Investigation Overview', 13, 'bold', '#312e81', 6);
    line('Multi-input investigation of a 10-participant investment group conversation over a 3-day window (15–17 December 2026). Inputs analysed: chat exports, screenshots, URLs and pasted text.', 10);
    line(`Total messages analysed: ${evidenceRecords.length ? 150 : 0} (synthetic sample)`, 10);
    line(`Overall risk indicator: ${riskOverview.score}/100 (${riskOverview.level} indicators)`, 10, 'bold', '#b45309', 14);

    line('2. Executive Summary', 13, 'bold', '#312e81', 6);
    line('The conversation shows repeated promotional wording shared across several participants, testimonial-style messages following a common template, two statistically unusual activity bursts, and repeated sharing of a small set of URLs. These patterns are behavioural indicators only. They do not establish that any participant is a scammer or that the group is fraudulent.', 10, 'normal', '#1a2233', 14);

    line('3. Similar Promotional Messages', 13, 'bold', '#312e81', 6);
    similarityGroups.forEach((g) => {
      line(`• ${g.label} — ${g.similarity}% similarity, ${g.messageCount} messages, senders: ${g.senders.join(', ')}. ${g.evidence}`, 10);
    });
    y += 4;

    line('4. Activity Burst Findings', 13, 'bold', '#312e81', 6);
    activityBursts.forEach((b) => {
      line(`• ${formatDateTime(b.start)} — ${b.messageCount} messages in ${Math.round(b.messageCount / b.avgBaseline)}× the hourly baseline. ${b.description}`, 10);
    });
    y += 4;

    line('5. Recurring Investment Claims', 13, 'bold', '#312e81', 6);
    investmentClaims.forEach((c) => {
      line(`• ${c.claim} — posted ${c.occurrences} times by ${c.senders.join(', ')}. Example: "${c.example}"`, 10);
    });
    y += 4;

    line('6. URL Indicators', 13, 'bold', '#312e81', 6);
    sharedUrls.forEach((u) => {
      line(`• ${u.url} — ${u.appearances} appearances (${u.indicator} indicator). ${u.note}`, 10);
    });
    y += 4;

    line('7. Supporting Evidence', 13, 'bold', '#312e81', 6);
    evidenceRecords.forEach((e) => {
      line(`• [${e.id}] (${e.category}, ${formatDateTime(e.timestamp)}, ref ${e.messageRef}) ${e.description}`, 10);
    });
    y += 4;

    line('8. Recommended Actions', 13, 'bold', '#312e81', 6);
    [
      'Preserve the original chat exports and screenshots in unmodified form for chain-of-custody purposes.',
      'Have a human investigator review each burst window against the cited message references.',
      'Where URLs resolve to live destinations, request takedown review through the appropriate channel.',
      'Consider reporting the matter to the relevant financial-conduct authority if independent evidence supports it.',
    ].forEach((a) => line(`• ${a}`, 10));
    y += 4;

    line('9. Limitations and Disclaimer', 13, 'bold', '#312e81', 6);
    line('This report was generated from synthetic demonstration data and/or pre-production analysis components. Indicators describe observed behavioural patterns; they are not proof of fraud, and no individual or group is labelled a scammer or fraudulent by this document. Conclusions rest with the human investigator.', 10, 'normal', '#475569');

    doc.save(`investigation-report-${caseId}.pdf`);
  };

  const riskTone = riskOverview.score >= 76 ? 'high' : riskOverview.score >= 51 ? 'medium' : 'low';

  return (
    <div className="mx-auto max-w-5xl">
      <PageHeader
        title="Investigation Report"
        subtitle={`Synthetic demonstration report · selected demo case ${caseId}`}
        breadcrumbs={[{ label: 'Dashboard', to: '/dashboard' }, { label: 'Investigation Report' }]}
        actions={
          <>
            <span className="mock-banner">Synthetic demonstration data</span>
            <button onClick={generatePdf} className="btn-primary">
              <Download className="h-4 w-4" /> Download PDF
            </button>
            <button onClick={() => window.print()} className="btn-ghost">
              <Printer className="h-4 w-4" /> Print Report
            </button>
            <a href="/dashboard" className="btn-ghost">
              <ArrowLeft className="h-4 w-4" /> Back to Dashboard
            </a>
          </>
        }
      />

      <div className="space-y-5">
        <Section id="overview" title="1. Investigation Overview">
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              ['Case ID', caseId],
              ['Window analysed', '15–17 Dec 2026 (3 days)'],
              ['Participants', '10 (anonymised labels)'],
            ].map(([k, v]) => (
              <div key={k} className="rounded-xl border border-navy-700 bg-navy-850/70 p-4">
                <p className="text-xs uppercase tracking-wider text-slate-500">{k}</p>
                <p className="mt-1 text-sm font-semibold text-white">{v}</p>
              </div>
            ))}
          </div>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Multi-input investigation of a suspicious investment group conversation. The analysis examined chat exports,
            screenshots, shared URLs and pasted messages, looking for repeated promotional wording, templated
            testimonials, recurring claims, unusual activity bursts and repeated link sharing.
          </p>
        </Section>

        <Section id="risk" title="2. Risk Indicator">
          <div className="flex flex-col items-center gap-4 sm:flex-row sm:gap-8">
            <div className="relative flex h-32 w-32 items-center justify-center">
              <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" role="img" aria-label={`Risk score ${riskOverview.score} of 100`}>
                <circle cx="60" cy="60" r="50" fill="none" stroke="#1a2a4f" strokeWidth="10" />
                <circle
                  cx="60" cy="60" r="50" fill="none" stroke={riskOverview.score >= 76 ? '#ef4444' : riskOverview.score >= 51 ? '#f97316' : '#22c55e'}
                  strokeWidth="10" strokeLinecap="round"
                  strokeDasharray={2 * Math.PI * 50}
                  strokeDashoffset={2 * Math.PI * 50 * (1 - riskOverview.score / 100)}
                />
              </svg>
              <span className="absolute font-display text-3xl font-bold text-white">{riskOverview.score}</span>
            </div>
            <div>
              <span className={`badge ${riskStyles[riskTone]}`}>{riskOverview.level} indicators</span>
              <p className="mt-3 max-w-lg text-sm leading-relaxed text-slate-300">
                The score is a composite of named behavioural indicators (message similarity, burst volume, claim
                repetition, URL reuse). It is an investigative aid, not a verdict.
              </p>
            </div>
          </div>
        </Section>

        <Section id="summary" title="3. Executive Summary">
          <p className="text-sm leading-relaxed text-slate-300">
            Over the three-day window, the conversation exhibits four families of behavioural indicators:
          </p>
          <ul className="mt-3 space-y-2 text-sm text-slate-300">
            <li className="flex gap-2"><FileText className="mt-0.5 h-4 w-4 shrink-0 text-primary-300" />Near-identical promotional messages (up to 94% text similarity) posted by multiple participants.</li>
            <li className="flex gap-2"><FileText className="mt-0.5 h-4 w-4 shrink-0 text-primary-300" />Two activity bursts, the largest producing 48 messages in 40 minutes — roughly six times the hourly baseline.</li>
            <li className="flex gap-2"><FileText className="mt-0.5 h-4 w-4 shrink-0 text-primary-300" />Four recurring investment claims (guaranteed returns, risk-free investment, doubled money, VIP opportunity) circulating repeatedly.</li>
            <li className="flex gap-2"><FileText className="mt-0.5 h-4 w-4 shrink-0 text-primary-300" />A small set of URLs shared exclusively within promotional content, including one posted only at burst onset.</li>
          </ul>
          <p className="mt-4 rounded-xl border border-primary-500/30 bg-primary-600/10 p-3 text-xs leading-relaxed text-slate-300">
            <ShieldAlert className="mr-1.5 inline h-4 w-4 text-primary-300" />
            These are indicators of possible coordinated promotion, not conclusions. No participant is labelled a
            scammer and the group is not declared fraudulent.
          </p>
        </Section>

        <Section id="promo" title="4. Similar Promotional Messages">
          <ul className="space-y-3">
            {similarityGroups.map((g) => (
              <li key={g.id} className="rounded-xl border border-navy-700 bg-navy-850/70 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-white">{g.label}</h3>
                  <span className={`badge ${riskStyles[g.risk]}`}>{g.similarity}% similar \u00b7 {g.messageCount} messages</span>
                </div>
                <p className="mt-2 text-xs leading-relaxed text-slate-400">{g.evidence}</p>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="bursts" title="5. Activity Burst Findings">
          <ul className="space-y-3">
            {activityBursts.map((b) => (
              <li key={b.id} className="rounded-xl border border-navy-700 bg-navy-850/70 p-4">
                <h3 className="text-sm font-semibold text-white">{formatDateTime(b.start)} — {b.messageCount} messages</h3>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">{b.description}</p>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="claims" title="6. Recurring Investment Claims">
          <ul className="grid gap-3 sm:grid-cols-2">
            {investmentClaims.map((c) => (
              <li key={c.id} className="rounded-xl border border-navy-700 bg-navy-850/70 p-4">
                <h3 className="text-sm font-semibold text-white">{c.claim}</h3>
                <p className="mt-1 text-xs text-slate-400">{c.occurrences} occurrences \u00b7 {c.senders.join(', ')}</p>
                <p className="mt-2 text-xs italic leading-relaxed text-slate-500">&ldquo;{c.example}&rdquo;</p>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="urls" title="7. URL Indicators">
          <ul className="space-y-3">
            {sharedUrls.map((u) => (
              <li key={u.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-navy-700 bg-navy-850/70 p-4">
                <div>
                  <h3 className="font-mono text-xs text-accent-300">{u.url}</h3>
                  <p className="mt-1 text-xs text-slate-500">{u.note}</p>
                </div>
                <span className={`badge ${riskStyles[u.indicator === 'high' ? 'high' : u.indicator === 'medium' ? 'medium' : 'low']}`}>{u.appearances} appearances</span>
              </li>
            ))}
          </ul>
        </Section>

        <Section id="evidence" title="8. Supporting Evidence">
          <EvidenceTable records={evidenceRecords} />
        </Section>

        <Section id="actions" title="9. Recommended Actions">
          <ol className="list-decimal space-y-2 pl-5 text-sm text-slate-300">
            <li>Preserve the original chat exports and screenshots unmodified, for chain-of-custody purposes.</li>
            <li>Have a human investigator review each burst window against the cited message references.</li>
            <li>Where URLs resolve to live destinations, consider a takedown review through the appropriate channel.</li>
            <li>If independent evidence supports concern, report the matter to the relevant financial-conduct authority.</li>
          </ol>
        </Section>

        <Section id="limitations" title="10. Limitations and Disclaimer">
          <p className="text-sm leading-relaxed text-slate-300">
            This report was produced from synthetic demonstration data and pre-production analysis components. It must
            not be relied upon as verified fraud detection. Behavioural indicators describe observed patterns only;
            similar wording or synchronised posting can have innocent explanations and does not prove coordination,
            shared identity, or intent. The platform does not label individuals as scammers and does not declare groups
            fraudulent. Final conclusions rest with a qualified human investigator.
          </p>
        </Section>
      </div>
    </div>
  );
}
