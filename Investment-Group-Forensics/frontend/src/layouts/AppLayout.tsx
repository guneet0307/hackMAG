import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import Sidebar from '@/components/navigation/Sidebar';
import ToastNotification from '@/components/common/ToastNotification';
import { Menu } from 'lucide-react';
import { useInvestigation } from '@/context/InvestigationContext';
import { getProvenanceBadgeClass, getProvenanceLabel } from '@/utils/provenance';

export default function AppLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const { investigation } = useInvestigation();
  const provenanceLabel = getProvenanceLabel(investigation);

  return (
    <div className="flex min-h-screen bg-navy-950">
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-navy-700/60 bg-navy-950/85 px-4 backdrop-blur-md lg:hidden">
          <button className="btn-ghost px-3 py-2" onClick={() => setSidebarOpen(true)} aria-label="Open navigation menu">
            <Menu className="h-5 w-5" />
          </button>
          <span className="font-display text-sm font-semibold text-white">IG Forensics</span>
        </header>
        <main className="flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
        <footer className="border-t border-navy-700/60 px-6 py-4 text-center text-xs text-slate-500">
          Selected investigation: <span className={getProvenanceBadgeClass(investigation)}>{provenanceLabel}</span> · Indicators are not verified fraud detection.
        </footer>
      </div>
      <ToastNotification />
    </div>
  );
}
