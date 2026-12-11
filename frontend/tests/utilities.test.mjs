import { test } from 'node:test';
import assert from 'node:assert/strict';
import { escape, human, api, terminal, options, sessionSummary } from '../offline/api.js';

test('untrusted profile and camera names are escaped', () => {
  assert.equal(
    escape('<script>"x" & \'y\'</script>'),
    '&lt;script&gt;&quot;x&quot; &amp; &#39;y&#39;&lt;/script&gt;',
  );
  assert.ok(!options([{ id: '"><img>', name: '<script>' }]).includes('<script>'));
});
test('states remain readable and sessions finish explicitly', () => {
  assert.equal(human('LIVENESS_FAILED'), 'Liveness failed');
  assert.equal(terminal({ finished_at: null }), false);
  assert.equal(terminal({ finished_at: '2026-12-07' }), true);
});

test('face similarity is displayed separately from denied access and uncertain liveness', () => {
  const text = sessionSummary({
    state: 'VERIFICATION_FAILED',
    reason: 'Liveness uncertain',
    face_match: 1,
    similarity: 0.82,
    liveness: 'UNKNOWN',
  });
  assert.ok(text.includes('Verification failed'));
  assert.ok(text.includes('Face match'));
  assert.ok(text.includes('Cosine 0.820'));
  assert.ok(text.includes('Liveness UNKNOWN'));
  assert.ok(!text.includes('82%'));
});
test('API sends the CSRF defense header and propagates validation failures', async () => {
  const saved = globalThis.fetch;
  try {
    globalThis.fetch = async (path, init) => {
      assert.equal(path, '/api/cameras');
      assert.equal(init.headers['X-FacePass-Client'], 'console');
      assert.deepEqual(JSON.parse(init.body), { name: 'camera' });
      return { ok: false, status: 422, json: async () => ({ detail: [{ msg: 'Invalid FPS' }] }) };
    };
    await assert.rejects(api('/cameras', 'POST', { name: 'camera' }), {
      message: 'Invalid FPS',
      status: 422,
    });
  } finally {
    globalThis.fetch = saved;
  }
});
