"""Tools offered to the agent, served over MCP on standard input and output.

These tools are the only access of the agent to the project. The mode of the project is read again
at each call: in protected mode, no text value from the data, no error message and no image goes
out.
"""

from __future__ import annotations

import argparse
import io
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as PillowImage
from pydantic import ValidationError

from t4science.agents.prompt import gallery, gallery_source, kit_help
from t4science.data import reader
from t4science.errors import InvalidInputError, NotFoundError
from t4science.figures.explanation import Explanation, describe_results
from t4science.figures.report import for_agent
from t4science.figures.store import FigureStore
from t4science.project import APP_DIR, Project

MAX_BATCH = 60
SAMPLE_ROWS = 8
SAMPLE_CHARS = 6000
IMAGE_WIDTH = 1400


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def _compact(profile: reader.Profile) -> dict[str, Any]:
    """Profile without its empty fields, to keep answers short."""
    data = {k: v for k, v in asdict(profile).items() if v not in (None, [], False)}
    data["columns"] = [
        {k: v for k, v in column.items() if v is not None} for column in data.get("columns", [])
    ]
    return data


def build_server(project: Project) -> FastMCP:
    """Build the tool server of a project."""
    server = FastMCP("t4")
    store = FigureStore(project)

    def require_open() -> None:
        if project.mode() != "open":
            raise InvalidInputError(
                "Protected project: this content cannot be passed on to you. "
                "The user can switch the project to open mode."
            )

    @server.tool()
    def list_files() -> str:
        """List the data files of the project with their size, and the mode of the project.

        A project can have several folders. The files of the added ones are named "@alias/path".
        """
        files = [f"{f.path} ({f.size} bytes)" for f in project.files()]
        return _json({"mode": project.mode(), "count": len(files), "files": files[:400]})

    @server.tool()
    def describe_data(file: str, member: str = "") -> str:
        """Describe a file: columns, types, missing values, numerical ranges.

        `file` can be a pattern ("*.yaml") for a batch of YAML or JSON documents that share a
        structure. `member` names a file inside an archive.
        """
        if any(c in file for c in "*?["):
            names = project.glob(file)[:MAX_BATCH]
            if not names:
                raise NotFoundError("No file matches {path}", path=file)
            paths = [project.resolve(name) for name in names]
            if all(reader.kind_of(p) == "document" for p in paths):
                return _json({"read": len(paths)} | _compact(reader.profile_documents(paths)))
            return _json(
                {
                    "note": f"{len(paths)} files match; only {names[0]} is described.",
                    "profile": _compact(reader.profile(paths[0])),
                }
            )
        return _json(_compact(reader.profile(project.resolve(file), member)))

    @server.tool()
    def view_sample(file: str, member: str = "") -> str:
        """Show the first rows of a file. Refused if the project is protected."""
        require_open()
        sample = reader.preview(project.resolve(file), member, limit=SAMPLE_ROWS)
        return _json(asdict(sample))[:SAMPLE_CHARS]

    @server.tool(name="kit_help")
    def kit_reference() -> str:
        """Functions available to scripts (t4fig and paperfig) and list of the gallery models."""
        models = "\n".join(f"- {name}: {doc}" for name, doc in gallery().items())
        return f"{kit_help()}\n\n# Gallery models\n{models}"

    @server.tool()
    def read_model(name: str) -> str:
        """Give the code of a gallery model, to adapt to the data of the project."""
        source = gallery_source(name)
        if source is None:
            raise NotFoundError("Unknown model. Models: {names}", names=", ".join(gallery()))
        return f"# Replace the synthetic data of this model with those of the project.\n{source}"

    @server.tool()
    def list_figures() -> str:
        """List the figures of the project, the latest first."""
        return _json(store.names())

    @server.tool()
    def read_figure(name: str) -> str:
        """Give the script, template, results and explanation of an existing figure."""
        figure = store.get(name)
        return _json(
            {
                "template": figure.template,
                "width": figure.width,
                "script": figure.script,
                "results": []
                if figure.stale
                else describe_results(figure.results, figure.script, project.mode()),
                "style_edits_of_the_user": figure.style.for_agent(project.mode()),
                "explanation": figure.explanation and figure.explanation.explanation.model_dump(),
                "explanation_up_to_date": figure.explanation is not None
                and not figure.explanation_stale,
            }
        )

    @server.tool()
    def write_figure(name: str, script: str) -> str:
        """Save the complete script of a figure, run it and return the inspection report.

        `name`: lowercase letters without accents, digits and hyphens, e.g. "power-performance".
        Use the same name to change a figure; the former version is kept.
        """
        store.write_script(name, script)
        result = store.run(name)
        answer = for_agent(result, project.mode())
        figure = store.get(name)
        if result.ok and (figure.explanation is None or figure.explanation_stale):
            answer["next"] = "Once the figure is final, call explain_figure."
        return _json(answer)

    @server.tool()
    def explain_figure(
        name: str,
        summary: str,
        reading: str,
        data: str,
        transformations: str,
        findings: str,
        limits: str = "",
    ) -> str:
        """Write the explanation displayed under the figure, in Markdown with LaTeX ($...$).

        `summary`: two sentences at most, the question asked and the answer.
        `reading`: each axis (quantity, unit, scale, direction of better), then the colours,
        markers, lines, bands and panels.
        `data`: what the files contain, what one observation is, the sample size.
        `transformations`: each step between the file and the drawing, in order, with its formula
        and the meaning of each symbol.
        `findings`: what the figure shows, with numbers.
        `limits`: what the figure does not allow to conclude, if useful.
        A computed number is quoted by its marker, e.g. "[[median#1]]", also valid inside a formula.
        It is replaced by the value and its unit. "[[group#1]]" gives the name of the group.
        """
        fields = {
            "summary": summary,
            "reading": reading,
            "data": data,
            "transformations": transformations,
            "findings": findings,
            "limits": limits,
        }
        try:
            explanation = Explanation.model_validate(fields)
        except ValidationError as error:
            bad = ", ".join(str(e["loc"][0]) for e in error.errors())
            raise InvalidInputError("Empty or too long section: {names}", names=bad) from error
        store.explain(name, explanation)
        return _json({"ok": True})

    @server.tool()
    def view_figure(name: str) -> Image:
        """Show the image of a figure, to judge the result. Refused if the project is protected."""
        require_open()
        return Image(data=shrink_png(store.export(name, "figure.png")), format="png")

    return server


def shrink_png(path: Path) -> bytes:
    """Image reduced to a reasonable width for a model."""
    with PillowImage.open(path) as image:
        image.thumbnail((IMAGE_WIDTH, IMAGE_WIDTH))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def main() -> None:
    """Entry point started for the agent."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    root = parser.parse_args().project.resolve()
    if not (root / APP_DIR).is_dir():
        raise SystemExit("This folder is not a T4 Science project.")
    build_server(Project(root)).run()


if __name__ == "__main__":
    main()
