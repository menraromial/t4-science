# T4 Science

[Français](README.fr.md)

A local application that analyses research data and produces figures at the exact format of a conference or journal (SIGMETRICS, ACM, OSDI, Nature). You describe the figure, an AI agent writes the Python script, and the application runs it in a sandbox and checks the result.

It runs on Linux. The interface is in English or French, with a light and a dark theme that can follow the system.

## Install the desktop application

Download a package from the [releases page](https://github.com/menraromial/t4-science/releases). Python is included.

On Ubuntu and Debian:

```bash
sudo apt install ./t4-science-0.4.1-amd64.deb
```

Elsewhere, install `bubblewrap` and the Liberation fonts with your package manager, then run the AppImage:

```bash
chmod +x t4-science-0.4.1-x86_64.AppImage
./t4-science-0.4.1-x86_64.AppImage
```

Ubuntu 24.04 blocks `bubblewrap` by default. If a figure fails with `setting up uid map: Permission denied`, load the profile that Ubuntu ships:

```bash
sudo apt install apparmor-profiles
sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/
sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict
```

Ubuntu 26.04 needs no such step.

When a new version is published, **Update available** appears at the bottom of the sidebar. Click it to download the update or to skip that version; nothing is downloaded before. The application then offers to restart. The deb package asks for your password, and the AppImage replaces its own file. To look for a version right away, open **Settings**, then **About**.

## Run from the source code

You need [uv](https://docs.astral.sh/uv/), Node.js 22 or later and `bubblewrap`.

```bash
uv sync
cd web && npm ci && npm run build && cd ..
uv run t4 examples/test-data
```

The command adds the folder to the list of projects, then opens the browser on an address that contains an access token. The server only listens on `127.0.0.1` and refuses any request without this token.

`examples/test-data` holds fictional data. [examples/GUIDE.md](examples/GUIDE.md) suggests requests and gives the expected results.

## Projects and conversations

The application opens on the list of your projects. A project has one or several folders: the figures go into the first one, and the others are only read. In a script or a message, a file of an added folder is written `@folder/file.csv`.

The sidebar shows every project with its conversations. Several agents can work at the same time, in one project or in several. Removing a project from the list deletes nothing on the disk.

The settings of a project hold its folders, what the agent can see, the template of new figures and instructions sent with each message.

## Choose the AI provider, the model and the effort

Under the message box, pick the provider, one of its models and how long it thinks, for each message. The list of models comes from the provider; you can also type an identifier. Open **Settings** to add, test, turn off or remove a provider.

There are four kinds of provider:

- Claude Code, with the account of this machine or another one;
- Codex, with the account of this machine or another one;
- any agent that speaks the [Agent Client Protocol](https://agentclientprotocol.com) (Gemini CLI, OpenCode, GitHub Copilot CLI and others are prefilled), or your own command;
- any server that offers `/chat/completions` in the OpenAI format, online (OpenAI, Mistral, DeepSeek, OpenRouter) or on your machine (Ollama, LM Studio, vLLM), or your own address.

**Sign in** opens the page of the provider in your browser, and the application follows when you are done. It works with Claude Code, Codex, OpenRouter and the ACP agents that offer it, such as Gemini CLI and Auggie. The installed command does the sign-in and keeps it in a folder of its own under `~/.local/share/t4-science/accounts`; OpenRouter gives a key to the application instead. The sign-in of your terminal can be used too, and T4 Science never changes it. Removing a provider deletes the sign-in made for it. The same command can be added several times, each with its own account. You can also fill in a key, a command or environment variables by hand. This is the only way for the other APIs, whose form has a link to the page where keys are created, and for GitHub Copilot CLI, which needs a token in `COPILOT_GITHUB_TOKEN`: its own sign-in goes to the system keyring, which the sandbox hides.

Anthropic [does not let other applications offer a claude.ai sign-in](https://code.claude.com/docs/en/legal-and-compliance) as their own. T4 Science starts the unmodified `claude auth login` command and never receives its result. Use the Anthropic Console or an API key if your use goes beyond a personal one.

An API model must support tool calls. Keys are stored in `~/.config/t4-science/secrets.json`, readable by your account only and not encrypted. The interface never shows them again.

Codex and ACP agents run in a sandbox that hides your home folder, except the folders listed in their settings. The agent reaches the project through the tools of T4 Science.

## Language of the answers

The agent answers in the language you ask for. If you ask for none, it uses the one chosen in the settings, which is that of your message by default.

## Dictate a message

The microphone button writes what you say into the message box, where you can correct it. By default, a Whisper model transcribes on your machine and your voice does not leave it; the settings offer three sizes to download, from 60 to 574 MB. You can also choose an API provider that offers `/audio/transcriptions`.

## What the agent can see

A project starts **Protected**. The agent then receives file names, field names, types, statistics and the numbers recorded by the scripts. It receives no text value, no error message and no image, unless you choose to show it a figure.

In **Open** mode, it also reads extracts of the data, error messages and images.

File names, field names and whatever you type in the conversation are sent in both modes.

## Explanation and style

A text under each figure describes the axes, the data, the transformations with their formulas, and what the figure shows. Its numbers come from the script, which records them with `t4.result("median", value, "ms", group="A")`. The application says when the code has changed since the explanation was written.

Click a curve, an axis, a text or the legend to change its colour, line, marker, font or position. These edits go to `style.json` and are applied after the script, so they survive a new version of it.

## Files written to disk

The application creates a `t4-figures` folder inside the main folder of the project and writes nothing else in your folders. Conversations are kept there too, in `conversations/`. Each figure has its own folder with `figure.py`, `style.json`, the previous versions, the explanations and the exports in `out/`.

A script runs without the application:

```bash
PYTHONPATH=t4-figures/kit python t4-figures/my-figure/figure.py
```

## Develop

```bash
uv run pytest
uv run mypy
uv run ruff check
cd desktop && npm test
```

After a change in `web/`, run `npm run build` there and reload the page.

To build the desktop packages, which land in `desktop/dist`:

```bash
cd web && npm ci && npm run build
cd ../desktop && npm ci && npm run python && npm run dist
```

A `v*` tag pushed to GitHub builds the same packages and publishes them as a release. The tag must match the version in `pyproject.toml` and `desktop/package.json`. The release also holds `latest-linux.yml`, which the installed applications read to find out that a new version exists.

Messages are written in English in the code. French is in `src/t4science/locales/fr.json` for the server and `web/src/fr.ts` for the interface; the tests and the type checker report a missing translation.

T4 Science is under the [MIT licence](LICENSE). The provider logos come from [Lobe Icons](https://github.com/lobehub/lobe-icons) (MIT licence) and belong to their owners.

The specification is in [docs/specification.md](docs/specification.md).
