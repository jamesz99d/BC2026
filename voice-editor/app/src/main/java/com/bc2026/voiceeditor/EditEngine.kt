package com.bc2026.voiceeditor

import android.content.Context
import android.net.Uri
import java.io.File

data class EditResult(val ok: Boolean, val message: String, val needsConfirm: Boolean = false)

/**
 * Applies commands to the open CSV, saves immediately, and keeps every previous
 * version as a snapshot in app-private storage (never leaves the device).
 */
class EditEngine(private val ctx: Context, private val uri: Uri) {
    var doc: CsvDocument = load()
        private set
    val log = mutableListOf<String>()               // spoken text + result, newest last
    private val historyDir = File(ctx.filesDir, "history/${uri.toString().hashCode()}").apply { mkdirs() }
    private var pending: Command? = null            // a risky command waiting for "confirm"

    private fun load(): CsvDocument =
        CsvDocument.parse(ctx.contentResolver.openInputStream(uri)!!.bufferedReader().use { it.readText() })

    fun versions(): List<File> = historyDir.listFiles()?.sortedBy { it.name } ?: emptyList()

    fun execute(cmd: Command, spoken: String): EditResult {
        val r = run(cmd)
        log.add("\"$spoken\" → ${r.message}")
        return r
    }

    private fun run(cmd: Command): EditResult = when (cmd) {
        is Command.Undo -> undo()
        is Command.Cancel -> { pending = null; EditResult(true, "Cancelled") }
        is Command.Confirm -> pending?.let { p -> pending = null; apply(p, confirmed = true) }
            ?: EditResult(false, "Nothing to confirm")
        else -> apply(cmd, confirmed = false)
    }

    private fun apply(cmd: Command, confirmed: Boolean): EditResult {
        val next = doc.copy()
        val msg: String = when (cmd) {
            is Command.SetValue -> {
                val r = next.findRow(cmd.item); if (r < 0) return notFound(cmd.item)
                val c = next.findColumn(cmd.column); if (c < 0) return EditResult(false, "No column '${cmd.column}'")
                pad(next.rows[r], c)
                val old = next.rows[r][c]; next.rows[r][c] = cmd.value
                "${cmd.item} ${next.header[c]}: $old → ${cmd.value}"
            }
            is Command.Adjust -> {
                val r = next.findRow(cmd.item); if (r < 0) return notFound(cmd.item)
                val c = next.findColumn(null); if (c < 0) return EditResult(false, "No value column")
                pad(next.rows[r], c)
                val old = next.rows[r][c].toDoubleOrNull() ?: return EditResult(false, "'${next.rows[r][c]}' is not a number")
                val v = NumberWords.format(old + cmd.delta); next.rows[r][c] = v
                "${cmd.item} ${next.header[c]}: ${NumberWords.format(old)} → $v"
            }
            is Command.AddRow -> {
                if (next.findRow(cmd.item) >= 0) return EditResult(false, "'${cmd.item}' already exists")
                val row = MutableList(maxOf(next.header.size, 1)) { "" }
                row[0] = cmd.item; if (cmd.value != null && row.size > 1) row[1] = cmd.value
                next.rows.add(row); "Added row ${row.joinToString(", ")}"
            }
            is Command.DeleteRow -> {
                val r = next.findRow(cmd.item); if (r < 0) return notFound(cmd.item)
                if (!confirmed) { pending = cmd; return EditResult(true, "Delete '${cmd.item}'? Say \"confirm\" or \"cancel\"", needsConfirm = true) }
                next.rows.removeAt(r); "Deleted row ${cmd.item}"
            }
            else -> return EditResult(false, "Unsupported")
        }
        snapshot()
        save(next)
        return EditResult(true, msg)
    }

    private fun undo(): EditResult {
        val last = versions().lastOrNull() ?: return EditResult(false, "Nothing to undo")
        save(CsvDocument.parse(last.readText()))
        last.delete()
        return EditResult(true, "Undone")
    }

    /** Restore any earlier version; the current state is snapshotted first so this is also undoable. */
    fun restore(version: File): EditResult {
        val text = version.readText(); snapshot(); save(CsvDocument.parse(text))
        return EditResult(true, "Restored ${version.name}").also { log.add("Restore → ${it.message}") }
    }

    private fun snapshot() { File(historyDir, "%013d.csv".format(System.currentTimeMillis())).writeText(doc.serialize()) }

    private fun save(next: CsvDocument) {
        ctx.contentResolver.openOutputStream(uri, "wt")!!.bufferedWriter().use { it.write(next.serialize()) }
        doc = next
    }

    private fun pad(row: MutableList<String>, c: Int) { while (row.size <= c) row.add("") }
    private fun notFound(item: String) = EditResult(false, "No row named '$item'")
}
