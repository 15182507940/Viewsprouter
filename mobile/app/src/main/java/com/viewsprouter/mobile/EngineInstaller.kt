package com.viewsprouter.mobile

import android.content.Context
import android.util.Log
import java.io.File

/**
 * 指标引擎放在 nativeLibraryDir（系统允许在此执行原生二进制），规避 Android 10+ 对
 * App 可写目录（filesDir）的 W^X 执行限制。引擎以 jniLibs/arm64-v8a/libengine.so 打包，
 * 安装时由系统解压到 nativeLibraryDir，这里直接返回该路径。
 */
object EngineInstaller {
    fun ensure(context: Context): String {
        val engine = File(context.applicationInfo.nativeLibraryDir, "libengine.so")
        try {
            engine.setExecutable(true, false)
        } catch (e: Exception) {
            Log.e("VWPY", "chmod engine failed", e)
        }
        Log.i("VWPY", "engine path=" + engine.absolutePath + " exists=" + engine.exists())
        return engine.absolutePath
    }
}