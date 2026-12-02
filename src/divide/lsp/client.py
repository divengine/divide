"""divide's language server session: TurboFrame's ``LspSession``, named divide.

The server runs in a process group of its own and ends with divide, its own
children (node, php workers) with it; its temporary directory is under the
user's cache (``divide/tmp``) and goes when it stops.
"""

from __future__ import annotations

from turboframe.lsp.session import (Location, LspSession, ServerDiagnostic, diagnostics_in,  # noqa: F401
                                    server_temp_dir, temp_root, uri_of)

from divide import __version__

__all__ = ["DivideSession", "Location", "LspSession", "ServerDiagnostic", "diagnostics_in", "server_temp_dir",
           "temp_root", "uri_of"]


class DivideSession(LspSession):
    CLIENT_NAME = "divide"  # what the server is told the client is
    CLIENT_VERSION = __version__
    APP_NAME = "divide"  # the folder of the servers' temporary directories, under the user's cache
