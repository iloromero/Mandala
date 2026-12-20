[Home](../README.md) › [Docs Hub](README.md) › **Start Here**

# Installation and Operation

How to install, configure, update, back up, and remove Mandala Studio. For a first tour of the app, see the [User Guide](USER_GUIDE.md).

**Contents:** [What you need](#what-you-need) · [Docker](#docker) · [Without Docker](#without-docker) · [Run it as a service](#run-it-as-a-linux-service) · [Other devices](#use-it-from-other-devices) · [Settings](#environment-variables) · [Where data is kept](#where-your-data-is-kept) · [Back up](#back-up-and-restore) · [Update](#update) · [Remove](#remove) · [Safety](#safety-and-privacy) · [GPU](#graphics-card) · [Problems](#problems)

## What you need

| | With Docker | Without Docker |
|---|---|---|
| System | Linux, macOS, or Windows with Docker | Linux or macOS |
| Software | Docker with Compose | Python 3.11 or newer, [uv](https://docs.astral.sh/uv/), Node.js 20 or newer, the Cairo library |
| Browser | A current one; WebGL for the 3D view | The same |
| Memory | 2 GB for designing. **Upload Design** uses up to 24 processes and about 6 GB at its peak | The same |
| Internet | Only to install | Only to install |

No graphics card, account, or AI model is needed.

## Docker

```bash
git clone https://github.com/iloromero/Mandala.git
cd Mandala
docker compose up --build
```

Open <http://127.0.0.1:8000>.

| Task | Command |
|---|---|
| Run in the background | `docker compose up --build -d` |
| See what it is doing | `docker compose logs -f` |
| Stop | `docker compose down` |
| Use another port | Change `127.0.0.1:8000:8000` in `docker-compose.yml`, for example to `127.0.0.1:8010:8000` |

Projects are kept in the Docker volume `mandala_data`. They survive `docker compose down`, but not `docker compose down -v`.

## Without Docker

```bash
git clone https://github.com/iloromero/Mandala.git
cd Mandala/backend && uv sync
cd ../frontend && npm install && npm run build
cd ../backend && .venv/bin/uvicorn mandala_api.main:app --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000>. One program serves both the interface and the API. The interface comes from `frontend/dist`, so it has to be built before the program starts.

PNG export and SVG upload need the Cairo library. If it is missing, install `libcairo2` (Debian, Ubuntu), `cairo` (Fedora), or `brew install cairo` (macOS).

## Run it as a Linux service

Save this as `~/.config/systemd/user/mandala-studio.service` and change the two paths:

```ini
[Unit]
Description=Mandala Studio

[Service]
WorkingDirectory=/path/to/Mandala/backend
Environment=MANDALA_DATA_DIR=/path/to/Mandala/backend/data
ExecStart=/path/to/Mandala/backend/.venv/bin/uvicorn mandala_api.main:app --host 127.0.0.1 --port 8000
Restart=on-failure

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now mandala-studio
journalctl --user -u mandala-studio -f     # what it is doing
```

It starts when you log in. To start it with the computer, also run `loginctl enable-linger`.

## Use it from other devices

By default, only the computer that runs the app can open it. To open it from a tablet or another computer at home:

- Without Docker, start it with `--host 0.0.0.0`.
- With Docker, change `127.0.0.1:8000:8000` to `8000:8000` in `docker-compose.yml`.

Then open `http://<address of the computer>:8000`. Every device sees the same saved projects. Settings such as the laser profile and an API key belong to each browser.

**The app has no login.** Anybody who can open it can change and delete projects. Do this only in a network you trust, and never open the port to the internet.

## Environment variables

| Variable | Default | Meaning |
|---|---|---|
| `MANDALA_DATA_DIR` | `backend/data` (Docker: `/app/data`) | Folder of the project database |
| `MANDALA_AI_ENABLED` | `false` | `true` lets API clients use AI models without `user_opt_in`. The app itself does not need it: choosing a model in the settings is the opt-in |
| `MANDALA_AI_API_KEY` | empty | Key for an AI server, used when a request carries none. It goes to whichever OpenAI-compatible server is set up |

With Docker, `MANDALA_AI_ENABLED` can be set in a `.env` file next to `docker-compose.yml`. Add other variables under `environment` in `docker-compose.yml`.

Everything else is set in the app and kept in the browser. See [Settings](INTERFACE_REFERENCE.md#settings-window).

## Where your data is kept

| What | Where |
|---|---|
| Projects and their earlier versions | `mandala_studio.db` in the data folder (SQLite) |
| Laser profile, units, theme, AI server and key, export choices | In each browser, under `mandala_studio_settings_v1` |
| The design on the canvas | In the open page only. Save it to keep it: after a reload, the app starts with Stella |
| Uploaded pictures and recreated designs | In memory. The last few results are kept until the app restarts |

## Back up and restore

Stop the app and copy the database:

```bash
cp backend/data/mandala_studio.db ~/mandala-backup.db
```

With Docker:

```bash
docker compose cp mandala-studio:/app/data/mandala_studio.db ./mandala-backup.db
```

To restore, stop the app, copy the file back to the same place, and start the app. With Docker:

```bash
docker compose cp ./mandala-backup.db mandala-studio:/app/data/mandala_studio.db
docker compose restart
```

Single designs can be saved as `.json` files with **Files → Download**.

## Update

```bash
git pull
```

Then repeat the install commands: `docker compose up --build`, or `uv sync` and `npm install && npm run build`, and restart the app. Back up the database first.

Designs from older versions keep their drawing. Their recipes are brought up to date when they are opened; see [Versions](RECIPE_FORMAT.md#versions).

## Remove

- Docker: `docker compose down -v` deletes the app's container **and all saved projects**. Leave out `-v` to keep them.
- Without Docker: stop the app and delete the folder. The projects are inside it, in `backend/data`.

## Safety and privacy

- The app works offline. It sends nothing to anybody unless you set up an AI server on another computer or a paid service.
- **Scan Local Models** only asks this computer, and the computers you name. It never sends an API key.
- What an AI server receives is listed in [AI Models](AI_MODELS.md#what-is-sent).
- An uploaded SVG cannot load files or web addresses. Files are limited to 25 MB and pictures to 80 million pixels.
- There is no login. See [Use it from other devices](#use-it-from-other-devices).

## Graphics card

A graphics card is not used. Nearly all the work is exact polygon geometry, which runs on the processor. An experimental CUDA part exists for benchmarks only: `docker-compose.gpu.yml` passes an NVIDIA card into the container, and it needs CuPy, which is not installed. Measurements are in [Benchmarks](BENCHMARKS.md).

## Problems

| Problem | What to do |
|---|---|
| The page shows "Not Found" | The interface was not built. Run `npm run build` in `frontend` and restart the app. |
| The port is in use | Choose another one with `--port 8010`, or in `docker-compose.yml`. |
| `no library called "cairo" was found` | Install Cairo; see [Without Docker](#without-docker). |
| Other devices cannot open the app | Check `--host 0.0.0.0` and the firewall of the computer. |
| The scan finds no AI server with Docker | See [AI Models](AI_MODELS.md#with-docker). |
| Projects are gone after an update | The app uses another data folder. Check `MANDALA_DATA_DIR`. |

More in [When something goes wrong](USER_GUIDE.md#15-when-something-goes-wrong).

---

[Docs Hub](README.md) · [User Guide](USER_GUIDE.md) →
