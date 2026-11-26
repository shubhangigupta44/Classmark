import { useCallback, useEffect, useState } from 'react';

const base = (import.meta.env?.VITE_API_URL || '').replace(/\/$/, '');
export const authKey = 'classmark.auth';

export async function api(path, { body, token, checkInToken, signal, csv } = {}) {
  let response;
  try {
    response = await fetch(base + '/api' + path, {
      method: body === undefined ? 'GET' : 'POST',
      headers: {
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
        ...(token && { Authorization: 'Bearer ' + token }),
        ...(checkInToken && { 'X-Check-In-Token': checkInToken }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
      cache: 'no-store',
    });
  } catch (error) {
    if (error.name === 'AbortError') throw error;
    throw new Error('Unable to connect. Please check your internet connection and try again.');
  }

  if (response.ok && csv) return response.blob();
  const payload = await response.json().catch(() => null);
  if (response.ok && payload === null) {
    throw new Error('The server returned an unexpected response. Please try again.');
  }
  if (!response.ok) {
    if (payload?.code === 'unauthorized' && token) window.dispatchEvent(new CustomEvent('classmark:expired', { detail: token }));
    const error = new Error(payload?.message || 'The service is temporarily unavailable. Please try again.');
    error.code = payload?.code;
    throw error;
  }
  return payload;
}

export function useData(path, token, { interval = 0, checkInToken } = {}) {
  const [result, setResult] = useState({});
  const [revision, setRevision] = useState(0);
  const reload = useCallback(() => setRevision(n => n + 1), []);
  const key = JSON.stringify([path, token, checkInToken, revision]);

  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const data = await api(path, { token, checkInToken, signal: controller.signal });
        if (!controller.signal.aborted) setResult({ key, data });
      } catch (error) {
        if (!controller.signal.aborted) {
          setResult(previous => ({ key, data: previous.key === key ? previous.data : undefined, error }));
        }
      } finally {
        if (interval && !controller.signal.aborted) timer = setTimeout(load, interval);
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [path, token, interval, checkInToken, key]);

  return { ...(result.key === key ? result : {}), loading: !!path && result.key !== key, reload };
}

export const query = (name, value) => value ? '?' + new URLSearchParams({ [name]: value }) : '';
const india = { timeZone: 'Asia/Kolkata' };
export const fullDate = value => new Intl.DateTimeFormat('en-IN', { ...india, dateStyle: 'long' }).format(new Date(value));
export const shortDate = value => new Intl.DateTimeFormat('en-IN', { ...india, month: 'short', day: 'numeric' }).format(new Date(value));
export const clockTime = value => new Intl.DateTimeFormat('en-IN', { ...india, hour: 'numeric', minute: '2-digit' }).format(new Date(value));
export const percentage = value => value == null ? '—' : value + '%';

export function requestId() {
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
}
