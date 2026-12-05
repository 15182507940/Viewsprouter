package com.viewsprouter.mobile

import android.content.Context
import android.util.Log
import java.io.File

/** 把 assets 下的目录树（如前端静态资源）复制到 App 私有目录，供 Flask 当作真实文件提供。 */
object AssetInstaller {
    fun copyTree(context: Context, assetDir: String, destDir: File) {
        val children = try { context.assets.list(assetDir) } catch (e: Exception) { null }
        try {
            if (children == null || children.isEmpty()) {
                destDir.parentFile?.mkdirs()
                context.assets.open(assetDir).use { input ->
                    destDir.outputStream().use { out -> input.copyTo(out) }
                }
            } else {
                destDir.mkdirs()
                for (name in children) {
                    copyTree(context, "$assetDir/$name", File(destDir, name))
                }
            }
        } catch (e: Exception) {
            Log.e("VWPY", "copy asset $assetDir -> $destDir failed", e)
        }
    }
}