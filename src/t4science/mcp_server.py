"""Outils offerts à l'agent, servis en MCP sur l'entrée et la sortie standard.

Ces outils sont le seul accès de l'agent au projet. Le mode du projet est relu à chaque appel :
en mode protégé, aucune valeur textuelle venue des données, aucun message d'erreur et aucune image
ne sort.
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
    """Profil sans les champs vides, pour limiter la longueur des réponses."""
    data = {k: v for k, v in asdict(profile).items() if v not in (None, [], False)}
    data["columns"] = [
        {k: v for k, v in column.items() if v is not None} for column in data.get("columns", [])
    ]
    return data


def _matches(project: Project, pattern: str) -> list[Path]:
    paths = [
        p
        for p in sorted(project.root.glob(pattern))
        if p.is_file() and not p.is_relative_to(project.app_dir)
    ]
    if not paths:
        raise NotFoundError(f"Aucun fichier ne correspond à {pattern}")
    return [project.resolve(str(p.relative_to(project.root))) for p in paths[:MAX_BATCH]]


def build_server(project: Project) -> FastMCP:
    """Construit le serveur d'outils d'un projet."""
    server = FastMCP("t4")
    store = FigureStore(project)

    def require_open() -> None:
        if project.mode() != "ouvert":
            raise InvalidInputError(
                "Projet protégé : ce contenu ne peut pas t'être transmis. "
                "L'utilisateur peut passer le projet en mode ouvert."
            )

    @server.tool()
    def lister_fichiers() -> str:
        """Liste les fichiers de données du projet, avec leur taille, et le mode du projet."""
        files = [f"{f.path} ({f.size} octets)" for f in project.files()]
        return _json({"mode": project.mode(), "nombre": len(files), "fichiers": files[:400]})

    @server.tool()
    def decrire_donnees(fichier: str, membre: str = "") -> str:
        """Décrit un fichier : colonnes, types, valeurs manquantes, plages numériques.

        `fichier` peut être un motif (« *.yaml ») pour un lot de documents YAML ou JSON de même
        structure. `membre` désigne un fichier à l'intérieur d'une archive.
        """
        if any(c in fichier for c in "*?["):
            paths = _matches(project, fichier)
            if all(reader.kind_of(p) == "document" for p in paths):
                return _json({"lus": len(paths)} | _compact(reader.profile_documents(paths)))
            first = str(paths[0].relative_to(project.root))
            return _json(
                {
                    "remarque": f"{len(paths)} fichiers ; seul {first} est décrit.",
                    "profil": _compact(reader.profile(paths[0])),
                }
            )
        return _json(_compact(reader.profile(project.resolve(fichier), membre)))

    @server.tool()
    def voir_extrait(fichier: str, membre: str = "") -> str:
        """Montre les premières lignes d'un fichier. Refusé si le projet est protégé."""
        require_open()
        sample = reader.preview(project.resolve(fichier), membre, limit=SAMPLE_ROWS)
        return _json(asdict(sample))[:SAMPLE_CHARS]

    @server.tool()
    def aide_kit() -> str:
        """Fonctions disponibles pour les scripts (t4fig et figpapier) et liste des modèles."""
        models = "\n".join(f"- {name} : {doc}" for name, doc in gallery().items())
        return f"{kit_help()}\n\n# Modèles de la galerie\n{models}"

    @server.tool()
    def lire_modele(nom: str) -> str:
        """Donne le code d'un modèle de la galerie, à adapter aux données du projet."""
        source = gallery_source(nom)
        if source is None:
            raise NotFoundError(f"Modèle inconnu. Modèles : {', '.join(gallery())}")
        return (
            "# Dans ce modèle, remplace fp.style(...) par t4.style(), fp.figure(largeur=...) par "
            "t4.figure(...), fp.sauver(...) par t4.exporter(fig), et les données synthétiques par "
            f"celles du projet.\n{source}"
        )

    @server.tool()
    def lister_figures() -> str:
        """Liste les figures du projet, la plus récente en tête."""
        return _json(store.names())

    @server.tool()
    def lire_figure(nom: str) -> str:
        """Donne le script, le gabarit, les résultats et l'explication d'une figure existante."""
        figure = store.get(nom)
        return _json(
            {
                "gabarit": figure.template,
                "largeur": figure.width,
                "script": figure.script,
                "resultats": []
                if figure.stale
                else describe_results(figure.results, figure.script, project.mode()),
                "retouches_de_l_utilisateur": figure.style.for_agent(project.mode()),
                "explication": figure.explanation and figure.explanation.explication.model_dump(),
                "explication_a_jour": figure.explanation is not None
                and not figure.explanation_stale,
            }
        )

    @server.tool()
    def ecrire_figure(nom: str, script: str) -> str:
        """Enregistre le script complet d'une figure, l'exécute et rend le rapport de contrôle.

        `nom` : minuscules sans accent, chiffres et tirets, ex. « performance-puissance ».
        Réutilise le même nom pour modifier une figure ; l'ancienne version est conservée.
        """
        store.write_script(nom, script)
        result = store.run(nom)
        answer = for_agent(result, project.mode())
        figure = store.get(nom)
        if result.ok and (figure.explanation is None or figure.explanation_stale):
            answer["a_faire"] = "Une fois la figure définitive, appelle expliquer_figure."
        return _json(answer)

    @server.tool()
    def expliquer_figure(
        nom: str,
        en_bref: str,
        lecture: str,
        donnees: str,
        transformations: str,
        constats: str,
        limites: str = "",
    ) -> str:
        """Écrit l'explication affichée sous la figure, en Markdown avec formules LaTeX ($...$).

        `en_bref` : deux phrases au plus, la question posée et la réponse.
        `lecture` : chaque axe (grandeur, unité, échelle, sens du mieux), puis les couleurs,
        marqueurs, lignes, bandes et panneaux.
        `donnees` : ce que contiennent les fichiers lus, ce qu'est une observation, l'effectif.
        `transformations` : chaque étape entre le fichier et le tracé, dans l'ordre, avec sa formule
        et le sens de chaque symbole.
        `constats` : ce que montre la figure, chiffres à l'appui.
        `limites` : ce que la figure ne permet pas de conclure, si c'est utile.
        Un nombre calculé se cite par son marqueur, ex. « [[mediane#1]] », valable aussi dans une
        formule. Il est remplacé par la valeur et son unité. « [[groupe#1]] » donne le nom du
        groupe.
        """
        fields = {
            "en_bref": en_bref,
            "lecture": lecture,
            "donnees": donnees,
            "transformations": transformations,
            "constats": constats,
            "limites": limites,
        }
        try:
            explanation = Explanation.model_validate(fields)
        except ValidationError as error:
            bad = ", ".join(str(e["loc"][0]) for e in error.errors())
            raise InvalidInputError(f"Section vide ou trop longue : {bad}") from error
        store.explain(nom, explanation)
        return _json({"reussi": True})

    @server.tool()
    def voir_figure(nom: str) -> Image:
        """Montre l'image d'une figure, pour juger du rendu. Refusé si le projet est protégé."""
        require_open()
        return Image(data=shrink_png(store.export(nom, "figure.png")), format="png")

    return server


def shrink_png(path: Path) -> bytes:
    """Image réduite à une largeur raisonnable pour un modèle."""
    with PillowImage.open(path) as image:
        image.thumbnail((IMAGE_WIDTH, IMAGE_WIDTH))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def main() -> None:
    """Point d'entrée lancé par l'agent."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--projet", type=Path, required=True)
    root = parser.parse_args().projet.resolve()
    if not (root / APP_DIR).is_dir():
        raise SystemExit("Ce dossier n'est pas un projet T4 Science.")
    build_server(Project(root)).run()


if __name__ == "__main__":
    main()
