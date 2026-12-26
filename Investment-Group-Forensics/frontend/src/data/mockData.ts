/**
 * SYNTHETIC MOCK DATA — ILLUSTRATIVE ONLY
 *
 * Every value in this file is fabricated for demonstration purposes.
 * It does NOT represent real analysis of real conversations and must never
 * be presented as verified fraud detection. Replace via the service layer
 * once the FastAPI backend is connected.
 */
import type {
  ActivityBurst,
  ChatMessage,
  EvidenceRecord,
  Finding,
  GraphNode,
  InvestmentClaim,
  SharedUrl,
  SimilarityGroup,
  TimelineEvent,
} from '@/types/investigation';

const SENDER_NAMES = [
  'Participant A', 'Participant B', 'Participant C', 'Participant D',
  'Participant E', 'Participant F', 'Participant G', 'Participant H',
  'Participant I', 'Participant J',
];

function iso(day: number, hour: number, minute: number): string {
  const d = new Date(Date.UTC(2026, 11, day, hour, minute));
  return d.toISOString();
}

/* ------------------------------------------------------------------ */
/* 150-message synthetic conversation (10 participants, 3 days)       */
/* ------------------------------------------------------------------ */

const NORMAL_SNIPPETS = [
  'Good morning everyone, has anyone tried the new freeway route to the office?',
  'The community clean-up is scheduled for Saturday at 10am near the park entrance.',
  'Does anyone have the notes from last week\u2019s residents\u2019 meeting?',
  'Traffic on the ring road was terrible this morning, left twenty minutes early.',
  'My cousin just moved to the neighbourhood, say hi when you see her around.',
  'Reminder: water maintenance on Tuesday between 9am and noon.',
  'Great photos from the weekend hike, thanks for sharing!',
  'Can someone recommend a good bicycle repair shop nearby?',
  'The bakery on the corner reopened under new management, the bread is excellent.',
  'Book club meets Thursday evening, we are finishing chapter twelve.',
  'Anyone else watching the weather warnings for later this week?',
  'Lost a set of keys near the north entrance, please let me know if found.',
  'The school fundraiser exceeded its target this year, well done all.',
  'Does the recycling collection move a day because of the holiday?',
  'Thanks to whoever fixed the fence by the playground, much appreciated.',
];

const PROMO_SNIPPETS = [
  'Join our exclusive VIP investment opportunity \u2014 limited slots for serious members only!',
  'This platform changed my life. Invested small, withdrew huge profits in days.',
  'Guaranteed returns every week. No losses in three years of trading.',
  'Risk-free investment, your capital is fully protected by our partners.',
  'Doubled my money in 14 days. Screenshots available on request.',
  'Only 12 spots left in the elite trading circle. DM to secure yours.',
  'Our AI trading system never loses. Verified payouts daily.',
  'Withdrawals processed within minutes. See my latest payout slip.',
  'Members are earning 40% monthly. Do not miss this window.',
  'Registration closes tonight. After that the VIP group is sealed.',
];

const TESTIMONIAL_SNIPPETS = [
  'I started with 200 and received 1,450 back within two weeks, completely stress free.',
  'I was skeptical at first but my withdrawal of 3,800 landed in my account same day.',
  'Third payout this month, this platform is different from all the others.',
  'My rent was overdue until this group appeared, now I trade with confidence.',
  'From student budget to full time trader in four months, all thanks to this signal team.',
];

const URL_SAMPLES = [
  'https://vip-wealth-circle.net/join',
  'https://t.me/eliteprofitsignal',
  'https://secure-crypto-vault.com/register',
  'https://bit.ly/fastpayouts',
];

function buildMessages(): ChatMessage[] {
  const messages: ChatMessage[] = [];
  let id = 1;
  let seed = 42;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return seed / 2147483647;
  };

  // Day 1 (Dec 15): mostly normal chatter, first promo seeds
  for (let hour = 8; hour <= 22; hour++) {
    const perHour = 3 + Math.floor(rand() * 3); // 3-5 msgs/hour
    for (let m = 0; m < perHour; m++) {
      const minute = Math.floor(rand() * 60);
      const sender = SENDER_NAMES[Math.floor(rand() * SENDER_NAMES.length)];
      const r = rand();
      let content: string;
      let category: ChatMessage['category'] = 'normal';
      let flags: string[] = [];
      if (r < 0.14) {
        content = PROMO_SNIPPETS[Math.floor(rand() * PROMO_SNIPPETS.length)];
        category = 'promotional';
        flags = ['repeated phrasing', 'urgency cue'];
      } else if (r < 0.2) {
        content = TESTIMONIAL_SNIPPETS[Math.floor(rand() * TESTIMONIAL_SNIPPETS.length)];
        category = 'promotional';
        flags = ['testimonial pattern'];
      } else {
        content = NORMAL_SNIPPETS[Math.floor(rand() * NORMAL_SNIPPETS.length)];
      }
      messages.push({ id: id++, sender, timestamp: iso(15, hour, minute), content, category, flags });
    }
  }

  // Day 2 (Dec 16): baseline morning, then a coordinated burst 19:00-19:40
  for (let hour = 7; hour <= 18; hour++) {
    const perHour = 2 + Math.floor(rand() * 3); // 2-4
    for (let m = 0; m < perHour; m++) {
      const minute = Math.floor(rand() * 60);
      const sender = SENDER_NAMES[Math.floor(rand() * SENDER_NAMES.length)];
      const r = rand();
      let content: string;
      let category: ChatMessage['category'] = 'normal';
      let flags: string[] = [];
      if (r < 0.1) {
        content = PROMO_SNIPPETS[Math.floor(rand() * PROMO_SNIPPETS.length)];
        category = 'promotional';
        flags = ['repeated phrasing'];
      } else if (r < 0.16) {
        content = URL_SAMPLES[Math.floor(rand() * URL_SAMPLES.length)];
        category = 'promotional';
        flags = ['shared link'];
      } else {
        content = NORMAL_SNIPPETS[Math.floor(rand() * NORMAL_SNIPPETS.length)];
      }
      messages.push({ id: id++, sender, timestamp: iso(16, hour, minute), content, category, flags });
    }
  }
  // Burst window: 19:00-19:40, ~48 messages, mostly from A/B/C
  const burstSenders = ['Participant A', 'Participant B', 'Participant C'];
  for (let i = 0; i < 48; i++) {
    const minute = 19 * 60 + Math.floor(rand() * 40);
    const sender = burstSenders[i % 3];
    const r = rand();
    let content: string;
    let category: ChatMessage['category'];
    const flags: string[] = ['burst window'];
    if (r < 0.45) {
      content = PROMO_SNIPPETS[i % PROMO_SNIPPETS.length];
      category = 'promotional';
      flags.push('near-identical wording');
    } else if (r < 0.6) {
      content = TESTIMONIAL_SNIPPETS[i % TESTIMONIAL_SNIPPETS.length];
      category = 'promotional';
      flags.push('testimonial pattern');
    } else if (r < 0.7) {
      content = URL_SAMPLES[i % URL_SAMPLES.length];
      category = 'promotional';
      flags.push('shared link');
    } else {
      content = NORMAL_SNIPPETS[i % NORMAL_SNIPPETS.length];
      category = 'normal';
    }
    messages.push({ id: id++, sender, timestamp: iso(16, Math.floor(minute / 60), minute % 60), content, category, flags });
  }

  // Day 3 (Dec 17): quieter, testimonials + recurring claims
  for (let hour = 9; hour <= 21; hour++) {
    const perHour = 2 + Math.floor(rand() * 2);
    for (let m = 0; m < perHour; m++) {
      const minute = Math.floor(rand() * 60);
      const sender = SENDER_NAMES[Math.floor(rand() * SENDER_NAMES.length)];
      const r = rand();
      let content: string;
      let category: ChatMessage['category'] = 'normal';
      let flags: string[] = [];
      if (r < 0.12) {
        content = TESTIMONIAL_SNIPPETS[Math.floor(rand() * TESTIMONIAL_SNIPPETS.length)];
        category = 'promotional';
        flags = ['testimonial pattern'];
      } else if (r < 0.18) {
        content = PROMO_SNIPPETS[Math.floor(rand() * PROMO_SNIPPETS.length)];
        category = 'claim';
        flags = ['recurring claim'];
      } else if (r < 0.22) {
        content = URL_SAMPLES[Math.floor(rand() * URL_SAMPLES.length)];
        category = 'promotional';
        flags = ['shared link'];
      } else {
        content = NORMAL_SNIPPETS[Math.floor(rand() * NORMAL_SNIPPETS.length)];
      }
      messages.push({ id: id++, sender, timestamp: iso(17, hour, minute), content, category, flags });
    }
  }

  messages.sort((a, b) => a.timestamp.localeCompare(b.timestamp));
  return messages.map((m, i) => ({ ...m, id: i + 1 }));
}

export const chatMessages: ChatMessage[] = buildMessages();

// Assign clusters to near-identical promotional messages
const clusterDefs = [
  { id: 'P1', keys: ['guaranteed returns', 'no losses'] },
  { id: 'P2', keys: ['vip investment opportunity', 'elite trading circle', 'limited slots', 'spots left'] },
  { id: 'P3', keys: ['doubled my money', 'withdrew huge profits', '40% monthly'] },
  { id: 'P4', keys: ['risk-free investment', 'fully protected'] },
];
chatMessages.forEach((m) => {
  if (m.category !== 'promotional') return;
  const lower = m.content.toLowerCase();
  const match = clusterDefs.find((c) => c.keys.some((k) => lower.includes(k)));
  if (match) m.clusterId = match.id;
});

/* ------------------------------------------------------------------ */
/* Similar promotional message groups                                 */
/* ------------------------------------------------------------------ */

export const similarityGroups: SimilarityGroup[] = [
  {
    id: 'P1',
    label: 'Guaranteed returns wording',
    preview: 'Guaranteed returns every week. No losses in three years of trading.',
    similarity: 94,
    messageCount: 9,
    senders: ['Participant A', 'Participant C', 'Participant F'],
    firstSeen: iso(15, 10, 14),
    lastSeen: iso(17, 15, 42),
    messages: [
      { sender: 'Participant A', timestamp: iso(15, 10, 14), content: 'Guaranteed returns every week. No losses in three years of trading.' },
      { sender: 'Participant C', timestamp: iso(16, 19, 12), content: 'Guaranteed returns every week. Absolutely no losses in 3 years of trading!!' },
      { sender: 'Participant F', timestamp: iso(17, 15, 42), content: 'Weekly GUARANTEED returns. No losing trades in three years for our members.' },
    ],
    evidence: 'Three participants posted near-identical wording within a 48-hour window. Phrases differ only in punctuation and emphasis.',
    risk: 'high',
  },
  {
    id: 'P2',
    label: 'VIP scarcity / urgency pattern',
    preview: 'Only 12 spots left in the elite trading circle. DM to secure yours.',
    similarity: 91,
    messageCount: 11,
    senders: ['Participant A', 'Participant B', 'Participant D'],
    firstSeen: iso(15, 9, 3),
    lastSeen: iso(17, 20, 18),
    messages: [
      { sender: 'Participant B', timestamp: iso(15, 9, 3), content: 'Join our exclusive VIP investment opportunity \u2014 limited slots for serious members only!' },
      { sender: 'Participant A', timestamp: iso(16, 19, 8), content: 'Only 12 spots left in the elite trading circle. DM to secure yours.' },
      { sender: 'Participant D', timestamp: iso(17, 20, 18), content: 'Registration closes tonight. After that the VIP group is sealed.' },
    ],
    evidence: 'Recurring scarcity framing ("limited slots", "closes tonight") posted in turn by different participants, consistent with a rotating promotional script.',
    risk: 'high',
  },
  {
    id: 'P3',
    label: 'Large-profit testimonial template',
    preview: 'Doubled my money in 14 days. Screenshots available on request.',
    similarity: 88,
    messageCount: 8,
    senders: ['Participant B', 'Participant E', 'Participant G'],
    firstSeen: iso(15, 12, 27),
    lastSeen: iso(17, 11, 5),
    messages: [
      { sender: 'Participant E', timestamp: iso(15, 12, 27), content: 'Doubled my money in 14 days. Screenshots available on request.' },
      { sender: 'Participant B', timestamp: iso(16, 19, 21), content: 'Invested small, withdrew huge profits in days. This platform changed my life.' },
      { sender: 'Participant G', timestamp: iso(17, 11, 5), content: 'Members are earning 40% monthly. Do not miss this window.' },
    ],
    evidence: 'Structured success stories follow the same template: small starting amount, large withdrawal, short timeframe. Numbers vary, structure does not.',
    risk: 'medium',
  },
  {
    id: 'P4',
    label: 'Risk-free safety reassurance',
    preview: 'Risk-free investment, your capital is fully protected by our partners.',
    similarity: 85,
    messageCount: 6,
    senders: ['Participant C', 'Participant H'],
    firstSeen: iso(15, 14, 45),
    lastSeen: iso(17, 9, 30),
    messages: [
      { sender: 'Participant C', timestamp: iso(15, 14, 45), content: 'Risk-free investment, your capital is fully protected by our partners.' },
      { sender: 'Participant H', timestamp: iso(17, 9, 30), content: 'Your capital is 100% protected. This is a risk-free investment with our partners.' },
    ],
    evidence: 'Safety reassurance phrasing repeats across participants ahead of the Day-2 promotional burst, a pattern seen in coordinated onboarding scripts.',
    risk: 'medium',
  },
];

/* ------------------------------------------------------------------ */
/* Recurring investment claims                                        */
/* ------------------------------------------------------------------ */

export const investmentClaims: InvestmentClaim[] = [
  { id: 'C1', claim: 'Guaranteed returns', occurrences: 14, senders: ['Participant A', 'Participant C', 'Participant F'], example: 'Guaranteed returns every week. No losses in three years of trading.', risk: 'high' },
  { id: 'C2', claim: 'Risk-free investment', occurrences: 9, senders: ['Participant C', 'Participant H'], example: 'Risk-free investment, your capital is fully protected by our partners.', risk: 'high' },
  { id: 'C3', claim: 'Doubled money', occurrences: 11, senders: ['Participant B', 'Participant E', 'Participant G'], example: 'Doubled my money in 14 days. Screenshots available on request.', risk: 'medium' },
  { id: 'C4', claim: 'VIP investment opportunity', occurrences: 13, senders: ['Participant A', 'Participant B', 'Participant D'], example: 'Join our exclusive VIP investment opportunity \u2014 limited slots for serious members only!', risk: 'medium' },
];

/* ------------------------------------------------------------------ */
/* Activity bursts                                                    */
/* ------------------------------------------------------------------ */

export const activityBursts: ActivityBurst[] = [
  {
    id: 'B1',
    start: iso(16, 19, 0),
    end: iso(16, 19, 40),
    messageCount: 48,
    avgBaseline: 8,
    description: 'A 40-minute window produced six times the hourly baseline volume. 70% of the messages were promotional or testimonial content posted by three participants.',
    dominantSender: 'Participant A',
  },
  {
    id: 'B2',
    start: iso(15, 20, 10),
    end: iso(15, 20, 35),
    messageCount: 19,
    avgBaseline: 6,
    description: 'A short late-evening spike dominated by repeated VIP-slot announcements from two participants.',
    dominantSender: 'Participant B',
  },
];

/* ------------------------------------------------------------------ */
/* Shared URLs                                                        */
/* ------------------------------------------------------------------ */

export const sharedUrls: SharedUrl[] = [
  { id: 'U1', url: 'https://vip-wealth-circle.net/join', appearances: 12, firstSeen: iso(15, 9, 30), senders: ['Participant A', 'Participant B', 'Participant C'], indicator: 'high', note: 'Domain registered recently (synthetic placeholder); posted exclusively inside promotional messages.' },
  { id: 'U2', url: 'https://t.me/eliteprofitsignal', appearances: 9, firstSeen: iso(15, 11, 12), senders: ['Participant B', 'Participant D'], indicator: 'medium', note: 'External channel invite shared only alongside profit testimonials.' },
  { id: 'U3', url: 'https://secure-crypto-vault.com/register', appearances: 7, firstSeen: iso(16, 19, 15), senders: ['Participant A', 'Participant E'], indicator: 'medium', note: 'First appeared at the start of the Day-2 burst window.' },
  { id: 'U4', url: 'https://bit.ly/fastpayouts', appearances: 5, firstSeen: iso(17, 10, 2), senders: ['Participant C'], indicator: 'low', note: 'Link-shortener hides the destination; posted only by one participant.' },
];

/* ------------------------------------------------------------------ */
/* Timeline events                                                    */
/* ------------------------------------------------------------------ */

export const timelineEvents: TimelineEvent[] = [
  { id: 'T1', timestamp: iso(15, 20, 10), type: 'burst', title: 'Late-evening activity spike', description: '19 messages in 25 minutes, mostly VIP scarcity announcements.', severity: 'medium' },
  { id: 'T2', timestamp: iso(16, 8, 20), type: 'promo', title: 'Morning promotional seeding', description: 'First appearance of the guaranteed-returns wording cluster.', severity: 'medium' },
  { id: 'T3', timestamp: iso(16, 19, 0), type: 'burst', title: 'Coordinated promotional burst', description: '48 messages in 40 minutes from three participants; 70% promotional content.', severity: 'high' },
  { id: 'T4', timestamp: iso(16, 19, 15), type: 'url', title: 'New URL enters the conversation', description: 'secure-crypto-vault.com/register first shared during the burst window.', severity: 'medium' },
  { id: 'T5', timestamp: iso(17, 9, 30), type: 'claim', title: 'Risk-free claim repeats', description: 'Safety-reassurance wording reposted after the burst, echoing the pre-burst script.', severity: 'medium' },
  { id: 'T6', timestamp: iso(17, 15, 42), type: 'claim', title: 'Guaranteed-returns claim resurfaces', description: 'Third posting day in a row of the identical returns promise.', severity: 'high' },
];

/* ------------------------------------------------------------------ */
/* Evidence records                                                   */
/* ------------------------------------------------------------------ */

export const evidenceRecords: EvidenceRecord[] = [
  { id: 'EV-001', category: 'Promotional messages', timestamp: iso(15, 9, 3), description: 'VIP scarcity announcement posted by Participant B, later repeated near-identically by Participants A and D.', messageRef: 'MSG-011' },
  { id: 'EV-002', category: 'Investment claims', timestamp: iso(15, 10, 14), description: 'Guaranteed weekly returns claim; identical wording reposted on Dec 16 and Dec 17.', messageRef: 'MSG-023' },
  { id: 'EV-003', category: 'Promotional messages', timestamp: iso(15, 12, 27), description: 'Testimonial template (small deposit, large withdrawal, short timeframe) from Participant E.', messageRef: 'MSG-047' },
  { id: 'EV-004', category: 'URL indicators', timestamp: iso(15, 20, 12), description: 'vip-wealth-circle.net/join shared inside a late-evening spike from two different participants.', messageRef: 'MSG-089' },
  { id: 'EV-005', category: 'Activity bursts', timestamp: iso(16, 19, 0), description: '48 messages in 40 minutes \u2014 six times the hourly baseline; 70% promotional content.', messageRef: 'MSG-102..149' },
  { id: 'EV-006', category: 'URL indicators', timestamp: iso(16, 19, 15), description: 'secure-crypto-vault.com/register first posted at burst onset by Participant A.', messageRef: 'MSG-107' },
  { id: 'EV-007', category: 'Investment claims', timestamp: iso(17, 9, 30), description: 'Risk-free / capital-protection claim reposted after the burst by a non-burst participant.', messageRef: 'MSG-151' },
  { id: 'EV-008', category: 'Promotional messages', timestamp: iso(17, 15, 42), description: 'Guaranteed-returns wording reposted a third consecutive day with only punctuation differences.', messageRef: 'MSG-158' },
];

/* ------------------------------------------------------------------ */
/* Recent findings (dashboard)                                        */
/* ------------------------------------------------------------------ */

export const recentFindings: Finding[] = [
  { id: 'F1', title: 'Coordinated promotional burst', category: 'Activity burst', timestamp: iso(16, 19, 0), evidence: '48 messages in 40 minutes from three participants; 70% promotional wording.', risk: 'high' },
  { id: 'F2', title: 'Guaranteed-returns wording repeated across senders', category: 'Investment claim', timestamp: iso(17, 15, 42), evidence: 'Same claim posted by three participants over three days, 94% text similarity.', risk: 'high' },
  { id: 'F3', title: 'New promotional URL during burst', category: 'URL indicator', timestamp: iso(16, 19, 15), evidence: 'Registration link first shared at burst onset, 12 total appearances.', risk: 'medium' },
  { id: 'F4', title: 'Template-based profit testimonials', category: 'Promotional messages', timestamp: iso(17, 11, 5), evidence: 'Success stories share one structure with varying figures, 88% similarity.', risk: 'medium' },
];

/* ------------------------------------------------------------------ */
/* Dashboard aggregates                                               */
/* ------------------------------------------------------------------ */

export const metrics = {
  totalMessages: chatMessages.length,
  similarPromotional: 34,
  activityBursts: activityBursts.length,
  recurringClaims: investmentClaims.length,
  suspiciousUrls: sharedUrls.length,
};

export const riskOverview = {
  score: 72,
  level: 'Elevated' as const,
  distribution: [
    { label: 'Few indicators', range: '0\u201325', count: 0, color: '#22c55e' },
    { label: 'Some indicators', range: '26\u201350', count: 3, color: '#f59e0b' },
    { label: 'Elevated indicators', range: '51\u201375', count: 2, color: '#f97316' },
    { label: 'Many indicators', range: '76\u2013100', count: 1, color: '#ef4444' },
  ],
};

export const messageActivity = (() => {
  // per-hour counts across the three synthetic days
  const buckets = new Map<string, number>();
  chatMessages.forEach((m) => {
    const d = new Date(m.timestamp);
    const key = `${d.getUTCDate()} Dec ${String(d.getUTCHours()).padStart(2, '0')}:00`;
    buckets.set(key, (buckets.get(key) ?? 0) + 1);
  });
  return Array.from(buckets.entries()).map(([hour, count]) => ({ hour, count }));
})();

export const riskCategoryBreakdown = [
  { category: 'Promotional similarity', value: 34 },
  { category: 'Investment claims', value: 27 },
  { category: 'Activity bursts', value: 48 },
  { category: 'URL indicators', value: 33 },
  { category: 'Testimonial patterns', value: 18 },
];

export const messageDistribution = SENDER_NAMES.map((name) => {
  const msgs = chatMessages.filter((m) => m.sender === name);
  const promo = msgs.filter((m) => m.category === 'promotional').length;
  return { sender: name.replace('Participant ', 'P'), normal: msgs.length - promo, promotional: promo };
});

export const promoOverTime = (() => {
  const buckets = new Map<string, { promo: number; total: number }>();
  chatMessages.forEach((m) => {
    const d = new Date(m.timestamp);
    const key = `${d.getUTCDate()} Dec ${String(d.getUTCHours()).padStart(2, '0')}:00`;
    const b = buckets.get(key) ?? { promo: 0, total: 0 };
    b.total += 1;
    if (m.category === 'promotional') b.promo += 1;
    buckets.set(key, b);
  });
  return Array.from(buckets.entries()).map(([hour, v]) => ({ hour, ...v }));
})();

/* ------------------------------------------------------------------ */
/* X-ray map graph (nodes + edges)                                    */
/* ------------------------------------------------------------------ */

export const graphNodes: GraphNode[] = [
  { id: 'A', type: 'participant', label: 'Participant A' },
  { id: 'B', type: 'participant', label: 'Participant B' },
  { id: 'C', type: 'participant', label: 'Participant C' },
  { id: 'D', type: 'participant', label: 'Participant D' },
  { id: 'E', type: 'participant', label: 'Participant E' },
  { id: 'F', type: 'participant', label: 'Participant F' },
  { id: 'G', type: 'participant', label: 'Participant G' },
  { id: 'H', type: 'participant', label: 'Participant H' },
  { id: 'P1', type: 'cluster', label: 'Promotional Cluster 1' },
  { id: 'P2', type: 'cluster', label: 'Promotional Cluster 2' },
  { id: 'P3', type: 'cluster', label: 'Testimonial Cluster' },
  { id: 'P4', type: 'cluster', label: 'Safety-Reassurance Cluster' },
  { id: 'C1', type: 'claim', label: 'Claim: Guaranteed returns' },
  { id: 'C2', type: 'claim', label: 'Claim: Risk-free investment' },
  { id: 'C4', type: 'claim', label: 'Claim: VIP opportunity' },
  { id: 'U1', type: 'url', label: 'vip-wealth-circle.net' },
  { id: 'U2', type: 'url', label: 't.me/eliteprofitsignal' },
  { id: 'U3', type: 'url', label: 'secure-crypto-vault.com' },
];

export const graphEdges: { source: string; target: string; label?: string }[] = [
  { source: 'A', target: 'P1' }, { source: 'C', target: 'P1' }, { source: 'F', target: 'P1' },
  { source: 'A', target: 'P2' }, { source: 'B', target: 'P2' }, { source: 'D', target: 'P2' },
  { source: 'B', target: 'P3' }, { source: 'E', target: 'P3' }, { source: 'G', target: 'P3' },
  { source: 'C', target: 'P4' }, { source: 'H', target: 'P4' },
  { source: 'P1', target: 'C1' }, { source: 'P4', target: 'C2' }, { source: 'P2', target: 'C4' }, { source: 'P3', target: 'C4' },
  { source: 'P1', target: 'U1' }, { source: 'P2', target: 'U1' }, { source: 'P3', target: 'U2' }, { source: 'P4', target: 'U3' },
];

/* ------------------------------------------------------------------ */
/* Conversation detail for a node (X-ray map panel)                   */
/* ------------------------------------------------------------------ */

export function nodeEvidence(nodeId: string): { type: string; messages: { sender: string; timestamp: string; content: string }[]; connections: number; note: string } {
  const participants = graphEdges.filter((e) => e.target === nodeId || e.source === nodeId);
  const group = similarityGroups.find((g) => g.id === nodeId);
  if (group) {
    return {
      type: 'Promotional message cluster',
      messages: group.messages,
      connections: participants.length,
      note: group.evidence,
    };
  }
  const claim = investmentClaims.find((c) => c.id === nodeId);
  if (claim) {
    return {
      type: 'Recurring investment claim',
      messages: [{ sender: claim.senders.join(', '), timestamp: firstSeenOf(nodeId), content: claim.example }],
      connections: participants.length,
      note: `Posted ${claim.occurrences} times by ${claim.senders.length} different participants.`,
    };
  }
  const url = sharedUrls.find((u) => u.id === nodeId);
  if (url) {
    return {
      type: 'Shared URL indicator',
      messages: [{ sender: url.senders.join(', '), timestamp: url.firstSeen, content: url.url }],
      connections: participants.length,
      note: url.note,
    };
  }
  return {
    type: 'Conversation participant',
    messages: chatMessages.filter((m) => m.sender === nodeId).slice(0, 4).map((m) => ({ sender: m.sender, timestamp: m.timestamp, content: m.content })),
    connections: participants.length,
    note: 'Participant label is a privacy placeholder, not a verified identity.',
  };
}

function firstSeenOf(id: string): string {
  const claim = investmentClaims.find((c) => c.id === id);
  if (!claim) return iso(15, 9, 0);
  const key = claim.claim.toLowerCase().split(' ')[0];
  const msg = chatMessages.find((m) => m.content.toLowerCase().includes(key));
  return msg?.timestamp ?? iso(15, 9, 0);
}

/* ------------------------------------------------------------------ */
/* Ghost town statistics                                              */
/* ------------------------------------------------------------------ */

export const replayStats = {
  originalCount: chatMessages.length,
};

export const investigationMeta = {
  id: 'INV-2026-0017',
  name: 'Investment Group Forensics \u2014 Demo Case',
  generatedAt: iso(23, 9, 0),
};
