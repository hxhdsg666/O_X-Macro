// huXuh's Macro 手机版 · 引擎单元测试（node --test mobile/tests/）
const test = require('node:test');
const assert = require('node:assert');
const E = require('../js/engine.js');

test('clamp / round', () => {
  assert.equal(E.clamp(5, 0, 1), 1); assert.equal(E.clamp(-2, 0, 1), 0); assert.equal(E.clamp('x', 0, 1), 0);
  assert.equal(E.round(0.123456, 4), 0.1235);
});

test('clickIntervalMs: steady / ramp / wave / jitter', () => {
  assert.equal(E.clickIntervalMs({ intervalMs: 100, rhythm: 'steady', jitter: 0 }, 0), 100);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'ramp', jitter: 0 }, 0)), 170);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'ramp', jitter: 0 }, 4000)), 130);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'ramp', jitter: 0 }, 8000)), 90);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'ramp', jitter: 0 }, 20000)), 90);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'wave', jitter: 0 }, 600)), 135);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'wave', jitter: 0 }, 1800)), 65);
  // jitter 边界：rnd=0 → 最小倍率，rnd=1 → 最大倍率
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'steady', jitter: 20 }, 0, () => 0)), 80);
  assert.equal(Math.round(E.clickIntervalMs({ intervalMs: 100, rhythm: 'steady', jitter: 20 }, 0, () => 1)), 120);
  assert.ok(E.clickIntervalMs({ intervalMs: 0.01, rhythm: 'steady', jitter: 0 }, 0) >= 1);
});

test('eventEnd / scriptDuration', () => {
  assert.equal(E.eventEnd({ type: 'tap', at: 100, hold: 500 }), 600);
  assert.equal(E.eventEnd({ type: 'swipe', at: 200, dur: 300 }), 500);
  assert.equal(E.eventEnd({ type: 'wait', at: 400, ms: 250 }), 650);
  assert.equal(E.scriptDuration([{ type: 'tap', at: 100 }, { type: 'swipe', at: 200, dur: 400 }]), 600);
  assert.equal(E.scriptDuration([]), 0);
});

test('normalizeEvent: 类型别名 / 坐标夹回 / 长按 / 非法事件', () => {
  assert.deepEqual(E.normalizeEvent({ type: 'click', at: 12.6, x: 1.5, y: -1 }), { type: 'tap', at: 13, x: 1, y: 0 });
  assert.deepEqual(E.normalizeEvent({ type: 'longpress', at: 0, x: 0.5, y: 0.5, dur: 700 }), { type: 'tap', at: 0, x: 0.5, y: 0.5, hold: 700 });
  assert.deepEqual(E.normalizeEvent({ type: 'tap', at: 0, x: 0.5, y: 0.5, hold: 0 }), { type: 'tap', at: 0, x: 0.5, y: 0.5 });
  assert.deepEqual(E.normalizeEvent({ type: 'drag', at: 100, x1: 0.1, y1: 0.2, x2: 0.9, y2: 0.8, ms: 250 }), { type: 'swipe', at: 100, x1: 0.1, y1: 0.2, x2: 0.9, y2: 0.8, dur: 250 });
  assert.deepEqual(E.normalizeEvent({ type: 'sleep', at: 50, ms: 300 }), { type: 'wait', at: 50, ms: 300 });
  assert.equal(E.normalizeEvent({ type: 'unknown', at: 0 }), null);
  assert.equal(E.normalizeEvent(null), null);
  assert.equal(E.normalizeEvent({ type: 'swipe', at: 0, x1: 0, y1: 0, x2: 1, y2: 1, dur: 1 }).dur, 20);
});

test('normalizeScript: 排序 / 过滤 / 时长 / 命名', () => {
  const s = E.normalizeScript({ name: ' demo ', events: [
    { type: 'tap', at: 300, x: 0.5, y: 0.5 }, { type: 'bogus' }, { type: 'tap', at: 100, x: 0.2, y: 0.3 }
  ] });
  assert.equal(s.name, 'demo'); assert.equal(s.events.length, 2); assert.equal(s.events[0].at, 100); assert.equal(s.duration, 300);
  const arr = E.normalizeScript([{ type: 'tap', at: 0, x: 0, y: 0 }]);
  assert.ok(arr && arr.name === '未命名');
  assert.equal(E.normalizeScript({ events: [] }), null);
  assert.equal(E.normalizeScript({ events: [{ type: 'bogus' }] }), null);
  assert.equal(E.normalizeScript(null), null);
  const steps = E.normalizeScript({ name: 'x', steps: [{ type: 'wait', at: 0, ms: 100 }] });
  assert.equal(steps.duration, 100);
  assert.equal(E.normalizeScript({ name: 'a'.repeat(80), events: [{ type: 'tap', at: 0 }] }).name.length, 40);
});

test('parseAIResult: 代码块 / 裸 JSON / 前后说明 / 嵌套括号 / 非法', () => {
  const r1 = E.parseAIResult('好的：\n```json\n{"name":"A","events":[{"type":"tap","at":0,"x":0.5,"y":0.5}]}\n```\n完成');
  assert.equal(r1.name, 'A'); assert.equal(r1.events.length, 1); assert.ok(!r1.display.includes('{'));
  const r2 = E.parseAIResult('{"name":"B","events":[{"type":"swipe","at":10,"x1":0,"y1":0,"x2":1,"y2":1,"dur":100}]}');
  assert.equal(r2.name, 'B'); assert.equal(r2.events[0].type, 'swipe');
  const r3 = E.parseAIResult('{"script":{"name":"C","events":[{"type":"tap","at":0}]},"note":"x"}');
  assert.equal(r3.name, 'C');
  assert.equal(E.parseAIResult('没有 JSON'), null);
  assert.equal(E.parseAIResult('{"name":"x","events":[]}'), null);
  assert.equal(E.parseAIResult('{"name":"bad","events":[{"type":"tap"'), null);
  const r4 = E.parseAIResult('{"name":"D","events":[{"type":"tap","at":0}]} 尾巴');
  assert.equal(r4.name, 'D'); assert.equal(r4.display, '尾巴');
});

test('formatDuration / formatClock / formatPct', () => {
  assert.equal(E.formatDuration(0), '0.0s'); assert.equal(E.formatDuration(1234), '1.2s');
  assert.equal(E.formatDuration(61000), '1:01'); assert.equal(E.formatClock(0), '00:00');
  assert.equal(E.formatClock(65000), '01:05'); assert.equal(E.formatPct(0.123), '12%');
});

function collect() {
  const log = [];
  return { log, onEvent: (ev, i) => log.push('e' + i + '@' + Math.round(performance.now() - t0)), onLoop: (l) => log.push('L' + l), onDone: () => log.push('D'), onProgress: () => {} };
}
let t0 = 0;
const wait = (ms) => new Promise(r => setTimeout(r, ms));

test('Timeline: 事件按顺序触发并完成', async () => {
  t0 = performance.now();
  const c = collect(); const order = [];
  const tl = new E.Timeline({ events: [{ type: 'tap', at: 0 }, { type: 'tap', at: 40 }, { type: 'tap', at: 90 }], onEvent: (ev, i) => order.push(i), onDone: c.onDone });
  tl.start(); await wait(180);
  assert.deepEqual(order, [0, 1, 2]); assert.ok(c.log.includes('D')); assert.equal(tl.running, false);
});

test('Timeline: 循环次数与循环间隙', async () => {
  t0 = performance.now();
  const loops = []; const times = [];
  let done = 0;
  const tl = new E.Timeline({ events: [{ type: 'tap', at: 0 }], loops: 3, gapMs: 40, onLoop: (l) => loops.push(l), onEvent: () => times.push(performance.now()), onDone: () => { done++; } });
  tl.start(); await wait(260);
  assert.deepEqual(loops, [0, 1, 2]); assert.equal(done, 1); assert.equal(times.length, 3);
  assert.ok(times[1] - times[0] >= 30, 'gap ' + (times[1] - times[0]));
});

test('Timeline: 无限循环 + stop 不再回调 done', async () => {
  const loops = []; let done = 0;
  const tl = new E.Timeline({ events: [{ type: 'tap', at: 0 }], loopForever: true, gapMs: 20, onLoop: (l) => loops.push(l), onDone: () => { done++; } });
  tl.start(); await wait(120); tl.stop(); await wait(60);
  assert.ok(loops.length >= 2, 'loops ' + loops.length); assert.equal(done, 0); assert.equal(tl.running, false);
});

test('Timeline: 暂停/继续保留断点', async () => {
  const fired = [];
  const tl = new E.Timeline({ events: [{ type: 'tap', at: 0 }, { type: 'tap', at: 80 }, { type: 'tap', at: 160 }], onEvent: (ev, i) => fired.push(i) });
  tl.start(); await wait(30); tl.pause();
  assert.equal(tl.paused, true); await wait(120);
  assert.deepEqual(fired, [0]);
  tl.resume(); await wait(200);
  assert.deepEqual(fired, [0, 1, 2]); assert.equal(tl.running, false);
});

test('Timeline: 速度倍率与跳过开头等待', async () => {
  t0 = performance.now();
  const times = [];
  const tl = new E.Timeline({ events: [{ type: 'tap', at: 100 }, { type: 'tap', at: 300 }], speed: 2, trimStart: true, onEvent: () => times.push(performance.now() - t0) });
  tl.start(); await wait(200);
  assert.equal(times.length, 2);
  assert.ok(times[0] < 60, 'trimStart+speed: first at ' + times[0]);
  assert.ok(times[1] - times[0] >= 70 && times[1] - times[0] < 160, 'delta ' + (times[1] - times[0]));
});

test('Timeline: 空事件立即完成', () => {
  let done = 0;
  const tl = new E.Timeline({ events: [], onDone: () => { done++; } });
  tl.start(); assert.equal(done, 1); assert.equal(tl.running, false);
});

test('Timeline startIndex 断点续接：只从指定事件开始，后续循环从头', async () => {
  const events = [
    { type: 'tap', at: 0, x: 0.1, y: 0.1 },
    { type: 'tap', at: 60, x: 0.2, y: 0.2 },
    { type: 'tap', at: 120, x: 0.3, y: 0.3 },
    { type: 'tap', at: 180, x: 0.4, y: 0.4 }
  ];
  const fired = [];
  await new Promise((resolve) => {
    const tl = new E.Timeline({ events, loops: 2, speed: 1, startIndex: 2, onEvent: (e, i) => fired.push(i), onDone: resolve });
    tl.start();
  });
  assert.deepEqual(fired, [2, 3, 0, 1, 2, 3]);
});
