/* 验证打字机渲染节奏：直接从 app.js 里抽 makeTypewriter 源码来跑，
   不复制一份逻辑（复制会漂移，测的就不是线上那份了）。 */
const fs = require("fs");
const path = require("path");

const src = fs.readFileSync(path.join(__dirname, "..", "frontend", "app.js"), "utf8");
const start = src.indexOf("function makeTypewriter");
if (start < 0) throw new Error("app.js 里找不到 makeTypewriter");
// 找到函数的结束大括号（配平计数）
let i = src.indexOf("{", start), depth = 0, end = -1;
for (; i < src.length; i++) {
  if (src[i] === "{") depth++;
  else if (src[i] === "}") { depth--; if (depth === 0) { end = i + 1; break; } }
}
const code = src.slice(start, end);
const makeTypewriter = new Function(code + "; return makeTypewriter;")();

/* ---- 假时钟：把 setTimeout 变成可推进的队列 ---- */
let now = 0;
let seq = 0;
let queue = [];
const realTimeout = global.setTimeout;
global.setTimeout = (fn, ms) => { const t = { id: ++seq, at: now + (ms || 0), fn }; queue.push(t); return t; };
global.clearTimeout = (t) => { queue = queue.filter((x) => x !== t); };

function advance(ms) {
  const target = now + ms;
  while (true) {
    queue.sort((a, b) => a.at - b.at || a.id - b.id);
    const t = queue[0];
    if (!t || t.at > target) break;
    queue.shift();
    now = t.at;
    t.fn();
  }
  now = target;
}

const el = { textContent: "", scrollTop: 0, scrollHeight: 999 };
const tw = makeTypewriter(el, el);

// 模拟后端：一次送来一整句（这正是"看着不像流式"的起因）
const chunk = "娱乐区 149 条，占了 83%！";
tw.push(chunk);

advance(200);
const after200 = el.textContent.length;
advance(1500);
const after1700 = el.textContent.length;

console.log(`200ms 后已显示 ${after200}/${chunk.length} 字`);
console.log(`1.7s 后已显示 ${after1700}/${chunk.length} 字`);
if (!(after200 > 0 && after200 < chunk.length)) throw new Error("一开始不该整段出现");
if (after1700 !== chunk.length) throw new Error("最终应显示完整");
// 逐字检查：前 100ms 内出现的字数应该很少
el.textContent = "";
queue = [];
const tw2 = makeTypewriter(el, el);
tw2.push(chunk);
advance(100);
console.log(`重启后 100ms 显示 ${el.textContent.length} 字 -> "${el.textContent}"`);
if (el.textContent.length > 5) throw new Error("100ms 内冒出的字太多了，节奏太快");

// flush：done 帧到了也要等字打完
el.textContent = "";
queue = [];
const tw3 = makeTypewriter(el, el);
tw3.push("一二三四五六七八九十");
let flushed = false;
tw3.flush().then(() => { flushed = true; });
// Promise 的 then 是微任务，假时钟推不动它，得让出一次事件循环再看
const letMicrotasks = () => new Promise((r) => setImmediate(r));

(async () => {
  advance(50);
  await letMicrotasks();
  console.log(`flush 后 50ms：已显示 ${el.textContent.length} 字，flush 是否完成=${flushed}`);
  if (flushed) throw new Error("字没打完 flush 就 resolve 了，会导致瞬间补全");
  advance(3000);
  await letMicrotasks();
  console.log(`flush 后 3s：已显示 ${el.textContent.length} 字，flush 是否完成=${flushed}`);
  if (!flushed) throw new Error("字打完了 flush 却没 resolve，收尾会卡住");

  // 出错兜底：finishNow 立即放完并解锁
  el.textContent = "";
  queue = [];
  const tw4 = makeTypewriter(el, el);
  tw4.push("半截文字");
  tw4.finishNow();
  let done4 = false;
  tw4.flush().then(() => { done4 = true; });
  advance(10);
  await letMicrotasks();
  console.log(`finishNow 后 10ms：flush 完成=${done4}`);
  if (!done4) throw new Error("finishNow 之后 flush 应该立即完成");

  global.setTimeout = realTimeout;
  console.log("\n打字机渲染节奏验证通过：逐字出现、done 等字打完、兜底不卡");
})();
