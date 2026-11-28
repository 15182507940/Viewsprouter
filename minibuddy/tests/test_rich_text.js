/* 验证回复渲染：``` 代码块要变成等宽块、未闭合不能乱、行内强调要生效。
   直接从 app.js 抽 renderRich / appendPlain 源码来跑（不复制一份逻辑），
   并用极简 DOM 桩替代浏览器。 */
const fs = require("fs");
const path = require("path");

const src = fs.readFileSync(path.join(__dirname, "..", "frontend", "app.js"), "utf8");

function extract(name) {
  const start = src.indexOf("function " + name);
  if (start < 0) throw new Error("app.js 里找不到 " + name);
  let i = src.indexOf("{", start), depth = 0;
  for (; i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}") { depth--; if (depth === 0) return src.slice(start, i + 1); }
  }
  throw new Error(name + " 大括号不配平");
}

/* ---------- 极简 DOM 桩 ---------- */
class El {
  constructor(tag) {
    this.tagName = tag;
    this.className = "";
    this.id = "";
    this.type = "";
    this._text = "";
    this.children = [];
    this.style = {};
  }
  get textContent() {
    return this._text + this.children.map((c) => (c.tagName === "#text" ? c._text : c.textContent)).join("");
  }
  set textContent(v) { this._text = String(v == null ? "" : v); this.children = []; }
  appendChild(c) { this.children.push(c); return c; }
  replaceChildren(frag) { this.children = frag.children.slice(); this._text = ""; }
  addEventListener() {}
  querySelector() { return null; }
}
const doc = {
  createElement: (t) => new El(t),
  createDocumentFragment: () => new El("#frag"),
  createTextNode: (t) => { const e = new El("#text"); e._text = String(t); return e; },
};
global.document = doc;

/* 渲染器后来拆成四个函数，测试必须把依赖一起抽进去，否则 appendPlain 里
   调 inlineInto 会 ReferenceError（历史上漏抽导致自检长期报假失败）。 */
const code = extract("appendPlain") + "\n" + extract("renderRich")
  + "\n" + extract("inlineInto") + "\n" + extract("maybeFold")
  + "\nreturn { appendPlain, renderRich };";
const { renderRich } = new Function("document", code)(doc);

function findAll(node, pred, out = []) {
  if (pred(node)) out.push(node);
  (node.children || []).forEach((c) => findAll(c, pred, out));
  return out;
}
const byClass = (root, cls) => findAll(root, (n) => (n.className || "").split(" ").includes(cls));

/* ---------- 1. 纯文本 ---------- */
let box = new El("p");
renderRich(box, "就是普通的一句话，没有代码。", false);
if (box.textContent !== "就是普通的一句话，没有代码。") throw new Error("纯文本应原样显示");
if (byClass(box, "codeblock").length) throw new Error("纯文本不该生成代码块");
console.log("1. 纯文本正常:", JSON.stringify(box.textContent));

/* ---------- 2. 一个闭合代码块 ---------- */
const md = "给你写好了：\n\n```python\nfrom collections import Counter\n\ndef f(xs):\n    return Counter(xs)\n```\n\n就这样。";
box = new El("p");
renderRich(box, md, false);
const blocks = byClass(box, "codeblock");
if (blocks.length !== 1) throw new Error("应生成 1 个代码块，实际 " + blocks.length);
const codeText = blocks[0]._text;
if (codeText.startsWith("python")) throw new Error("语言标识行不该显示在代码块里");
if (!codeText.includes("    return Counter(xs)")) throw new Error("缩进没保留");
if (box.textContent.includes("```")) throw new Error("不该有裸露的三反引号");
if (!byClass(box, "code-copy").length) throw new Error("非流式状态应带复制按钮");
console.log("2. 代码块正常，首行:", JSON.stringify(codeText.split("\n")[0]), "缩进保留:", codeText.includes("    return"));

/* ---------- 3. 流式中未闭合 ---------- */
box = new El("p");
renderRich(box, "写好了：\n```python\ndef f():\n    pass", true);
if (byClass(box, "codeblock").length !== 0) throw new Error("未闭合的代码块不该提前变成代码块（会跳）");
if (!box.textContent.includes("```python")) throw new Error("未闭合时应保留原始反引号");
if (!byClass(box, "caret").length) throw new Error("流式中应有光标");
console.log("3. 未闭合按普通文本处理，光标在");

/* ---------- 4. 行内代码与加粗 ---------- */
box = new El("p");
renderRich(box, "用 `most_common()` 就行，**注意**它已经排好序。", false);
const inline = byClass(box, "inline");
const bold = findAll(box, (n) => n.tagName === "b");
if (inline.length !== 1 || inline[0].textContent !== "most_common()") throw new Error("行内代码没渲染出来");
if (bold.length !== 1 || bold[0].textContent !== "注意") throw new Error("加粗没渲染出来");
if (box.textContent.includes("**") || box.textContent.includes("`")) throw new Error("不该留下 Markdown 标记");
console.log("4. 行内代码/加粗正常:", JSON.stringify(box.textContent));

/* ---------- 5. 多个代码块 ---------- */
box = new El("p");
renderRich(box, "一：\n```js\nlet a = 1;\n```\n二：\n```js\nlet b = 2;\n```", false);
if (byClass(box, "codeblock").length !== 2) throw new Error("两个代码块应都渲染");
if (box.textContent.includes("```")) throw new Error("不该有裸露的反引号");
console.log("5. 多个代码块正常:", byClass(box, "codeblock").length, "个");

console.log("\n回复渲染验证通过：代码块等宽、缩进保留、未闭合不乱、行内强调生效");
