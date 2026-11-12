// 用 Node 模拟浏览器环境，验证采集脚本的解析逻辑（不需要登录态）
const fs = require('fs');
const vm = require('vm');

const SRC = fs.readFileSync('D:/My Boys/信息破茧/demo/importers/douyin_page_capture.js', 'utf8');

function fakeEl() {
  const el = {
    style: {}, innerHTML: '', textContent: '', onclick: null,
    appendChild() {}, remove() {}, click() {},
    querySelector() { return fakeEl(); },
  };
  return el;
}

const sandbox = {
  console,
  setTimeout: setTimeout,
  setInterval: () => 0,
  clearInterval: () => {},
  Blob: function () {},
  URL: { createObjectURL: () => 'blob:x', revokeObjectURL: () => {} },
  location: { href: 'https://www.douyin.com/history' },
  document: { createElement: () => fakeEl(), body: { appendChild() {} } },
  XMLHttpRequest: function () {},
  Promise, Date, JSON, Number, String, Object, Array, Math, RegExp, Error,
};
sandbox.XMLHttpRequest.prototype = { open() {}, send() {}, addEventListener() {} };
sandbox.window = sandbox;
sandbox.globalThis = sandbox;

// 「原始」fetch：返回我们伪造的抖音响应
let PAYLOAD = null;
sandbox.fetch = () => Promise.resolve({
  headers: { get: () => 'application/json' },
  clone: () => ({ text: () => Promise.resolve(PAYLOAD) }),
});

vm.createContext(sandbox);
vm.runInContext(SRC, sandbox);

const mock = {
  status_code: 0,
  data: {
    aweme_list: [
      {
        aweme_id: '7123456789012345678',
        desc: '手冲咖啡入门教程',
        create_time: 1761000000,
        author: { nickname: '咖啡研究所', uid: 'MS4wLjABAAAA', sec_uid: 'MS4wLjABAAAAxxx' },
        video: { duration: 42000 },
      },
      {
        aweme_id: '7123456789012345679',
        desc: '线性代数怎么学',
        create_time: 1761003600,
        author: { nickname: '数学小助手', uid: 'MS4wLjABBBBB', sec_uid: 'MS4wLjABBBBBxxx' },
        video: { duration: 183000 },
      },
    ],
    has_more: 1,
  },
};

(async () => {
  PAYLOAD = JSON.stringify(mock);
  await sandbox.fetch('https://www.douyin.com/aweme/v1/web/history/');
  await new Promise((r) => setTimeout(r, 80));

  const recs = Array.from(sandbox.window.__ICP_STORE__.values());
  console.log(`捕获 ${recs.length} 条`);
  console.log(JSON.stringify(recs, null, 2));

  const ok =
    recs.length === 2 &&
    recs[0].videoId === '7123456789012345678' &&
    recs[0].author === '咖啡研究所' &&
    recs[0].duration === 42 &&
    recs[0].url.includes('/video/7123456789012345678') &&
    !!recs[0].occurredAt;
  console.log(ok ? '\n✅ 解析逻辑验证通过' : '\n❌ 解析结果不符预期');

  await sandbox.fetch('https://www.douyin.com/aweme/v1/web/history/');
  await new Promise((r) => setTimeout(r, 80));
  const again = sandbox.window.__ICP_STORE__.size;
  console.log(again === 2 ? '✅ 去重正确（重复响应未增加条数）' : `❌ 去重失效：${again}`);

  // 扁平结构（无 aweme_list 包裹）
  PAYLOAD = JSON.stringify([{ aweme_id: '99', desc: '扁平结构测试', author: { nickname: 'X' } }]);
  await sandbox.fetch('https://x/');
  await new Promise((r) => setTimeout(r, 80));
  console.log(`扁平结构 -> 总数 ${sandbox.window.__ICP_STORE__.size}（应为 3）`);
})();
