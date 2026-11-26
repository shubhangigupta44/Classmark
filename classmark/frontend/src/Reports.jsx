import React, { useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { ClipboardList, Download, Search, UsersRound } from 'lucide-react';
import { api, clockTime, fullDate, percentage, query, shortDate, useData } from './api';
import { useFaculty } from './faculty';
import { Alert, Button, CourseSelect, Empty, PageTitle, Status, WaitState } from './ui';

function SearchRoll({ value, onChange }) {
  return <label>Search roll number<span className="search-field"><Search size={17} /><input type="search" value={value} onChange={e => onChange(e.target.value)} placeholder="Enter a roll number" /></span></label>;
}

export function Records() {
  const { auth } = useFaculty();
  const [params, setParams] = useSearchParams();
  const [find, setFind] = useState('');
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState('');
  const courses = useData('/courses', auth.token);
  const course = params.get('course') || courses.data?.[0]?.id || '';
  const sessions = useData(course ? '/sessions' + query('courseId', course) : null, auth.token);
  const session = params.get('session') || sessions.data?.[0]?.id || '';
  const attendance = useData(session ? '/sessions/' + session + '/attendance' : null, auth.token, { interval: 8000 });
  const report = attendance.data;
  const rows = report?.rows.filter(row => row.rollNumber.includes(find.trim().toUpperCase()));

  async function exportRecords() {
    setExporting(true);
    setError('');
    try {
      const blob = await api('/reports/export' + query('sessionId', session), { token: auth.token, csv: true });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'attendance-' + session + '.csv';
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setExporting(false);
    }
  }

  return <>
    <PageTitle title="Attendance records" description="Review check-ins by course and session.">
      <Button variant="secondary" disabled={!report || exporting} onClick={exportRecords}><Download size={18} /> {exporting ? 'Exporting…' : 'Export session CSV'}</Button>
    </PageTitle>
    {error && <Alert>{error}</Alert>}
    <section className="card filters" aria-label="Attendance filters">
      <label htmlFor="records-course">Course<CourseSelect id="records-course" courses={courses.data} value={course} onChange={next => {
        setParams(next ? { course: next } : {});
        setError('');
      }} /></label>
      <label>Session<select value={session} disabled={!sessions.data?.length} onChange={e => {
        setParams({ course, session: e.target.value });
        setError('');
      }}>
        {sessions.data?.length ? sessions.data.map(item => <option key={item.id} value={item.id}>{item.title} · {shortDate(item.startsAt)}</option>) : <option value="">No sessions</option>}
      </select></label>
      <SearchRoll value={find} onChange={setFind} />
    </section>
    {[courses, sessions, attendance].filter(resource => resource.loading || resource.error).map((resource, i) => <WaitState key={i} resource={resource} />)}
    {!report && sessions.data?.length === 0 && <section className="card"><Empty title="No sessions for this course" description="A session will appear after you create one." icon={ClipboardList} /></section>}
    {courses.data?.length === 0 && <section className="card"><Empty title="No courses assigned" icon={ClipboardList} /></section>}
    {report && <section className="card">
      <div className="card-heading report-heading"><div><h2>{report.session.title}</h2><p>{fullDate(report.session.startsAt)} · {clockTime(report.session.startsAt)} IST</p></div>
        <div className="report-counts"><Status value={report.session.status} /><span><strong>{report.present}</strong> present</span><span><strong>{report.absent ?? '—'}</strong> absent</span></div>
      </div>
      {report.absent == null && <p className="table-note">{report.session.rosterSize == null ? 'Absence counts require a complete roster.' : 'Absences are recorded after check-in ends.'}</p>}
      {rows.length ? <div className="table-scroll"><table><thead><tr><th>Student</th><th>Roll number</th><th>Status</th><th>Check-in time (IST)</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.rollNumber}><td><strong>{row.name}</strong></td><td>{row.rollNumber}</td><td><Status value={row.status} />{row.source === "correction" && <span className="form-note"> Faculty correction</span>}</td><td>{row.markedAt ? clockTime(row.markedAt) : '—'}</td></tr>)}</tbody>
      </table></div> : <Empty title={find ? 'No students match that roll number' : 'No attendance is available'} icon={ClipboardList} />}
    </section>}
  </>;
}

export function StudentSummary() {
  const { auth } = useFaculty();
  const [selected, setSelected] = useState('');
  const [find, setFind] = useState('');
  const courses = useData('/courses', auth.token);
  const course = selected || courses.data?.[0]?.id || '';
  const summary = useData(course ? '/students/summary' + query('courseId', course) : null, auth.token);
  const rows = summary.data?.filter(row => row.rollNumber.includes(find.trim().toUpperCase()));
  return <>
    <PageTitle title="Student attendance summaries" description="See how often each student attended their eligible completed sessions." />
    <section className="card filters summary-filters" aria-label="Student filters">
      <label htmlFor="summary-course">Course<CourseSelect id="summary-course" courses={courses.data} value={course} onChange={setSelected} /></label>
      <SearchRoll value={find} onChange={setFind} />
    </section>
    {[courses, summary].filter(resource => resource.loading || resource.error).map((resource, i) => <WaitState key={i} resource={resource} />)}
    {courses.data?.length === 0 && <section className="card"><Empty title="No courses assigned" icon={UsersRound} /></section>}
    {rows && <section className="card">
      <div className="card-heading"><div><h2>Student attendance</h2><p>{rows.length} {rows.length === 1 ? 'student' : 'students'} · Active and cancelled sessions are excluded.</p></div></div>
      {rows.length ? <div className="table-scroll"><table><thead><tr><th>Student</th><th>Roll number</th><th>Course</th><th>Eligible sessions</th><th>Attended</th><th>Attendance</th></tr></thead>
        <tbody>{rows.map(row => <tr key={row.rollNumber}><td><strong>{row.name}</strong></td><td>{row.rollNumber}</td><td>{row.course}</td><td>{row.eligible}</td><td>{row.attended}</td>
          <td><div className="percentage-cell"><strong>{percentage(row.percentage)}</strong>{row.percentage != null && <progress max="100" value={row.percentage} aria-label={'Attendance for ' + row.name} />}</div></td></tr>)}</tbody>
      </table></div> : <Empty title={find ? 'No students match that roll number' : 'No enrolled students'} icon={UsersRound} />}
    </section>}
  </>;
}
