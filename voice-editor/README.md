# Voice Editor (Phase 2 MVP)

Offline Android app: say the wake word, speak a command, and it edits a CSV file.
Every edit is saved right away and the previous version is kept for undo and restore.
No INTERNET permission is requested, so audio and files stay on the device.

## Build
1. Open this folder in Android Studio (JDK 17, Android SDK 34).
2. Speech model: download `vosk-model-small-en-us-0.15` from https://alphacephei.com/vosk/models,
   unzip it to `app/src/main/assets/model-en-us/`, and add a file named `uuid` in that folder
   containing any text (e.g. `en-us-0.15`). Vosk uses it to know when to re-unpack the model.
3. Picovoice key: sign up at https://console.picovoice.ai, then add this line to `local.properties`
   (that file is git-ignored, so never share it):
   `picovoice.accessKey=YOUR_KEY`
4. Run on the device. Copy `sample-inventory.csv` to the device to try it.

## Commands (wake word: "Computer")
| Say | Effect |
|---|---|
| set tomatoes to twelve | Set the 2nd column (quantity) |
| set tomatoes supplier to green farm | Set a named column |
| increase onions by five / decrease onions by two | Add to or subtract from the quantity |
| add item garlic with ten | Append a row |
| delete item chicken, then "confirm" or "cancel" | Remove a row (always asks first) |
| undo | Revert the last change |

Unrecognized speech never changes the file. The History button restores any earlier version.

## Known limits
- Built-in wake word "Computer". A custom "Hey Ledger" needs a .ppn file from the Picovoice console.
- English only, CSV only, listens only while the app is on screen.
