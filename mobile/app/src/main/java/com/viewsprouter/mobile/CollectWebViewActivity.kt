package com.viewsprouter.mobile

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.util.Log
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import com.chaquo.python.Python
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * 采集页：WebView 只用于「登录」。
 *  - B站：取 Cookie 交给 Python，用 requests 直连历史接口翻页（不占 WebView）。
 *  - 抖音：接口需页面签名，只能在本 WebView（已登录抖音页）里执行电脑版采集脚本，
 *          结束后回调 __collect.done(payload) → 交给 Python douyin_import 入库。
 * 打开后轮询登录态，检测到已登录即自动开始采集；同时保留「开始采集」按钮兜底。
 */
class CollectWebViewActivity : Activity() {
    private lateinit var web: WebView
    private lateinit var platform: String
    private lateinit var startBtn: Button
    private lateinit var hintView: TextView

    private val handler = Handler(Looper.getMainLooper())
    private var autoStarted = false
    private var collectBusy = false

    private val pollRunnable = object : Runnable {
        override fun run() {
            if (isFinishing || isDestroyed) return
            if (!autoStarted) {
                val logged = if (platform == "douyin") isDouyinLoggedIn() else getBiliCookie().contains("SESSDATA=")
                if (logged) {
                    hintView.text = "检测到已登录，自动开始采集…"
                    runCollect()
                    return
                }
            }
            handler.postDelayed(this, 1500)
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        platform = intent.getStringExtra("platform") ?: "bilibili"
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)

        val root = LinearLayout(this)
        root.orientation = LinearLayout.VERTICAL

        val bar = LinearLayout(this)
        bar.orientation = LinearLayout.HORIZONTAL
        bar.setPadding(16, 20, 16, 16)
        bar.setBackgroundColor(Color.parseColor("#F1F5F9"))

        hintView = TextView(this)
        hintView.text = if (platform == "douyin")
            "登录抖音后会自动采集；也可点「开始采集」" else "登录 B站 后会自动采集；也可点「开始采集」"
        hintView.textSize = 13f
        hintView.setTextColor(Color.parseColor("#334155"))
        bar.addView(hintView, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))

        startBtn = Button(this)
        startBtn.text = "开始采集"
        bar.addView(startBtn)

        val closeBtn = Button(this)
        closeBtn.text = "关闭"
        bar.addView(closeBtn)

        root.addView(bar, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.mediaPlaybackRequiresUserGesture = true
        if (platform == "douyin") {
            // 抖音移动 UA 会被导向移动精简页（无登录入口）。用桌面 UA + 宽视口，
            // 打开与电脑版一致的完整网页版，右上角可登录、能刷视频。
            web.settings.userAgentString = DESKTOP_UA
            web.settings.useWideViewPort = true
            web.settings.loadWithOverviewMode = true
        }
        web.addJavascriptInterface(CollectBridge(), "__collect")
        web.webViewClient = object : WebViewClient() {
            override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                Log.e("VWPY", "collect webview renderer gone, crashed=" + (detail?.didCrash() ?: false))
                Toast.makeText(this@CollectWebViewActivity, "采集页被系统回收，请重试", Toast.LENGTH_LONG).show()
                setResult(RESULT_CANCELED, Intent().putExtra("error", "采集页被系统回收，请重试"))
                finish()
                return true
            }
        }
        root.addView(web, LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        setContentView(root)

        startBtn.setOnClickListener { runCollect() }
        closeBtn.setOnClickListener {
            setResult(RESULT_CANCELED, Intent().putExtra("error", "用户取消"))
            finish()
        }

        web.loadUrl(if (platform == "douyin") "https://www.douyin.com/" else "https://www.bilibili.com/")
        handler.postDelayed(pollRunnable, 3000)
    }

    override fun onDestroy() {
        handler.removeCallbacksAndMessages(null)
        super.onDestroy()
    }

    private fun runCollect() {
        autoStarted = true
        handler.removeCallbacks(pollRunnable)
        if (platform == "douyin") { runDouyin(); return; }

        val cookie = getBiliCookie()
        if (cookie.isEmpty() || !cookie.contains("SESSDATA=")) {
            Toast.makeText(this, "还没登录 B站，请先在本页登录后会自动采集", Toast.LENGTH_LONG).show()
            autoStarted = false; handler.postDelayed(pollRunnable, 1500); return
        }
        startBtn.isEnabled = false
        startBtn.text = "采集中…"
        hintView.text = "采集中，请稍候（在后台拉取观看记录）…"
        web.loadUrl("about:blank")
        Thread { postCollectBili(cookie) }.start()
    }

    private fun runDouyin() {
        startBtn.isEnabled = false
        startBtn.text = "采集中…"
        hintView.text = "正在采集抖音（在页面内拉取，请稍候）…"
        collectBusy = true
        handler.postDelayed({
            if (collectBusy) {
                collectBusy = false
                hintView.text = "采集超时，请重试或用「导入记录」"
                Toast.makeText(this, "抖音采集超时（可能被风控或网络问题），请重试或用「导入记录」", Toast.LENGTH_LONG).show()
                restoreDouyin("超时（可能被风控/网络），请重试或用「导入记录」")
            }
        }, 60000L)
        Thread {
            var js: String? = null
            try {
                js = Python.getInstance().getModule("mobile_douyin").callAttr("build_js").toString()
            } catch (e: Throwable) {
                Log.e("VWPY", "build douyin js failed", e)
            }
            val finalJs = js
            runOnUiThread {
                if (finalJs == null) {
                    Toast.makeText(this, "抖音采集脚本初始化失败", Toast.LENGTH_LONG).show()
                    startBtn.isEnabled = true; startBtn.text = "开始采集"; autoStarted = false
                    handler.postDelayed(pollRunnable, 1500)
                } else {
                    web.evaluateJavascript(finalJs, null)
                }
            }
        }.start()
    }

    private fun isDouyinLoggedIn(): Boolean {
        val c = getAllCookie(listOf("https://www.douyin.com", "https://douyin.com"))
        return c.contains("sessionid=") || c.contains("sid_guard=") ||
            c.contains("uid_tt=") || c.contains("passport_csrf_token=")
    }

    private fun getBiliCookie(): String =
        getAllCookie(listOf("https://www.bilibili.com", "https://api.bilibili.com", "https://bilibili.com"))

    private fun getAllCookie(urls: List<String>): String {
        val cm = CookieManager.getInstance()
        val kv = LinkedHashMap<String, String>()
        for (u in urls) {
            val chunk = cm.getCookie(u) ?: ""
            for (piece in chunk.split(";")) {
                val p = piece.trim()
                if (p.isEmpty()) continue
                val i = p.indexOf('=')
                if (i > 0) {
                    val k = p.substring(0, i)
                    if (!kv.containsKey(k)) kv[k] = p.substring(i + 1)
                }
            }
        }
        return kv.entries.joinToString("; ") { it.key + "=" + it.value }
    }

    private fun postCollectBili(cookie: String) {
        try {
            val obj = postJson("http://127.0.0.1:8123/api/mobile/collect-bili", "{\"cookie\":" + JSONObject.quote(cookie) + "}")
            runOnUiThread {
                if (obj.optBoolean("ok")) {
                    setResult(RESULT_OK, Intent().putExtra("count", obj.optInt("count", 0)).putExtra("platform", platform))
                    finish()
                } else {
                    Toast.makeText(this, obj.optString("error", "采集失败"), Toast.LENGTH_LONG).show()
                    restoreBili(obj.optString("error", "采集失败"))
                }
            }
        } catch (e: Exception) {
            Log.e("VWPY", "collect-bili error", e)
            runOnUiThread { restoreBili("采集请求失败：" + (e.message ?: "")) }
        }
    }

    private fun postIngestDouyin(payloadJson: String) {
        try {
            val obj = postJson("http://127.0.0.1:8123/api/mobile/ingest", "{\"platform\":\"douyin\",\"raw\":" + payloadJson + "}")
            runOnUiThread {
                if (obj.optBoolean("ok")) {
                    setResult(RESULT_OK, Intent().putExtra("count", obj.optInt("count", 0)).putExtra("platform", platform))
                    finish()
                } else {
                    Toast.makeText(this, obj.optString("error", "抖音入库失败"), Toast.LENGTH_LONG).show()
                    restoreDouyin(obj.optString("error", "抖音入库失败"))
                }
            }
        } catch (e: Exception) {
            runOnUiThread { restoreDouyin("抖音请求失败：" + (e.message ?: "")) }
        }
    }

    private fun postJson(endpoint: String, body: String): JSONObject {
        val conn = URL(endpoint).openConnection() as HttpURLConnection
        conn.requestMethod = "POST"
        conn.setRequestProperty("Content-Type", "application/json; charset=utf-8")
        conn.connectTimeout = 15000
        conn.readTimeout = 180000
        conn.doOutput = true
        conn.outputStream.use { it.write(body.toByteArray(Charsets.UTF_8)) }
        val code = conn.responseCode
        val stream = if (code < 400) conn.inputStream else conn.errorStream
        val resp = stream?.bufferedReader()?.readText() ?: "{}"
        Log.i("VWPY", "post $endpoint code=$code resp=" + resp.take(160))
        return try { JSONObject(resp) } catch (e: Exception) { JSONObject() }
    }

    private fun restoreBili(msg: String) {
        startBtn.isEnabled = true; startBtn.text = "开始采集"
        hintView.text = "采集失败：" + msg
        autoStarted = false
        web.loadUrl("https://www.bilibili.com/")
        handler.postDelayed(pollRunnable, 2000)
    }

    private fun restoreDouyin(msg: String) {
        startBtn.isEnabled = true; startBtn.text = "开始采集"
        hintView.text = "采集失败：" + msg
        autoStarted = false
        handler.postDelayed(pollRunnable, 2000)
    }

    inner class CollectBridge {
        @JavascriptInterface
        fun progress(n: Int) {
            runOnUiThread {
                if (platform == "douyin" && collectBusy) hintView.text = "正在采集抖音…已翻 " + n + " 页"
            }
        }

        @JavascriptInterface
        fun done(json: String) {
            collectBusy = false
            runOnUiThread {
                try {
                    val obj = JSONObject(json)
                    if (obj.optBoolean("ok")) {
                        if (obj.has("payload")) {
                            val payload = obj.getJSONObject("payload").toString()
                            Thread { postIngestDouyin(payload) }.start()
                        } else if (obj.has("items")) {
                            val n = obj.optJSONArray("items")?.length() ?: 0
                            setResult(RESULT_OK, Intent().putExtra("count", n).putExtra("platform", platform))
                            finish()
                        }
                    } else {
                        val msg = obj.optString("error", "采集失败，请登录后重试")
                        Toast.makeText(this@CollectWebViewActivity, msg, Toast.LENGTH_LONG).show()
                        if (platform == "douyin") restoreDouyin(msg) else restoreBili(msg)
                    }
                } catch (e: Exception) {
                    Log.e("VWPY", "collect done parse failed", e)
                    Toast.makeText(this@CollectWebViewActivity, "采集结果解析失败：" + e.message, Toast.LENGTH_LONG).show()
                    startBtn.isEnabled = true; startBtn.text = "开始采集"; autoStarted = false
                }
            }
        }
    }

    companion object {
        const val DESKTOP_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    }
}