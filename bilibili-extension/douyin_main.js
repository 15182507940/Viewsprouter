/**
 * 在抖音页面主世界里运行。
 *
 * 为什么必须跑在主世界（world: MAIN）：
 * 抖音的接口请求需要页面自己的安全 SDK 补 a_bogus / msToken 等签名。
 * 只有主世界的 fetch 才会被 SDK 接管；隔离世界(content script)发的请求拿不到签名会被拒。
 * 所以本文件只做三件事：点开登录框读二维码、判断是否登录、调页面自己的接口取数据。
 *
 * 本脚本不实现、不伪造任何签名，也不构造非法请求。
 */
(function () {
  if (window.__mwDouyinLoaded) return;
  window.__mwDouyinLoaded = true;

  const send = (type, data) => {
    window.postMessage({ __mwDouyin: true, type: type, data: data || {} }, '*');
  };
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  // ---------------------------------------------------------------- 二维码
  /** 点开登录弹窗。真实浏览器里抖音会给码；用合成点击兜底 React 事件。 */
  function openLoginDialog() {
    if (document.querySelector('#animate_qrcode_container img')) return 'ready';
    const nodes = Array.prototype.slice.call(
      document.querySelectorAll('button, div, span, a, p'));
    const btn = nodes.find(function (e) {
      const t = (e.textContent || '').trim();
      return (t === '登录' || t === '登录/注册' || t === '登錄') &&
             e.offsetParent !== null && e.children.length <= 3;
    });
    if (!btn) return 'no_button';
    const r = btn.getBoundingClientRect();
    const opts = { bubbles: true, cancelable: true, view: window,
                   clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
    ['mousedown', 'mouseup', 'click'].forEach(function (t) {
      btn.dispatchEvent(new MouseEvent(t, opts));
    });
    if (typeof btn.click === 'function') btn.click();
    return 'clicked';
  }

  /** 读二维码。优先用 DOM 里现成的 data:image，读不到就返回位置交给插件截图。 */
  function readQrCode() {
    const img = document.querySelector('#animate_qrcode_container img') ||
                document.querySelector('#douyin_login_comp_scan_code img') ||
                document.querySelector('img[aria-label="二维码"]');
    if (!img) return null;
    const src = img.getAttribute('src') || '';
    const r = img.getBoundingClientRect();
    if (src.indexOf('data:image') === 0 && src.length > 3000) {
      return { kind: 'dataurl', value: src, w: r.width, h: r.height };
    }
    if (r.width >= 90 && r.height >= 90) {
      return { kind: 'rect', x: r.left, y: r.top, w: r.width, h: r.height };
    }
    return null;
  }

  // ---------------------------------------------------------------- 登录态
  async function apiJson(url) {
    const r = await fetch(url, { credentials: 'include' });
    const t = await r.text();
    try { return JSON.parse(t); } catch (e) { return { __raw: t.slice(0, 200) }; }
  }

  async function whoAmI() {
    try {
      const j = await apiJson('https://www.douyin.com/aweme/v1/web/user/profile/self/?');
      return (j && j.user && j.user.sec_uid) ? j.user : null;
    } catch (e) { return null; }
  }

  // ---------------------------------------------------------------- 采集
  const num = (v) => (typeof v === 'number' && isFinite(v) ? v : 0);

  async function collect(secUid) {
    const out = { history: [], liked: [], favorite: [], errors: [] };

    try {
      let cursor = 0;
      for (let p = 0; p < 12; p++) {
        const d = await apiJson('https://www.douyin.com/aweme/v1/web/history/read/?count=20&cursor=' + cursor);
        const list = (d && d.aweme_list) || [];
        out.history = out.history.concat(list);
        if (!list.length || !d || !d.has_more) break;
        const next = num(d.max_cursor) || num(d.cursor);
        if (!next || next === cursor) break;
        cursor = next;
        send('progress', { stage: 'history', count: out.history.length });
        await sleep(400);
      }
    } catch (e) { out.errors.push('history: ' + e.message); }

    try {
      let mc = 0;
      for (let p = 0; p < 12; p++) {
        const d = await apiJson('https://www-hj.douyin.com/aweme/v1/web/aweme/favorite/'
          + '?sec_user_id=' + encodeURIComponent(secUid)
          + '&count=18&max_cursor=' + mc + '&min_cursor=0&publish_video_strategy_type=2');
        const list = (d && d.aweme_list) || [];
        out.liked = out.liked.concat(list);
        if (!list.length || !d || !d.has_more) break;
        const next = num(d.max_cursor);
        if (!next || next === mc) break;
        mc = next;
        send('progress', { stage: 'liked', count: out.liked.length });
        await sleep(400);
      }
    } catch (e) { out.errors.push('liked: ' + e.message); }

    try {
      let cursor = 0;
      for (let p = 0; p < 8; p++) {
        const d = await apiJson('https://www-hj.douyin.com/aweme/v1/web/aweme/listcollection/?count=10&cursor=' + cursor);
        const list = (d && d.aweme_list) || (d && d.collect_list) || [];
        out.favorite = out.favorite.concat(list);
        if (!list.length || !d || !d.has_more) break;
        const next = num(d.cursor) || num(d.max_cursor);
        if (!next || next === cursor) break;
        cursor = next;
        await sleep(400);
      }
    } catch (e) { out.errors.push('favorite: ' + e.message); }

    return out;
  }

  // ---------------------------------------------------------------- 归一化
  function pick(o, keys, dflt) {
    for (let i = 0; i < keys.length; i++) {
      const path = keys[i].split('.');
      let v = o;
      for (let j = 0; j < path.length && v != null; j++) v = v[path[j]];
      if (v !== undefined && v !== null && v !== '') return v;
    }
    return dflt;
  }

  function normalize(raw) {
    const conv = function (it, source) {
      const aw = (it && it.aweme_info) ? it.aweme_info : (it || {});
      const st = aw.statistics || {};
      const topics = [];
      const tags = aw.text_extra || aw.tag_list || [];
      for (let i = 0; i < tags.length; i++) {
        const t = tags[i] || {};
        const n = t.hashtag_name || t.tag_name || t.tagName;
        if (n) topics.push(String(n).replace(/^#/, ''));
      }
      let ts = Number(pick(it, ['watch_time', 'view_time', 'last_view_time'], 0)) ||
               Number(pick(aw, ['create_time'], 0));
      if (ts > 1e12) ts = Math.floor(ts / 1000);
      const dur = Math.round(Number(pick(aw, ['video.duration', 'duration'], 0)) / 1000);
      const id = String(pick(aw, ['aweme_id', 'awemeId'], ''));
      return {
        id: id, videoId: id,
        title: String(pick(aw, ['desc', 'preview_title'], '') || '').trim() || '未命名视频',
        author: String(pick(aw, ['author.nickname', 'author.name'], '') || ''),
        authorId: String(pick(aw, ['author.sec_uid', 'author.uid'], '') || ''),
        url: id ? ('https://www.douyin.com/video/' + id) : '',
        occurredAt: ts ? new Date(ts * 1000).toISOString() : '',
        durationSeconds: dur > 0 ? dur : 0,
        watchCompleted: (it && it.watch_completed != null) ? Number(it.watch_completed) : null,
        topics: topics,
        stats: { play: Number(st.play_count || 0), digg: Number(st.digg_count || 0),
                 comment: Number(st.comment_count || 0), share: Number(st.share_count || 0),
                 collect: Number(st.collect_count || 0) },
        source: source
      };
    };
    const payload = {
      schemaVersion: 2, source: 'minibuddy-plugin', exportedAt: new Date().toISOString(),
      records: { watch_history: [], liked_videos: [], favorite_videos: [] }
    };
    const seen = {};
    const add = function (arr, source, list) {
      for (let i = 0; i < (list || []).length; i++) {
        const r = conv(list[i], source);
        const key = source + ':' + r.videoId;
        if (!r.videoId || seen[key]) continue;
        seen[key] = 1;
        arr.push(r);
      }
    };
    add(payload.records.watch_history, 'history', raw.history);
    add(payload.records.liked_videos, 'like', raw.liked);
    add(payload.records.favorite_videos, 'favorite', raw.favorite);
    return payload;
  }

  // ---------------------------------------------------------------- 主流程
  const STATE = { active: false, sentQr: '', loggedIn: false, done: false };

  async function run() {
    STATE.active = true;
    send('status', { stage: 'opening', text: '正在打开登录框…' });
    openLoginDialog();

    // 等二维码出现（最多 30 秒）
    let qr = null;
    for (let i = 0; i < 30; i++) {
      await sleep(1000);
      qr = readQrCode();
      if (qr) break;
      // 已经登录的话不会有二维码，直接往下走
      const me = await whoAmI();
      if (me) { STATE.loggedIn = true; break; }
      if (i === 5) openLoginDialog();
      if (i % 5 === 0) send('status', { stage: 'opening', text: '等待二维码出现…' });
    }

    if (qr) {
      if (qr.kind === 'dataurl' && qr.value !== STATE.sentQr) {
        STATE.sentQr = qr.value;
        send('qr', { kind: 'dataurl', value: qr.value });
      } else if (qr.kind === 'rect') {
        send('qr', { kind: 'rect', x: qr.x, y: qr.y, w: qr.w, h: qr.h });
      } else if (STATE.sentQr) {
        // 刷新出的新码
        send('qr', { kind: 'dataurl', value: STATE.sentQr });
      }
      send('status', { stage: 'waiting_scan', text: '请用抖音 App 扫码登录' });
    } else if (!STATE.loggedIn) {
      send('error', { text: '没找到登录二维码，请确认浏览器里打开的抖音是未登录状态' });
      return;
    }

    // 轮询登录（最多 5 分钟）
    let me = STATE.loggedIn ? await whoAmI() : null;
    for (let i = 0; !me && i < 300; i++) {
      await sleep(1000);
      me = await whoAmI();
      if (i === 60) send('status', { stage: 'waiting_scan', text: '仍在等待扫码…' });
    }
    if (!me) { send('error', { text: '扫码超时（5 分钟）' }); return; }

    send('status', { stage: 'collecting', text: '登录成功，正在采集…' });
    // 收掉登录弹窗，避免遮挡
    try {
      const close = document.querySelector('#douyin_login_comp_scan_code')
        ?.closest('[class*="modal"], [class*="dialog"]');
      const x = document.querySelector('[class*="close"], [aria-label="关闭"]');
      if (x && x.offsetParent) x.click();
    } catch (e) { /* 关不掉也不影响采集 */ }

    let raw;
    try {
      raw = await collect(me.sec_uid || '');
    } catch (e) {
      send('error', { text: '采集失败：' + e.message });
      return;
    }

    const total = (raw.history || []).length + (raw.liked || []).length + (raw.favorite || []).length;
    if (!total) {
      send('error', {
        text: '接口没有返回记录' + (raw.errors.length ? '（' + raw.errors[0] + '）' : '') +
              '。可能是账号里确实没有观看记录，或被平台风控，可改用「导入记录」'
      });
      return;
    }

    send('status', { stage: 'importing', text: '采集完成，正在写入…' });
    send('records', normalize(raw));
    STATE.done = true;
    send('status', { stage: 'done', text: '数据已发送到 MiniWorkBuddy，可以关闭本页' });
  }

  // ---------------------------------------------------------------- 启动
  // 只有后端标记了「有人在等抖音数据」时才启动，避免用户平时刷抖音被打扰
  async function bootstrap() {
    let pending = false;
    try {
      const r = await fetch('http://127.0.0.1:8000/api/douyin/pending', { cache: 'no-store' });
      pending = (await r.json()).pending === true;
    } catch (e) {
      // 本地服务没开时安静退出，不打扰用户
      return;
    }
    if (!pending) return;
    if (window.top !== window) return;
    run();
  }

  send('ready', {});
  setTimeout(bootstrap, 1200);
})();
