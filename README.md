# NeuTTS for Home Assistant

<img src="neutts/logo.png" alt="" width="96" align="right">

Local text-to-speech for [Home Assistant Assist](https://www.home-assistant.io/voice_control/) in 9 languages with 22 voices. It runs on the CPU, so there is no GPU to buy and no cloud service involved.

This app wraps [NeuTTS Mini 1](https://huggingface.co/neuphonic/neutts-mini-1), a small speech model by [Neuphonic](https://github.com/neuphonic/neutts), in a [Wyoming](https://www.home-assistant.io/integrations/wyoming/) server that Home Assistant discovers by itself.

- **Private:** speech is made on your own machine. The internet is only used to install the app and download the model, and NeuTTS's usage reporting is left out of the build.
- **Fast:** on an Intel N100, speech starts after about 0.2 seconds.
- **Streaming:** long answers start playing while the rest is still being written.
- **Reads text as written:** numbers, dates, times, prices and temperatures.
- **Your own voices:** copy a voice from a recording of a few seconds, on a page inside Home Assistant.

Languages: English, German, Spanish, French, Italian, Portuguese, Korean, Chinese and Japanese.

## Requirements

- A Home Assistant installation with apps (called add-ons in older versions), such as Home Assistant OS.
- One of these processors:
  - **Intel or AMD**, 64-bit (`amd64`) with AVX2: most Intel processors since 2013 and AMD since 2015.
  - **ARM**, 64-bit (`aarch64`), **experimental**: tested only under emulation so far, not on a real board. A Raspberry Pi 5 has the instructions that make NeuTTS fast. A Raspberry Pi 4, Home Assistant Green or similar does not, and may be too slow for voice replies.
- A free [Hugging Face](https://huggingface.co) account, because Neuphonic asks everyone to accept the model's terms.

## Install

[![Add this repository to Home Assistant](https://my.home-assistant.io/badges/supervisor_add_addon_repository.svg)](https://my.home-assistant.io/redirect/supervisor_add_addon_repository/?repository_url=https%3A%2F%2Fgithub.com%2Fal-faheem%2Fha-neutts)

1. Use the button above, or add `https://github.com/al-faheem/ha-neutts` under **Settings → Apps → Install app → ⋮ → Repositories**.
2. Install **NeuTTS**. Your machine compiles the speech engine during installation, which takes about 5 minutes on an Intel N100 and longer on slower boards.
3. Accept the terms on the [model's page](https://huggingface.co/neuphonic/neutts-mini-1), then create a [token](https://huggingface.co/settings/tokens) with read access.
4. Put the token in the app's `hf_token` option and start the app. It downloads the model (79 MB) once.
5. Open **Settings → Devices & services**. NeuTTS appears there as discovered; select **Add**.
6. Open **Settings → Voice assistants**, choose an assistant, set **Text-to-speech** to **neutts** and pick a voice.

Voices, options and troubleshooting are in the [documentation](neutts/DOCS.md).

## Limitations

- Each voice speaks its own language. The language of a text is not detected.
- There is no speed setting.

## License and credits

The app's own code is under the [MIT license](LICENSE). It downloads NeuTTS when it is installed and started, and NeuTTS has its own terms:

- **Engine and model:** Neuphonic, under the [NeuTTS Open License 1.1](neutts/licenses/NeuTTS-Open-License.txt). It allows free use, but **commercial use only below 1 million US dollars of yearly revenue**. Read the license for the exact terms.
- **Voices:** made by Neuphonic from [Mozilla Common Voice](https://commonvoice.mozilla.org) (CC0) and [FLEURS](https://huggingface.co/datasets/google/fleurs) by Google ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Each voice's source is in [NeuTTS's list](https://github.com/neuphonic/neutts/blob/main/neutts/voices/VOICES.md).
- **Libraries inside the engine:** see its [third-party notices](https://github.com/neuphonic/neutts/blob/main/runtime/THIRD_PARTY_NOTICES.md).
- **Protocol:** [Wyoming](https://github.com/OHF-Voice/wyoming)

This is an unofficial project. It is not affiliated with Neuphonic or Home Assistant.
