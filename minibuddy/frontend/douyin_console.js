/**
 * MiniWorkBuddy · 抖音数据采集（控制台版）
 *
 * 用法：在已打开的 douyin.com 页面按 F12 → Console → 粘贴本文件全部内容 → 回车。
 *
 * 它做什么：
 *   1. 判断你是否已登录抖音
 *   2. 没登录就把登录二维码读出来，送到本机运行的 MiniWorkBuddy 页面上显示
 *   3. 你扫码后，调用「这个页面自己」的接口读观看历史 / 喜欢 / 收藏
 *   4. 把结果 POST 给本机的 MiniWorkBuddy，自动入库
 *
 * 它不做什么：
 *   · 不实现、不伪造任何请求签名（a_bogus 等）——签名由抖音页面自己的 SDK 补
 *   · 不构造接口地址以外的请求，不碰你的密码、手机号
 *   · 不把数据发往任何外部服务器，只发给 127.0.0.1
 *
 * 跨域失败时的兜底：自动下载一个 JSON 文件，拖回 MiniWorkBuddy 页面即可。
 */
(function () {
  'use strict';

  var API = 'http://127.0.0.1:8000';
  var TAG = '[MiniWorkBuddy]';
  if (window.__mwbDouyin) {
    console.log(TAG, '脚本已在运行，不重复加载');
    return;
  }
  window.__mwbDouyin = true;

  // ------------------------------------------------------------ 浮窗
  var box = document.createElement('div');
  box.style.cssText = [
    'position:fixed', 'top:16px', 'right:16px', 'z-index:2147483647',
    'width:260px', 'padding:14px 16px', 'border-radius:14px',
    'background:#151519', 'color:#f2f2f5', 'font:13px/1.6 -apple-system,Segoe UI,sans-serif',
    'box-shadow:0 12px 32px rgba(0,0,0,.42)', 'border:1px solid #2c2c34'
  ].join(';');

  var title = document.createElement('div');
  title.textContent = '正在连接 MiniWorkBuddy…';
  title.style.cssText = 'font-weight:600;margin-bottom:8px;font-size:13px';

  var logEl = document.createElement('div');
  logEl.style.cssText = 'color:#9a9aa8;font-size:12px;line-height:1.55;max-height:190px;overflow:auto;white-space:pre-wrap;word-break:break-word';

  var closeBtn = document.createElement('button');
  closeBtn.textContent = '×';
  closeBtn.style.cssText = 'position:absolute;top:8px;right:10px;background:none;border:0;color:#6a6a78;font-size:18px;cursor:pointer;line-height:1';

  box.style.position = 'fixed';
  box.appendChild(closeBtn);
  box.appendChild(title);
  box.appendChild(logEl);
  document.documentElement.appendChild(box);
  closeBtn.onclick = function () { box.remove(); };

  function log(msg) {
    console.log(TAG, msg);
    var line = document.createElement('div');
    line.textContent = msg;
    logEl.appendChild(line);
    logEl.scrollTop = logEl.scrollHeight;
  }
  function setTitle(t) { title.textContent = t; }
  function fail(msg) {
    setTitle('采集没成功');
    log('✗ ' + msg);
  }

  var sleep = function (ms) { return new Promise(function (r) { setTimeout(r, ms); }); };

  // ------------------------------------------------------------ 通信
  function post(path, body) {
    return fetch(API + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json(); });
  }

  // ------------------------------------------------------------ 登录框
  function openLoginDialog() {
    if (document.querySelector('#animate_qrcode_container img')) return 'ready';
    var nodes = Array.prototype.slice.call(
      document.querySelectorAll('button, div, span, a, p'));
    var btn = nodes.filter(function (e) {
      var t = (e.textContent || '').trim();
      return (t === '登录' || t === '登录/注册' || t === '登錄') &&
             e.offsetParent !== null && e.children.length <= 3;
    })[0];
    if (!btn) return 'no_button';
    var r = btn.getBoundingClientRect();
    var opt = {
      bubbles: true, cancelable: true, view: window,
      clientX: r.left + r.width / 2, clientY: r.top + r.height / 2
    };
    ['mousedown', 'mouseup', 'click'].forEach(function (t) {
      btn.dispatchEvent(new MouseEvent(t, opt));
    });
    if (typeof btn.click === 'function') btn.click();
    return 'clicked';
  }

  function readQr() {
    var img = document.querySelector('#animate_qrcode_container img') ||
              document.querySelector('#douyin_login_comp_scan_code img') ||
              document.querySelector('img[aria-label="二维码"]');
    if (!img) return null;
    var src = img.getAttribute('src') || '';
    // 占位图只有 1KB 左右；真二维码一般 > 3KB
    if (src.indexOf('data:image') === 0 && src.length > 3000) return src;
    return null;
  }

  // ------------------------------------------------------------ 接口
  function apiJson(url) {
    return fetch(url, { credentials: 'include' }).then(function (r) {
      return r.text().then(function (t) {
        try { return JSON.parse(t); } catch (e) { return { __raw: String(t).slice(0, 160) }; }
      });
    });
  }

  function whoAmI() {
    return apiJson('https://www.douyin.com/aweme/v1/web/user/profile/self/?')
      .then(function (j) { return (j && j.user && j.user.sec_uid) ? j.user : null; })
      .catch(function () { return null; });
  }

  var num = function (v) { return (typeof v === 'number' && isFinite(v)) ? v : 0; };

  // 采集时间范围（天）：0 = 全部。MiniWorkBuddy 页面复制脚本时会把所选范围写进 __MW_DAYS__。
  var DAYS = (typeof window.__MW_DAYS__ === 'number' && window.__MW_DAYS__ > 0) ? window.__MW_DAYS__ : 0;
  var CUTOFF_TS = DAYS > 0 ? Math.floor(Date.now() / 1000) - DAYS * 86400 : 0;
  if (DAYS > 0) log('只采集最近 ' + DAYS + ' 天的观看历史');

  // 观看时间的取法和归一化保持一致（update_time 是兜底，liked/favorite 不用它过滤）
  function itemTs(it) {
    var ts = Number(pick(it, ['watch_time'], 0)) || Number(pick(it, ['view_time'], 0)) ||
             Number(pick(it, ['last_view_time'], 0)) || Number(pick(it, ['update_time'], 0));
    if (ts > 1e12) ts = Math.floor(ts / 1000);
    return ts;
  }

  function fetchPages(url, pickList, pickCursor, maxPages, label, cutoff) {
    var out = [], cursor = 0, p = 0;
    function step() {
      if (p++ >= maxPages) return Promise.resolve(out);
      var u = url(cursor);
      return apiJson(u).then(function (d) {
        var list = pickList(d) || [];
        // 时间范围过滤 + 提前终止（观看历史按时间倒序返回，本页最旧的都已越界就停）
        var pageMinTs = Infinity;
        if (cutoff) {
          var kept = [];
          for (var i = 0; i < list.length; i++) {
            var ts = itemTs(list[i]);
            if (ts && ts < cutoff) continue;
            if (ts && ts < pageMinTs) pageMinTs = ts;
            kept.push(list[i]);
          }
          list = kept;
        }
        out = out.concat(list);
        if (list.length) log(label + ' ' + out.length + ' 条');
        if (cutoff && list.length === 0) return out;   // 整页都越界了，后面只会更旧
        if (!list.length || !d || !d.has_more) return out;
        if (cutoff && isFinite(pageMinTs) && pageMinTs < cutoff) {
          log(label + ' 已到达时间范围边界，提前结束');
          return out;
        }
        var next = pickCursor(d);
        if (!next || next === cursor) return out;
        cursor = next;
        return sleep(420).then(step);
      }).catch(function (e) {
        log(label + ' 中断：' + e.message);
        return out;
      });
    }
    return step();
  }

  function collect(secUid) {
    var result = { history: [], liked: [], favorite: [] };
    // 2024 起抖音 web 接口要求完整公共参数，只传 count/cursor 会回 code 4
    var BASE = 'device_platform=webapp&aid=6383&channel=channel_pc_web' +
               '&os_method=1&os_platform=WIN&version_code=170400&version_name=17.4.0';
    return fetchPages(
      function (c) { return 'https://www.douyin.com/aweme/v1/web/history/read/?' + BASE +
                            '&count=20&max_cursor=' + c; },
      function (d) { return d && d.aweme_list; },
      function (d) { return num(d.max_cursor) || num(d.cursor); },
      12, '观看历史', CUTOFF_TS
    ).then(function (h) {
      result.history = h;
      return fetchPages(
        function (c) {
          return 'https://www.douyin.com/aweme/v1/web/aweme/favorite/?' + BASE +
                 '&sec_user_id=' + encodeURIComponent(secUid) + '&count=18&max_cursor=' + c +
                 '&min_cursor=0&publish_video_strategy_type=2';
        },
        function (d) { return d && d.aweme_list; },
        function (d) { return num(d.max_cursor); },
        12, '喜欢的视频'
      );
    }).then(function (l) {
      result.liked = l;
      return fetchPages(
        function (c) { return 'https://www.douyin.com/aweme/v1/web/aweme/listcollection/?' + BASE +
                              '&count=10&cursor=' + c; },
        function (d) { return (d && d.aweme_list) || (d && d.collect_list); },
        function (d) { return num(d.cursor) || num(d.max_cursor); },
        8, '收藏'
      );
    }).then(function (f) {
      result.favorite = f;
      return result;
    });
  }

  // ------------------------------------------------------------ 归一化
  function pickPath(o, path, dflt) {
    var v = o;
    for (var i = 0; i < path.length && v != null; i++) v = v[path[i]];
    return (v === undefined || v === null || v === '') ? dflt : v;
  }
  function pick(o, keys, dflt) {
    for (var i = 0; i < keys.length; i++) {
      var v = pickPath(o, keys[i].split('.'), undefined);
      if (v !== undefined) return v;
    }
    return dflt;
  }

  function normalize(raw) {
    var payload = {
      schemaVersion: 2,
      source: 'minibuddy-console',
      exportedAt: new Date().toISOString(),
      records: { watch_history: [], liked_videos: [], favorite_videos: [] }
    };
    var seen = {};

    function conv(it, source) {
      var aw = (it && it.aweme_info) ? it.aweme_info : (it || {});
      var st = aw.statistics || {};
      var topics = [];
      var tags = aw.text_extra || aw.tag_list || [];
      for (var i = 0; i < tags.length; i++) {
        var t = tags[i] || {};
        var n = t.hashtag_name || t.tag_name || t.tagName;
        if (n) topics.push(String(n).replace(/^#/, ''));
      }
      var ts = Number(pick(it, ['watch_time', 'view_time', 'last_view_time'], 0)) ||
               Number(pick(aw, ['create_time'], 0));
      if (ts > 1e12) ts = Math.floor(ts / 1000);
      var dur = Math.round(Number(pick(aw, ['video.duration', 'duration'], 0)) / 1000);
      var id = String(pick(aw, ['aweme_id', 'awemeId'], ''));
      var wc = pick(it, ['watch_completed', 'watchCompleted'], null);
      return {
        id: id,
        videoId: id,
        title: String(pick(aw, ['desc', 'preview_title'], '') || '').trim() || '未命名视频',
        author: String(pick(aw, ['author.nickname', 'author.name'], '') || ''),
        authorId: String(pick(aw, ['author.sec_uid', 'author.uid'], '') || ''),
        url: id ? ('https://www.douyin.com/video/' + id) : '',
        occurredAt: ts ? new Date(ts * 1000).toISOString() : '',
        durationSeconds: dur > 0 ? dur : 0,
        watchCompleted: (wc === null || wc === undefined) ? null : Number(wc),
        topics: topics,
        stats: {
          play: Number(st.play_count || 0), digg: Number(st.digg_count || 0),
          comment: Number(st.comment_count || 0), share: Number(st.share_count || 0),
          collect: Number(st.collect_count || 0)
        },
        source: source
      };
    }

    function add(key, source, list) {
      for (var i = 0; i < (list || []).length; i++) {
        var r = conv(list[i], source);
        if (!r.videoId) continue;
        var k = source + ':' + r.videoId;
        if (seen[k]) continue;
        seen[k] = 1;
        payload.records[key].push(r);
      }
    }
    add('watch_history', 'history', raw.history);
    add('liked_videos', 'like', raw.liked);
    add('favorite_videos', 'favorite', raw.favorite);
    return payload;
  }

  // ------------------------------------------------------------ 兜底下载
  function download(payload) {
    var blob = new Blob([JSON.stringify(payload, null, 1)], { type: 'application/json' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = '抖音数据_' + new Date().toISOString().slice(0, 10) + '.json';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { a.remove(); }, 1000);
  }

  // ------------------------------------------------------------ 主流程
  function run() {
    setTitle('正在检查登录状态…');
    log('页面：' + location.host);

    whoAmI().then(function (me) {
      if (me) {
        log('已登录：' + (me.nickname || me.sec_uid.slice(0, 10) + '…'));
        return me;
      }

      // 未登录 → 点开登录框，把二维码送到本机页面
      setTitle('正在获取登录二维码…');
      log('未登录，正在打开登录框');
      openLoginDialog();

      var tries = 0;
      return new Promise(function (resolve) {
        var timer = setInterval(function () {
          tries++;
          var qr = readQr();
          if (qr) {
            clearInterval(timer);
            log('二维码已送出，请到 MiniWorkBuddy 页面查看并扫码');
            setTitle('请用抖音 App 扫码');
            post('/api/douyin/qr', { image: qr, source: 'console' })
              .catch(function () { log('⚠ 无法连接本机服务，二维码只在本页显示'); });
            // 等扫码
            var wait = setInterval(function () {
              whoAmI().then(function (u) {
                if (!u) return;
                clearInterval(wait);
                log('扫码成功：' + (u.nickname || '已登录'));
                resolve(u);
              });
            }, 1500);
          } else if (tries % 6 === 0) {
            log('等待二维码…（' + tries + 's）');
            openLoginDialog();
          }
          if (tries > 60) {
            clearInterval(timer);
            fail('60 秒内没读到二维码。请确认抖音页面是未登录状态，或直接改用「导入记录」');
            resolve(null);
          }
        }, 1000);
      });
    }).then(function (me) {
      if (!me) return null;
      setTitle('登录成功，正在采集…');
      log('开始读取观看历史 / 喜欢 / 收藏（只读，不改动）');
      return collect(me.sec_uid || '').then(function (raw) {
        var total = raw.history.length + raw.liked.length + raw.favorite.length;
        if (!total) {
          fail('接口没有返回任何记录。可能是账号里确实没有观看记录，或被平台风控。可以改用「导入记录」');
          return null;
        }
        log('采集完成：观看 ' + raw.history.length + ' / 喜欢 ' + raw.liked.length +
            ' / 收藏 ' + raw.favorite.length);

        var payload = normalize(raw);
        setTitle('正在写入 MiniWorkBuddy…');
        return post('/api/douyin/collect', payload).then(function (r) {
          if (r && r.ok) {
            setTitle('搞定，正在跳回 MiniWorkBuddy…');
            log('✓ 已入库 ' + r.count + ' 条，' + (r.categories || '?') + ' 个分类');
            log('1 秒后自动跳回 MiniWorkBuddy 页面');
            // 采集完直接把当前标签页带回产品页，别让用户自己找回去
            setTimeout(function () {
              try { location.href = API + '/'; } catch (e) {}
            }, 1200);
          } else {
            fail((r && r.error) || '写入失败');
            download(payload);
            log('已下载 JSON，可拖回页面导入');
          }
          return null;
        }).catch(function () {
          // 跨域被拦 → 降级下载
          download(payload);
          setTitle('已下载数据文件');
          log('⚠ 无法直接写入（跨域被拦），已下载 JSON');
          log('把它拖进 MiniWorkBuddy 页面即可');
          return null;
        });
      });
    }).catch(function (e) {
      fail(e && e.message ? e.message : String(e));
      log('如果反复失败，直接用「导入记录」选 JSON 文件');
    });
  }

  log('脚本已载入，版本 1.0');
  run();
})();
