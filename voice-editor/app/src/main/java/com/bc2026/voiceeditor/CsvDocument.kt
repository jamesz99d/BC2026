package com.bc2026.voiceeditor

/** Minimal CSV model: first row is the header, first column is the item name. */
class CsvDocument(val rows: MutableList<MutableList<String>>) {

    val header: List<String> get() = rows.firstOrNull() ?: emptyList()

    fun copy() = CsvDocument(rows.map { it.toMutableList() }.toMutableList())

    fun findRow(item: String): Int =
        (1 until rows.size).firstOrNull { rows[it].firstOrNull()?.trim()?.equals(item.trim(), true) == true } ?: -1

    /** Column by name; falls back to the second column (e.g. "quantity"). */
    fun findColumn(name: String?): Int {
        if (name != null) {
            val i = header.indexOfFirst { it.trim().equals(name.trim(), true) }
            if (i >= 0) return i
            return -1
        }
        return if (header.size > 1) 1 else -1
    }

    fun serialize(): String = rows.joinToString("\n") { r -> r.joinToString(",") { quote(it) } } + "\n"

    companion object {
        fun parse(text: String): CsvDocument {
            val rows = mutableListOf<MutableList<String>>()
            var row = mutableListOf<String>()
            val cell = StringBuilder()
            var inQuotes = false
            var i = 0
            while (i < text.length) {
                val c = text[i]
                when {
                    inQuotes && c == '"' && i + 1 < text.length && text[i + 1] == '"' -> { cell.append('"'); i++ }
                    c == '"' -> inQuotes = !inQuotes
                    !inQuotes && c == ',' -> { row.add(cell.toString()); cell.clear() }
                    !inQuotes && (c == '\n' || c == '\r') -> {
                        if (c == '\r' && i + 1 < text.length && text[i + 1] == '\n') i++
                        row.add(cell.toString()); cell.clear()
                        if (row.any { it.isNotEmpty() }) rows.add(row)
                        row = mutableListOf()
                    }
                    else -> cell.append(c)
                }
                i++
            }
            if (cell.isNotEmpty() || row.isNotEmpty()) { row.add(cell.toString()); rows.add(row) }
            return CsvDocument(rows)
        }

        private fun quote(s: String) =
            if (s.any { it == ',' || it == '"' || it == '\n' }) "\"" + s.replace("\"", "\"\"") + "\"" else s
    }
}
