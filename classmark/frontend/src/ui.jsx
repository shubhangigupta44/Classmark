import React from 'react';
import { AlertCircle, Inbox, LoaderCircle, ScanLine } from 'lucide-react';

export function Brand({ light = false }) {
  return <span className={'brand ' + (light ? 'brand-light' : '')}>
    <span className="brand-icon"><ScanLine size={22} strokeWidth={2.15} /></span><span>Classmark<span className="brand-dot">.</span></span>
  </span>;
}

export function Button({ variant = 'primary', className = '', type = 'button', ...props }) {
  return <button type={type} className={`button ${variant} ${className}`} {...props} />;
}

export function Alert({ children, tone = 'error' }) {
  return <div className={'alert ' + tone} role={tone === 'error' ? 'alert' : 'status'}><AlertCircle size={18} /> <span>{children}</span></div>;
}

export function PageTitle({ title, description, children }) {
  return <header className="page-title"><div><h1>{title}</h1>{description && <p>{description}</p>}</div>{children}</header>;
}

export const statuses = { active: 'Active', closed: 'Closed', expired: 'Expired', cancelled: 'Cancelled', Present: 'Present', Absent: 'Absent', Pending: 'Pending', pending: 'Pending review', approved: 'Approved', rejected: 'Rejected', Unverified: 'Unverified' };
export function Status({ value }) {
  return <span className={'status status-' + value.toLowerCase()}>{value === 'active' && <span />} {statuses[value] || value}</span>;
}

export function Empty({ title, description, icon: Icon = Inbox, children }) {
  return <div className="empty"><span className="empty-icon"><Icon size={23} /></span>
    <strong>{title}</strong>{description && <p>{description}</p>}{children}
  </div>;
}

export function WaitState({ resource }) {
  if (resource.loading) return <div className="loading" role="status"><LoaderCircle size={20} /> Loading…</div>;
  if (resource.error) return <div className="fetch-error"><Alert>{resource.error.message}</Alert><Button variant="secondary" onClick={resource.reload}>Try again</Button></div>;
  return null;
}

export function CourseSelect({ id = 'course', courses = [], value, onChange, all = false, required = false }) {
  return <select id={id} name="course" value={value} onChange={event => onChange(event.target.value)} required={required}>
    <option value="">{all ? 'All courses' : 'Select a course'}</option>
    {courses.map(course => <option key={course.id} value={course.id}>{course.code} · {course.name}</option>)}
  </select>;
}
