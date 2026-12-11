package org.spatial.annotations

import android.Manifest
import android.content.pm.PackageManager
import android.graphics.*
import android.os.Bundle
import android.text.InputType
import android.view.Gravity
import android.view.Surface
import android.view.View
import android.view.WindowManager
import android.widget.*
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.*
import java.io.ByteArrayOutputStream
import java.security.MessageDigest
import java.time.Instant
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.math.min

data class DriveRegion(val marker: String, val box: List<Float>)
data class DriveRegions(val sha256: String, val regions: List<DriveRegion>)
private data class TaggedDrive(val text: String, val box: List<Float>)

/** A frozen Camera2 frame and its wearer-authorized labels, drawn in both eyes. */
class DriveCaptureActivity : AppCompatActivity() {
    private var endpoint = ""
    private var active: ApiClient? = null
    private var auth: AuthState? = null
    private var generation = 0
    private var operation: Job? = null
    private var expiry: Job? = null
    private var cameraTimeout: Job? = null
    private var eyes = emptyList<Eye>()
    private var status = emptyList<TextView>()
    private val camera by lazy { Camera2Capture(this, true) {
        @Suppress("DEPRECATION")
        when (windowManager.defaultDisplay.rotation) {
            Surface.ROTATION_90 -> 90
            Surface.ROTATION_180 -> 180
            Surface.ROTATION_270 -> 270
            else -> 0
        }
    } }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        supportActionBar?.hide()
        endpoint = intent.getStringExtra("server").orEmpty().ifBlank {
            getSharedPreferences("drive-study", MODE_PRIVATE).getString("endpoint", null) ?: "http://127.0.0.1:8127"
        }
        loginScreen()
        if (!hasCamera()) requestPermissions(arrayOf(Manifest.permission.CAMERA), 53)
    }

    private fun hasCamera() = ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED

    private fun loginScreen(hint: String = "") {
        eyes = emptyList()
        status = emptyList()
        val form = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(16, 6, 16, 6) }
        setContentView(ScrollView(this).apply { addView(form) })
        val message = TextView(this).apply { text = hint.ifBlank { "Drive labels · sign in as the current wearer" } }
        form.addView(message)
        fun field(prompt: String, value: String = "", secret: Boolean = false) = EditText(this).apply {
            this.hint = prompt
            setSingleLine()
            if (secret) inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            setText(value)
            isSaveEnabled = false
            form.addView(this)
        }
        val server = field("Study server", endpoint)
        val user = field("Wearer username")
        val password = field("Wearer password", secret = true)
        val sign = Button(this).apply { text = "Sign in to drive study" }; form.addView(sign)
        sign.setOnClickListener {
            if (!hasCamera()) {
                message.text = "Grant camera access to capture a drive."
                requestPermissions(arrayOf(Manifest.permission.CAMERA), 53)
                return@setOnClickListener
            }
            val url = runCatching { ServerAddress.normalize(server.text.toString(), BuildConfig.DEBUG) }
                .getOrElse { message.text = "Enter a valid study server URL."; return@setOnClickListener }
            val name = user.text.toString().trim()
            val pass = password.text.toString()
            password.text.clear()
            endpoint = url
            val session = AuthState(object : TokenStore {
                override fun read(): String? = null
                override fun write(value: String?) {}
            })
            val client = ApiClient(url, session)
            val current = generation
            sign.isEnabled = false
            operation = lifecycleScope.launch {
                try {
                    val result = client.login(name, pass)
                    if (current != generation) return@launch
                    session.save(result)
                    auth = session; active = client
                    getSharedPreferences("drive-study", MODE_PRIVATE).edit().putString("endpoint", url).apply()
                    viewer(result.user.username)
                    expiry = lifecycleScope.launch {
                        delay((Instant.parse(result.expiresAt).toEpochMilli() - System.currentTimeMillis()).coerceAtLeast(0))
                        handoff("Session expired. Sign in again.")
                    }
                } catch (e: CancellationException) { throw e }
                catch (e: Exception) { message.text = e.message ?: "Sign-in failed" }
                finally { sign.isEnabled = true }
            }
        }
    }

    private fun viewer(name: String) {
        val row = LinearLayout(this).apply { setBackgroundColor(Color.BLACK) }
        val images = mutableListOf<Eye>()
        val captions = mutableListOf<TextView>()
        repeat(2) {
            val panel = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }
            row.addView(panel, LinearLayout.LayoutParams(0, -1, 1f))
            val caption = TextView(this).apply { setTextColor(Color.WHITE); gravity = Gravity.CENTER; text = "$name · Aim, then capture" }
            panel.addView(caption); captions.add(caption)
            val eye = Eye(); panel.addView(eye, LinearLayout.LayoutParams(-1, 0, 1f)); images.add(eye)
            val bar = LinearLayout(this)
            for ((title, action) in listOf<Pair<String, () -> Unit>>(
                "Scan QR" to { capture("marker") }, "Appearance" to { capture("appearance") },
                "Switch wearer" to { handoff("Display cleared. Sign in as the next wearer.") }
            )) {
                val b = Button(this).apply { text = title; isAllCaps = false; textSize = 12f; minWidth = 0
                    setPadding(1, 0, 1, 0); setOnClickListener { action() } }
                bar.addView(b, LinearLayout.LayoutParams(0, -2, 1f))
            }
            panel.addView(bar)
        }
        eyes = images; status = captions; setContentView(row)
    }

    private fun clearFrame() {
        generation++
        operation?.cancel(); cameraTimeout?.cancel(); camera.stop()
        eyes.forEach { it.show(null, emptyList()) }
    }

    private fun handoff(message: String) {
        clearFrame(); expiry?.cancel()
        val old = active
        // Drop all UI access to this in-memory session before optional server revocation.
        active = null; auth = null
        loginScreen(message)
        if (old != null) lifecycleScope.launch { runCatching { old.logout() } }
    }

    private fun capture(mode: String) {
        val client = active ?: return
        if (auth?.token() == null) { handoff("Sign in again."); return }
        clearFrame()
        val current = generation
        val accepted = AtomicBoolean(false)
        status.forEach { it.text = "Capturing…" }
        cameraTimeout = lifecycleScope.launch {
            delay(12000)
            if (current == generation) { clearFrame(); status.forEach { it.text = "No camera frame. Try again." } }
        }
        // The first Camera2 buffers can precede auto-exposure and focus settling.
        val readyAt = android.os.SystemClock.elapsedRealtime() + 750
        camera.start({ frame ->
            if (android.os.SystemClock.elapsedRealtime() >= readyAt && accepted.compareAndSet(false, true)) {
                val photo = FramePreview.bitmap(frame, true)
                runOnUiThread {
                    if (current == generation) {
                        camera.stop(); cameraTimeout?.cancel()
                        status.forEach { it.text = "Identifying drives…" }
                        operation = lifecycleScope.launch {
                            try {
                                val jpeg = withContext(Dispatchers.Default) {
                                    ByteArrayOutputStream().use { check(photo.compress(Bitmap.CompressFormat.JPEG, 90, it)); it.toByteArray() }
                                }
                                val answer = try { client.driveRegions(jpeg, mode) } catch (e: ApiException) {
                                    if (e.code != 429) throw e
                                    status.forEach { it.text = "Recognition busy · retrying…" }
                                    delay((e.retryAfterSeconds ?: 1).coerceIn(1, 5) * 1000L)
                                    client.driveRegions(jpeg, mode)
                                }
                                val digest = MessageDigest.getInstance("SHA-256").digest(jpeg).joinToString("") { "%02x".format(it) }
                                check(digest == answer.sha256) { "Image and result did not match. Capture again." }
                                val labels = answer.regions.map { r ->
                                    require(MarkerId.parse(r.marker) == r.marker && Detection("drive", 1f, r.box).valid())
                                    val obj = client.lookup(r.marker)
                                    val notes = client.annotations(obj.id)
                                    TaggedDrive((listOf(obj.name ?: obj.markerId) + notes.map { it.content }).joinToString(" · "), r.box)
                                }
                                if (current == generation && auth?.token() != null) {
                                    eyes.forEach { it.show(photo, labels) }
                                    status.forEach { it.text = "${auth?.session?.user?.username} · " +
                                        if (labels.isEmpty()) "No enrolled drive recognized" else "${labels.size} drive labels" }
                                }
                            } catch (e: CancellationException) { throw e }
                            catch (e: Exception) {
                                if (current == generation) {
                                    if (e is ApiException && e.code == 401) handoff("Session expired. Sign in again.")
                                    else status.forEach { it.text = e.message ?: "Capture failed. Try again." }
                                }
                            }
                        }
                    }
                }
            }
        }, { msg -> runOnUiThread { if (current == generation && !accepted.get()) status.forEach { it.text = msg } } })
    }

    override fun onPause() {
        handoff("Display cleared. Sign in to capture.")
        super.onPause()
    }

    private inner class Eye : View(this@DriveCaptureActivity) {
        private var image: Bitmap? = null
        private var tags = emptyList<TaggedDrive>()
        private val ink = Paint(Paint.ANTI_ALIAS_FLAG or Paint.FILTER_BITMAP_FLAG)
        private var description = "Clear display"
        fun show(photo: Bitmap?, labels: List<TaggedDrive>) {
            image = photo; tags = labels
            description = if (photo == null) "Clear display" else
                "Captured image ${photo.width}×${photo.height}. " + labels.joinToString("; ") { it.text }
            contentDescription = if (photo == null) description else "Drawing capture"
            invalidate()
        }
        override fun onDraw(canvas: Canvas) {
            val photo = image ?: return
            val scale = min(width.toFloat()/photo.width, height.toFloat()/photo.height)
            val w = photo.width*scale; val h = photo.height*scale
            val x = (width-w)/2; val y = (height-h)/2
            ink.style = Paint.Style.FILL; ink.color = Color.WHITE
            canvas.drawBitmap(photo, null, RectF(x,y,x+w,y+h), ink)
            for (tag in tags) {
                val b = tag.box
                val left=x+b[0]*w; val top=y+b[1]*h
                ink.style=Paint.Style.STROKE; ink.strokeWidth=2f; ink.color=Color.YELLOW
                canvas.drawRect(left,top,x+b[2]*w,y+b[3]*h,ink)
                ink.style=Paint.Style.FILL; ink.textSize=(height*.059f).coerceIn(12f,25f)
                if (ink.measureText(tag.text)>width-8f) ink.textSize *= (width-8f)/ink.measureText(tag.text)
                val tw=ink.measureText(tag.text)+8
                val tx=left.coerceIn(0f, (width-tw).coerceAtLeast(0f))
                val base=(top-4).coerceIn(ink.textSize, height.toFloat())
                ink.color=Color.BLACK; canvas.drawRect(tx,base-ink.textSize,tx+tw,base+3,ink)
                ink.color=Color.WHITE; canvas.drawText(tag.text,tx+4,base,ink)
            }
            if (contentDescription != description) contentDescription = description
        }
    }
}
