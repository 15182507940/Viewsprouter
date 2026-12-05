package com.viewsprouter.mobile

import android.webkit.JavascriptInterface

/** 暴露给移动前端的原生能力：采集、导入、平台标识。 */
class JsBridge(private val act: MainActivity) {

    @JavascriptInterface
    fun collect(platform: String) {
        act.runOnUiThread { act.startCollect(platform) }
    }

    @JavascriptInterface
    fun pickImportFile() {
        act.runOnUiThread { act.pickImportFile() }
    }

    @JavascriptInterface
    fun platform(): String = "android"
}