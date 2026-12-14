package com.bc2026.voiceeditor

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.view.View
import android.text.InputType
import android.widget.*

/**
 * Single screen built in code (no XML, no AndroidX) to keep the APK small.
 * E-ink friendly: black on white, large text, no animations, redraw only on change.
 */
class MainActivity : Activity() {
    private lateinit var status: TextView
    private lateinit var lastEdit: TextView
    private lateinit var table: TextView
    private lateinit var listenBtn: Button
    private var engine: EditEngine? = null
    private var voice: VoiceEngine? = null
    private var listening = false
    private var modelReady = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.decorView.setBackgroundColor(Color.WHITE)

        status = text(22f, bold = true)
        lastEdit = text(20f)
        table = text(18f).apply { typeface = Typeface.MONOSPACE }
        listenBtn = button("Start listening") { toggleListening() }

        val row = LinearLayout(this).apply {
            addView(button("Open CSV") { openFile() })
            addView(listenBtn)
        }
        val row2 = LinearLayout(this).apply {
            addView(button("Speak now") { if (ready()) voice?.listenNow() })
            addView(button("Undo") { show(engine?.execute(Command.Undo, "[button] undo")) })
            addView(button("History") { showHistory() })
            addView(button("Key") { askForKey() })
        }
        val root = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL; setPadding(32, 32, 32, 32)
            addView(row); addView(row2); addView(status); addView(lastEdit)
            addView(ScrollView(context).apply { addView(table) })
        }
        setContentView(root)

        status.text = "Open a CSV file to begin."
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED)
            requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), 1)

        voice = VoiceEngine(this, accessKey = { picovoiceKey() }, onStatus = { s -> runOnUiThread { status.text = s } },
            onCommand = { said -> runOnUiThread { handleSpeech(said) } })
        voice!!.init { modelReady = true; runOnUiThread { status.text = "Ready. Open a CSV file." } }
    }

    private fun handleSpeech(said: String) {
        val e = engine ?: return
        val cmd = CommandParser.parse(said, e.doc.header)
        if (cmd == null) { lastEdit.text = "Didn't understand: \"$said\" (no change made)"; return }
        show(e.execute(cmd, said))
    }

    private fun show(r: EditResult?) {
        r ?: return
        lastEdit.text = (if (r.ok) "" else "✗ ") + r.message
        renderTable()
    }

    private fun renderTable() {
        val rows = engine?.doc?.rows ?: return
        val widths = IntArray(rows.maxOf { it.size }) { c -> rows.maxOf { it.getOrNull(c)?.length ?: 0 } }
        table.text = rows.joinToString("\n") { r -> r.mapIndexed { c, v -> v.padEnd(widths[c]) }.joinToString(" | ") }
    }

    private fun ready(): Boolean {
        if (engine == null) { status.text = "Open a CSV file first."; return false }
        if (!modelReady) { status.text = "Speech model still loading…"; return false }
        if (picovoiceKey().isEmpty()) { status.text = "Tap Key and enter your Picovoice AccessKey."; return false }
        return true
    }

    private fun toggleListening() {
        if (!listening && !ready()) return
        listening = !listening
        if (listening) voice?.startWakeWord() else voice?.stop()
        listenBtn.text = if (listening) "Stop listening" else "Start listening"
    }

    private fun openFile() = startActivityForResult(
        Intent(Intent.ACTION_OPEN_DOCUMENT).apply { addCategory(Intent.CATEGORY_OPENABLE); type = "*/*"
            putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("text/csv", "text/comma-separated-values", "text/plain")) }, 2)

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        val uri: Uri = data?.data ?: return
        if (requestCode != 2 || resultCode != RESULT_OK) return
        contentResolver.takePersistableUriPermission(uri,
            Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_GRANT_WRITE_URI_PERMISSION)
        engine = try { EditEngine(this, uri) } catch (e: Exception) { status.text = "Can't open: ${e.message}"; null }
        engine?.let { status.text = "Opened. Columns: ${it.doc.header.joinToString(", ")}"; renderTable() }
    }

    private fun showHistory() {
        val e = engine ?: return
        val versions = e.versions().reversed()
        val labels = (versions.map { "Version saved ${java.util.Date(it.name.removeSuffix(".csv").toLong())}" } +
            listOf("—— Edit log ——") + e.log.reversed()).toTypedArray()
        AlertDialog.Builder(this).setTitle("Restore a version").setItems(labels) { _, i ->
            if (i < versions.size) show(e.restore(versions[i]))
        }.setNegativeButton("Close", null).show()
    }

    /** Key entered in the app (stored in app-private prefs) wins over a build-time key. */
    private fun picovoiceKey(): String =
        getSharedPreferences("settings", MODE_PRIVATE).getString("picovoiceKey", null)?.takeIf { it.isNotBlank() }
            ?: BuildConfig.PICOVOICE_KEY

    private fun askForKey() {
        val input = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            hint = "Picovoice AccessKey"
        }
        AlertDialog.Builder(this).setTitle("Picovoice AccessKey").setView(input)
            .setPositiveButton("Save") { _, _ ->
                getSharedPreferences("settings", MODE_PRIVATE).edit().putString("picovoiceKey", input.text.toString().trim()).apply()
                status.text = "Key saved on this device."
            }.setNegativeButton("Cancel", null).show()
    }

    // Pause the mic whenever the app is not on screen (battery + privacy).
    override fun onPause() { super.onPause(); if (listening) toggleListening() }
    override fun onDestroy() { voice?.release(); super.onDestroy() }

    private fun text(size: Float, bold: Boolean = false) = TextView(this).apply {
        textSize = size; setTextColor(Color.BLACK); setPadding(0, 16, 0, 16)
        if (bold) setTypeface(typeface, Typeface.BOLD)
    }
    private fun button(label: String, onClick: (View) -> Unit) = Button(this).apply {
        text = label; textSize = 18f; setTextColor(Color.BLACK); isAllCaps = false; setOnClickListener(onClick)
    }
}
