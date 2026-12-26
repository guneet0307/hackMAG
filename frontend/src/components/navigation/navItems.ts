import { LayoutDashboard, Radar, MessagesSquare, Network, ChartNoAxesGantt, Ghost, FileText, Settings } from 'lucide-react';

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
