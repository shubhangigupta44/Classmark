import assert from 'node:assert/strict';
import { test } from 'node:test';
import { api } from '../src/api.js';

test('network failures suggest checking connectivity', async t => {
  t.mock.method(globalThis, 'fetch', async () => {
    throw new TypeError('Failed to fetch');
  });
  await assert.rejects(api('/check-in/session'), {
    message: 'Unable to connect. Please check your internet connection and try again.',
  });
});

test('a rejected check-in returns the API error instead of succeeding', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response(
    JSON.stringify({ code: 'duplicate', message: 'Your attendance has already been recorded for this session.' }),
    { status: 409 },
  ));
  await assert.rejects(api('/check-in', { body: {} }), { code: 'duplicate' });
});

test('check-in waits for the successful write response', async t => {
  let respond;
  t.mock.method(globalThis, 'fetch', async (_url, request) => {
    assert.equal(request.method, 'POST');
    return new Promise(resolve => { respond = resolve; });
  });
  let completed = false;
  const mark = api('/check-in', { body: { rollNumber: 'DEMO001' } }).then(result => {
    completed = true;
    return result;
  });
  await Promise.resolve();
  assert.equal(completed, false);
  respond(new Response(JSON.stringify({ rollNumber: 'DEMO001' }), { status: 201 }));
  assert.deepEqual(await mark, { rollNumber: 'DEMO001' });
});

test('an HTML response cannot be interpreted as a successful check-in', async t => {
  t.mock.method(globalThis, 'fetch', async () => new Response('<html>Static website</html>'));
  await assert.rejects(api('/check-in', { body: {} }), {
    message: 'The server returned an unexpected response. Please try again.',
  });
});

test('public QR lookup keeps its token out of the API URL', async t => {
  t.mock.method(globalThis, 'fetch', async (url, request) => {
    assert.equal(url, '/api/check-in/session?id=course.session');
    assert.equal(request.headers['X-Check-In-Token'], 'test-qr-token');
    return new Response(JSON.stringify({ title: 'Cloud lab' }));
  });
  assert.deepEqual(await api('/check-in/session?id=course.session', { checkInToken: 'test-qr-token' }), { title: 'Cloud lab' });
});
