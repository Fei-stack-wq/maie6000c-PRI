const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const {webcrypto} = require('node:crypto');
const {File} = require('node:buffer');

for (const outcome of ['success', 'rejected', 'network-unknown', 'success-detached']) {
  test(`upload form uses the right next request after ${outcome}`, async () => {
    const elements = new Map(), storage = new Map();
    const element = selector => {
      if (!elements.has(selector)) elements.set(selector, {
        addEventListener(event, fn) { this[event] = fn; }, setAttribute() {},
      });
      return elements.get(selector);
    };
    const host = {isConnected: true, querySelector: element, setAttribute() {}};
    const file = new File(['shop_id,product_id,body\ns,p,拉链坏了'], 'repeat.csv');
    element('#batch-file').files = [file];
    element('#batch-platform').value = 'demo';
    let sent;
    const context = {
      window: {location: {hash: '#batches'}}, crypto: webcrypto, TextDecoder, TextEncoder,
      URLSearchParams, sessionStorage: {
        getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value),
        removeItem: key => storage.delete(key),
      },
      I18n: {t: value => value, html: (parts, ...args) => parts.reduce(
        (value, part, i) => value + part + (args[i] ?? ''), '')},
      WorkbenchUI: {tr: value => value}, BatchActions: {mount() {}, html: () => ''},
      ProductRoutes: {parse: () => null, href: (_, id) => '#batches/' + (id || '')},
      ReviewAuth: {mount: (_, callback) => callback({firstElementChild: host})},
      ReviewAPI: {canReview: true, async request(url, payload) {
        if (!payload) return {items: [], total: 0};
        sent = payload;
        if (outcome === 'network-unknown') throw new Error('network failed');
        if (outcome === 'rejected') throw Object.assign(new Error('rejected'), {
          detail: {code: 'batch_rejected', batch_id: 'rejected-id'},
        });
        if (outcome === 'success-detached') host.isConnected = false;
        return {batch_id: 'accepted-id'};
      }},
    };
    vm.createContext(context);
    for (const filename of ['batch-upload.js', 'batch-pages.js']) {
      vm.runInContext(fs.readFileSync(path.join(__dirname, '../../frontend', filename), 'utf8'), context);
      context.BatchUpload = context.window.BatchUpload;
    }
    context.window.BatchPages.mount({}, {filters: {page: '1'}});
    const form = element('#batch-upload-form');
    await form.submit({preventDefault() {}, currentTarget: form});
    assert.ok(sent);
    const next = await context.BatchUpload.prepare(file, 'demo');
    if (outcome === 'network-unknown') assert.equal(next.idempotency_key, sent.idempotency_key);
    else assert.notEqual(next.idempotency_key, sent.idempotency_key);
    assert.equal(form.inert, false);
    if (outcome === 'rejected') assert.equal(context.window.location.hash, '#batches/rejected-id');
    if (outcome === 'success') assert.equal(context.window.location.hash, '#batches/accepted-id');
    if (outcome === 'success-detached') assert.equal(context.window.location.hash, '#batches');
  });
}
