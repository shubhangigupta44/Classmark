import React, { useEffect, useState } from 'react';
import { Link, Navigate } from 'react-router-dom';
import { BookOpen, LogOut, ShieldCheck, UserPlus, UsersRound } from 'lucide-react';
import { api, useData } from './api';
import { Alert, Brand, Button, PageTitle, WaitState } from './ui';

const adminKey = 'classmark.admin';

function storedAdmin() {
  try {
    return JSON.parse(sessionStorage.getItem(adminKey));
  } catch {
    return null;
  }
}

export function AdminArea({ login = false }) {
  const [auth, setAuth] = useState(storedAdmin);

  function update(value) {
    if (value) sessionStorage.setItem(adminKey, JSON.stringify(value));
    else sessionStorage.removeItem(adminKey);
    setAuth(value);
  }

  useEffect(() => {
    const clear = event => {
      if (event.detail === storedAdmin()?.token) update(null);
    };
    window.addEventListener('classmark:expired', clear);
    return () => window.removeEventListener('classmark:expired', clear);
  }, []);

  if (login) return auth ? <Navigate replace to="/admin" /> : <AdminLogin onSuccess={update} />;
  return auth ? <AdminDashboard auth={auth} onSignOut={() => update(null)} /> : <Navigate replace to="/admin/login" />;
}

function useAction() {
  const [state, setState] = useState({ busy: false });

  async function run(action) {
    setState({ busy: true });
    try {
      await action();
      setState({ busy: false });
    } catch (error) {
      setState({ busy: false, error: error.message });
    }
  }

  return { ...state, run };
}

function AdminLogin({ onSuccess }) {
  const action = useAction();

  function submit(event) {
    event.preventDefault();
    const body = Object.fromEntries(new FormData(event.currentTarget));
    action.run(async () => onSuccess(await api('/admin/login', { body })));
  }

  return <main className="student-page">
    <section className="student-card">
      <div className="student-header"><Brand /><span><ShieldCheck size={19} /> Administration</span></div>
      <div className="student-body">
        <PageTitle title="Admin sign-in" description="Manage course access and enrollments." />
        <form className="form" onSubmit={submit}>
          <label>Email address<input name="email" type="email" autoComplete="username" maxLength={160} required /></label>
          <label>Password<input name="password" type="password" autoComplete="current-password" maxLength={160} required /></label>
          {action.error && <Alert>{action.error}</Alert>}
          <Button type="submit" disabled={action.busy}>{action.busy ? 'Signing in…' : 'Sign in'}</Button>
        </form>
        <nav className="portal-link login-links" aria-label="Other sign-in options">
          <Link className="text-link" to="/login">Faculty sign-in</Link>
          <Link className="text-link" to="/student/login">Student sign-in</Link>
        </nav>
      </div>
    </section>
  </main>;
}

function CreateForm({ title, icon: Icon, endpoint, token, actionLabel, onCreated, children, secret }) {
  const action = useAction();
  const [success, setSuccess] = useState('');

  function submit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    setSuccess('');
    action.run(async () => {
      if (secret && body[secret] !== body.confirmation) throw new Error('The two entries must match.');
      delete body.confirmation;
      const result = await api(endpoint, { body, token });
      form.reset();
      setSuccess(onCreated(result));
    });
  }

  return <section className="card admin-form-card">
    <div className="card-heading"><h2><Icon size={19} /> {title}</h2></div>
    <form className="form" onSubmit={submit}>
      {children}
      {action.error && <Alert>{action.error}</Alert>}
      {success && <p className="admin-success" role="status">{success}</p>}
      <Button type="submit" disabled={action.busy}>{action.busy ? 'Saving…' : actionLabel}</Button>
    </form>
  </section>;
}

function SecretFields({ name, maxLength, label }) {
  return <>
    <label>{label}<input name={name} type="password" minLength={12} maxLength={maxLength} autoComplete="new-password" required /></label>
    <label>Confirm {label.toLowerCase()}<input name="confirmation" type="password" minLength={12} maxLength={maxLength} autoComplete="new-password" required /></label>
  </>;
}

function DirectoryTable({ title, headings, rows, empty }) {
  return <section className="card">
    <div className="card-heading"><h3>{title} ({rows.length})</h3></div>
    {rows.length ? <div className="table-scroll">
      <table aria-label={title}>
        <thead><tr>{headings.map(heading => <th key={heading} scope="col">{heading}</th>)}</tr></thead>
        <tbody>{rows.map(([key, ...cells]) => <tr key={key}>
          {cells.map((cell, index) => <td key={headings[index]}>{cell}</td>)}
        </tr>)}</tbody>
      </table>
    </div> : <p className="table-note">{empty}</p>}
  </section>;
}

function AdminDirectory({ faculty, courses, students }) {
  const [courseFilter, setCourseFilter] = useState('');
  const courseNames = new Map(courses.map(item => [item.id, item.code + ' · ' + item.name]));
  const facultyNames = new Map(faculty.map(item => [item.email, item.name]));
  return <section className="admin-directory" aria-labelledby="admin-directory-heading">
    <h2 id="admin-directory-heading">Directory</h2>
    <DirectoryTable title="Faculty" headings={['Name', 'Email']}
      rows={faculty.map(item => [item.email, item.name, item.email])} empty="No faculty accounts yet." />
    <DirectoryTable title="Courses" headings={['Course ID', 'Code', 'Name', 'Faculty owner']}
      rows={courses.map(item => [item.id, item.id, item.code, item.name, facultyNames.get(item.facultyId) || item.facultyId])}
      empty="No courses yet." />
    <label className="admin-course-filter">Filter student enrollments by course
      <select value={courseFilter} onChange={event => setCourseFilter(event.target.value)}>
        <option value="">All courses</option>
        {courses.map(item => <option key={item.id} value={item.id}>{item.code} · {item.name} ({item.id})</option>)}
      </select>
    </label>
    <DirectoryTable title="Student enrollments" headings={['Name', 'Roll number', 'Course', 'Course ID']}
      rows={students.filter(item => !courseFilter || item.courseId === courseFilter).map(item =>
        [item.courseId + ':' + item.rollNumber, item.name, item.rollNumber, courseNames.get(item.courseId), item.courseId]
      )} empty="No student enrollments to show." />
  </section>;
}

function AdminDashboard({ auth, onSignOut }) {
  const { token, admin } = auth;
  const source = useData('/admin/directory', token);
  const [newFaculty, setNewFaculty] = useState([]);
  const [newCourses, setNewCourses] = useState([]);
  const [newStudents, setNewStudents] = useState([]);
  const logout = useAction();
  const faculty = [...(source.data?.faculty || []), ...newFaculty];
  const courses = [...(source.data?.courses || []), ...newCourses];
  const students = [...(source.data?.students || []), ...newStudents];

  function signOut() {
    logout.run(async () => {
      await api('/admin/logout', { token, body: {} });
      onSignOut();
    });
  }

  return <div className="student-workspace">
    <header className="student-toolbar"><div><Brand /><span>Administration</span></div>
      <Button variant="quiet" disabled={logout.busy} onClick={signOut}><LogOut size={17} /> Sign out</Button>
    </header>
    <main className="admin-content">
      <PageTitle title="Portal administration" description={admin.name + ' · Manage faculty, courses, and student enrollments.'} />
      {logout.error && <Alert>{logout.error}</Alert>}
      <WaitState resource={source} />
      {source.data && <>
        <div className="admin-grid">
          <CreateForm title="Faculty accounts" icon={UsersRound} endpoint="/admin/faculty" token={token}
            actionLabel="Create faculty account" secret="password" onCreated={item => {
              setNewFaculty(items => [...items, item]);
              return 'Faculty account created for ' + item.email + '.';
            }}>
            <label>Faculty name<input name="name" maxLength={100} required /></label>
            <label>Faculty email<input name="email" type="email" maxLength={160} required /></label>
            <SecretFields name="password" maxLength={160} label="Faculty password" />
          </CreateForm>
          <CreateForm title="Courses" icon={BookOpen} endpoint="/admin/courses" token={token}
            actionLabel="Add course" onCreated={item => {
              setNewCourses(items => [...items, item]);
              return 'Course ' + item.id + ' added and assigned.';
            }}>
            <label>Course ID<input name="courseId" placeholder="e.g. cloud-lab" maxLength={30} required /></label>
            <label>Course code<input name="code" placeholder="e.g. UCS531-L" maxLength={30} required /></label>
            <label>Course name<input name="name" maxLength={100} required /></label>
            <label>Faculty owner<select name="email" defaultValue="" required>
              <option value="" disabled>Choose a faculty member</option>
              {faculty.map(item => <option key={item.email} value={item.email}>{item.name} · {item.email}</option>)}
            </select></label>
          </CreateForm>
          <CreateForm title="Student enrollments" icon={UserPlus} endpoint="/admin/students" token={token}
            actionLabel="Enroll student" secret="credential" onCreated={item => {
              setNewStudents(items => [...items, item]);
              return item.rollNumber + ' enrolled in ' + item.courseId + '.';
            }}>
            <label>Course<select name="courseId" defaultValue="" required>
              <option value="" disabled>Choose a course</option>
              {courses.map(item => <option key={item.id} value={item.id}>{item.code} · {item.name} ({item.id})</option>)}
            </select></label>
            <label>Roll number<input name="rollNumber" minLength={3} maxLength={24} required /></label>
            <label>Student name<input name="name" maxLength={100} required /></label>
            <SecretFields name="credential" maxLength={128} label="Student access credential" />
          </CreateForm>
        </div>
        <p className="form-note">Add the full course roster before opening a session. New enrollments apply to future sessions.</p>
        <AdminDirectory faculty={faculty} courses={courses} students={students} />
      </>}
    </main>
  </div>;
}
