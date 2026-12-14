package com.bc2026.voiceeditor

import ai.picovoice.porcupine.Porcupine
import ai.picovoice.porcupine.PorcupineManager
import android.content.Context
import org.json.JSONObject
import org.vosk.Model
import org.vosk.Recognizer
import org.vosk.android.RecognitionListener
import org.vosk.android.SpeechService
import org.vosk.android.StorageService

/**
 * Wake word (Porcupine) → one command (Vosk, offline) → back to wake-word listening.
 * Audio is processed in memory only and never stored or sent anywhere.
 */
class VoiceEngine(
    private val ctx: Context,
    private val accessKey: () -> String,
    private val onStatus: (String) -> Unit,
    private val onCommand: (String) -> Unit,
) {
    private var model: Model? = null
    private var porcupine: PorcupineManager? = null
    private var speech: SpeechService? = null

    /** Unpacks the bundled Vosk model from assets/model-en-us on first run. */
    fun init(onReady: () -> Unit) {
        onStatus("Loading speech model…")
        StorageService.unpack(ctx, "model-en-us", "model",
            { m -> model = m; onReady() },
            { e -> onStatus("Model error: ${e.message}") })
    }

    fun startWakeWord() {
        stopCommand()
        if (porcupine == null) {
            porcupine = PorcupineManager.Builder()
                .setAccessKey(accessKey())
                // Built-in keyword for the demo; a custom "Hey Ledger" .ppn can replace it via setKeywordPath().
                .setKeyword(Porcupine.BuiltInKeyword.COMPUTER)
                .build(ctx) { _ -> ctx.mainExecutor.execute { onWake() } }
        }
        porcupine!!.start()
        onStatus("Listening for \"Computer\"…")
    }

    /** Push-to-talk fallback: skip the wake word and listen for one command. */
    fun listenNow() = onWake()

    private fun onWake() {
        porcupine?.stop()              // only one component may hold the mic
        val m = model ?: return onStatus("Model not ready")
        onStatus("Say a command…")
        speech = SpeechService(Recognizer(m, 16000f), 16000f).also { s ->
            s.startListening(object : RecognitionListener {
                override fun onResult(hypothesis: String) {
                    val text = JSONObject(hypothesis).optString("text")
                    if (text.isNotBlank()) { onCommand(text); startWakeWord() }
                }
                override fun onFinalResult(hypothesis: String) {}
                override fun onPartialResult(hypothesis: String) {}
                override fun onError(e: Exception) { onStatus("Mic error: ${e.message}"); startWakeWord() }
                override fun onTimeout() { startWakeWord() }
            }, 8000)                   // give up after 8 s of no command
        }
    }

    private fun stopCommand() { speech?.stop(); speech?.shutdown(); speech = null }

    fun stop() { stopCommand(); porcupine?.stop(); onStatus("Stopped") }

    fun release() { stop(); porcupine?.delete(); porcupine = null; model?.close() }
}
