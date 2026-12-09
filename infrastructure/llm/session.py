"""Role preparation shared by every adapter: context, Developer workspace, copy-back."""
from dataclasses import dataclass
from pathlib import Path

from infrastructure import workspace
from infrastructure.llm.context import load_context


@dataclass(frozen=True)
class Session:
    prompt: str
    context_text: str
    cwd: Path
    project: Path
    before: object
    isolated: bool

    def copy_back(self):
        """Apply allowed changes to the project; return the rejected paths."""
        if not self.isolated:
            return []
        return workspace.copy_back(self.cwd, self.project, self.before)


def prepare(role, stage, context, project, run_dir):
    """The Developer works in a copy without .git and tests; other roles in the project."""
    project = Path(project)
    cwd, before = project, None
    if role == "developer":
        cwd = Path(run_dir) / "workspace"
        before = workspace.copy_out(project, cwd)
        context = {**context, "project": str(cwd)}
    prompt = (f"Do the {stage} stage. Reply with one JSON object only, as "
              "reply_format in the stage context says.")
    return Session(prompt, load_context(role, stage, context, project), cwd, project, before,
                   role == "developer")
