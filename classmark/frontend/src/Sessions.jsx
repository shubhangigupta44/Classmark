import React, { useEffect, useRef, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { ArrowLeft, CalendarDays, CheckCircle2, Clock3, GraduationCap, Maximize, Minimize, QrCode, RefreshCw, ScanLine, UsersRound } from 'lucide-react';
import { QRCodeSVG } from 'qrcode.react';
import { api, clockTime, fullDate, query, requestId, useData } from './api';
import { useFaculty } from './faculty';
import { Alert, Brand, Button, CourseSelect, Empty, PageTitle, Status, WaitState } from './ui';

export function CreateSession() {
  const { auth } = useFaculty();
  const navigate = useNavigate();
  const courses = useData('/courses', auth.token);
  const [selected, setSelected] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const latest = useRef(null);
  const course = selected || (courses.data?.length === 1 ? courses.data[0].id : '');

  async function create(event) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    const body = { courseId: course, title: fields.title.trim(), duration: Number(fields.duration) };
    const signature = JSON.stringify(body);
    if (latest.current?.signature !== signature) latest.current = { signature, id: requestId() };
    setBusy(true);
    setError('');
    try {
      const session = await api('/sessions', { token: auth.token, body: { ...body, requestId: latest.current.id } });
      navigate('/sessions/' + session.id + '/qr', { replace: true });
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <>
    <PageTitle title="Create an attendance session" description="Open a timed check-in for a lecture or lab." />
    <div className="form-layout">
      <section className="card form-card">
        <div className="card-heading"><div><h2>Session details</h2><p>The QR code will be ready as soon as the session starts.</p></div></div>
        {!courses.data ? <WaitState resource={courses} /> : courses.data.length === 0 ?
          <Empty title="No courses assigned" description="A course must be assigned to your faculty account." /> :
          <form className="form" onSubmit={create}>
            <label htmlFor="create-course">Course<CourseSelect id="create-course" courses={courses.data} value={course} onChange={setSelected} required /></label>
            <label>Class or lab title<input name="title" placeholder="e.g. Lab 4 · Serverless APIs" required maxLength={100} /></label>
            <div className="form-grid">
              <label>Session date<input value={fullDate(Date.now())} readOnly /></label>
              <label>Check-in duration (minutes)<input type="number" name="duration" defaultValue={10} min={1} max={60} required /></label>
            </div>
            <p className="form-note inline"><Clock3 size={17} />Your session starts when you select Create session. The server sets the official time.</p>
            {error && <Alert>{error}</Alert>}
            <div className="form-actions"><Link className="button secondary" to="/">Cancel</Link><Button type="submit" disabled={busy}><QrCode size={18} /> {busy ? 'Creating…' : 'Create session'}</Button></div>
          </form>}
      </section>
      <aside className="help-card"><div className="heading-icon"><ScanLine size={24} /></div><h2>In the classroom</h2>
        <ol><li>Project the QR code when class starts.</li><li>Ask students to scan with their phone camera.</li><li>Watch the check-in count or close the session early.</li></ol>
      </aside>
    </div>
  </>;
}

export function Projection() {
  const { auth } = useFaculty();
  const { id } = useParams();
  const session = useData('/sessions/' + id, auth.token, { interval: 3000 });
  const item = session.data;
  const [change, setChange] = useState(null);
  const [failure, setFailure] = useState('');
  const [remaining, setRemaining] = useState(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [notice, setNotice] = useState('');
  const screen = useRef(null);

  useEffect(() => {
    if (!item) return;
    const end = Date.parse(item.expiresAt) - Date.parse(item.serverTime) + performance.now();
    const tick = () => setRemaining(Math.max(0, Math.ceil((end - performance.now()) / 1000)));
    tick();
    const interval = setInterval(tick, 250);
    return () => clearInterval(interval);
  }, [item]);

  useEffect(() => {
    const sync = () => setFullscreen(document.fullscreenElement === screen.current);
    document.addEventListener('fullscreenchange', sync);
    return () => document.removeEventListener('fullscreenchange', sync);
  }, []);

  async function toggleFullscreen() {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await screen.current.requestFullscreen();
    } catch {
      setNotice('Fullscreen is unavailable in this browser.');
    }
  }

  async function update(action) {
    setChange(action);
    setFailure('');
    setNotice('');
    try {
      await api('/sessions/' + id + '/' + action, { body: {}, token: auth.token });
      setNotice(action === 'close' ? 'Session closed.' : 'QR refreshed. The previous code has been invalidated.');
      session.reload();
    } catch (error) {
      setFailure(error.message);
    } finally {
      setChange(null);
    }
  }

  const active = item?.status === 'active' && remaining !== 0;
  const checkInUrl = item?.checkInUrl && new URL(item.checkInUrl, window.location.origin).href;
  const countdown = remaining == null ? '—' : [Math.floor(remaining / 60), remaining % 60].map(n => String(n).padStart(2, '0')).join(':');

  return <main className="projection" ref={screen}>
    <div className="projection-top"><Link to="/" className="button quiet"><ArrowLeft size={18} /> Dashboard</Link><Brand />
      <Button variant="quiet" onClick={toggleFullscreen} className="fullscreen-button" aria-label={fullscreen ? 'Exit fullscreen' : 'Enter fullscreen'}>{fullscreen ? <Minimize size={18} /> : <Maximize size={18} />} <span>{fullscreen ? 'Exit fullscreen' : 'Fullscreen'}</span></Button>
    </div>
    <div className="projection-body">
      {!item && <WaitState resource={session} />}
      {item && <>
        <div className="projection-heading"><span>{item.course}</span><h1>{item.title}</h1><p>{fullDate(item.startsAt)} · {clockTime(item.startsAt)}</p></div>
        <div className="projection-stage">
          <div className="projection-stat"><Clock3 size={23} /><strong>{active ? countdown : '00:00'}</strong><span>Time remaining</span></div>
          <section className="qr-panel" aria-label="Class check-in QR">
            {active && checkInUrl ? <>
              <QRCodeSVG value={checkInUrl} title="Student attendance check-in QR code" size={328} marginSize={4} level="M" />
              <span>Scan with your phone camera</span>
              <a className="text-link qr-open" href={checkInUrl} target="_blank" rel="noopener noreferrer">Open check-in link</a>
            </> : <Empty title="Check-in ended" description="Attendance is available in session records." icon={QrCode} />}
          </section>
          <div className="projection-stat"><UsersRound size={23} /><strong>{item.present ?? 0}</strong><span>Students present</span></div>
        </div>
        <div className="projection-actions">
          <Status value={active ? 'active' : (item.status === 'active' ? 'expired' : item.status)} />
          {active ? <>
            <Button variant="secondary" onClick={() => update('refresh-qr')} disabled={!!change}><RefreshCw size={17} /> {change === 'refresh-qr' ? 'Refreshing…' : 'Refresh QR'}</Button>
            <Button variant="danger" onClick={() => update('close')} disabled={!!change}>{change === 'close' ? 'Closing…' : 'Close session'}</Button>
          </> : <Link className="button primary" to={'/records?' + new URLSearchParams({ course: item.courseId, session: id })}>View records</Link>}
        </div>
        {session.error && <WaitState resource={session} />}
      </>}
      {notice && <div className="projection-message" role="status">{notice}</div>}
      {failure && <Alert>{failure}</Alert>}
    </div>
  </main>;
}

export function StudentCheckIn() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const token = params.get('token');
  const session = useData('/check-in/session' + query('id', id), undefined, { checkInToken: token });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState(null);
  const [complete, setComplete] = useState(null);
  const stopped = ['closed', 'expired', 'invalid_qr'].includes(error?.code);
  const duplicate = error?.code === 'duplicate';

  async function mark(event) {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    setError(null);
    setSaving(true);
    try {
      setComplete(await api('/check-in', { body: { id, token, ...data } }));
    } catch (failure) {
      setError(failure);
    } finally {
      setSaving(false);
    }
  }

  return <main className="student-page">
    <section className="student-card">
      <div className="student-header"><Brand /><span><GraduationCap size={19} /> TIET · Patiala</span></div>
      <div className="student-body">
        {complete ? <div className="success">
          <div className="heading-icon"><CheckCircle2 size={29} /></div>
          <PageTitle title="Attendance Marked Successfully" description="Your check-in has been saved." />
          <dl><div><dt>Roll number</dt><dd>{complete.rollNumber}</dd></div><div><dt>Course</dt><dd>{complete.course}</dd></div>
            <div><dt>Session date</dt><dd>{fullDate(complete.startsAt)}</dd></div><div><dt>Submission time (IST)</dt><dd>{clockTime(complete.markedAt)}</dd></div></dl>
        </div> : <>
          <div className="heading-icon"><ScanLine size={26} /></div>
          <PageTitle title="Mark your attendance" description="Enter your registered student details to check in." />
          {!session.data && (session.error && ['closed', 'expired', 'invalid_qr'].includes(session.error.code)
            ? <Alert>{session.error.message}</Alert> : <WaitState resource={session} />)}
          {session.data && <>
            <div className="student-session"><span>{session.data.course}</span><strong>{session.data.title}</strong><div><CalendarDays size={16} /> {fullDate(session.data.startsAt)} · {clockTime(session.data.startsAt)} IST</div></div>
            {duplicate ? <Alert tone="info">{error.message}</Alert> : stopped ? <Alert>{error.message}</Alert> : <form className="form" onSubmit={mark}>
              <label>Roll number<input name="rollNumber" required minLength={3} maxLength={24} autoCapitalize="characters" autoComplete="username" spellCheck={false} placeholder="Enter your roll number" /></label>
              <label>Student access credential<input name="credential" required type="password" maxLength={128} autoComplete="current-password" placeholder="Enter your access credential" /></label>
              {error && <Alert>{error.message}</Alert>}
              <Button type="submit" disabled={saving}>{saving ? 'Saving attendance…' : 'Mark attendance'}</Button>
            </form>}
          </>}
        </>}
      </div>
    </section>
    <div className="student-footer">Thapar Institute of Engineering and Technology</div>
  </main>;
}
