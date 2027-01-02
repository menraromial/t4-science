"""t4worker: keeps a figure in memory and redraws it at each style edit.

The script runs once. Each request is then handled in a copy of the process (fork), so the original
figure stays intact and the data are neither read nor computed again.

The first line on standard input holds the code to run: the script without the changes that the
application makes, in {"code": "..."}. Then one request per line: {"style": {...}, "full": false}.
One {"ok": ...} answer per line on standard output. Whatever the script prints goes to out/log.txt.
"""

from __future__ import annotations

import json
import os
import sys
import traceback
import types
from pathlib import Path


def _run(code: str, script: Path) -> None:
    """Run the code as if it were the script."""
    module = types.ModuleType("__main__")
    module.__file__ = str(script)
    sys.modules["__main__"] = module
    exec(compile(code, str(script), "exec"), module.__dict__)  # noqa: S102


def main() -> None:
    script = Path(sys.argv[1]).resolve()
    sys.argv = [str(script)]
    with os.fdopen(os.dup(1), "w") as answers:
        log = os.open(script.parent / "out" / "log.txt", os.O_WRONLY | os.O_CREAT)
        os.dup2(log, 1)
        os.dup2(log, 2)

        def answer(ok: bool) -> None:
            answers.write(json.dumps({"ok": ok}) + "\n")
            answers.flush()

        import t4fig as t4
        import t4style

        try:
            code = json.loads(sys.stdin.readline())["code"]
            figure = t4.capture(lambda: _run(code, script))
        except BaseException:
            traceback.print_exc()
            answer(False)
            return
        t4.prepare(figure)
        answer(True)
        for line in sys.stdin:
            request = json.loads(line)
            os.ftruncate(log, 0)
            os.lseek(log, 0, os.SEEK_SET)
            child = os.fork()
            if child == 0:
                code = 1
                try:
                    changes = t4style.merged(t4.recorded(), request["style"])
                    t4.write(figure, changes, full=request["full"])
                    code = 0
                except BaseException:
                    traceback.print_exc()
                finally:
                    sys.stdout.flush()
                    sys.stderr.flush()
                    os._exit(code)
            _, status = os.waitpid(child, 0)
            answer(status == 0)


if __name__ == "__main__":
    main()
