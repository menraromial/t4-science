"""t4atelier : garde une figure en mémoire pour la redessiner à chaque retouche.

Le script est exécuté une fois. Chaque demande est ensuite traitée dans une copie du processus
(fork) : la figure d'origine reste intacte et les données ne sont ni relues, ni recalculées.

Une demande par ligne sur l'entrée standard : {"style": {...}, "complet": false}. Une réponse
{"ok": ...} par ligne sur la sortie standard. Ce que le script affiche va dans out/journal.txt.
"""

from __future__ import annotations

import json
import os
import runpy
import sys
import traceback
from pathlib import Path


def main() -> None:
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script)]
    with os.fdopen(os.dup(1), "w") as reponses:
        journal = os.open(script.parent / "out" / "journal.txt", os.O_WRONLY | os.O_CREAT)
        os.dup2(journal, 1)
        os.dup2(journal, 2)

        def repondre(ok: bool) -> None:
            reponses.write(json.dumps({"ok": ok}) + "\n")
            reponses.flush()

        import t4fig as t4

        try:
            figure = t4.capturer(lambda: runpy.run_path(str(script), run_name="__main__"))
        except BaseException:
            traceback.print_exc()
            repondre(False)
            return
        t4.preparer(figure)
        repondre(True)
        for ligne in sys.stdin:
            demande = json.loads(ligne)
            os.ftruncate(journal, 0)
            os.lseek(journal, 0, os.SEEK_SET)
            enfant = os.fork()
            if enfant == 0:
                code = 1
                try:
                    t4.ecrire(figure, demande["style"], complet=demande["complet"])
                    code = 0
                except BaseException:
                    traceback.print_exc()
                finally:
                    sys.stdout.flush()
                    sys.stderr.flush()
                    os._exit(code)
            _, etat = os.waitpid(enfant, 0)
            repondre(etat == 0)


if __name__ == "__main__":
    main()
