import React, { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { ClipboardCheck, GraduationCap, LogOut } from 'lucide-react';
import { api, clockTime, fullDate, percentage, query, useData } from './api';
import { TARGET, attendancePlan } from './attendancePlan';
import { useFaculty } from './faculty';
import { Alert, Brand, Button, CourseSelect, Empty, PageTitle, Status, WaitState } from './ui';

const studentKey = 'classmark.student';

function savedStudent() {
  try {
    return JSON.parse(sessionStorage.getItem(studentKey));
  } catch {
    return null;
  }
}

export function StudentArea({ login = false }) {
  const [auth, setAuth] = useState(savedStudent);
  function update(value) {
    if (value) sessionStorage.setItem(studentKey, JSON.stringify(value));
    else sessionStorage.removeItem(studentKey);
    setAuth(value);
  }
  useEffect(() => {
    const clear = event => {
      if (event.detail === savedStudent()?.token) update(null);
    };
    window.addEventListener('classmark:expired', clear);
    return () => window.removeEventListener('classmark:expired', clear);
  }, []);

  if (login) return auth ? <Navigate replace to="/student" /> : <StudentLogin onSuccess={update} />;
  return auth ? <StudentPortal auth={auth} onSignOut={() => update(null)} /> : <Navigate replace to="/student/login" />;
}

function StudentLogin({ onSuccess }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function signIn(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError('');
    try {
      onSuccess(await api('/student/login', { body }));
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <main className="student-page">
    <section className="student-card">
      <div className="student-header"><Brand /><span><GraduationCap size={19} /> Student portal</span></div>
      <div className="student-body">
        <PageTitle title="Student sign-in" description="View your attendance and request corrections for your course." />
        <form className="form" onSubmit={signIn}>
          <label>Course ID<input name="courseId" placeholder="e.g. ucs531" maxLength={30} required /></label>
          <label>Roll number<input name="rollNumber" autoComplete="username" autoCapitalize="characters" minLength={3} maxLength={24} required /></label>
          <label>Student access credential<input type="password" name="credential" autoComplete="current-password" maxLength={128} required /></label>
          {error && <Alert>{error}</Alert>}
          <Button type="submit" disabled={busy}>{busy ? 'Signing in…' : 'Sign in'}</Button>
        </form>
        <p className="portal-link"><Link className="text-link" to="/login">Faculty sign-in</Link></p>
      </div>
    </section>
  </main>;
}

function Planner({ attended, eligible }) {
  const [remaining, setRemaining] = useState('');
  const future = remaining === '' ? null : Number(remaining);
  const valid = future !== null && Number.isInteger(future) && future >= 0 && future <= 500;
  const plan = valid ? attendancePlan(attended, eligible, future) : null;
  const current = eligible ? percentage(Math.round(attended * 1000 / eligible) / 10) : '—';

  return <section className="card portal-card">
    <h2>{TARGET}% attendance calculator</h2>
    <p className="form-note">Enter the number of classes you expect to remain. The estimate uses your verified completed sessions.</p>
    <p className="portal-total"><strong>{current}</strong><span>{attended} attended / {eligible} counted</span></p>
    <label>Remaining classes<input type="number" min={0} max={500} step={1} value={remaining} onChange={event => setRemaining(event.target.value)} placeholder="e.g. 12" /></label>
    <div className="planner-result" aria-live="polite">
      {future !== null && !valid && <p>Enter a whole number from 0 to 500.</p>}
      {valid && !plan && <p>Add remaining classes to calculate your target.</p>}
      {plan && (plan.possible
        ? <p>Attend <strong>{plan.required} of {future}</strong> remaining classes to reach or keep {TARGET}%. You can miss <strong>{plan.canMiss}</strong>.</p>
        : <p>{TARGET}% is out of reach with {future} remaining. Attending all of them would bring you to <strong>{percentage(Math.round(plan.best * 10) / 10)}</strong>.</p>)}
    </div>
  </section>;
}

function AuditHistory({ events }) {
  return <details className="audit">
    <summary>View audit trail</summary>
    <ol>{events.map(event => (
      <li key={event.action}>
        <strong className="audit-action">{event.action}</strong> · {event.actor}
        <small>{fullDate(event.at)} · {clockTime(event.at)} IST</small>
        {event.action !== 'submitted' && <div className="audit-transition">{event.before} → {event.after}</div>}
        <p>{event.note}</p>
      </li>
    ))}</ol>
  </details>;
}

function CorrectionForm({ onSubmit, buttonText, label, minLength, busy, error, children }) {
  return <form className="form correction-form" onSubmit={event => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    onSubmit(data.get('note'));
  }}>
    <label>{label}<textarea name="note" minLength={minLength} maxLength={500} rows={3} required /></label>
    {error && <Alert>{error}</Alert>}
    <div className="correction-actions">{children}<Button type="submit" disabled={busy}>{busy ? 'Saving…' : buttonText}</Button></div>
  </form>;
}

function StudentSession({ item, token, reload }) {
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(reason) {
    setBusy(true);
    setError('');
    try {
      await api('/student/corrections', { token, body: { sessionId: item.id, reason } });
      reload();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <article className="correction-item">
    <div className="correction-top">
      <div><h3>{item.title}</h3><p>{fullDate(item.startsAt)}</p></div>
      <div className="correction-badges"><Status value={item.status} />
        {item.source === 'correction' && <span className="form-note">Faculty correction</span>}
        {item.correction && <Status value={item.correction.decision} />}
      </div>
    </div>
    {item.canRequest && !open && <Button variant="secondary" className="compact" onClick={() => setOpen(true)}>Request correction</Button>}
    {item.canRequest && open && <CorrectionForm label="Reason for the correction" buttonText="Submit request" minLength={10} onSubmit={submit} busy={busy} error={error}>
      <Button variant="quiet" disabled={busy} onClick={() => setOpen(false)}>Cancel</Button>
    </CorrectionForm>}
    {item.correction && <AuditHistory events={item.correction.history} />}
  </article>;
}

function StudentPortal({ auth, onSignOut }) {
  const records = useData('/student/attendance', auth.token, { interval: 12000 });
  const [signingOut, setSigningOut] = useState(false);
  const [error, setError] = useState('');
  const data = records.data;
  async function signOut() {
    setSigningOut(true);
    setError('');
    try {
      await api('/student/logout', { token: auth.token, body: {} });
      onSignOut();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setSigningOut(false);
    }
  }

  return <div className="student-workspace">
    <header className="student-toolbar"><div><Brand /><span>Student portal</span></div>
      <Button variant="quiet" disabled={signingOut} onClick={signOut}><LogOut size={17} /> Sign out</Button>
    </header>
    <main className="student-content">
      <PageTitle title="My attendance" description={data ? data.name + ' · ' + data.rollNumber + ' · ' + data.course.name : undefined} />
      {error && <Alert>{error}</Alert>}
      <WaitState resource={records} />
      {data && <div className="portal-grid">
        <Planner attended={data.attended} eligible={data.eligible} />
        <section className="card">
          <div className="card-heading"><div><h2>Completed sessions</h2><p>Request a review of a verified absence.</p></div></div>
          {data.sessions.length ? data.sessions.map(item => <StudentSession key={item.id} item={item} token={auth.token} reload={records.reload} />)
            : <Empty title="No completed sessions" icon={ClipboardCheck} />}
        </section>
      </div>}
    </main>
  </div>;
}

function FacultyCase({ item, token, reload }) {
  const [decision, setDecision] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function review(note) {
    setError('');
    setBusy(true);
    try {
      await api('/corrections/review', { token, body: {
        sessionId: item.sessionId, rollNumber: item.rollNumber, decision, note,
      } });
      reload();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  return <article className="correction-item">
    <div className="correction-top"><div><h3>{item.title}</h3><p>{item.name} · {item.rollNumber} · {fullDate(item.submittedAt)}</p></div><Status value={item.decision} /></div>
    <p className="correction-reason">{item.reason}</p>
    {item.decision === 'pending' && (decision ?
      <CorrectionForm label="Decision note" buttonText={decision === 'approved' ? 'Confirm approval' : 'Confirm rejection'} minLength={5} onSubmit={review} busy={busy} error={error}>
        <Button variant="quiet" disabled={busy} onClick={() => { setDecision(''); setError(''); }}>Cancel</Button>
      </CorrectionForm> : <div className="correction-actions">
        <Button variant="secondary" onClick={() => setDecision('rejected')}>Reject</Button>
        <Button onClick={() => setDecision('approved')}>Approve</Button>
      </div>)}
    <AuditHistory events={item.history} />
  </article>;
}

export function FacultyCorrections() {
  const { auth } = useFaculty();
  const courses = useData('/courses', auth.token);
  const [selected, setSelected] = useState('');
  const course = selected || courses.data?.[0]?.id || '';
  const cases = useData(course ? '/corrections' + query('courseId', course) : null, auth.token, { interval: 12000 });
  return <>
    <PageTitle title="Attendance corrections" description="Review student requests and see how attendance records changed." />
    <section className="card filters summary-filters"><label htmlFor="correction-course">Course
      <CourseSelect id="correction-course" courses={courses.data} value={course} onChange={setSelected} />
    </label></section>
    <WaitState resource={courses} /><WaitState resource={cases} />
    {courses.data?.length === 0 && <Empty title="No assigned courses" />}
    {cases.data && <section className="card">
      <div className="card-heading"><div><h2>Correction requests</h2><p>{cases.data.filter(item => item.decision === 'pending').length} awaiting review</p></div></div>
      {cases.data.length ? cases.data.map(item => <FacultyCase key={item.id} item={item} token={auth.token} reload={cases.reload} />)
        : <Empty title="No requests for this course" icon={ClipboardCheck} />}
    </section>}
  </>;
}
