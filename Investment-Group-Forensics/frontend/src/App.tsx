import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { InvestigationProvider } from '@/context/InvestigationContext';
import PublicLayout from '@/layouts/PublicLayout';
import AppLayout from '@/layouts/AppLayout';
import Landing from '@/pages/Landing';
import Investigation from '@/pages/Investigation';
import Dashboard from '@/pages/Dashboard';
import CrowdSignals from '@/pages/CrowdSignals';
import XrayMap from '@/pages/XrayMap';
import PivotTimeline from '@/pages/PivotTimeline';
import GhostTown from '@/pages/GhostTown';
import Report from '@/pages/Report';
import Settings from '@/pages/Settings';

export default function App() {
  return (
    <InvestigationProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<PublicLayout />}>
            <Route path="/" element={<Landing />} />
          </Route>
          <Route element={<AppLayout />}>
            <Route path="/investigation" element={<Investigation />} />
            <Route path="/dashboard" element={<Dashboard />} />
            <Route path="/dashboard/settings" element={<Settings />} />
            <Route path="/crowd-signals" element={<CrowdSignals />} />
            <Route path="/xray-map" element={<XrayMap />} />
            <Route path="/pivot-timeline" element={<PivotTimeline />} />
            <Route path="/ghost-town" element={<GhostTown />} />
            <Route path="/report" element={<Report />} />
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </InvestigationProvider>
  );
}
