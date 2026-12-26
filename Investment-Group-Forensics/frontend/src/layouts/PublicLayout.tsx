import { Outlet } from 'react-router-dom';
import Navbar from '@/components/navigation/Navbar';

export default function PublicLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-navy-950">
      <Navbar />
      <main className="flex-1">
        <Outlet />
      </main>
      <footer className="border-t border-navy-700/60 py-6 text-center text-xs text-slate-500">
        Investment Group Forensics — demonstration build using synthetic data. Findings are investigative indicators, not proof of fraud.
      </footer>
    </div>
  );
}
