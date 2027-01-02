# T4 Science: specification

[Français](specification.fr.md)

Version 0.4, 1 January 2027. “T4 Science” is a working name, taken from the project folder.

## 1. Purpose

A local application where a researcher gathers data folders in a project, asks for an analysis or a figure in French or English, edits the figure with the mouse, then exports it at the exact format of the target conference. The code behind each figure stays readable and runs without the application.

It first serves its author, on Linux. An online version for other researchers will come later if they are interested.

The quality of the figures comes before the number of features. Existing tools, Open-Science included, did not convince on this point.

## 2. Out of scope

- Training or fine-tuning neural networks, GPU computing, clusters.
- User accounts, hosting, collaborative editing.
- Systematic literature reviews, and articles written entirely by the AI. The agent writes reports and slides from the figures of the project; in an article, it writes the parts it is asked for.

## 3. Interface

The screen has three areas:

- on the left, all the projects with their conversations;
- in the centre, the conversation with the agent;
- on the right, the figures and the data of the project.

The application opens on the list of projects, without choosing one, with a message box below it. A message written there starts a new project, or a conversation in the project chosen under the message. The left and right areas can be hidden, and the right one can be resized or take the full width.

Ctrl+K finds everything that can be opened by its name: projects, conversations, figures, documents, data files and settings.

The code of a figure opens in one click below the figure. There are no notebook cells. Rulers around the work plane count the millimetres of the printed figure, from the top left corner of the image.

The interface is drawn in greys so that the figures bring the colours. Its only accent colour tells what is selected or in progress. Corners are almost square, and lines separate the areas instead of boxes and shadows.

The theme is light, dark, or that of the system. A figure always keeps its white paper background.

## 4. Features

### 4.1 Projects and data

- A project can be created without a folder, by hand or by a first message. It then gets one in `T4 Science`, in the documents folder of the system or in the place chosen in the settings. Its name is the beginning of the message until the agent gives a title with `name_project`, once, and never over a name given by the user. Folders can be added at any time.
- A project can have several folders. The first one receives the `t4-figures` folder; the others are only read, and a file in them is written `@folder/file.csv`.
- A project keeps several conversations, and agents can work in several of them at the same time.
- Formats read: CSV, TSV, Parquet, JSON, JSONL, YAML, Excel, logs and text, alone or compressed (gzip, zstd, zip, tar).
- For an unstructured log, the agent proposes an extraction rule, the application shows it on a sample, and the user approves it.
- When a file is opened, the application shows the columns, the types, the missing values and the range of each variable.
- Large files are read in chunks. The display never loads a whole file into memory.
- The original data are never modified. Any transformation writes a new file.

### 4.2 Figures

A figure is a folder that holds the script, the list of the data read and the exports (PDF, SVG, PNG). There are two engines:

- matplotlib for numerical results, with `paperfig.py` as the base library;
- LaTeX (TikZ) for diagrams, with `t4diagram.sty` as the base library and `t4objects.tex` for its drawn objects.

The gallery has eight plotting scripts and eight diagrams. For a plot, the user picks a model in the gallery and connects their data, and the agent adapts the script. For a diagram, no model is needed: the user describes, and the agent chooses or invents the form. Any diagram can be kept as a model, in the `models` folder of the settings, which every project shares (`save_model` for the agent, with the consent of the user).

Mouse editing, for matplotlib figures: a click on a curve, an axis, a text or the legend opens its settings. Texts and legend are moved by dragging, the edges of the sheet set the size of the figure, and forms or drawn objects can be added on it. The elements that share an original colour form a series and change together, or one by one on request. Each change is written in the script itself, which stays the only truth, as a line `t4.change(target, ...)` or `t4.add(form, ...)` before `t4.export(fig)`. The application only writes again the lines at the first level whose values are constants; the others belong to the author of the script. `write_figure` puts these lines back in the script that the agent writes, unless the user asks to start afresh. The `style.json` of the versions before 0.6.1 is still read, and joins the script at the first change. No change touches the data: a smoothed curve is a monotone interpolation that goes through every point. The script runs once and the figure stays in memory in the sandbox; a change is redrawn in 0.3 to 0.4 s without reading the data again.

A diagram is a figure folder whose source is `figure.tex` instead of `figure.py`. It has the same versions, styles, widths, explanation and exports, and the same place in the documents. Its look comes from its style through `t4diagram-style.tex`, which the application writes: font, text sizes, colours, width. A diagram wider or higher than its style is reduced, and a defect says by how much.

A diagram is changed on its image, and the TikZ source stays the only truth. While it compiles, LaTeX writes in its log the position of each node and the route of each line (`diagram-nodes.tex`); `sketch.py` matches them with the statements that `tikz.py` has read in the source, by name, then by line and order. An edit (`POST /api/diagrams/edit`) changes one option, one text or one statement, and returns the new source without a compilation or a call to the agent. A move adds `shift={(..mm,..mm)}` to the block, and the opposite one to the blocks that TikZ places from it. What the reader does not recognise is only changed in the editor. The changes made by hand in a row are one version, and those of position or size leave the explanation up to date.

The drawn objects are nodes with a PGF shape of the library. The drawing is at the top and the text below it; arrows stop at the drawing, which keeps its proportions when its size changes. A source adds others with `\newobject{name}{colour}{width}{height}{drawing}`, and the editor then offers them in its palette. The pictures of the palette come from the library, through `scripts/object_icons.py`, which also writes the outlines used by the plots (`t4objects.json`).

The sandbox of a diagram holds its source and the library, and no data. The agent therefore sees the image and the errors of a diagram even in a protected project. It writes one with `write_diagram`, after `diagram_help`, which gives the styles of the library and the models.

A hook on the nodes of TikZ writes their place and their line in the log of LaTeX. A click on a block of the image then opens its line in the source, which SyncTeX does not do inside a picture. A node made in a loop or by a command leads to the line of that loop or command. An error of TikZ is told in plain words, on its line.

Under each figure, an explanation describes the axes, the data, the transformations and what the figure shows, with formulas in LaTeX. The agent writes it. The numbers it quotes are computed and recorded by the script, then inserted by the application. It belongs to one version of the script and is marked as out of date when the code changes.

### 4.3 Figure styles

A style (called `template` in the files and the API) sets the widths, the height and text limits if any, the text size, the font, the colours, the lines, the axes and the grid. There are three kinds: publication, general (automatic, article, thesis or report, slides 16:9) and own, made by the user. The automatic style is that of a new project. It imposes nothing: the agent chooses the form, the size and the colours in the script, from the question. The sizes of the general styles are choices of this project and have no text limit.

The styles of the user are in `styles.json`, in the configuration folder, and are copied into `t4-figures/kit/templates.json` of each open project. A deleted style stays in the projects where a figure uses it, without its notes: a folder received from someone else could otherwise give instructions to the agent. The notes of a style are sent to the provider with each request about a figure of this style. The agent reads the styles with `list_styles`, applies one with `use_style` and writes one with `save_style`, after the user agrees. Each drawing records a mark of the style it was made with, which tells the interface when the style has changed since.

Fonts: `look.font` holds the font of the whole figure and `look.fonts` those of the title, the axis names, the axis numbers, the legend and the annotations when they differ. The choices are the families that `fc-list` reports with digits and Latin letters, without the fonts of signs. The edits of a figure come after its style, first the whole figure, then each kind of text, then each text. The sandbox sees the personal font folders read-only, and an index `fonts.json` tells the kit which files to load. A missing font is drawn in Liberation Sans and reported as a defect. The agent searches the names with `list_fonts`.

Styles from web pages: an address written by the user is permission to read that page and the links and pictures on it. The agent reads the text with `read_web_page`, looks at online PDF pages and pictures with `view_page`, and saves with `save_style`, which records up to ten sources, addresses or file names (`sources`), and the date (`read_on`). They are removed, like the notes, from the styles of a folder received from someone else.

Files given with a message: up to ten pictures (PNG, JPEG, WebP, GIF, TIFF, BMP), PDF, Word, PowerPoint or UTF-8 text files, 40 MB in all. They are chosen, dropped or pasted, in the message box or in the form of a new style, and kept in `t4-figures/conversations/<conversation>/`; they are deleted with the conversation. Giving a file is permission for the agent to read it, even in a protected project. Data files are refused, because a figure reads them from a folder of the project. `view_page` shows a picture or a page, whole or in part (`area`), with what is measured on it: the main colours and the surface they cover, and for a PDF the size, the fonts in points, and the width and colour of the lines. The agent takes these values for the style and states what it judged by eye.

The publication styles:

| Target | One column | Full width | Source |
|---|---|---|---|
| SIGMETRICS (`acmsmall`) | none | 5.48 in | 2027 call, class measured |
| ACM two columns (`sigconf`) | 3.34 in | 7.01 in | class measured |
| OSDI | 3.33 in | 7.00 in | 2027 call |
| Nature | 89 mm | 183 mm | journal guide |
| ASPLOS, SOSP | to be read | to be read | call of the target year |

Nature also asks for a height of 170 mm at most and a text of 5 to 7 pt. Each of these styles records the address of its source and the date it was read, because the instructions change from year to year.

### 4.4 Checks before export

The application measures the file it produced and reports:

- a width or height outside the style;
- a text too small or too large at the final size;
- two overlapping texts, or a text covered by a point;
- a font that is not embedded;
- colours that colour-blind readers confuse, or that merge in greyscale.

The figures that served as models show why these checks are needed:

- `courbe-nature-effets.pdf` is 196.5 mm wide, beyond the 183 mm of Nature;
- `courbe-nature-correlations.pdf` is 198.4 mm high, beyond the 170 mm;
- the original `figpapier.py` library sets the text at 7.5 pt by default, even for the Nature template, limited to 7 pt;
- the “LSTM” label of `courbe-nature-composition` is partly covered by a point, and “GPU 1” touches the grey bar of `papier-chronogramme`.

The excess width probably comes from `savefig.bbox = "tight"`, which computes the size again at export. The template must fix the final size.

### 4.5 LaTeX documents

A document is a report, slides (Beamer) or an article. It is a folder of `t4-figures/documents` that holds the sources, the former versions and the PDF.

- The agent writes it from the figures, their explanations and the computed numbers. Without an agent, the application puts the figures and their explanations together. A report can become slides, and slides a report.
- The editor shows the PDF beside the source, compiles when the user stops typing and reports each error on its line. A place in the PDF leads to its source, and a line of the source to its place in the PDF.
- A project figure is drawn at the width measured in the document (text, column or page), and drawn again when it changes. A number is written `\figvalue{figure}{key}` and follows the script.
- The user adds pictures and PDF files by dropping, pasting or choosing them; each goes to the place of the cursor, and a strip shows those of the document. Ghostscript converts the EPS files when the machine has it.
- A document style is a folder of LaTeX files. Eleven are provided: two reports, four sets of slides, ACM in two columns, SIGMETRICS, IEEE, Elsevier and Springer LNCS. Users add their own from their files, a document or a conversation; these stay in their configuration folder.
- A document started elsewhere opens from a zip or from its files. The export gives the PDF, or an archive of the sources that compiles without the application.
- The compilers of the machine (pdfLaTeX, LuaLaTeX, XeLaTeX, Tectonic) are detected, and the user picks one in the settings or for a document. Without any, the application offers to download Tectonic. A font that the machine lacks is replaced by the closest one installed, and the document says so.
- The settings also say who compiles: the application when the user stops typing, or the agent on request. Both use the compilers of the machine.
- LaTeX runs without `shell-escape`, in a sandbox that does not see the data. Only Tectonic has the network, to download LaTeX packages.
- The tools of the agent are `list_documents`, `create_document`, `read_source`, `write_source`, `edit_source`, `add_picture`, `compile_document`, `view_document` and `save_document_style`. In a protected project, seeing a page needs the user's agreement, and so does reading a text that the user wrote or brought.

### 4.6 Function search

This module takes over the method of the `perf_power_*` notebooks. The user chooses x and y, for instance power and performance, with an optional group (server, cluster).

- Initial catalogue: linear, power, logarithm, Michaelis-Menten, saturating exponential, logistic, Hill, double Hill, polynomials of degree 2, 3 and 5. Users can add their own formula.
- Least-squares fit with several starting points and bounds.
- Comparison by adjusted R², nRMSE, AIC, BIC and leave-one-out cross-validation.
- Results: ranked table, fitted curve with confidence interval, residuals, equation and table in LaTeX.

These computations are fixed, tested code. The agent chooses what to run and comments on the results, but it does not rewrite the formulas at each request.

Symbolic regression, which looks for a formula without a catalogue, may be added later.

### 4.7 Agents

- Users add as many providers as they want in the settings, test them and choose the default one. They choose the provider, the model and the effort for each message. A provider taken up during a conversation receives the text of the earlier messages.
- There are four kinds of provider: the Claude Code command, the Codex command, any command that speaks the Agent Client Protocol, and any server in the OpenAI `/chat/completions` format, remote or local.
- The list of models and effort levels is asked from the provider itself. An identifier can also be typed.
- This list is kept for twelve hours. A change of the program of the agent (path, size or date) makes the application ask again at once.
- The settings compare the version of an agent with the one its publisher offers, asked when the page opens. The update runs the command of the agent itself (`claude update`, `codex update`), only when the user clicks and when no agent is answering. Agents whose documentation gives no such command have no button.
- The answer is in the language the user asks for, otherwise in the one of the settings, otherwise in that of the message.
- Users can write instructions for all their projects and others for one project.
- Presets fill in the fields for common providers. A custom command or address is added in the same way.
- Users sign in to a provider in their browser, and the application follows by itself. The command of the provider does it and keeps the result; the application sees neither password nor token. OpenRouter gives a key instead. A sign-in made in the application has its own folder; the one of the machine can be used but is never changed, and removing a provider deletes the sign-in made for it. Everything can still be filled in by hand.
- Mistral Vibe signs in through the protocol. Kimi Code leaves it to its command `kimi login`, which the application runs in the sandbox: it shows the code to confirm, and offers the accounts of kimi.ai and of kimi.com. The program of Kimi Code is in the folder where it keeps its sign-in; the sandbox shows this program read-only, so that another account does not hide it and the agent cannot change it.
- A session is closed at the end of each answer when the agent offers it, since Kimi Code refuses to load one that is still held.
- Keys are written to a separate file, readable by the user's account only, and the interface never receives them.
- Codex and ACP agents run in a sandbox that hides the home folder, except the folders listed in their settings.
- The agent has no direct access to any file. It uses tools provided by the application (MCP protocol), which are the same for all agents.
- The scripts run in a sandbox, without network and without access to the home folder. They read the project and write only to the output folder of the figure.
- Each project starts “Protected”. The agent then receives the names of files and fields, the types, statistics, the check report and the numbers that the scripts record with `t4.result`, rounded to four digits. It receives no text value, no error message and no image. The user can show it a figure, case by case.
- In “Open” mode, the agent also reads extracts, error messages and images.
- The agent reads PDF files and texts page by page, or sees a page as an image. In a protected project, the user is asked first.
- Outside the project, the user decides, never the agent. A path or an address written by the user is an agreement. Otherwise the tool puts a question in the conversation and waits. The agreements are kept in memory, for one conversation. The places that hold passwords and keys are always refused.
- A web search is made by the provider in a separate session, without the tools of the project, which only receives the query. Pages are read by the application, from public addresses only. An address that the agent composes itself is submitted to the user, because it could carry data away.

These choices protect the content of the files. They do not protect a document the user lets the agent read, information placed in a file or field name, nor what the user writes in the conversation.

### 4.8 Dictation

The microphone of the message box turns speech into text, which the user corrects before sending. A Whisper model does it on the machine; it is downloaded once, when the user asks for it, and its checksum is verified. An API provider can be used instead, in which case the recording is sent to it.

## 5. Technical choices

| Part | Choice | Reason |
|---|---|---|
| Form | local web application, and an Electron window with Python included | one interface for the browser and the desktop |
| Server | Python, FastAPI | same language as the figure scripts and the notebooks |
| Interface | React, TypeScript | good tooling for SVG editing and a code editor |
| Dictation | whisper.cpp | runs on the processor, without a service |
| Data | DuckDB and pandas | read compressed CSV and Parquet directly |
| Computation | one isolated process per run | each figure is computed again identically; a persistent kernel will be added if large files require it |
| LaTeX | pdfLaTeX, LuaLaTeX, XeLaTeX or Tectonic, whichever the machine has | left out of the packages, as TeX Live weighs about 1 GB; Tectonic can be downloaded from the application |
| Storage | ordinary files, conversation included | the project is readable and can be versioned with Git |

Forking T3 Code is ruled out. Its code mostly manages repositories, branches and programming agents, and it changes every day. Only the idea of connecting several agents is kept.

A settings form is ruled out too, because it limits figures to the cases it foresees. Here, the agent writes a script that the user can take over.

The server only listens on the machine and requires a token, since another program or a web page could otherwise send it scripts to run.

## 6. Steps

**Step 1, from data to figure (done).** Open a folder, see the data, ask Claude Code for a figure, display it, read and edit its code, export it at the template width. Part of step 2 is already there: templates, checks of the size, the text size and the overlaps, return to the previous version.

**Step 2, editing (in progress).** Mouse editing is done. The visible gallery, the checks of colours and embedded fonts, and the ASPLOS and SOSP templates remain. The step succeeds if all the defects listed in 4.4 are detected.

**Languages, providers and desktop (done).** The interface is in English or French. Providers are set up in the application. The AppImage and deb packages contain Python and its libraries; agents are installed separately. The application reports a new version, and the user decides to install it or to skip it. Claude Code and Codex have produced real figures. The other ACP agents and the APIs have only been tried against simulations. Antigravity has produced a figure with a simulated Gemini server. The sign-in of Claude Code, Codex, Antigravity, Auggie and OpenRouter has been tried up to the page of the provider, without an account.

**Projects and conversations (done).** List of projects, projects with several folders, simultaneous conversations, choice of the model and effort, dictation, themes.

**Step 3, LaTeX (done).** Reports, slides and articles are done, with the editor and the document styles. A two-page `acmart` article with three project figures compiles from the application, which was the criterion of success. Claude Code wrote a report and slides on the made-up data. TikZ diagrams are figures of the project, with a library, models, editing on the image, and defects measured in the PDF.

**Step 4, function search.** The step succeeds if the module finds the same scores as the `perf_power_approximation_generic` notebook.

An online version comes after step 4.

## 7. Before a wider release

- Say wherever the application is presented that it is independent of T3 Code, since the names are close.
- Add no screenshot of an article to the gallery, because the rights belong to publishers or authors.
- Read the terms of the providers on the use of a personal subscription by a third-party application. Anthropic does not let them offer a claude.ai sign-in; starting the unmodified Claude Code command for its user is not covered explicitly, so ask before a wider release.

## 8. Sources

Pages read on 1 January 2027.

- SIGMETRICS 2027: https://sigmetrics.org/sigmetrics2027/pages/cfp.html
- OSDI '27: https://www.usenix.org/conference/osdi27/call-for-papers
- Nature: https://research-figure-guide.nature.com/figures/preparing-figures-our-specifications
- ACP: https://agentclientprotocol.com/get-started/agents.md
