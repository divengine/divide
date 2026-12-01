"""Git for a project (UI-independent): what changed, the history, the branches, and git's own commands.

The service is TurboFrame's (``turboframe.git``): divide runs the system's ``git`` for everything, reads what
it prints in its machine formats and lets git make every change, with its output line by line. git never
asks anything (its prompts are off, and on Linux and macOS it runs in a session of its own, so ssh cannot ask
on divide's screen); a cancelled or timed-out git ends with its whole process group.
"""

from __future__ import annotations

import turboframe.git
from turboframe.git import *  # noqa: F401,F403  (the service, re-exported: divide's code says divide.run.git)

__all__ = list(turboframe.git.__all__)
