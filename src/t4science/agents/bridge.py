"""Link between a confined agent and the tools of the application. Standard library only.

The sandbox of the agent hides the project, so the tool server runs outside of it. This program is
started by the agent and copies its input and output to a Unix socket.
"""

import os
import socket
import sys
import threading


def main() -> None:
    """Copy standard input to the socket and the socket to standard output."""
    link = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    link.connect(sys.argv[1])

    def send() -> None:
        while data := os.read(0, 65536):
            link.sendall(data)
        link.shutdown(socket.SHUT_WR)

    threading.Thread(target=send, daemon=True).start()
    while data := link.recv(65536):
        view = memoryview(data)
        while view:
            view = view[os.write(1, view) :]


if __name__ == "__main__":
    main()
