import ast
import os
import re
import hashlib
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional


@dataclass
class SymbolInfo:
    file: str
    symbol: str
    start_line: int
    end_line: int
    type: str

    def to_dict(self):
        return asdict(self)


@dataclass
class CodeChunk:
    path: str
    start_line: int
    end_line: int
    kind: str
    symbol: Optional[str]
    content: str
    content_hash: str

    def to_dict(self):
        return asdict(self)


IGNORED_DIRS = {
    ".git", "node_modules", "__pycache__", ".chroma_db",
    "dist", "build", ".venv", ".pytest_cache", ".coverage",
}

INDEXABLE_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".json", ".toml", ".yaml", ".yml", ".md",
    ".html", ".css", ".sql", ".sh",
}

CONFIG_NAMES = {
    "requirements.txt", "package.json", "pyproject.toml",
    "dockerfile", "makefile", ".dockerignore", ".gitignore",
    "tsconfig.json", "docker-compose.yml", "docker-compose.yaml",
}


def parse_python_file(filepath: str, rel_path: str) -> List[SymbolInfo]:
    symbols = []
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            source = f.read()
            tree = ast.parse(source, filename=filepath)
    except Exception as e:
        return symbols

    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            symbols.append(SymbolInfo(
                file=rel_path,
                symbol=node.name,
                start_line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                type="class"
            ))
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append(SymbolInfo(
                        file=rel_path,
                        symbol=f"{node.name}.{child.name}",
                        start_line=child.lineno,
                        end_line=child.end_lineno or child.lineno,
                        type="method"
                    ))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            symbols.append(SymbolInfo(
                file=rel_path,
                symbol=node.name,
                start_line=node.lineno,
                end_line=node.end_lineno or node.lineno,
                type="function"
            ))

    return symbols


def parse_js_ts_file(filepath: str, rel_path: str) -> List[SymbolInfo]:
    symbols = []
    class_pattern = re.compile(r'(?:export\s+)?(?:default\s+)?class\s+([a-zA-Z0-9_]+)')
    func_pattern = re.compile(r'(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([a-zA-Z0-9_]+)\s*\(')
    arrow_pattern = re.compile(r'(?:export\s+)?(?:const|let|var)\s+([a-zA-Z0-9_]+)\s*=\s*(?:async\s+)?(?:\([^)]*\)|[a-zA-Z0-9_]+)\s*=>')
    route_pattern = re.compile(r'([a-zA-Z0-9_]+)\.(get|post|put|delete|patch|all|use)\s*\(')

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception:
        return symbols

    in_symbol = None
    bracket_count = 0

    for i, line in enumerate(lines):
        line_num = i + 1
        if in_symbol:
            bracket_count += line.count('{') - line.count('}')
            if bracket_count <= 0:
                symbols.append(SymbolInfo(
                    file=rel_path,
                    symbol=in_symbol["name"],
                    start_line=in_symbol["start"],
                    end_line=line_num,
                    type=in_symbol["type"]
                ))
                in_symbol = None
                bracket_count = 0
            continue

        class_match = class_pattern.search(line)
        func_match = func_pattern.search(line) or arrow_pattern.search(line)
        route_match = route_pattern.search(line)

        if class_match:
            in_symbol = {"name": class_match.group(1), "start": line_num, "type": "class"}
            bracket_count = line.count('{') - line.count('}')
            if bracket_count <= 0 and '{' in line:
                symbols.append(SymbolInfo(file=rel_path, symbol=in_symbol["name"], start_line=line_num, end_line=line_num, type="class"))
                in_symbol = None
                bracket_count = 0
        elif func_match:
            in_symbol = {"name": func_match.group(1), "start": line_num, "type": "function"}
            bracket_count = line.count('{') - line.count('}')
            if bracket_count <= 0 and '{' in line:
                symbols.append(SymbolInfo(file=rel_path, symbol=in_symbol["name"], start_line=line_num, end_line=line_num, type="function"))
                in_symbol = None
                bracket_count = 0
        elif route_match:
            in_symbol = {"name": f"{route_match.group(1)}.{route_match.group(2)}", "start": line_num, "type": "route"}
            bracket_count = line.count('{') - line.count('}')
            if bracket_count <= 0 and '{' in line:
                symbols.append(SymbolInfo(file=rel_path, symbol=in_symbol["name"], start_line=line_num, end_line=line_num, type="route"))
                in_symbol = None
                bracket_count = 0

    if in_symbol:
        symbols.append(SymbolInfo(
            file=rel_path,
            symbol=in_symbol["name"],
            start_line=in_symbol["start"],
            end_line=len(lines),
            type=in_symbol["type"]
        ))

    return symbols


def is_test_file(rel_path: str) -> bool:
    norm = rel_path.replace("\\", "/").lower()
    return (
        norm.startswith("tests/")
        or norm.startswith("test/")
        or "/tests/" in norm
        or "/test/" in norm
        or norm.endswith("_test.py")
        or norm.endswith("test_.py")
        or "test_" in norm
        or norm.endswith(".test.js")
        or norm.endswith(".spec.js")
        or norm.endswith(".test.ts")
        or norm.endswith(".spec.ts")
    )


def is_config_file(rel_path: str) -> bool:
    base = os.path.basename(rel_path).lower()
    return base in CONFIG_NAMES or base.endswith((".json", ".toml", ".yaml", ".yml"))


def chunk_file(filepath: str, rel_path: str) -> List[CodeChunk]:
    chunks: List[CodeChunk] = []
    if not os.path.isfile(filepath):
        return chunks

    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            lines = f.readlines()
    except Exception:
        return chunks

    if not lines:
        return chunks

    total_lines = len(lines)
    is_test = is_test_file(rel_path)
    is_config = is_config_file(rel_path)

    if rel_path.endswith(".py"):
        symbols = parse_python_file(filepath, rel_path)
        for sym in symbols:
            s_idx = max(0, sym.start_line - 1)
            e_idx = min(total_lines, sym.end_line)
            snippet = "".join(lines[s_idx:e_idx])
            kind = "test" if is_test else sym.type
            c_hash = hashlib.sha256(snippet.encode("utf-8")).hexdigest()
            chunks.append(CodeChunk(
                path=rel_path,
                start_line=sym.start_line,
                end_line=sym.end_line,
                kind=kind,
                symbol=sym.symbol,
                content=snippet,
                content_hash=c_hash,
            ))

    elif rel_path.endswith((".js", ".jsx", ".ts", ".tsx")):
        symbols = parse_js_ts_file(filepath, rel_path)
        for sym in symbols:
            s_idx = max(0, sym.start_line - 1)
            e_idx = min(total_lines, sym.end_line)
            snippet = "".join(lines[s_idx:e_idx])
            kind = "test" if is_test else sym.type
            c_hash = hashlib.sha256(snippet.encode("utf-8")).hexdigest()
            chunks.append(CodeChunk(
                path=rel_path,
                start_line=sym.start_line,
                end_line=sym.end_line,
                kind=kind,
                symbol=sym.symbol,
                content=snippet,
                content_hash=c_hash,
            ))

    if not chunks:
        kind = "test" if is_test else ("config" if is_config else ("doc" if rel_path.endswith(".md") else "code"))
        step = 60
        window_size = 80
        for start in range(1, total_lines + 1, step):
            end = min(total_lines, start + window_size - 1)
            snippet = "".join(lines[start - 1 : end])
            c_hash = hashlib.sha256(snippet.encode("utf-8")).hexdigest()
            base_name = os.path.basename(rel_path)
            chunks.append(CodeChunk(
                path=rel_path,
                start_line=start,
                end_line=end,
                kind=kind,
                symbol=f"{base_name}:{start}-{end}",
                content=snippet,
                content_hash=c_hash,
            ))
            if end >= total_lines:
                break

    return chunks


def find_all_indexable_files(repo_dir: str) -> List[str]:
    indexable_files = []
    base_path = Path(repo_dir)

    for root, dirs, files in os.walk(base_path):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

        for f in files:
            p = os.path.join(root, f)
            rel = os.path.relpath(p, repo_dir).replace("\\", "/")
            ext = os.path.splitext(f)[1].lower()
            fname_lower = f.lower()

            if ext in INDEXABLE_EXTENSIONS or fname_lower in CONFIG_NAMES:
                indexable_files.append(rel)

    return sorted(indexable_files)
