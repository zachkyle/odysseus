import assert from 'node:assert/strict';
import { after, test } from 'node:test';

const originals = {
  window: globalThis.window,
  navigator: globalThis.navigator,
  document: globalThis.document,
  MediaRecorder: globalThis.MediaRecorder,
};

function define(name, value) {
  Object.defineProperty(globalThis, name, { value, configurable: true, writable: true });
}

after(() => {
  for (const [name, value] of Object.entries(originals)) {
    if (value === undefined) delete globalThis[name];
    else define(name, value);
  }
});

test('one click starts and the next click stops or cancels recording', async () => {
  const events = [];
  const sendBtn = {
    dataset: { mode: 'mic' },
    className: 'send-btn mic-mode',
    classList: {
      add: name => events.push(`class+${name}`),
      remove: name => events.push(`class-${name}`),
    },
  };

  define('window', { isSecureContext: true, _updateSendBtnIcon: () => {} });
  define('document', { querySelector: () => sendBtn });
  let resolveMedia;
  define('navigator', {
    mediaDevices: {
      getUserMedia: () => new Promise(resolve => { resolveMedia = resolve; }),
    },
  });
  define('MediaRecorder', class {
    constructor() { events.push('construct'); this.state = 'inactive'; }
    start() { this.state = 'recording'; events.push('start'); }
    stop() { this.state = 'inactive'; events.push('stop'); }
  });

  const { default: voiceRecorder } = await import('../static/js/voiceRecorder.js');

  assert.equal(voiceRecorder.toggleRecording(undefined, undefined, undefined), true);
  assert.equal(voiceRecorder.getIsRecording(), true);

  // The second click cancels a start still waiting for microphone permission.
  voiceRecorder.toggleRecording(undefined, undefined, undefined);
  assert.equal(voiceRecorder.getIsRecording(), false);

  const stoppedTracks = [];
  resolveMedia({ getTracks: () => [{ stop: () => stoppedTracks.push(true) }] });
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(stoppedTracks, [true]);
  assert.ok(!events.includes('construct'));
  assert.ok(!events.includes('start'));

  // A later click starts cleanly, and the next click stops it.
  resolveMedia = undefined;
  assert.equal(voiceRecorder.toggleRecording(undefined, undefined, undefined), true);
  resolveMedia({ getTracks: () => [{ stop: () => {} }] });
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(events.includes('start'));
  assert.equal(voiceRecorder.getIsRecording(), true);

  assert.equal(voiceRecorder.toggleRecording(undefined, undefined, undefined), false);
  assert.ok(events.includes('stop'));
});
