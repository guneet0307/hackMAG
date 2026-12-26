import { Link, NavLink } from 'react-router-dom';
import { Shield, Menu, X, Radar } from 'lucide-react';
import { useState } from 'react';

const links = [
  { to: '/', label: 'Home' },
  { to: '/#features', label: 'Features', hash: true },
  { to: '/#how-it-works', label: 'How it works', hash: true },
  { to: '/#about', label: 'About', hash: true },
];

export default function Navbar() {
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 border-b border-navy-700/60 bg-navy-950/85 backdrop-blur-md">
      <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
        <Link to="/" className="flex items-center gap-2.5" aria-label="Investment Group Forensics home">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-primary-600 to-accent-500 shadow-glow">
            <Shield className="h-5 w-5 text-white" />
          </span>
          <span className="font-display text-base font-semibold tracking-tight text-white sm:text-lg">
            Investment Group <span className="text-primary-400">Forensics</span>
          </span>
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main navigation">
          {links.map((l) =>
            l.hash ? (
              <a
                key={l.label}
                href={l.to}
                className="rounded-lg px-3 py-2 text-sm font-medium text-slate-300 transition-colors hover:bg-navy-800 hover:text-white"
              >
                {l.label}
              </a>
            ) : (
              <NavLink
                key={l.label}
                to={l.to}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                    isActive ? 'text-white' : 'text-slate-300 hover:bg-navy-800 hover:text-white'
                  }`
                }
              >
                {l.label}
              </NavLink>
            ),
          )}
          <Link to="/investigation" className="btn-primary ml-3">
            <Radar className="h-4 w-4" />
            Start Investigation
          </Link>
        </nav>

        <button
          className="btn-ghost md:hidden"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-label={open ? 'Close menu' : 'Open menu'}
        >
          {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {open && (
        <nav className="border-t border-navy-700/60 bg-navy-950 px-4 pb-4 pt-2 md:hidden" aria-label="Mobile navigation">
          {links.map((l) =>
            l.hash ? (
              <a
                key={l.label}
                href={l.to}
                onClick={() => setOpen(false)}
                className="block rounded-lg px-3 py-2.5 text-sm font-medium text-slate-300 hover:bg-navy-800 hover:text-white"
              >
                {l.label}
              </a>
            ) : (
              <NavLink
                key={l.label}
                to={l.to}
                onClick={() => setOpen(false)}
                className={({ isActive }) =>
                  `block rounded-lg px-3 py-2.5 text-sm font-medium ${isActive ? 'text-white' : 'text-slate-300'}`
                }
              >
                {l.label}
              </NavLink>
            ),
          )}
          <Link to="/investigation" onClick={() => setOpen(false)} className="btn-primary mt-2 w-full">
            <Radar className="h-4 w-4" />
            Start Investigation
          </Link>
        </nav>
      )}
    </header>
  );
}
