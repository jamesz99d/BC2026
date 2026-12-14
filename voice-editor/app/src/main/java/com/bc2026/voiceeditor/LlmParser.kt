package com.bc2026.voiceeditor

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.URL

/**
 * Turns free-form speech ("I took 3 books", "3 books out") into a Command using the Gemini API.
 *
 * What leaves the device: the transcribed sentence, the column names and the item names (first column).
 * Never audio, never other cell values. Call from a background thread.
 */
class LlmParser(private val apiKey: String, private val model: String = DEFAULT_MODEL) {

    fun parse(spoken: String, doc: CsvDocument): Command? {
        val items = doc.rows.drop(1).mapNotNull { it.firstOrNull()?.trim() }.filter { it.isNotEmpty() }
        val prompt = """
            You convert a spoken inventory instruction into one structured edit of a CSV table.
            Columns: ${doc.header.joinToString(", ")}
            Existing items (first column): ${items.joinToString(", ")}
            Default quantity column: ${doc.header.getOrNull(1) ?: "none"}

            Rules:
            - Taking, using, selling, removing, "out", "gone" -> action "adjust" with a NEGATIVE delta.
            - Receiving, buying, restocking, delivered, "in", "added" -> action "adjust" with a POSITIVE delta.
            - "We have N", "now N", "set to N", "count is N" -> action "set" with value N.
            - A new item not in the list being added -> "add_row" with value = quantity if given.
            - Deleting/removing an item entirely from the list -> "delete_row".
            - "undo", "go back", "that's wrong" -> "undo". "yes"/"confirm" -> "confirm". "no"/"cancel" -> "cancel".
            - "item" MUST be copied exactly from the existing items list (match plurals/synonyms), except for add_row.
            - "column" is the column name to change for "set", or "" for the default quantity column.
            - If the request is unclear or matches no item, use action "unknown". Never guess.

            Instruction: "$spoken"
        """.trimIndent()

        val schema = JSONObject()
            .put("type", "OBJECT")
            .put("properties", JSONObject()
                .put("action", JSONObject().put("type", "STRING").put("enum",
                    JSONArray(listOf("set", "adjust", "add_row", "delete_row", "undo", "confirm", "cancel", "unknown"))))
                .put("item", JSONObject().put("type", "STRING"))
                .put("column", JSONObject().put("type", "STRING"))
                .put("value", JSONObject().put("type", "STRING"))
                .put("delta", JSONObject().put("type", "NUMBER")))
            .put("required", JSONArray(listOf("action")))

        val body = JSONObject()
            .put("contents", JSONArray().put(JSONObject().put("parts", JSONArray().put(JSONObject().put("text", prompt)))))
            .put("generationConfig", JSONObject()
                .put("temperature", 0)
                .put("responseMimeType", "application/json")
                .put("responseSchema", schema))

        val conn = URL("https://generativelanguage.googleapis.com/v1beta/models/$model:generateContent")
            .openConnection() as HttpURLConnection
        try {
            conn.requestMethod = "POST"
            conn.connectTimeout = 5000
            conn.readTimeout = 10000
            conn.doOutput = true
            conn.setRequestProperty("Content-Type", "application/json")
            conn.setRequestProperty("x-goog-api-key", apiKey)     // header, so the key is never in a URL/log
            conn.outputStream.use { it.write(body.toString().toByteArray()) }
            if (conn.responseCode !in 200..299) {
                val err = conn.errorStream?.bufferedReader()?.use { it.readText() }?.take(200)
                throw IllegalStateException("Gemini HTTP ${conn.responseCode}: $err")
            }
            val resp = JSONObject(conn.inputStream.bufferedReader().use { it.readText() })
            val text = resp.getJSONArray("candidates").getJSONObject(0)
                .getJSONObject("content").getJSONArray("parts").getJSONObject(0).getString("text")
            return toCommand(JSONObject(text), items, doc)
        } finally {
            conn.disconnect()
        }
    }

    /** Validates the model's answer against the real file before trusting it. */
    private fun toCommand(j: JSONObject, items: List<String>, doc: CsvDocument): Command? {
        val item = j.optString("item").trim()
        val known = items.firstOrNull { it.equals(item, ignoreCase = true) }
        val column = j.optString("column").trim().ifEmpty { null }
            ?.takeIf { c -> doc.header.any { it.equals(c, true) } }
        val value = j.optString("value").trim()
        return when (j.optString("action")) {
            "set" -> if (known != null && value.isNotEmpty()) Command.SetValue(known, column, NumberWords.normalize(value)) else null
            "adjust" -> if (known != null && j.has("delta") && j.getDouble("delta") != 0.0) Command.Adjust(known, j.getDouble("delta")) else null
            "add_row" -> if (item.isNotEmpty() && known == null) Command.AddRow(item, value.ifEmpty { null }?.let { NumberWords.normalize(it) }) else null
            "delete_row" -> known?.let { Command.DeleteRow(it) }
            "undo" -> Command.Undo
            "confirm" -> Command.Confirm
            "cancel" -> Command.Cancel
            else -> null
        }
    }

    companion object { const val DEFAULT_MODEL = "gemini-3.5-flash-lite" }
}
