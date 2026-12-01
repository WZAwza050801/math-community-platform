package edu.example.mathcommunity.community_app

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.Intent
import androidx.core.content.FileProvider
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.embedding.android.FlutterActivity
import io.flutter.plugin.common.MethodChannel
import java.io.File
import java.io.ByteArrayOutputStream
import java.util.concurrent.Executors

class MainActivity : FlutterActivity() {
    private val worker = Executors.newSingleThreadExecutor()
    private var pendingPdf: File? = null
    private var openingPdf = false
    private val requestCode = 8217
    private val imageRequestCode = 8218
    private var pendingImage: MethodChannel.Result? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val folder = File(cacheDir, "public-attachments")
        worker.execute {
            val cutoff = System.currentTimeMillis() - 24 * 60 * 60 * 1000L
            folder.listFiles()?.filter { it.isFile && it.name.startsWith("public-pdf-") && it.lastModified() < cutoff }
                ?.forEach { it.delete() }
        }
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, "community/attachments")
            .setMethodCallHandler { call, result ->
                if (call.method == "pickPng") {
                    if (pendingImage != null) {
                        result.error("busy", "图片选择器已打开。", null)
                        return@setMethodCallHandler
                    }
                    try {
                        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                            addCategory(Intent.CATEGORY_OPENABLE)
                            type = "image/png"
                            addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                        }
                        pendingImage = result
                        @Suppress("DEPRECATION")
                        startActivityForResult(intent, imageRequestCode)
                    } catch (_: Exception) {
                        pendingImage = null
                        result.error("picker_unavailable", "无法打开系统图片选择器。", null)
                    }
                    return@setMethodCallHandler
                }
                if (call.method != "openPublicPdf") {
                    result.notImplemented()
                    return@setMethodCallHandler
                }
                val bytes = call.argument<ByteArray>("bytes")
                val signature = byteArrayOf(37, 80, 68, 70, 45)
                if (bytes == null || bytes.size < signature.size || bytes.size > 2097152 ||
                    !signature.indices.all { bytes[it] == signature[it] }) {
                    result.error("invalid_pdf", "PDF 内容无效。", null)
                    return@setMethodCallHandler
                }
                if (openingPdf) {
                    result.error("busy", "已有 PDF 正在打开。", null)
                    return@setMethodCallHandler
                }
                openingPdf = true
                worker.execute {
                    var file: File? = null
                    try {
                        if (!folder.exists() && !folder.mkdirs()) throw IllegalStateException("无法创建缓存目录")
                        file = File.createTempFile("public-pdf-", ".pdf", folder)
                        file.writeBytes(bytes)
                        val created = file
                        runOnUiThread {
                            try {
                                if (isFinishing || isDestroyed) throw IllegalStateException("页面已关闭")
                                val uri = FileProvider.getUriForFile(this, "$packageName.public-attachments", created)
                                val intent = Intent(Intent.ACTION_VIEW).apply {
                                    setDataAndType(uri, "application/pdf")
                                    addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
                                    clipData = ClipData.newRawUri("public-pdf", uri)
                                }
                                pendingPdf = created
                                @Suppress("DEPRECATION")
                                startActivityForResult(intent, requestCode)
                                result.success(null)
                            } catch (error: Exception) {
                                pendingPdf = null
                                openingPdf = false
                                created.delete()
                                result.error(if (error is ActivityNotFoundException) "no_viewer" else "open_failed", "无法打开 PDF。", null)
                            }
                        }
                    } catch (_: Exception) {
                        file?.delete()
                        runOnUiThread {
                            openingPdf = false
                            result.error("save_failed", "无法准备 PDF 预览。", null)
                        }
                    }
                }
            }
    }

    @Deprecated("Used to clean up the single temporary public PDF after its viewer returns")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == imageRequestCode) {
            val callback = pendingImage ?: return
            if (resultCode != RESULT_OK) {
                pendingImage = null
                callback.success(null)
                return
            }
            val uri = data?.data
            if (uri == null || uri.scheme != "content") {
                pendingImage = null
                callback.error("invalid_image", "无法读取所选图片。", null)
                return
            }
            worker.execute {
                try {
                    val bytes = contentResolver.openInputStream(uri)?.use { input ->
                        val buffer = ByteArray(8192)
                        val output = ByteArrayOutputStream()
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            if (count == 0) throw IllegalArgumentException("无法读取所选图片。")
                            if (output.size() + count > 2097152) throw IllegalArgumentException("图片超过 2 MB。")
                            output.write(buffer, 0, count)
                        }
                        output.toByteArray()
                    } ?: throw IllegalArgumentException("无法读取所选图片。")
                    val signature = byteArrayOf(137.toByte(), 80, 78, 71, 13, 10, 26, 10)
                    if (bytes.size < signature.size || !signature.indices.all { bytes[it] == signature[it] }) {
                        throw IllegalArgumentException("请选择 PNG 图片。")
                    }
                    runOnUiThread {
                        if (pendingImage === callback) {
                            pendingImage = null
                            callback.success(bytes)
                        }
                    }
                } catch (error: Exception) {
                    runOnUiThread {
                        if (pendingImage === callback) {
                            pendingImage = null
                            callback.error("invalid_image", if (error is IllegalArgumentException) error.message else "图片读取失败。", null)
                        }
                    }
                }
            }
            return
        }
        if (requestCode == this.requestCode) {
            pendingPdf?.delete()
            pendingPdf = null
            openingPdf = false
        }
    }

    override fun onDestroy() {
        pendingImage?.error("picker_interrupted", "图片选择已中断，请重新选择。", null)
        pendingImage = null
        worker.shutdown()
        super.onDestroy()
    }
}
