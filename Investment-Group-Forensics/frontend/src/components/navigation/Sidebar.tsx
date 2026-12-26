import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard, Radar, MessagesSquare, Network, ChartNoAxesGantt, Ghost, FileText, Settings, X, Shield,
} from 'lucide-react';
import { useInvestigation } from '@/context/InvestigationContext';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';

export const NAV_ITEMS = [
  { to: '/dashboard', label: 'Overview', icon: LayoutDashboard },
  { to: '/investigation', label: 'New Investigation', icon: Radar },
  { to: '/crowd-signals', label: 'Crowd Signals', icon: MessagesSquare },
  { to: '/xray-map', label: 'X-ray Map', icon: Network },
  { to: '/pivot-timeline', label: 'Pivot Timeline', icon: ChartNoAxesGantt },
  { to: '/ghost-town', label: 'Ghost Town Replay', icon: Ghost },
  { to: '/report', label: 'Investigation Report', icon: FileText },
  { to: '/dashboard/settings', label: 'Settings', icon: Settings },
];

export default function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const { investigation } = useInvestigation();
  const provenanceLabel = getProvenanceLabel(investigation);

  const content = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center justify-between border-b border-navy-700/60 px-4">
        <button
          onClick={() => navigate('/dashboard')}
          className="flex items-center gap-2.5 rounded-lg focus:outline-none focus-visible:ring-2 focus-visible:ring-primary-400"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary-600 to-accent-500">
            <Shield className="h-4 w-4 text-white" />
          </span>
          <span className="font-display text-sm font-semibold text-white">IG Forensics</span>
        </button>
        <button className="rounded-lg p-1.5 text-slate-400 hover:bg-navy-800 hover:text-white lg:hidden" onClick={onClose} aria-label="Close sidebar">
          <X className="h-5 w-5" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto p-3" aria-label="Investigation sections">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/dashboard'}
            onClick={onClose}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-primary-600/20 text-white ring-1 ring-primary-500/40'
                  : 'text-slate-400 hover:bg-navy-800 hover:text-white'
              }`
            }
          >
            <Icon className="h-[18px] w-[18px]" />
            {label}
          </NavLink>
        ))}
      </nav>

      <div className="border-t border-navy-700/60 p-3">
        <span className={`${getProvenanceBadgeClass(investigation)} w-full`}>Selected: {provenanceLabel}</span>
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile overlay */}
      <div
        className={`fixed inset-0 z-40 bg-navy-950/70 backdrop-blur-sm transition-opacity lg:hidden ${
          open ? 'opacity-100' : 'pointer-events-none opacity-0'
        }`}
        onClick={onClose}
        aria-hidden="true"
      />
      <aside
        className={`fixed inset-y-0 left-0 z-50 w-64 border-r border-navy-700/60 bg-navy-900 transition-transform duration-200 lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
        aria-label="Investigation navigation"
      >
        {content}
      </aside>
    </>
  );
}
