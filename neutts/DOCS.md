# NeuTTS

## Setup

1. Sign in to [Hugging Face](https://huggingface.co) and accept the terms on the [model's page](https://huggingface.co/neuphonic/neutts-mini-1).
2. Create a [token](https://huggingface.co/settings/tokens) with read access and put it in the `hf_token` option.
3. Start the add-on. The first start downloads the model (79 MB).
4. Open **Settings → Devices & services** and add the discovered **NeuTTS** device.
5. Open **Settings → Voice assistants**, choose an assistant, set **Text-to-speech** to **neutts** and pick a voice.

If nothing is discovered, add the **Wyoming Protocol** integration by hand. The host is the **Hostname** shown on the add-on's information page and the port is `10221`.

## Options

Restart the add-on after changing an option.

| Option | Default | Meaning |
|---|---|---|
| `hf_token` | empty | Your Hugging Face token. It is sent only to Hugging Face, and only while files are missing, so you can clear it after the download. The first voice you make needs it once more. |
| `default_voice` | `amelia` | Used when a request names neither a voice nor a language. Voice assistants always use the voice you pick in their settings. |
| `british_english` | `false` | English voices read numbers, dates and times the British way. The accent does not change. |
| `japanese` | `false` | Adds the Japanese voices. They need a dictionary, another 107 MB to download. |
| `threads` | `3` | CPU threads used while speaking (1–4). |
| `loudness_db` | `-16` | Evens out the loudness of the voices. Lower is quieter; `0` leaves them as they are. |
| `log_text` | `false` | Write the spoken text to the add-on log. Turn this on only while testing. |

## Voices

| Language | Female | Male |
|---|---|---|
| English | `amelia` | `oscar` |
| German | `lena` | `jonas`, `felix` |
| Spanish (Latin American recordings) | `lucia`, `carmen` | `diego` |
| French | `camille`, `chloe` | `louis` |
| Italian | `giulia` | `marco` |
| Portuguese (Brazilian recordings) | `beatriz` | `rafael` |
| Korean | `minji` | `junho` |
| Chinese (Mandarin) | `mei` | `wei`, `hao` |
| Japanese (needs the `japanese` option) | `haruka` | `kenji` |

## Your own voices

NeuTTS can copy a voice from a short recording, on the CPU. Only copy your own voice, or one whose owner agrees.

1. Start the add-on and select **Open web UI**.
2. Choose an audio file or record one. 5 to 8 seconds of one person sound best, without music, echo or background noise. The copy also takes over the pace and mood of the recording.
3. Move **Start** and **End** so that only whole words are selected, and write exactly what is said in between.
4. Enter a name and the language, then select **Make voice**. The first time, this downloads another 49 MB with your token.
5. Try the voice with a few sentences, then keep or discard it.

Home Assistant finds a new voice within a minute, and you can choose it in your voice assistant. Older versions of Home Assistant only see it after you reload the NeuTTS entry under **Settings → Devices & services → Wyoming Protocol**.

Recording in the browser only works when Home Assistant is opened over HTTPS. Making a voice takes several seconds on an Intel N100, and the add-on cannot speak during that time.

If you delete a voice that an assistant still uses, choose another one for that assistant.

### Where they are stored

Your voices are in the folder `voices` in the add-on's config folder (`addon_configs/…_neutts`), so they are part of its backups. Each voice is a file such as `anna.mtv` and an entry in `voices.json`:

```json
{
  "anna": {"language": "en", "transcript": "Every word that is said in the recording."}
}
```

You can also add voice files made with [NeuTTS's own tools](https://github.com/neuphonic/neutts/tree/main/runtime) there by hand, and restart the add-on. The language is one of `en`, `de`, `es`, `fr`, `it`, `pt`, `ko`, `zh` or `ja`. A voice added by hand with the name of a stock voice replaces it.

## Installing the model by hand

Instead of using a token, you can put `neutts-backbone-q8_0.gguf` and `neutts-decoder-q8_0.gguf` from the [model's page](https://huggingface.co/neuphonic/neutts-mini-1) in a folder `models` in the add-on's config folder. Japanese also needs the page's `japanese` folder there. Making voices also needs `neutts-voice-encoder-q8_0.gguf`.

## Using it from another machine

The Wyoming port is not published by default. To use the add-on from outside Home Assistant, set a host port for `10221/tcp` in the add-on's network settings. The protocol has no password, so do this only on a network you trust.

## Troubleshooting

- **The log says the model needs your Hugging Face account, or the token is not accepted:** repeat steps 1 and 2 of the setup with the same account, then restart the add-on.
- **The installation fails, or the log shows "Illegal instruction":** an Intel or AMD processor needs AVX2. On ARM, reinstall the add-on if you moved your installation to another board, because the engine is built for the processor it is installed on.
- **A voice is missing in Home Assistant:** reload the NeuTTS entry under **Settings → Devices & services → Wyoming Protocol**. For your own voices, also look for a warning in the add-on log.
- **Speech starts late or stutters:** the processor may be too slow, which is likely on ARM boards older than the Raspberry Pi 5. The log shows how long each sentence took and how much audio it gave.
- **Numbers or words sound wrong:** check that the voice's language is the language of the text.
