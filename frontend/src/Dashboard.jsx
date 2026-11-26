import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, CalendarDays, CircleCheck, ClipboardList, Clock3, Plus, QrCode, UsersRound } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { clockTime, percentage, query, shortDate, useData } from './api';
import { useFaculty } from './faculty';
import { CourseSelect, Empty, PageTitle, Status, WaitState } from './ui';

function Metric({ label, value, note, icon: Icon, tone }) {
  return <article className="metric card">
    <div className="metric-top"><span>{label}</span><span className={'metric-icon ' + tone}><Icon size={19} /></span></div>
    <strong>{value}</strong><small>{note}</small>
  </article>;
}

function Trend({ trend }) {
  return <article className="card chart-card">
    <div className="card-heading"><div><h2>Attendance trend</h2><p>Percentage present by completed session</p></div><span className="chart-tag"><Activity size={15} /></span></div>
    {trend.length ? <div className="trend" role="img" aria-label={'Attendance trend. ' + trend.map(item => item.title + ': ' + item.percentage + '%').join(', ')}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={trend} margin={{ top: 12, right: 16, bottom: 0, left: 2 }}>
          <defs><linearGradient id="trend-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#68734D" stopOpacity={0.28} /><stop offset="100%" stopColor="#68734D" stopOpacity={0.02} /></linearGradient></defs>
          <CartesianGrid vertical={false} stroke="#e9e3db" strokeDasharray="4 4" />
          <XAxis dataKey="date" tickFormatter={shortDate} axisLine={false} tickLine={false} tickMargin={9} minTickGap={16} />
          <YAxis domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} tickFormatter={value => value + '%'} width={47} axisLine={false} tickLine={false} />
          <Tooltip labelFormatter={shortDate} formatter={(value, _name, item) => [value + '%', item.payload.title]} />
          <Area isAnimationActive={false} type="monotone" dataKey="percentage" stroke="#68734D" strokeWidth={2.5} fill="url(#trend-fill)" dot={{ r: 3, fill: '#68734D' }} />
        </AreaChart>
      </ResponsiveContainer>
    </div> : <div className="trend-empty grid-background"><Empty title="No attendance trend yet" description="Completed sessions with a full roster will appear here." icon={Activity} /></div>}
  </article>;
}

function Distribution({ data }) {
  const total = data.present + data.absent;
  return <article className="card chart-card distribution">
    <div className="card-heading"><div><h2>Attendance breakdown</h2><p>Completed sessions with a full roster</p></div></div>
    <div className="donut" role="img" aria-label={total ? `${data.present} present, ${data.absent} absent` : 'No completed attendance'}>
      {total > 0 ? <ResponsiveContainer width="100%" height="100%"><PieChart>
        <Pie isAnimationActive={false} data={[{ value: data.present, color: '#68734D' }, { value: data.absent, color: '#C98F96' }]} dataKey="value" innerRadius="73%" outerRadius="95%" startAngle={90} endAngle={-270} stroke="none">
          <Cell fill="#68734D" /><Cell fill="#C98F96" />
        </Pie>
      </PieChart></ResponsiveContainer> : <div className="donut-placeholder" />}
      <div className="donut-label"><strong>{percentage(data.average)}</strong><span>Present</span></div>
    </div>
    <div className="donut-legend"><span><i />Present <strong>{data.present}</strong></span><span><i />Absent <strong>{data.absent}</strong></span></div>
  </article>;
}

export default function Dashboard() {
  const { auth } = useFaculty();
  const [course, setCourse] = useState('');
  const courses = useData('/courses', auth.token);
  const dashboard = useData('/dashboard' + query('courseId', course), auth.token, { interval: 15000 });
  const data = dashboard.data;
  return <>
    <PageTitle title="Attendance overview" description="Track classroom check-ins, sessions, and attendance at a glance.">
      <Link to="/sessions/new" className="button primary"><Plus size={18} /> Create session</Link>
    </PageTitle>
    <section className="welcome">
      <div className="welcome-copy"><div className="welcome-kicker"><span /> Faculty dashboard</div>
        <h2>Welcome, {auth.faculty.name}.</h2>
        <p>{data?.active.length ? 'Your live QR sessions are accepting student check-ins.' : 'Start your next class with a quick QR check-in.'}</p>
        {data?.active[0] && <Link className="button welcome-action" to={'/sessions/' + data.active[0].id + '/qr'}><QrCode size={17} /> Open live QR</Link>}
      </div>
      <div className="welcome-art" aria-hidden="true"><div className="hero-orbit hero-orbit-one" /><div className="hero-orbit hero-orbit-two" /><span className="hero-tile"><QrCode size={67} strokeWidth={1.2} /></span><span className="hero-tick"><CircleCheck size={22} /></span></div>
    </section>
    <div className="section-bar"><h2>At a glance</h2>
      <div className="small-filter"><label htmlFor="dashboard-course">Course</label><CourseSelect id="dashboard-course" courses={courses.data} value={course} onChange={setCourse} all /></div>
    </div>
    {courses.error && <WaitState resource={courses} />}
    {!data ? <WaitState resource={dashboard} /> : <>
      {dashboard.error && <WaitState resource={dashboard} />}
      <div className="metrics">
        <Metric label="Total students" value={data.totalStudents} note="Unique enrolled students" icon={UsersRound} tone="green" />
        <Metric label="Total sessions" value={data.totalSessions} note="All created sessions" icon={CalendarDays} tone="sand" />
        <Metric label="Average attendance" value={percentage(data.average)} note="Completed sessions" icon={Activity} tone="rose" />
        <Metric label="Active sessions" value={data.active.length} note={data.active.length ? 'Accepting check-ins' : 'No live check-ins'} icon={Clock3} tone="lavender" />
      </div>
      <div className="charts"><Trend trend={data.trend} /><Distribution data={data} /></div>
      <section className="card">
        <div className="card-heading"><div><h2>Recent sessions</h2><p>Review check-ins from your latest classes.</p></div><Link className="button secondary compact" to="/records">View records</Link></div>
        {data.recent.length ? <div className="table-scroll"><table><thead><tr><th>Session</th><th>Date</th><th>Status</th><th><span className="sr-only">Actions</span></th></tr></thead>
          <tbody>{data.recent.map(session => <tr key={session.id}><td><strong>{session.title}</strong><span>{session.course}</span></td>
            <td>{shortDate(session.startsAt)} · {clockTime(session.startsAt)}</td><td><Status value={session.status} /></td>
            <td><Link className="text-link" to={session.status === 'active' ? '/sessions/' + session.id + '/qr' : '/records?' + new URLSearchParams({ course: session.courseId, session: session.id })}>{session.status === 'active' ? 'Open QR' : 'View attendance'}</Link></td>
          </tr>)}</tbody></table></div> : <Empty title="No sessions yet" description="Create a session to take attendance for your next class." icon={ClipboardList} />}
      </section>
    </>}
  </>;
}
