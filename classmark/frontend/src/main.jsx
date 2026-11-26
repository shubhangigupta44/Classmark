import React, { lazy, Suspense, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { HashRouter, Link, Navigate, NavLink, Outlet, Route, Routes, useLocation, useNavigate } from 'react-router-dom';
import { ArrowUpRight, BookOpen, ClipboardCheck, ClipboardList, FileCheck2, Eye, EyeOff, GraduationCap, LayoutDashboard, LogOut, Menu, Plus, QrCode, UsersRound, X } from 'lucide-react';
import { api, authKey, useData } from './api';
import { Faculty, useFaculty } from './faculty';
import { CreateSession, Projection, StudentCheckIn } from './Sessions';
import { Records, StudentSummary } from './Reports';
import { FacultyCorrections, StudentArea } from './Corrections';
import { AdminArea } from './Admin';
import { Alert, Brand, Button, PageTitle, WaitState } from './ui';
import './style.css';

const Dashboard = lazy(() => import('./Dashboard'));

function getAuth() {
  try {
    return JSON.parse(sessionStorage.getItem(authKey));
  } catch {
    return null;
  }
}

function App() {
  const [auth, setAuth] = useState(getAuth);
  function updateAuth(value) {
    if (value) sessionStorage.setItem(authKey, JSON.stringify(value));
    else sessionStorage.removeItem(authKey);
    setAuth(value);
  }
  useEffect(() => {
    const clear = event => {
      if (event.detail === getAuth()?.token) updateAuth(null);
    };
    window.addEventListener('classmark:expired', clear);
    return () => window.removeEventListener('classmark:expired', clear);
  }, []);
  return <Faculty.Provider value={{ auth, updateAuth }}>
    <HashRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/admin/login" element={<AdminArea login />} />
        <Route path="/admin" element={<AdminArea />} />
        <Route path="/student/login" element={<StudentArea login />} />
        <Route path="/student" element={<StudentArea />} />
        <Route path="/check-in/:id" element={<StudentCheckIn />} />
        <Route element={<RequireFaculty />}>
          <Route path="/sessions/:id/qr" element={<Projection />} />
          <Route element={<Shell />}>
            <Route index element={<Suspense fallback={<WaitState resource={{ loading: true }} />}><Dashboard /></Suspense>} />
            <Route path="/sessions/new" element={<CreateSession />} />
            <Route path="/records" element={<Records />} />
            <Route path="/students" element={<StudentSummary />} />
            <Route path="/corrections" element={<FacultyCorrections />} />
          </Route>
        </Route>
        <Route path="*" element={<main className="public-center">
          <Brand /><PageTitle title="Page unavailable" description="Check the address or return to Classmark." />
          <Link className="button primary" to="/">Go to dashboard</Link>
        </main>} />
      </Routes>
    </HashRouter>
  </Faculty.Provider>;
}

function RequireFaculty() {
  const { auth } = useFaculty();
  const location = useLocation();
  const check = useData(auth ? '/auth/me' : null, auth?.token);
  if (!auth) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  if (!check.data) return <main className="public-center"><Brand /><WaitState resource={check} /></main>;
  return <Outlet />;
}

const menu = [
  { to: '/', name: 'Overview', icon: LayoutDashboard },
  { to: '/sessions/new', name: 'Create session', icon: Plus },
  { to: '/records', name: 'Attendance records', icon: ClipboardList },
  { to: '/students', name: 'Student summaries', icon: UsersRound },
  { to: '/corrections', name: 'Corrections', icon: FileCheck2 },
];

function Shell() {
  const { auth, updateAuth } = useFaculty();
  const location = useLocation();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState('');
  const initials = auth.faculty.name.split(' ').slice(-2).map(word => word[0]).join('');
  async function signOut() {
    setSigningOut(true);
    setError('');
    try {
      await api('/auth/logout', { body: {}, token: auth.token });
      updateAuth(null);
      navigate('/login', { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSigningOut(false);
    }
  }
  return <div className="shell">
    <a className="skip" href="#main-content" onClick={event => {
      event.preventDefault();
      document.getElementById('main-content').focus();
    }}>Skip to content</a>
    <header className="mobile-bar"><Link to="/"><Brand /></Link><Button className="icon-button" variant="quiet" aria-label={menuOpen ? 'Close menu' : 'Open menu'} aria-expanded={menuOpen} aria-controls="faculty-sidebar" onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X /> : <Menu />}</Button></header>
    <aside id="faculty-sidebar" className={'sidebar ' + (menuOpen ? 'menu-open' : '')}>
      <Link className="sidebar-brand" to="/" onClick={() => setMenuOpen(false)}><Brand /></Link>
      <div className="workspace">
        <div className="workspace-icon"><GraduationCap size={22} /></div>
        <div><strong>Faculty workspace</strong><span>TIET · Patiala</span></div>
      </div>
      <div className="nav-label">Workspace</div>
      <nav aria-label="Faculty navigation">
        {menu.map(({ to, name, icon: Icon }) => <NavLink key={to} to={to} end={to === '/'} onClick={() => setMenuOpen(false)}>
          <Icon size={18} />{name}
        </NavLink>)}
      </nav>
      <div className="side-footer">
        {error && <Alert>{error}</Alert>}
        <div className="profile">
          <span className="avatar">{initials}</span>
          <div><strong>{auth.faculty.name}</strong><span>Faculty member</span></div>
          <button className="logout" title="Sign out" aria-label="Sign out" disabled={signingOut} onClick={signOut}><LogOut size={18} /></button>
        </div>
      </div>
    </aside>
    {menuOpen && <button className="drawer-backdrop" aria-label="Close menu" onClick={() => setMenuOpen(false)} />}
    <div className="app-body">
      <div className="topbar">
        <span><BookOpen size={16} /> Faculty <span className="crumb-divider">/</span> <strong>{menu.find(item => item.to === location.pathname)?.name || 'Attendance'}</strong></span>
        <span className="topbar-campus"><GraduationCap size={17} /> Thapar Institute of Engineering and Technology</span>
      </div>
      <main className="content" id="main-content" tabIndex={-1}><Outlet /></main>
    </div>
  </div>;
}

function Login() {
  const { auth, updateAuth } = useFaculty();
  const location = useLocation();
  const navigate = useNavigate();
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  if (auth) return <Navigate to="/" replace />;
  async function signIn(event) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.currentTarget));
    setError('');
    setBusy(true);
    try {
      updateAuth(await api('/auth/login', { body: form }));
      navigate(location.state?.from || '/', { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  return <div className="login-layout">
    <section className="login-story">
      <Brand light />
      <div className="story-content">
        <div className="story-art" aria-hidden="true">
          <div className="orbit orbit-one" /><div className="orbit orbit-two" />
          <div className="art-tile art-qr"><QrCode size={80} strokeWidth={1.35} /></div>
          <div className="art-tile art-check"><ClipboardCheck size={31} strokeWidth={1.5} /></div>
          <div className="art-tile art-arrow"><ArrowUpRight size={18} /></div>
        </div>
        <h1>More time<br />for teaching.</h1>
        <p>Take attendance with a classroom QR code and keep every session in one place.</p>
      </div>
      <span className="story-footer"><GraduationCap size={19} /> Thapar Institute of Engineering and Technology</span>
    </section>
    <main className="login-main">
      <div className="login-inner">
        <div className="login-mobile-brand"><Brand /></div>
        <div className="heading-icon"><GraduationCap size={25} /></div>
        <PageTitle title="Faculty sign-in" description="Access your courses and attendance records." />
        <form className="form" onSubmit={signIn}>
          <label>Email address<input type="email" name="email" autoComplete="username" maxLength={160} required placeholder="you@thapar.edu" /></label>
          <div className="password-row"><label htmlFor="faculty-password">Password</label>
            <div className="password-field">
              <input id="faculty-password" type={show ? 'text' : 'password'} name="password" autoComplete="current-password" maxLength={160} required placeholder="Enter your password" />
              <button type="button" title={show ? 'Hide password' : 'Show password'} aria-label={show ? 'Hide password' : 'Show password'} onClick={() => setShow(!show)}>{show ? <EyeOff size={19} /> : <Eye size={19} />}</button>
            </div>
          </div>
          {error && <Alert>{error}</Alert>}
          <Button className="login-submit" type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>
        </form>
        <nav className="portal-link login-links" aria-label="Other sign-in options">
          <Link className="text-link" to="/student/login">Student sign-in</Link>
          <Link className="text-link" to="/admin/login">Admin sign-in</Link>
        </nav>
      </div>
    </main>
  </div>;
}

createRoot(document.getElementById('root')).render(<App />);
