# Changelog

## 0.5.0

- Make your own voices: open the add-on's web UI, choose or record a clip of a few seconds, try the voice and keep it. It runs on the CPU and downloads another 49 MB the first time.
- Your own voices appear in Home Assistant without restarting the add-on.

## 0.4.0

- Experimental support for 64-bit ARM (`aarch64`), such as the Raspberry Pi 5. Tested under emulation only; reports from real boards are welcome.

## 0.3.0

First public release.

- Text-to-speech over the Wyoming protocol with NeuTTS Mini 1, streaming
- English, German, Spanish, French, Italian, Portuguese, Korean, Chinese and Japanese, with all 22 stock voices
- Automatic discovery by Home Assistant
- The model is downloaded on the first start with your own Hugging Face account
- Your own cloned voices from the add-on's config folder
