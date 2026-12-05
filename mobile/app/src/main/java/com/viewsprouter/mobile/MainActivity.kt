package com.viewsprouter.mobile

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.os.Bundle
import android.util.Log
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import com.chaquo.python.Python
import org.json.JSONObject
import java.io.BufferedReader
import java.io.File
import java.io.InputStreamReader
import java.net.InetSocketAddress
import java.net.Socket

class MainActivity : Activity() {
    private lateinit var web: WebView
    private val port = 8123
    private val REQ_IMPORT = 1001
    private val REQ_COLLECT = 1002

    @Volatile
    private var pyError: String? = null
    private var recovering = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val enginePath = EngineInstaller.ensure(this)
        AssetInstaller.copyTree(this, "frontend", File(filesDir, "frontend"))

        web = WebView(this)
        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.mediaPlaybackRequiresUserGesture = true
        web.addJavascriptInterface(JsBridge(this), "__vwBridge")
        web.webViewClient = object : WebViewClient() {
            override fun onRenderProcessGone(view: WebView?, detail: RenderProcessGoneDetail?): Boolean {
                Log.e("VWPY", "main webview renderer gone, crashed=" + (detail?.didCrash() ?: false))
                if (!recovering) {
                    recovering = true
                    Toast.makeText(this@MainActivity, "页面被系统回收，正在恢复…", Toast.LENGTH_SHORT).show()
                    runOnUiThread { recreate() }
                }
                return true
            }
        }
        setContentView(web)
        web.loadData(
            "<h2 style='font-family:sans-serif;text-align:center;margin-top:40px'>正在启动 Python 后端…</h2>",
            "text/html", "utf-8"
        )

        val baseDir = filesDir.absolutePath
        Thread {
            try {
                Python.getInstance().getModule("mobile_boot").callAttr("start", port, baseDir, enginePath)
            } catch (e: Throwable) {
                pyError = e.toString()
                Log.e("VWPY", "python start failed", e)
            }
        }.start()

        Thread {
            var ok = false
            for (i in 0 until 240) {
                if (isPortOpen(port)) { ok = true; break }
                if (pyError != null) break
                Thread.sleep(500)
            }
            Log.i("VWPY", "port ready=$ok pyError=$pyError")
            runOnUiThread {
                if (ok) {
                    web.loadUrl("http://127.0.0.1:$port/mobile/index.html")
                } else {
                    val detail = pyError ?: readStartLog() ?: "未知错误（端口 ${port} 未就绪）"
                    showError(detail)
                }
            }
        }.start()
    }

    private fun showError(detail: String) {
        val safe = detail.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        val html = "<div style='font-family:sans-serif;padding:16px;color:#b91c1c'>" +
            "<h3>后端启动失败</h3>" +
            "<pre style='white-space:pre-wrap;font-size:12px;color:#334155;background:#f8fafc;padding:10px;border-radius:8px'>$safe</pre>" +
            "<p style='color:#64748b;font-size:12px'>详见 App 私有目录 start_error.log</p></div>"
        web.loadData(html, "text/html; charset=utf-8", "utf-8")
    }

    private fun readStartLog(): String? {
        return try {
            val f = File(filesDir, "start_error.log")
            if (!f.exists()) return null
            val text = f.readText()
            if (text.length > 2000) text.substring(text.length - 2000) else text
        } catch (e: Exception) {
            null
        }
    }

    fun startCollect(platform: String) {
        val i = Intent(this, CollectWebViewActivity::class.java)
        i.putExtra("platform", platform)
        startActivityForResult(i, REQ_COLLECT)
    }

    fun pickImportFile() {
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT)
        i.addCategory(Intent.CATEGORY_OPENABLE)
        i.type = "*/*"
        startActivityForResult(i, REQ_IMPORT)
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_IMPORT) {
            if (resultCode == RESULT_OK && data?.data != null) {
                val text = readUri(data.data!!) ?: ""
                jsCall("window.onImportText && window.onImportText(" + JSONObject.quote(text) + ")")
            }
            return
        }
        if (requestCode == REQ_COLLECT) {
            if (resultCode == RESULT_OK && data != null && data.hasExtra("count")) {
                val c = data.getIntExtra("count", 0)
                jsCall("window.onCollectResult && window.onCollectResult(true,$c,'')")
            } else {
                val error = data?.getStringExtra("error") ?: "已取消"
                jsCall("window.onCollectResult && window.onCollectResult(false,0," + JSONObject.quote(error) + ")")
            }
        }
    }

    private fun jsCall(js: String) {
        runOnUiThread { web.evaluateJavascript(js, null) }
    }

    private fun readUri(uri: Uri): String? {
        return try {
            contentResolver.openInputStream(uri)?.use { ins ->
                BufferedReader(InputStreamReader(ins, Charsets.UTF_8)).readText()
            }
        } catch (e: Exception) {
            null
        }
    }

    private fun isPortOpen(p: Int): Boolean {
        return try {
            Socket().use { it.connect(InetSocketAddress("127.0.0.1", p), 300); true }
        } catch (e: Exception) {
            false
        }
    }
}