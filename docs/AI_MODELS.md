[Home](../README.md) › [Docs Hub](README.md) › **Automate & Connect**

# AI Models

Mandala Studio works without any AI model. A model can do two things: understand free wording in the **AI** tab, and find names for recreated designs. This page explains how to connect one, what it receives, and what it can and cannot do.

**Contents:** [What works without a model](#what-works-without-a-model) · [Connect a model](#connect-a-model) · [How the search works](#how-the-search-works) · [Other computers](#models-on-another-computer) · [API keys](#servers-that-need-an-api-key) · [Docker](#with-docker) · [Paid services](#paid-services) · [The AI tab](#the-ai-tab) · [Alert repair](#ai-fix-alerts-and-ai-improve-design) · [Names](#names-for-recreated-designs) · [What is sent](#what-is-sent) · [Problems](#problems)

## What works without a model

With *Built-in Offline Optimizer*, the default, these functions need no model and no internet:

- **AI Fix Alerts** and **AI Improve Design**. They try changes and measure each one.
- A few fixed requests in the AI tab, such as "12-fold circle" or "Prepare seven 1/8-inch layers. Introduce circles on layer three and make the back solid."
- Names for recreated designs, built from the measured shape and repeats.

## Connect a model

![AI settings](images/settings-ai.png)

1. Open the settings (gear) → **AI & Models**.
2. Press **Scan Local Models**.
3. Press **Use** next to a model. It is marked *In use*, and the fields below are filled in.

To go back to working without a model, choose *Built-in Offline Optimizer* under **Provider Protocol**.

### Supported servers

| Server | Usual port | Protocol | Start it, for example |
|---|---|---|---|
| [Ollama](https://ollama.com) | 11434 | Ollama | `ollama serve` |
| [vLLM](https://docs.vllm.ai) | 8000 | OpenAI-compatible | `vllm serve Qwen/Qwen3-8B` |
| [llama.cpp](https://github.com/ggml-org/llama.cpp) | 8080 | OpenAI-compatible | `llama-server -m model.gguf` |
| [LM Studio](https://lmstudio.ai) | 1234 | OpenAI-compatible | Start the server in its Developer page |
| [SGLang](https://docs.sglang.ai) | 30000 | OpenAI-compatible | `python -m sglang.launch_server --model-path …` |
| Others, such as LiteLLM | 4000, 5000, and others | OpenAI-compatible | |

Mandala Studio itself often uses port 8000. Start one of the two on another port when both run on the same computer.

## How the search works

- **On this computer**, every program that waits for connections is asked (on Linux), so a server on an unusual port is found too. On other systems, the usual ports are tried: 11434, 8000, 8001, 8002, 8080, 8081, 1234, 30000, 4000, and 5000.
- **On other computers**, only those you name are asked.
- The app recognises the kind of server from its answer. Web pages and other programs are left out.
- The search only reads the list of models. It loads no model and never sends an API key.
- It takes a few seconds.

## Models on another computer

Enter its address under **Extra LAN hosts** and scan again. Separate several computers with commas:

```text
192.168.1.20, 192.168.1.21:9000, http://workshop.local:8080
```

Without a port, the usual ports are tried. **If the server uses another port, add it.** If nothing answers at an address, the app says so. Check then that the server accepts connections from the network:

| Server | Setting |
|---|---|
| Ollama | `OLLAMA_HOST=0.0.0.0` |
| vLLM | Open by default (`--host 0.0.0.0`) |
| llama.cpp | `--host 0.0.0.0` |
| LM Studio | *Serve on local network* |

When you choose such a model, **Allow outbound requests** is switched on, because the server is not on the computer that runs the app.

## Servers that need an API key

A server that wants a key is listed without its models.

1. Press **Use with API key**.
2. Enter the key under **API Key**.
3. Press **List models** and choose one.

The key is stored in this browser only and goes to the chosen server only. When you choose another server, it is cleared.

## With Docker

Inside a container, `127.0.0.1` is the container and not your computer. The search therefore also asks `host.docker.internal`, which `docker-compose.yml` connects to your computer. The server has to accept connections from outside its own computer, with the settings in the table above. Scan again after changing them.

Only the usual ports are tried there. For another port, enter `host.docker.internal:9000` under **Extra LAN hosts**.

## Paid services

The buttons *OpenAI*, *OpenRouter*, and *Gemini* fill in the address. Enter your key, press **List models**, and choose a model. Other services with an OpenAI-compatible API work too: enter the address that ends in `/chat/completions`.

The service charges you for every request. Read [What is sent](#what-is-sent) first.

## The AI tab

1. Describe the change, for example "Wider frame, and 16 repeats instead of 12".
2. Press **Propose Parameter Changes**.
3. Check the list of changes. Nothing has changed yet.
4. Press **Apply** or **Reject**. Applying is one undo step.

The model does not draw. It answers with changes to settings, and the app checks each one:

- Only known settings with allowed values are accepted.
- Locked settings stay. The answer lists them as conflicts.
- Only the five outer shapes are possible.
- A design that would be too heavy to calculate is refused.
- The model can change settings and layers, or choose a preset. It cannot run commands, read files, save, or export.

Larger models understand the request better. A model has up to two minutes to answer.

## AI Fix Alerts and AI Improve Design

These buttons are in the status bar. Without a model, the built-in search does the work:

- **Fix** tries changes, gentlest first, and measures each at full accuracy, up to 60 drawings. It only edits the drawing and never relaxes your laser limits. A change that would leave the pattern hanging from a few bridges is refused.
- **Improve** proposes a richer border, a stronger frame, or smoother corners, and only if that adds no alert.

With a model set up, the model is asked first. If its answer does not clear the alerts, the built-in search is used instead, and the summary says so.

`UNCALIBRATED_KERF` is never cleared this way. It goes away when you [measure your kerf](CALIBRATION_GUIDE.md).

## Names for recreated designs

After **Upload Design**, a model that can see pictures suggests names that describe the geometry.

| Setup | Who chooses the name |
|---|---|
| A model is set up | That model. If it cannot see pictures, it gets the measured facts only |
| No model is set up, and Ollama on the same computer has a vision model in memory | That Ollama model. No model is loaded for this |
| Otherwise | Built from shape, repeats, and pattern, for example *Twelvefold Compass Rosette* |

Names of saved projects are not used twice.

## What is sent

| Function | What the server receives |
|---|---|
| Scan, List models | A request for the list of models |
| AI tab, Fix, Improve | Your text, twelve main settings of the design, the names of the locked settings, and the alerts |
| Names | A drawing of the recreated design and facts about its geometry |

Uploaded pictures, file names, and saved projects are never sent.

## Problems

| Problem | What to do |
|---|---|
| The scan finds nothing | Check that the server runs: `curl http://127.0.0.1:8000/v1/models` should show a list. With Docker, see [above](#with-docker). |
| Nothing answered at an address | Add the port. Check that the server accepts connections from the network, and its firewall. |
| *The server refused the API key* | Check the key for spaces, and that it belongs to this server. |
| *Outbound AI request … denied* | Tick **Allow outbound requests**. |
| *The model gave no answer* | A reasoning model used up its output limit. Try again, or choose a model that thinks less. |
| *Malformed JSON* | The model did not keep to the format. Choose a larger one. |
| *Stale AI proposal* | The model changed the design's identifier in its answer. Ask again. |
| It takes very long | The first request after a start often loads the model. A smaller model is faster. |

---

← [Recipe Format](RECIPE_FORMAT.md) · [Docs Hub](README.md) · [Development](DEVELOPMENT.md) →
