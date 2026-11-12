/**
 * 抖音「页面内采集」用户脚本 —— 自研，不含任何第三方代码
 *
 * 原理：只监听当前页面【已经收到】的 JSON 响应，把它整理成文件。
 *       - 不构造任何请求
 *       - 不实现、不伪造 a_bogus / X-Bogus / msToken 等任何签名
 *       - 不调用任何非本页自己发起的接口
 *       签名全部由抖音页面自身环境完成，脚本只做“读取 + 保存”。
 *
 * 用法：
 *   1. 浏览器打开 https://www.douyin.com 并登录（扫码 / 验证码 / 密码均可）
 *   2. 打开你要采集的页面：观看历史 / 喜欢 / 收藏
 *   3. 打开开发者工具（F12）→ Console，粘贴本文件全部内容回车
 *      （或把本文件做成书签小工具，见文件末尾 BOOKMARKLET 说明）
 *   4. 页面右上角出现采集浮窗
 *   5. 点【自动加载】让脚本替你滚动到底部翻页（或自己手动滚）
 *   6. 点【导出 JSON】，文件自动下载
 *   7. 把下载的文件拖进本系统即可分析
 *
 * 失败处理：若 30 秒内未捕获到任何记录，浮窗会明确提示“未捕获到数据”，
 *           不会静默失败，便于排查（多半是没登录或页面没打开）。
 */

(function () {
  'use strict';

  if (window.__ICP_CAPTURE_ON__) {
    console.warn('[采集] 已在运行中，请勿重复注入。');
    return;
  }
  window.__ICP_CAPTURE_ON__ = true;

  // ------------------------------------------------------------ 数据容器
  /** @type {Map<string, object>} key = videoId，天然去重 */
  const store = new Map();
  let capturedResponses = 0;

  // ------------------------------------------------------------ 字段抽取
  // 只取标量：跳过对象（例如 o.author 本身是对象，不能当作者名用）
  const pick = (o, keys) => {
    if (!o || typeof o !== 'object') return '';
    for (const k of keys) {
      const v = o[k];
      if (v === undefined || v === null || v === '') continue;
      if (typeof v === 'object') continue;
      return v;
    }
    return '';
  };

  // 抖音常见的两种数据结构：{aweme_info} 和 {video} 以及扁平结构
  function extractOne(raw) {
    const o = raw && raw.aweme_info ? raw.aweme_info : raw;
    if (!o || typeof o !== 'object') return null;

    const videoId = String(
      pick(o, ['aweme_id', 'video_id', 'item_id', 'id', 'group_id']) || ''
    );
    const title = String(pick(o, ['desc', 'title', 'text', 'caption']) || '');
    const authorObj = o.author || o.author_info || o.user || {};
    const author = String(
      pick(o, ['author', 'author_name', 'nickname']) ||
      pick(authorObj, ['nickname', 'name', 'author', 'unique_id']) || ''
    );
    const authorId = String(
      pick(o, ['author_id', 'sec_uid', 'uid']) ||
      pick(authorObj, ['uid', 'sec_uid', 'id', 'author_id']) || ''
    );

    // 没有 id 也没有标题 —— 不是一条视频记录
    if (!videoId && !title) return null;

    // 时间：抖音常见 create_time(秒) / 观看历史里的 view_time
    let ts = pick(o, ['create_time', 'view_time', 'watch_time', 'time', 'timestamp']);
    let occurredAt = '';
    if (ts) {
      const n = Number(ts);
      if (Number.isFinite(n) && n > 0) {
        const ms = n > 1e12 ? n : n > 1e9 ? n * 1000 : n * 1000;
        try {
          occurredAt = new Date(ms).toISOString();
        } catch (e) {
          occurredAt = '';
        }
      }
    }

    // 抖音 video.duration 单位是毫秒；万级以上按毫秒折算成秒
    const rawDur = Number(
      (o.video && (o.video.duration || o.video.duration_ms)) || o.duration || 0
    ) || 0;

    return {
      id: videoId || `no_id_${store.size}`,
      title,
      author,
      occurredAt: occurredAt || null,
      url: videoId ? `https://www.douyin.com/video/${videoId}` : '',
      videoId,
      authorId,
      duration: rawDur > 10000 ? Math.round(rawDur / 1000) : rawDur,
    };
  }

  /** 递归找“像视频列表”的对象数组 */
  function walk(node, depth) {
    if (depth > 6 || !node || typeof node !== 'object') return;
    if (Array.isArray(node)) {
      for (const item of node) {
        if (item && typeof item === 'object') {
          const rec = extractOne(item);
          if (rec) store.set(rec.videoId || rec.id, rec);
        }
      }
      return;
    }
    // 常见容器键，优先遍历，命中率高
    const preferred = ['aweme_list', 'data', 'list', 'items', 'records', 'result'];
    for (const k of preferred) if (k in node) walk(node[k], depth + 1);
    for (const k of Object.keys(node)) {
      if (preferred.includes(k)) continue;
      walk(node[k], depth + 1);
    }
  }

  // ------------------------------------------------------------ 拦截响应
  function onPayload(text) {
    if (!text || text.length > 8 * 1024 * 1024) return;
    if (text[0] !== '{' && text[0] !== '[') return;
    let json;
    try {
      json = JSON.parse(text);
    } catch (e) {
      return;
    }
    const before = store.size;
    walk(json, 0);
    if (store.size > before) capturedResponses += 1;
    refresh();
  }

  // fetch
  const origFetch = window.fetch;
  window.fetch = function (...args) {
    return origFetch.apply(this, args).then((res) => {
      try {
        const ct = (res.headers && res.headers.get && res.headers.get('content-type')) || '';
        if (/json/i.test(ct)) {
          res.clone().text().then(onPayload).catch(() => {});
        }
      } catch (e) {}
      return res;
    });
  };

  // XHR
  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (method, url, ...rest) {
    this.__url = url;
    return origOpen.call(this, method, url, ...rest);
  };
  XMLHttpRequest.prototype.send = function (...args) {
    try {
      this.addEventListener('load', function () {
        try {
          const ct = this.getResponseHeader('content-type') || '';
          if (/json/i.test(ct) && typeof this.responseText === 'string') {
            onPayload(this.responseText);
          }
        } catch (e) {}
      });
    } catch (e) {}
    return origSend.apply(this, args);
  };

  // ------------------------------------------------------------ 浮窗 UI
  let panel, counter, statusLine, autoTimer = null;

  function buildUI() {
    panel = document.createElement('div');
    panel.id = '__icp_capture_panel';
    panel.style.cssText = [
      'position:fixed', 'top:16px', 'right:16px', 'z-index:2147483647',
      'width:236px', 'padding:14px', 'border-radius:12px',
      'background:#fff', 'color:#111',
      'box-shadow:0 8px 28px rgba(0,0,0,.22)',
      'font:13px/1.6 -apple-system,"Microsoft YaHei",sans-serif',
    ].join(';');

    panel.innerHTML = `
      <div style="font-weight:700;font-size:14px;margin-bottom:6px">观看记录采集</div>
      <div id="__icp_count" style="font-size:26px;font-weight:800;color:#fe2c55">0</div>
      <div id="__icp_status" style="color:#888;font-size:12px;margin-bottom:10px">等待页面数据…</div>
      <button id="__icp_auto" style="${btn()}">自动加载更多</button>
      <button id="__icp_export" style="${btn('#fe2c55','#fff')}">导出 JSON</button>
      <button id="__icp_close" style="${btn('transparent','#999')}">关闭</button>
      <div style="margin-top:8px;font-size:11px;color:#aaa;line-height:1.5">
        只保存本页已收到的数据<br>不发请求 · 不伪造签名
      </div>`;
    document.body.appendChild(panel);

    counter = panel.querySelector('#__icp_count');
    statusLine = panel.querySelector('#__icp_status');
    panel.querySelector('#__icp_export').onclick = exportJSON;
    panel.querySelector('#__icp_close').onclick = () => {
      stopAuto();
      panel.remove();
      window.__ICP_CAPTURE_ON__ = false;
    };
    panel.querySelector('#__icp_auto').onclick = function () {
      if (autoTimer) { stopAuto(); return; }
      this.textContent = '停止加载';
      this.style.background = '#eee';
      autoTimer = setInterval(() => {
        window.scrollTo(0, document.body.scrollHeight);
      }, 1200);
      statusLine.textContent = '滚动中，数据会自动累积…';
    };
  }

  function btn(bg, fg) {
    bg = bg || '#f4f4f5'; fg = fg || '#111';
    return `display:block;width:100%;margin-top:6px;padding:7px 10px;border:1px solid #e5e5e5;` +
           `border-radius:8px;background:${bg};color:${fg};font-size:13px;cursor:pointer`;
  }

  function stopAuto() {
    if (autoTimer) { clearInterval(autoTimer); autoTimer = null; }
    const b = panel && panel.querySelector('#__icp_auto');
    if (b) { b.textContent = '自动加载更多'; b.style.background = '#f4f4f5'; }
  }

  function refresh() {
    if (!counter) return;
    counter.textContent = store.size;
    if (store.size > 0) {
      statusLine.textContent = `已捕获 ${capturedResponses} 次响应 · 点导出保存`;
      statusLine.style.color = '#22c55e';
    }
  }

  // 30 秒未捕获任何数据 -> 明确提示，不静默失败
  setTimeout(() => {
    if (store.size === 0 && statusLine) {
      statusLine.textContent = '未捕获到数据：请确认已登录，且当前在观看历史/喜欢/收藏页';
      statusLine.style.color = '#e11d48';
    }
  }, 30000);

  // ------------------------------------------------------------ 导出
  function exportJSON() {
    const part = location.href.includes('favorite') || location.href.includes('collect')
      ? 'favorite_videos'
      : (location.href.includes('like') || location.href.includes('love'))
        ? 'liked_videos'
        : 'watch_history';

    const payload = {
      schemaVersion: 2,
      source: 'page-capture',
      exportedAt: new Date().toISOString(),
      pageUrl: location.href,
      parts: [part],
      records: { [part]: Array.from(store.values()) },
    };

    const d = new Date();
    const ds = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = `抖音数据_${ds}.json`;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    statusLine.textContent = `已导出 ${store.size} 条`;
  }

  buildUI();
  console.log('%c[采集] 已启动 —— 滚动页面或点「自动加载更多」，然后点「导出 JSON」',
              'color:#fe2c55;font-weight:bold');

  // 暴露给控制台，方便手动排查
  window.__ICP_STORE__ = store;
})();

/*
 * ------------------------------------------------------------------
 * BOOKMARKLET 用法（一次安装，之后点一下即可）：
 *   1. 把本文件所有内容压缩成一行（可用任意 JS 压缩工具）
 *   2. 前面加 javascript: 前缀
 *   3. 新建书签，网址填这一整串，名称写「采集抖音记录」
 *   4. 以后在抖音页面点一下这个书签即可启动
 * ------------------------------------------------------------------
 */
