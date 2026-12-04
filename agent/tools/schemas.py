TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "list_files",
            "description": "List files under a directory of the repo (ignores node_modules, .git, .chroma_db).",
            "parameters": {
                "type": "object",
                "properties": {
                    "directory": {
                        "type": "string",
                        "default": "",
                        "description": "Relative directory path in workspace (empty string for root)",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": (
                "Read a file with line numbers. Use start_line/end_line for large files. "
                "Returns total line count so you know if you saw the whole file."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path relative to workspace root",
                    },
                    "start_line": {
                        "type": "integer",
                        "default": 1,
                        "description": "1-based starting line number",
                    },
                    "end_line": {
                        "type": "integer",
                        "default": 400,
                        "description": "1-based ending line number",
                    },
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_file",
            "description": (
                "Replace old_str with new_str in an EXISTING file. "
                "old_str must match EXACTLY ONE place in the file (including whitespace). "
                "Use read_file first to confirm exact text."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path relative to workspace root",
                    },
                    "old_str": {
                        "type": "string",
                        "description": "Exact text to be replaced (must be unique in file)",
                    },
                    "new_str": {
                        "type": "string",
                        "description": "New text to substitute in place of old_str",
                    },
                },
                "required": ["file_path", "old_str", "new_str"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Create a NEW file. Fails if the file already exists. Use edit_file to modify.",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Path relative to workspace root",
                    },
                    "content": {
                        "type": "string",
                        "description": "Full file content to write",
                    },
                },
                "required": ["file_path", "content"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_command",
            "description": "Run a shell command in the repository workspace. Returns exit code and output.",
            "parameters": {
                "type": "object",
                "properties": {
                    "cmd": {
                        "type": "string",
                        "description": "Shell command to execute",
                    },
                    "repo_dir": {
                        "type": "string",
                        "default": "",
                        "description": "Relative subdirectory in workspace to run command in",
                    },
                    "timeout": {
                        "type": "integer",
                        "default": 300,
                        "description": "Execution timeout in seconds",
                    },
                },
                "required": ["cmd"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_diff",
            "description": "Show the current uncommitted git diff of the repository. Use it to review work before creating a PR.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo_dir": {
                        "type": "string",
                        "default": "",
                        "description": "Relative repo directory path within workspace",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_codebase",
            "description": "Semantic search for conceptual matches across the codebase.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "Repository directory name",
                    },
                    "query": {
                        "type": "string",
                        "description": "Semantic query describing the code you are looking for",
                    },
                },
                "required": ["repo", "query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_references",
            "description": "Exact text/symbol search across the repository (skips node_modules).",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "Repository directory name",
                    },
                    "symbol_name": {
                        "type": "string",
                        "description": "Symbol or identifier name to search for",
                    },
                },
                "required": ["repo", "symbol_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_repository_map",
            "description": "Get a structural map of files and symbols (classes and functions) in the repository.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "Repository directory name (e.g. 'owner_repo')",
                    }
                },
                "required": ["repo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_symbol",
            "description": "Retrieve the source code of a specific class or function instead of reading an entire file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "Repository directory name",
                    },
                    "file_path": {
                        "type": "string",
                        "description": "Path to file relative to repo root",
                    },
                    "symbol": {
                        "type": "string",
                        "description": "Name of the class or function",
                    },
                },
                "required": ["repo", "file_path", "symbol"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "clone_repo",
            "description": "Clone a GitHub repository into the workspace. If already cloned, pulls latest.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {
                        "type": "string",
                        "description": "GitHub username or org name",
                    },
                    "repo": {
                        "type": "string",
                        "description": "Repository name",
                    },
                },
                "required": ["owner", "repo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_issues",
            "description": "List GitHub issues for a repository (open, closed, or all).",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {
                        "type": "string",
                        "description": "GitHub owner or organization",
                    },
                    "repo": {
                        "type": "string",
                        "description": "Repository name",
                    },
                    "state": {
                        "type": "string",
                        "default": "open",
                        "description": "Issue state: 'open', 'closed', or 'all'",
                    },
                    "limit": {
                        "type": "integer",
                        "default": 20,
                        "description": "Maximum number of issues to return",
                    },
                },
                "required": ["owner", "repo"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_issue",
            "description": "Fetch full description and comments for a specific GitHub issue.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {
                        "type": "string",
                        "description": "GitHub owner or organization",
                    },
                    "repo": {
                        "type": "string",
                        "description": "Repository name",
                    },
                    "issue_number": {
                        "type": "integer",
                        "description": "GitHub issue number",
                    },
                },
                "required": ["owner", "repo", "issue_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_pr",
            "description": "Commit all changes, push a new branch, and open a Pull Request on GitHub.",
            "parameters": {
                "type": "object",
                "properties": {
                    "owner": {
                        "type": "string",
                        "description": "GitHub owner or organization",
                    },
                    "repo": {
                        "type": "string",
                        "description": "Repository name",
                    },
                    "branch_name": {
                        "type": "string",
                        "description": "New branch name (e.g. 'agent/add-feature')",
                    },
                    "commit_message": {
                        "type": "string",
                        "description": "Git commit message",
                    },
                    "pr_title": {
                        "type": "string",
                        "description": "Pull Request title",
                    },
                    "pr_body": {
                        "type": "string",
                        "default": "",
                        "description": "Pull Request description (optional)",
                    },
                    "issue_number": {
                        "type": "integer",
                        "description": "Optional GitHub issue number solved by this PR (auto-appends Closes #N)",
                    },
                },
                "required": ["owner", "repo", "branch_name", "commit_message", "pr_title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "index_codebase",
            "description": "Index the codebase into the Vector Database. Set force=True to rebuild stale index.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repo": {
                        "type": "string",
                        "description": "Repository directory name",
                    },
                    "force": {
                        "type": "boolean",
                        "default": False,
                        "description": "Whether to force re-indexing an already indexed repository",
                    },
                },
                "required": ["repo"],
            },
        },
    },
]
