package com.bc2026.voiceeditor

sealed class Command {
    /** set <item> [<column>] to <value> */
    data class SetValue(val item: String, val column: String?, val value: String) : Command()
    /** increase|decrease <item> by <n> */
    data class Adjust(val item: String, val delta: Double) : Command()
    /** add row <item> [<value>] */
    data class AddRow(val item: String, val value: String?) : Command()
    /** delete row <item>  (always needs confirmation) */
    data class DeleteRow(val item: String) : Command()
    object Undo : Command()
    object Confirm : Command()
    object Cancel : Command()
}

/** Fixed command grammar. Returns null when the phrase is not understood (we never guess). */
object CommandParser {
    private val set1 = Regex("""^(?:set|change) (.+?) (\w+) to (.+)$""")
    private val set0 = Regex("""^(?:set|change) (.+?) to (.+)$""")
    private val adjust = Regex("""^(increase|decrease|add|remove|subtract) (.+?) by (.+)$""")
    private val addRow = Regex("""^add (?:row|item) (.+?)(?: with (.+))?$""")
    private val delRow = Regex("""^(?:delete|remove) (?:row|item) (.+)$""")

    fun parse(raw: String, columns: List<String>): Command? {
        val t = raw.lowercase().trim().replace(Regex("\\s+"), " ")
        if (t.isEmpty()) return null
        when (t) {
            "undo", "undo that", "go back" -> return Command.Undo
            "confirm", "yes", "yes confirm" -> return Command.Confirm
            "cancel", "no" -> return Command.Cancel
        }
        delRow.find(t)?.let { return Command.DeleteRow(it.groupValues[1]) }
        addRow.find(t)?.let { m ->
            return Command.AddRow(m.groupValues[1], m.groupValues[2].ifEmpty { null }?.let { NumberWords.normalize(it) })
        }
        adjust.find(t)?.let { m ->
            val n = NumberWords.toNumber(m.groupValues[3]) ?: return null
            val sign = if (m.groupValues[1] in setOf("decrease", "remove", "subtract")) -1 else 1
            return Command.Adjust(m.groupValues[2], sign * n)
        }
        set1.find(t)?.let { m ->
            // Only treat the middle word as a column if the file actually has that column.
            if (columns.any { it.trim().equals(m.groupValues[2], true) })
                return Command.SetValue(m.groupValues[1], m.groupValues[2], NumberWords.normalize(m.groupValues[3]))
        }
        set0.find(t)?.let { m -> return Command.SetValue(m.groupValues[1], null, NumberWords.normalize(m.groupValues[2])) }
        return null
    }
}

/** Converts spoken numbers ("twelve point five") to digits, since offline STT returns words. */
object NumberWords {
    private val units = listOf("zero","one","two","three","four","five","six","seven","eight","nine","ten",
        "eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen","eighteen","nineteen")
    private val tens = mapOf("twenty" to 20,"thirty" to 30,"forty" to 40,"fifty" to 50,"sixty" to 60,
        "seventy" to 70,"eighty" to 80,"ninety" to 90)

    fun toNumber(s: String): Double? {
        s.trim().toDoubleOrNull()?.let { return it }
        val words = s.trim().lowercase().replace("-", " ").split(" ").filter { it.isNotEmpty() && it != "and" }
        if (words.isEmpty()) return null
        val point = words.indexOf("point")
        val intPart = if (point >= 0) words.subList(0, point) else words
        var total = 0L; var current = 0L
        for (w in intPart) {
            when {
                units.indexOf(w) >= 0 -> current += units.indexOf(w)
                tens.containsKey(w) -> current += tens[w]!!
                w == "hundred" -> current = maxOf(current, 1) * 100
                w == "thousand" -> { total += maxOf(current, 1) * 1000; current = 0 }
                else -> return null
            }
        }
        var result = (total + current).toDouble()
        if (point >= 0) {
            val digits = words.subList(point + 1, words.size).map { units.indexOf(it).takeIf { d -> d in 0..9 } ?: return null }
            result = "${(total + current)}.${digits.joinToString("")}".toDouble()
        }
        return result
    }

    fun format(d: Double): String = if (d == Math.floor(d)) d.toLong().toString() else d.toString()

    /** Number words become digits; anything else is kept as text. */
    fun normalize(s: String): String = toNumber(s)?.let { format(it) } ?: s.trim()
}
