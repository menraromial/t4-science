# T4 Science

[Français](README.fr.md)

A local application that analyses research data and produces figures at the exact format of a conference or journal (SIGMETRICS, ACM, OSDI, Nature), or in a style of your own. You describe the figure, an AI agent writes the Python script, and the application runs it in a sandbox and checks the result. It then turns the figures into a PDF report, slides or an article in LaTeX.

It runs on Linux. The interface is in English or French, with a light and a dark theme that can follow the system.

## Install the desktop application

Download a package from the [releases page](https://github.com/menraromial/t4-science/releases). Python is included.

On Ubuntu and Debian:

```bash
sudo apt install ./t4-science-0.6.1-amd64.deb
```

Elsewhere, install `bubblewrap` and `fontconfig` with your package manager, then run the AppImage:

```bash
chmod +x t4-science-0.6.1-x86_64.AppImage
./t4-science-0.6.1-x86_64.AppImage
```

Ubuntu 24.04 blocks `bubblewrap` by default. If a figure fails with `setting up uid map: Permission denied`, load the profile that Ubuntu ships:

```bash
sudo apt install apparmor-profiles
sudo cp /usr/share/apparmor/extra-profiles/bwrap-userns-restrict /etc/apparmor.d/
sudo apparmor_parser -r /etc/apparmor.d/bwrap-userns-restrict
```

Ubuntu 26.04 needs no such step.

Reports, slides and articles need a LaTeX compiler, which the packages do not contain. Figures work without it. If you already have TeX Live, the application finds it. Otherwise, **Settings**, then **LaTeX**, offers two ways:

- download Tectonic, a compiler in one file that fetches the LaTeX packages of a document the first time it needs them;
- install TeX Live with the command shown for your distribution. On Ubuntu and Debian, it downloads about 1 GB:

```bash
sudo apt install latexmk biber texlive-latex-extra texlive-plain-generic \
  texlive-bibtex-extra texlive-fonts-extra texlive-science \
  texlive-publishers texlive-luatex texlive-xetex texlive-lang-french
```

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

The application opens on your projects, with a message box below them. Write what you want there: the application creates a project, and the agent gives it a title. To continue an existing project instead, choose it next to the model, under the message.

A project needs no folder to begin with, since a diagram or a report does without data. It then gets a folder of its own, in `T4 Science` among your documents, or in the place chosen in the general settings. **Add a folder**, in the menu of the project, gives it data at any time.

**New project** creates one by hand, with a name and folders if you want. The figures go into the first folder, and the others are only read. In a script or a message, a file of an added folder is written `@folder/file.csv`.

The sidebar shows every project with its conversations. Several agents can work at the same time, in one project or in several. Removing a project from the list deletes nothing on the disk.

**Ctrl+K** opens a project, a conversation, a figure, a document, a data file or a setting from its name. **Ctrl+B** hides the sidebar.

The settings of a project hold its folders, what the agent can see, the style of new figures and instructions sent with each message.

## Choose the AI provider, the model and the effort

Under the message box, pick the provider, one of its models and how long it thinks, for each message. The list of models comes from the provider; you can also type an identifier. Open **Settings** to add, test, turn off or remove a provider.

New models appear by themselves: the list is read again when the agent changes version, and every twelve hours otherwise. **Settings > Providers** tells when Claude Code, Codex, Antigravity, Kimi Code, Copilot CLI or Auggie has a newer version, with a button to install it. The agent then updates itself with its own command.

There are four kinds of provider:

- Claude Code, with the account of this machine or another one;
- Codex, with the account of this machine or another one;
- any agent that speaks the [Agent Client Protocol](https://agentclientprotocol.com) (Antigravity, Kimi Code, Mistral Vibe, OpenCode, GitHub Copilot CLI and others are prefilled), or your own command;
- any server that offers `/chat/completions` in the OpenAI format, online (OpenAI, Mistral, DeepSeek, OpenRouter) or on your machine (Ollama, LM Studio, vLLM), or your own address.

**Sign in** opens the page of the provider in your browser, and the application follows when you are done. It works with Claude Code, Codex, OpenRouter and the ACP agents that offer it, such as Antigravity, Kimi Code, Mistral Vibe and Auggie. When an agent is missing, its page shows the line that installs it. The installed command does the sign-in and keeps it in a folder of its own under `~/.local/share/t4-science/accounts`; OpenRouter gives a key to the application instead. The sign-in of your terminal can be used too, and T4 Science never changes it. Removing a provider deletes the sign-in made for it. The same command can be added several times, each with its own account. You can also fill in a key, a command or environment variables by hand. This is the only way for the other APIs, whose form has a link to the page where keys are created, and for GitHub Copilot CLI, which needs a token in `COPILOT_GITHUB_TOKEN`: its own sign-in goes to the system keyring, which the sandbox hides.

Anthropic [does not let other applications offer a claude.ai sign-in](https://code.claude.com/docs/en/legal-and-compliance) as their own. T4 Science starts the unmodified `claude auth login` command and never receives its result. Use the Anthropic Console or an API key if your use goes beyond a personal one.

Antigravity needs its `agy` command, and a sign-in made in T4 Science or a key in `GEMINI_API_KEY`: the sign-in of your terminal is in the system keyring, which the sandbox hides. It replaces Gemini CLI, which Google [closed to personal accounts](https://developers.google.com/gemini-code-assist/docs/deprecations/code-assist-individuals) in June 2026. Gemini CLI still works with a paid API key or a company account, through the command `gemini --acp`.

An API model must support tool calls. Keys are stored in `~/.config/t4-science/secrets.json`, readable by your account only and not encrypted. The interface never shows them again.

Codex and ACP agents run in a sandbox that hides your home folder, except the folders listed in their settings. The agent reaches the project through the tools of T4 Science.

## Language of the answers

The agent answers in the language you ask for. If you ask for none, it uses the one chosen in the settings, which is that of your message by default.

## Dictate a message

The microphone button writes what you say into the message box, where you can correct it. By default, a Whisper model transcribes on your machine and your voice does not leave it; the settings offer three sizes to download, from 60 to 574 MB. You can also choose an API provider that offers `/audio/transcriptions`.

## Documents, other files and the web

The agent reads PDF files and texts page by page, and can look at a page as an image, for a scan or an equation. Ask for it in the conversation, for instance "What energy does `papers/article.pdf` report?". In a protected project, it first asks for your agreement, since the text goes to the provider.

You can also send it outside the project:

- To read a file or a folder elsewhere on your machine, write its full path, such as `~/papers`. Without a path in your message, the agent asks and waits for your answer.
- To find information on the internet, say so. The agent asks before its first search and before it reads a site that comes from neither you, nor the search, nor a page it has read. It cites the pages it used.
- To use data from another folder in a figure, the agent asks to add the folder to the project.

These permissions are valid for one conversation and are forgotten when the application closes, except for an added folder, which stays until you remove it in the settings of the project. Folders that can hold passwords or keys, such as `~/.ssh`, are never read.

The search is made by Claude Code, Codex or Antigravity, in a separate session that receives the query and nothing from the project. The OpenAI format has no common way to search, so a provider of that kind can only read pages whose address you give.

## What the agent can see

A project starts **Protected**. The agent then receives file names, field names, types, statistics and the numbers recorded by the scripts. It receives no text value, no error message and no image, unless you choose to show it a figure or let it read a document. Diagrams are the exception: they are drawn without access to the data, so the agent sees them.

In **Open** mode, it also reads extracts of the data, error messages and images.

File names, field names, the documents you let it read and whatever you type in the conversation are sent in both modes.

## Figure styles

You do not choose a style to begin with. In the **Automatic** style, which a new project uses, the agent picks the form, the size and the look from your question, your data and the place where the figure will go, and you change what you want afterwards.

The other styles set the widths, the fonts, the colours, the lines, the axes and the grid. Three are general (article, thesis or report, slides) and four follow the instructions of a publication (SIGMETRICS, ACM, OSDI, Nature). The general sizes are only a starting point.

You can make your own in four ways:

- in the settings, under **Figure styles**, from a general style or a copy of any other;
- above a figure, with **Make a style from this figure**, which keeps the changes you made with the mouse;
- in the settings, with **From images, documents or web pages**: give figures you like, an article, a template or the instructions of a conference, and say what else you want;
- in a conversation, by describing what you want, adding files or pasting addresses.

In the last two cases the agent studies what you give, tells you what it found there and what it chose itself, and asks before it saves the style. The application measures the main colours of an image, and also the fonts, text sizes and line widths of a PDF, so a figure in PDF gives the closest result. You can then ask for changes in the same conversation, or come back to the style later with **Improve it with the agent**. The style keeps the names of its files, the addresses of its pages and the date they were read.

A figure can use any font installed on your machine, the same for the whole figure or a different one for the title, the axis names, the axis numbers, the legend and the annotations. The list first shows the fonts that publications usually ask for, and the publication styles start from the recommended one. If a font is missing on the machine that draws the figure, another replaces it and a defect says so. Matplotlib cannot draw the bold of a font that comes as a single variable file.

A style also has a field for what no setting can say, for instance "one message per figure, names next to the curves, our method in blue". This text goes to your AI provider with each request about a figure of that style. Your styles are available in every project, and each project keeps a copy of them in `t4-figures/kit/`, so its scripts still run without the application. When you change a style, its figures keep their drawing until you choose **Draw it again**.

## Explanation and edits

A text under each figure describes the axes, the data, the transformations with their formulas, and what the figure shows. Its numbers come from the script, which records them with `t4.result("median", value, "ms", group="A")`. The application says when the code has changed since the explanation was written.

You change a plot on its image, in an editor that works as the one of the diagrams:

- click a curve, bars, an axis, a text or the legend to change its colour, line, marker, font or place, and drag a text or the legend to move it;
- give a curve another form (straight, smooth, in steps), a surface below it, hollow markers or fewer of them;
- drag the edges of the sheet to change the size of the figure, and set the limits, the scale (linear or logarithmic) and the numbers of each axis;
- write on the figure, draw arrows, lines, brackets, boxes, ellipses, stars, bands and reference lines, draw by hand, or bring in any of the drawn objects of the diagrams.

Each change is written at once in the script, as a line `t4.change(...)` or `t4.add(...)` at its end, and the figure is drawn again in less than a second. You can edit, move or delete these lines in the **Code** tab. The agent leaves them in place when it writes the script again, unless you ask it to start afresh. They never change the data: a smoothed curve still goes through every point.

## Diagrams

A diagram shows how something works: the architecture of a system, a pipeline, a protocol, a network, hardware, a schedule. Describe it in the conversation or with **New diagram**, the button at the top of the figures, and the agent draws it in TikZ. It chooses the form: one of the models, several of them joined, or another one, for which it can search the web with your consent. Diagrams need LaTeX on the machine, or Tectonic, which the settings can download.

A diagram is a figure like the others. It takes the font, the text sizes, the colours and the width of its style, keeps its former versions, has an explanation, and can go into a report, slides or an article. It is exported as PDF, SVG and PNG. The application finds the lines that go through a text, the texts that overlap or are hidden, and those too small for the publication.

Each part is drawn as what it is. The library has 240 objects in 20 families: computers, network, software and security, and also energy, the body and medicine, sciences, space, nature, farming, the home, tools, industry, transport, places, money, teaching. The agent draws others when a subject needs them.

You then change the image by hand, without the agent: drag an element, double-click to write in it, choose its drawing and its colour, drag its corner to resize it, drag an object from the palette, connect two elements, bring the end of an arrow to another block, delete. The work plane keeps its size whatever that of the diagram. **Ctrl** and the wheel enlarge the image on the screen, and a button opens the editor in the whole window. Each change is written at once in the TikZ source, and the diagram is drawn again in about two seconds. The blocks next to the one you move stay in place; hold **Alt** to take along those that are placed from it. The arrow keys move a block by half a millimetre, and **Ctrl+Z** undoes.

**Export > Keep as a model** adds a diagram to your own models, for you and the agent, in all your projects. The agent can propose it too. The gallery has eight models to begin with, and yours come first.

The source stays yours to edit in the **Code** tab. **Ctrl+Enter** draws the diagram again, and an error is shown on its line. The source uses a small library of drawn objects, blocks, arrows, regions and legends, `t4diagram`, and accepts any TikZ.

## Reports, slides and articles

Above a figure, choose **Export**, then **Make a report** or **Make slides**. You can also open the **Documents** tab, or ask for the document in the conversation. Pick the figures, a style, the language, and what the agent should know, for instance who will read the document and how long it should be. The agent writes the text from the figures, their explanations and the numbers they computed. Without an agent, the application puts the figures and their explanations together.

The document opens with its PDF and its LaTeX source side by side. The PDF is made again when you stop typing, and an error is shown on its line. Double-click a page to go to its source; **Ctrl+Enter** in the source shows the line on the page. You can change the text yourself or ask the agent for it. Each text written over goes to the former versions.

Figures stay linked to the project. Each one is drawn at the width of the text of the document, with texts of the right size, and the PDF follows when a figure changes. The same goes for the numbers: `\figvalue{my-figure}{median}` is the value that the script records with `t4.result`.

You can also add your own pictures and PDF files: drop them on the source, paste them, or choose **Insert**, then **Picture or PDF…**. Each one goes where the cursor is, on its own slide or in a figure with a caption. The pictures of the document are shown above the source, where a click inserts one again and the cross deletes it. Photos are turned the right way, and WebP, GIF, BMP and TIFF pictures become PNG. EPS files need Ghostscript on the machine. The agent can put in a document a picture that you join to your message.

The **Talk** and **Course** styles of slides have room for logos on the title page. Add yours to the document, then write `\logos{\logo{images/lab.png}\hfil\logo[0.7cm]{images/team.pdf}}` before `\begin{document}`, or ask the agent. Without a logo, that room stays empty.

A report can become slides, and slides a report. **Export** gives the PDF, or a zip of the sources that compiles without the application, for instance on Overleaf. **Open a LaTeX document** brings in an article you have already started, as a zip or as files.

There are two styles of report, four of slides, and five of article: ACM in two columns, SIGMETRICS, IEEE, Elsevier and Springer LNCS. You can add your own in three ways:

- in the settings, under **Document styles**, from your LaTeX files (`.tex`, `.sty`, `.cls`, images and fonts);
- from a document, with **Keep its look as a style**;
- in a conversation, by giving a template or an example and saying what you want.

Your styles stay on your machine, in `~/.config/t4-science/document-styles`, and are available in all your projects.

LaTeX runs in a sandbox that sees the document, the fonts and the TeX installation, but not your data. It has no network either, except with Tectonic, which downloads LaTeX packages. In a protected project, the agent compiles and corrects the text without seeing the pages, unless you agree to show them.

### Who compiles, and with what

The application looks for the compilers of your machine: pdfLaTeX, LuaLaTeX, XeLaTeX and Tectonic. In **Settings**, then **LaTeX**, you can choose:

- who compiles: the application, each time you stop typing, or the agent, when you ask it or press **Compile**;
- the compiler you prefer, or the one that suits each document. A document can also have its own;
- the folder of your TeX Live, if it is not in a usual place.

The agent uses the same compilers as the application, so it needs one on the machine too. If a document asks for a compiler that you do not have, another one is used and the document says so.

Fonts also come from your machine. When a style names one that is not installed, the closest font you have takes its place, in figures and in documents, and you are told which.

## Files written to disk

The application creates a `t4-figures` folder inside the main folder of the project and writes nothing else in your folders. Conversations are kept there too, in `conversations/`. Each figure has its own folder with `figure.py` (`figure.tex` for a diagram), the previous versions, the explanations and the exports in `out/`. Each document has its own in `documents/`, with its sources, its former versions and its PDF.

A script runs without the application:

```bash
PYTHONPATH=t4-figures/kit python t4-figures/my-figure/figure.py
```

So does a diagram, from its folder:

```bash
TEXINPUTS=../kit: lualatex figure.tex
```

## The name

T4 Science takes its name from [T3 Code](https://github.com/pingdotgg/t3code), an application that runs AI coding agents, and brings the same idea to research. The four T's follow the path from data to paper: Tables (the data), Traces (the plots), TikZ (the diagrams) and TeX (the reports, slides and articles). The two projects are independent.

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
