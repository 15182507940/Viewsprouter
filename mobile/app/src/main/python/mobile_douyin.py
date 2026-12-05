# -*- coding: utf-8 -*-
"""抖音采集 JS 生成器（手机端）。

抖音 Web 接口需要页面签名(a_bogus)，不能用 Python requests 直连，必须在抖音网站
页面上下文里 fetch。这里把电脑版 douyin_live 的三段 JS（身份/翻页/收尾）组装成一个
在 App 的抖音 WebView（已登录）里一次 async 执行的脚本：内部循环翻页，结束时回调
`__collect.done(payload)`，payload 结构与电脑版完全一致 → 交给 douyin_import.parse 入库。
"""


def build_js(max_pages=12):
    import douyin_live as D

    meta = D._META_JS
    page = D._PAGE_JS.replace("__STATE__", "window.__S")
    fin = D._FINALIZE_JS.replace("__META__", "window.__META")

    p = []
    p.append("(async () => {\n try {\n")
    p.append("  try { const __f = window.fetch; window.fetch = function(u,o){ o = o || {}; try { const c = new AbortController(); const tt = setTimeout(function(){ try{c.abort()}catch(e){} }, 8000); o.signal = c.signal; return __f(u,o).then(function(r){ clearTimeout(tt); return r; }, function(e){ clearTimeout(tt); throw e; }); } catch(e){ return __f(u,o); } }; } catch(e){}\n")
    p.append("  const metaStr = await " + meta + ";\n")
    p.append("  let META = {}; try { META = JSON.parse(metaStr); } catch (e) {}\n")
    p.append("  window.__META = META;\n")
    p.append("  window.__MW_RAW = {history:[], liked:[], favorite:[], diag:[]};\n")
    p.append("  let cursor = 0, lastFirstId = '';\n")
    p.append("  for (let page = 0; page < %d; page++) {\n" % int(max_pages))
    p.append("    try { if (window.__collect && __collect.progress) __collect.progress(page + 1); } catch (e) {}\n")
    p.append("    window.__S = {source:'history', cursor:cursor, cutoff:0, secUid:(META.secUid||''), page:page, lastFirstId:lastFirstId};\n")
    p.append("    const sumStr = await " + page + ";\n")
    p.append("    let sum = {}; try { sum = JSON.parse(sumStr); } catch (e) { break; }\n")
    p.append("    lastFirstId = sum.firstId || lastFirstId;\n")
    p.append("    if (sum.stop) break;\n")
    p.append("    if (!sum.nextCursor) break;\n")
    p.append("    cursor = sum.nextCursor;\n")
    p.append("    await new Promise(r => setTimeout(r, 150));\n")
    p.append("  }\n")
    p.append("  const payloadStr = " + fin + ";\n")
    p.append("  let payload = null; try { payload = JSON.parse(payloadStr); } catch (e) {}\n")
    p.append("  if (payload && payload.records) { __collect.done(JSON.stringify({ok:true, payload:payload})); }\n")
    p.append("  else if (payload && payload.need_login) { __collect.done(JSON.stringify({ok:false, error:'未登录抖音，请先登录后会自动采集'})); }\n")
    p.append("  else { __collect.done(JSON.stringify({ok:false, error:'没有取到抖音观看记录（可能未登录或被风控）'})); }\n")
    p.append(" } catch (e) { __collect.done(JSON.stringify({ok:false, error:String(e)})); }\n")
    p.append("})()")
    return "".join(p)