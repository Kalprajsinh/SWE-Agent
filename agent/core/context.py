import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

WORKSPACE_ROOT = Path(__file__).parent.parent.parent / "workspace"


@dataclass
class RunContext:
    run_id: str
    workspace_root: Path
    repo_dir: Path
    github_pat: str
    sandbox: Optional[object] = field(default=None, repr=False)

    def safe_path(self, relative: str) -> Path:
        root = self.workspace_root.resolve()
        resolved = (root / relative).resolve()
        if not resolved.is_relative_to(root):
            raise ValueError(f"Path escape blocked: {relative!r}")
        return resolved


def create_run_context(github_pat: str, run_id: str = "", repo: str = "") -> RunContext:
    if not run_id:
        run_id = uuid.uuid4().hex[:8]

    workspace_root = WORKSPACE_ROOT
    workspace_root.mkdir(parents=True, exist_ok=True)
    if repo:
        repo_name = repo.replace("/", "_")
        repo_dir = workspace_root / repo_name
    else:
        repo_dir = workspace_root / "runs" / run_id / "repo"
        repo_dir.mkdir(parents=True, exist_ok=True)

    return RunContext(
        run_id=run_id,
        workspace_root=workspace_root,
        repo_dir=repo_dir,
        github_pat=github_pat,
    )
