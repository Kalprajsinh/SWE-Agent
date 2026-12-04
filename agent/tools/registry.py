from agent.tools.filesystem import list_files, read_file, write_file, edit_file
from agent.tools.git import clone_repo, git_diff
from agent.tools.shell import run_command
from agent.tools.github import create_pr, list_issues, get_issue
from agent.tools.code_search import (
    get_repository_map, get_symbol, find_references,
    search_codebase, index_codebase,
)

TOOLS = {
    "clone_repo": {
        "fn": clone_repo,
        "description": "Clone a GitHub repository into the local workspace. If already cloned, pulls latest.",
        "parameters": {
            "owner": "GitHub username or org name",
            "repo": "Repository name",
        },
    },
    "index_codebase": {
        "fn": index_codebase,
        "description": (
            "Index the codebase into the Vector Database for semantic search. "
            "Run once after cloning. Pass force=True to re-index a stale index."
        ),
        "parameters": {
            "repo": "Repository directory name (e.g. 'owner_repo')",
            "force": "Set to true to clear and rebuild an existing index (optional, default false)",
        },
    },
    "search_codebase": {
        "fn": search_codebase,
        "description": "Semantic search for conceptual matches (e.g. 'auth logic', 'database connection') across the codebase.",
        "parameters": {
            "repo": "Repository directory name",
            "query": "Semantic query describing the code you are looking for",
        },
    },
    "get_repository_map": {
        "fn": get_repository_map,
        "description": "Get a structural map of all files and symbols (classes/functions) in the repository.",
        "parameters": {
            "repo": "Repository directory name (e.g. 'owner_repo')",
        },
    },
    "get_symbol": {
        "fn": get_symbol,
        "description": "Retrieve the source code of a specific class or function instead of reading an entire file.",
        "parameters": {
            "repo": "Repository directory name",
            "file_path": "Path to the file relative to repo root",
            "symbol": "Name of the class or function",
        },
    },
    "find_references": {
        "fn": find_references,
        "description": "Find all usages of a specific function or class across the entire repository.",
        "parameters": {
            "repo": "Repository directory name",
            "symbol_name": "Name of the symbol to search for",
        },
    },
    "list_files": {
        "fn": list_files,
        "description": "List all files in a workspace directory recursively (skips node_modules, .git, etc.).",
        "parameters": {
            "directory": "Relative path within workspace (leave empty to list all)",
        },
    },
    "read_file": {
        "fn": read_file,
        "description": (
            "Read a file with line numbers. Use start_line/end_line to page through large files. "
            "Returns total line count so you know if the file was fully shown."
        ),
        "parameters": {
            "file_path": "Path relative to workspace root",
            "start_line": "First line to read (default: 1)",
            "end_line": "Last line to read (default: 400). Call again with start_line=N+1 for more.",
        },
    },
    "edit_file": {
        "fn": edit_file,
        "description": (
            "Replace old_str with new_str in an EXISTING file. "
            "old_str must match EXACTLY ONE location — whitespace and indentation must be exact. "
            "Use read_file first to confirm the exact text. "
            "Use write_file to create new files."
        ),
        "parameters": {
            "file_path": "Path relative to workspace root",
            "old_str": "The exact string to replace (must be unique in the file)",
            "new_str": "The replacement string",
        },
    },
    "write_file": {
        "fn": write_file,
        "description": (
            "Create a NEW file with given content. "
            "Fails if the file already exists — use edit_file to modify existing files."
        ),
        "parameters": {
            "file_path": "Path relative to workspace root",
            "content": "Full file content to write",
        },
    },
    "run_command": {
        "fn": run_command,
        "description": "Run a shell command in a workspace directory (for tests, install, build, etc.).",
        "parameters": {
            "cmd": "Shell command to run",
            "repo_dir": "Relative path within workspace (e.g. 'owner_repo')",
            "timeout": "Timeout in seconds (default: 300)",
        },
    },
    "git_diff": {
        "fn": git_diff,
        "description": "Show the current uncommitted diff of a repo. Use this to review your own changes before creating a PR.",
        "parameters": {
            "repo_dir": "Relative path within workspace (e.g. 'owner_repo')",
        },
    },
    "list_issues": {
        "fn": list_issues,
        "description": "List GitHub issues for a repository (open, closed, or all).",
        "parameters": {
            "owner": "GitHub owner/org",
            "repo": "Repository name",
            "state": "Issue state: 'open', 'closed', or 'all' (optional, default 'open')",
            "limit": "Maximum issues to return (optional, default 20)",
        },
    },
    "get_issue": {
        "fn": get_issue,
        "description": "Fetch full details and comments for a specific GitHub issue number.",
        "parameters": {
            "owner": "GitHub owner/org",
            "repo": "Repository name",
            "issue_number": "GitHub issue number (integer)",
        },
    },
    "create_pr": {
        "fn": create_pr,
        "description": "Commit all changes, push a new branch, and open a Pull Request on GitHub.",
        "parameters": {
            "owner": "GitHub owner/org",
            "repo": "Repository name",
            "branch_name": "New branch name (e.g. 'agent/add-loading-spinner')",
            "commit_message": "Git commit message",
            "pr_title": "Pull Request title",
            "pr_body": "Pull Request description (optional)",
            "issue_number": "Optional GitHub issue number solved by this PR (adds 'Closes #N')",
        },
    },
}
