"use client";

import { useEffect, useRef, useState } from "react";
import { api, API_BASE, ChatSession, Repo, User } from "../lib/api";
import { GithubIcon } from "../components/GithubIcon";
import {
    RotateCw,
    Search,
    ExternalLink,
    Loader2,
    AlertCircle,
    FolderGit2,
    MessageSquare,
    Sparkles,
    Bot,
    LogOut,
    Send,
    Plus,
    Trash2,
    X,
    Lock,
    Star,
    CheckCircle2,
    Terminal,
} from "lucide-react";

interface ChatMessage {
    id: string;
    role: "user" | "assistant" | "tool_call" | "tool_result" | "error";
    content?: string;
    toolName?: string;
    toolArgs?: any;
    toolResult?: string;
    prUrl?: string;
}

const LANG_COLORS: Record<string, string> = {
    JavaScript: "#f1e05a",
    TypeScript: "#3178c6",
    Python: "#3572A5",
    HTML: "#e34c26",
    CSS: "#563d7c",
    Go: "#00ADD8",
    Rust: "#dea584",
    Java: "#b07219",
    Ruby: "#701516",
    PHP: "#4F5D95",
    default: "#8b8b8b",
};

const SUGGESTIONS = [
    {
        icon: "📊",
        label: "Analyse coverage",
        prompt: "Analyse the repository and show me the current test coverage.",
    },
    {
        icon: "🧪",
        label: "Write unit tests & PR",
        prompt:
            "Clone the repository, identify untested files, and write unit tests for them. Then create a PR.",
    },
    {
        icon: "🔍",
        label: "Find untested code",
        prompt: "Find functions with no tests and write a comprehensive test suite for them.",
    },
    {
        icon: "📁",
        label: "Explore repository",
        prompt: "List all files in the repository and summarize their structure.",
    },
];

function timeAgo(ts: number) {
    const diff = Math.floor((Date.now() - ts) / 1000);
    if (diff < 60) return "just now";
    if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
    if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
    return `${Math.floor(diff / 86400)}d ago`;
}

let msgIdCounter = 0;
function nextMsgId(prefix: string): string {
    msgIdCounter += 1;
    return `${prefix}_${Date.now()}_${msgIdCounter}`;
}

export default function ChatbotPage() {
    const [user, setUser] = useState<User | null>(null);
    const [authLoading, setAuthLoading] = useState(true);
    const [pat, setPat] = useState("");
    const [loginError, setLoginError] = useState<string | null>(null);
    const [loginLoading, setLoginLoading] = useState(false);

    const [repos, setRepos] = useState<Repo[]>([]);
    const [reposLoading, setReposLoading] = useState(false);
    const [repoSearch, setRepoSearch] = useState("");
    const [selectedRepo, setSelectedRepo] = useState<Repo | null>(null);
    const [activeTab, setActiveTab] = useState<"repos" | "chats">("repos");

    const [sessions, setSessions] = useState<ChatSession[]>([]);
    const [sessionsLoading, setSessionsLoading] = useState(false);
    const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);

    const [messages, setMessages] = useState<ChatMessage[]>([]);
    const [input, setInput] = useState("");
    const [streaming, setStreaming] = useState(false);
    const [llmStatus, setLlmStatus] = useState<{
        online: boolean;
        model: string;
        provider: string;
    }>({
        online: false,
        model: "Checking LLM...",
        provider: "",
    });

    const chatAreaRef = useRef<HTMLDivElement>(null);
    const textareaRef = useRef<HTMLTextAreaElement>(null);

    const scrollToBottom = () => {
        if (chatAreaRef.current) {
            chatAreaRef.current.scrollTop = chatAreaRef.current.scrollHeight;
        }
    };

    useEffect(() => {
        scrollToBottom();
    }, [messages, streaming]);

    useEffect(() => {
        checkAuth();
        checkHealth();
    }, []);

    const checkAuth = async () => {
        setAuthLoading(true);
        try {
            const res = await api.getAuthStatus();
            if (res.authenticated && res.user) {
                setUser(res.user);
                loadRepos();
            } else {
                setUser(null);
            }
        } catch {
            setUser(null);
        } finally {
            setAuthLoading(false);
        }
    };

    const checkHealth = async () => {
        try {
            const h = await api.getHealth();
            setLlmStatus({
                online: !!h.llm_available,
                model: h.model || "Unknown model",
                provider: h.provider || "LLM",
            });
        } catch {
            setLlmStatus({
                online: false,
                model: "LLM offline",
                provider: "",
            });
        }
    };

    const loadRepos = async () => {
        setReposLoading(true);
        try {
            const data = await api.getRepos();
            setRepos(data);
        } catch {
            setRepos([]);
        } finally {
            setReposLoading(false);
        }
    };

    const loadSessions = async () => {
        setSessionsLoading(true);
        try {
            const data = await api.getChatSessions();
            setSessions(data.sessions || []);
        } catch {
            setSessions([]);
        } finally {
            setSessionsLoading(false);
        }
    };

    const handleTabSwitch = (tab: "repos" | "chats") => {
        setActiveTab(tab);
        if (tab === "chats") {
            loadSessions();
        }
    };

    const handlePatLogin = async (e: React.FormEvent) => {
        e.preventDefault();
        if (!pat.trim()) {
            setLoginError("Please enter your GitHub Personal Access Token.");
            return;
        }
        setLoginLoading(true);
        setLoginError(null);
        try {
            const res = await api.patLogin(pat.trim());
            if (res.ok && res.user) {
                setUser(res.user);
                loadRepos();
            } else {
                setLoginError("Login failed. Check your token and try again.");
            }
        } catch (err: any) {
            setLoginError(err?.message || "Failed to authenticate.");
        } finally {
            setLoginLoading(false);
        }
    };

    const handleOAuthLogin = () => {
        window.location.href = `${API_BASE}/auth/login`;
    };

    const handleLogout = async () => {
        try {
            await api.logout();
        } catch {
        }
        setUser(null);
        setSelectedRepo(null);
        setMessages([]);
        setCurrentSessionId(null);
    };

    const startNewChat = () => {
        setCurrentSessionId(null);
        setMessages([]);
        setInput("");
        if (textareaRef.current) {
            textareaRef.current.style.height = "auto";
        }
    };

    const loadSession = async (sessionId: string) => {
        setCurrentSessionId(sessionId);
        try {
            const data = await api.getChatSessionHistory(sessionId);
            const converted: ChatMessage[] = (data.history || []).map((m, idx) => ({
                id: `hist_${idx}`,
                role: m.role as "user" | "assistant",
                content: (m.content || "").replace(/<TOOL_CALL>[\s\S]*?<\/TOOL_CALL>/g, "").trim(),
            }));
            setMessages(converted);
        } catch {
            setMessages([
                {
                    id: nextMsgId("err"),
                    role: "error",
                    content: "Failed to load conversation history.",
                },
            ]);
        }
    };

    const deleteSession = async (e: React.MouseEvent, sessionId: string, title: string) => {
        e.stopPropagation();
        if (!confirm(`Delete conversation "${title}"?`)) return;
        try {
            await api.deleteChatSession(sessionId);
            if (currentSessionId === sessionId) {
                startNewChat();
            }
            loadSessions();
        } catch {
        }
    };

    const handleTextareaInput = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
        setInput(e.target.value);
        e.target.style.height = "auto";
        e.target.style.height = `${Math.min(e.target.scrollHeight, 180)}px`;
    };

    const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
        if (e.key === "Enter" && !e.shiftKey) {
            e.preventDefault();
            sendMessage();
        }
    };

    const sendMessage = async (overridePrompt?: string) => {
        const text = (overridePrompt ?? input).trim();
        if (!text || streaming) return;

        const userMsgId = nextMsgId("user");
        setMessages((prev) => [...prev, { id: userMsgId, role: "user", content: text }]);
        setInput("");
        if (textareaRef.current) {
            textareaRef.current.style.height = "auto";
        }

        setStreaming(true);

        let activeAssistantId = nextMsgId("asst");
        let accumulatedText = "";

        try {
            const res = await fetch(`${API_BASE}/chat`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "include",
                body: JSON.stringify({
                    message: text,
                    repo: selectedRepo?.full_name || "",
                    session_id: currentSessionId || "",
                }),
            });

            if (!res.ok) {
                const errJson = await res.json().catch(() => ({ detail: "Unknown error" }));
                setMessages((prev) => [
                    ...prev,
                    {
                        id: nextMsgId("err"),
                        role: "error",
                        content: errJson.detail || res.statusText,
                    },
                ]);
                return;
            }

            if (!res.body) return;

            const reader = res.body.getReader();
            const decoder = new TextDecoder();
            let buffer = "";

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;

                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n");
                buffer = lines.pop() || "";

                for (const line of lines) {
                    if (!line.startsWith("data: ")) continue;
                    const payloadStr = line.slice(6).trim();
                    if (payloadStr === "[DONE]") continue;

                    let ev: any;
                    try {
                        ev = JSON.parse(payloadStr);
                    } catch {
                        continue;
                    }

                    if (ev.type === "session_created") {
                        setCurrentSessionId(ev.data);
                        loadSessions();
                    } else if (ev.type === "token") {
                        accumulatedText += ev.data;
                        const display = accumulatedText.replace(/<TOOL_CALL>[\s\S]*?<\/TOOL_CALL>/g, "").trim();

                        setMessages((prev) => {
                            const exists = prev.find((m) => m.id === activeAssistantId);
                            if (exists) {
                                return prev.map((m) =>
                                    m.id === activeAssistantId ? { ...m, content: display } : m
                                );
                            } else {
                                return [
                                    ...prev,
                                    {
                                        id: activeAssistantId,
                                        role: "assistant",
                                        content: display,
                                    },
                                ];
                            }
                        });
                    } else if (ev.type === "tool_call") {
                        activeAssistantId = nextMsgId("asst");
                        accumulatedText = "";
                        setMessages((prev) => [
                            ...prev,
                            {
                                id: nextMsgId("tool_call"),
                                role: "tool_call",
                                toolName: ev.data?.tool || "tool",
                                toolArgs: ev.data?.args || {},
                            },
                        ]);
                    } else if (ev.type === "tool_result") {
                        const rawContent = String(ev.data || "");
                        let prFound: string | undefined = undefined;
                        if (rawContent.includes("github.com/") && rawContent.includes("pull")) {
                            const match = rawContent.match(/https:\/\/github\.com\/[^\s]+\/pull\/\d+/);
                            if (match) prFound = match[0];
                        }

                        setMessages((prev) => [
                            ...prev,
                            {
                                id: nextMsgId("tool_res"),
                                role: "tool_result",
                                toolResult: rawContent,
                                prUrl: prFound,
                            },
                        ]);
                    } else if (ev.type === "error") {
                        setMessages((prev) => [
                            ...prev,
                            {
                                id: nextMsgId("err"),
                                role: "error",
                                content: ev.data,
                            },
                        ]);
                    }
                }
            }
        } catch (err: any) {
            setMessages((prev) => [
                ...prev,
                {
                    id: nextMsgId("err"),
                    role: "error",
                    content: `Connection error: ${err?.message || err}`,
                },
            ]);
        } finally {
            setStreaming(false);
            checkHealth();
        }
    };

    const filteredRepos = repos.filter((r) => {
        const q = repoSearch.toLowerCase();
        return r.name.toLowerCase().includes(q) || r.full_name.toLowerCase().includes(q);
    });

    if (authLoading) {
        return (
            <div className="h-screen w-screen bg-[#0a0e1a] text-[#e2e8f0] flex flex-col items-center justify-center gap-3">
                <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] flex items-center justify-center text-2xl shadow-lg shadow-[#6c63ff]/20">
                    🤖
                </div>
                <div className="flex items-center gap-2 text-sm text-[#94a3b8]">
                    <Loader2 className="h-4 w-4 animate-spin text-[#a78bfa]" />
                    <span>Connecting to Coverage Agent...</span>
                </div>
            </div>
        );
    }

    if (!user) {
        return (
            <div className="relative min-h-screen h-screen w-screen overflow-hidden bg-[#0a0e1a] text-[#e2e8f0] flex items-center justify-center p-4">
                <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_80%_50%_at_20%_20%,rgba(108,99,255,0.12)_0%,transparent_60%),radial-gradient(ellipse_60%_40%_at_80%_80%,rgba(167,139,250,0.08)_0%,transparent_60%)]" />

                <div className="relative z-10 w-full max-w-[420px] rounded-3xl border border-white/14 bg-white/[0.04] p-10 sm:p-12 text-center backdrop-blur-xl shadow-2xl shadow-black/60 shadow-[#6c63ff]/15">
                    <div className="mx-auto mb-6 flex h-16 w-16 items-center justify-center rounded-[18px] bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] text-3xl shadow-lg shadow-[#6c63ff]/40">
                        🤖
                    </div>

                    <h1 className="text-2xl font-bold tracking-tight text-white mb-2">Coverage Agent</h1>
                    <p className="text-sm text-[#94a3b8] leading-relaxed mb-8">
                        AI-powered assistant that analyses your repositories and writes tests to improve coverage — automatically.
                    </p>

                    <button
                        type="button"
                        onClick={handleOAuthLogin}
                        className="w-full flex items-center justify-center gap-2.5 rounded-xl bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-[#6c63ff]/35 transition hover:shadow-xl hover:shadow-[#6c63ff]/50 active:scale-[0.99]"
                    >
                        <GithubIcon className="h-4 w-4" />
                        <span>Continue with GitHub</span>
                    </button>

                    <div className="my-6 flex items-center gap-3 text-xs text-[#64748b]">
                        <div className="h-px flex-1 bg-white/[0.08]" />
                        <span>or</span>
                        <div className="h-px flex-1 bg-white/[0.08]" />
                    </div>

                    <form onSubmit={handlePatLogin} className="space-y-3">
                        <input
                            type="password"
                            value={pat}
                            onChange={(e) => setPat(e.target.value)}
                            placeholder="Paste your GitHub Personal Access Token (PAT)"
                            className="w-full rounded-xl border border-white/14 bg-[#151d30] px-3.5 py-2.5 font-mono text-xs text-[#e2e8f0] placeholder:text-[#64748b] focus:border-[#6c63ff] focus:outline-none transition"
                        />
                        <button
                            type="submit"
                            disabled={loginLoading}
                            className="w-full flex items-center justify-center gap-2 rounded-xl border border-white/14 bg-white/[0.07] px-5 py-2.5 text-sm font-semibold text-[#e2e8f0] transition hover:border-[#6c63ff] hover:bg-white/10 disabled:opacity-50"
                        >
                            {loginLoading ? (
                                <>
                                    <Loader2 className="h-4 w-4 animate-spin text-[#a78bfa]" />
                                    <span>Verifying...</span>
                                </>
                            ) : (
                                <span>🔑 Login with PAT</span>
                            )}
                        </button>
                    </form>

                    {loginError && (
                        <div className="mt-4 rounded-xl border border-red-500/25 bg-red-500/10 p-3 text-xs text-red-400 text-left">
                            ⚠️ {loginError}
                        </div>
                    )}
                </div>
            </div>
        );
    }

    return (
        <div className="relative h-screen w-screen overflow-hidden bg-[#0a0e1a] text-[#e2e8f0] flex flex-row">
            <div className="pointer-events-none fixed inset-0 bg-[radial-gradient(ellipse_80%_50%_at_20%_20%,rgba(108,99,255,0.12)_0%,transparent_60%),radial-gradient(ellipse_60%_40%_at_80%_80%,rgba(167,139,250,0.08)_0%,transparent_60%)]" />

            <aside className="relative z-10 w-[300px] min-w-[260px] h-full flex flex-col bg-[#0f1524] border-r border-white/[0.08]">
                <div className="px-4 py-3.5 border-b border-white/[0.08] flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-[9px] bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] flex items-center justify-center text-sm shadow-md shadow-[#6c63ff]/30">
                        🤖
                    </div>
                    <div>
                        <div className="text-sm font-bold tracking-tight text-white">Coverage Agent</div>
                        <div className="text-[11px] text-[#64748b]">AI Test Writer</div>
                    </div>
                </div>

                <div className="mx-3.5 my-3 p-2.5 rounded-lg border border-white/[0.08] bg-white/[0.04] flex items-center gap-2.5">
                    <div className="h-8 w-8 rounded-full overflow-hidden bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] flex-shrink-0">
                        {user.avatar_url ? (
                            <img src={user.avatar_url} alt={user.login} className="h-full w-full object-cover" />
                        ) : (
                            <div className="h-full w-full flex items-center justify-center text-xs font-bold text-white">
                                {user.login[0]?.toUpperCase()}
                            </div>
                        )}
                    </div>
                    <div className="flex-1 overflow-hidden">
                        <div className="text-xs font-semibold text-[#e2e8f0] truncate">{user.name || user.login}</div>
                        <div className="text-[11px] text-[#64748b] truncate">@{user.login}</div>
                    </div>
                    <button
                        onClick={handleLogout}
                        title="Logout"
                        className="text-base text-[#64748b] hover:text-[#f87171] transition px-1"
                    >
                        ×
                    </button>
                </div>

                <div className="flex border-b border-white/[0.08]">
                    <button
                        type="button"
                        onClick={() => handleTabSwitch("repos")}
                        className={`flex-1 py-2.5 text-xs font-semibold tracking-wider transition border-b-2 ${activeTab === "repos"
                                ? "text-[#a78bfa] border-[#a78bfa]"
                                : "text-[#64748b] border-transparent hover:text-[#94a3b8]"
                            }`}
                    >
                        📁 Repos
                    </button>
                    <button
                        type="button"
                        onClick={() => handleTabSwitch("chats")}
                        className={`flex-1 py-2.5 text-xs font-semibold tracking-wider transition border-b-2 ${activeTab === "chats"
                                ? "text-[#a78bfa] border-[#a78bfa]"
                                : "text-[#64748b] border-transparent hover:text-[#94a3b8]"
                            }`}
                    >
                        💬 Chats
                    </button>
                </div>

                {activeTab === "repos" && (
                    <div className="flex-1 flex flex-col overflow-hidden">
                        <div className="px-3.5 pt-3 pb-2 flex items-center justify-between text-[11px] font-semibold text-[#64748b] uppercase tracking-wider">
                            <span>Repositories</span>
                            <button
                                onClick={loadRepos}
                                title="Refresh repos"
                                className="text-[#64748b] hover:text-[#a78bfa] transition"
                            >
                                <RotateCw className={`h-3.5 w-3.5 ${reposLoading ? "animate-spin" : ""}`} />
                            </button>
                        </div>

                        <div className="px-3 mb-2">
                            <div className="relative">
                                <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-[#64748b]" />
                                <input
                                    type="text"
                                    value={repoSearch}
                                    onChange={(e) => setRepoSearch(e.target.value)}
                                    placeholder="Filter repositories..."
                                    className="w-full rounded-lg border border-white/[0.08] bg-[#151d30] pl-8 pr-3 py-1.5 text-xs text-[#e2e8f0] placeholder:text-[#64748b] focus:border-[#6c63ff] focus:outline-none"
                                />
                            </div>
                        </div>

                        <div className="flex-1 overflow-y-auto px-2 space-y-0.5">
                            {reposLoading && repos.length === 0 ? (
                                <div className="py-8 text-center text-xs text-[#64748b]">
                                    <Loader2 className="h-4 w-4 animate-spin mx-auto mb-2 text-[#a78bfa]" />
                                    Loading repositories...
                                </div>
                            ) : filteredRepos.length === 0 ? (
                                <div className="py-8 text-center text-xs text-[#64748b]">No repositories found.</div>
                            ) : (
                                filteredRepos.map((repo) => {
                                    const isSelected = selectedRepo?.full_name === repo.full_name;
                                    const langColor = LANG_COLORS[repo.language] || LANG_COLORS.default;
                                    return (
                                        <div
                                            key={repo.id}
                                            onClick={() => setSelectedRepo(repo)}
                                            className={`p-2.5 rounded-lg cursor-pointer transition border ${isSelected
                                                    ? "bg-[#6c63ff]/15 border-[#6c63ff]/30 text-white"
                                                    : "border-transparent hover:bg-white/[0.07] text-[#e2e8f0]"
                                                }`}
                                        >
                                            <div className="text-xs font-semibold truncate">{repo.name}</div>
                                            <div className="mt-1 flex items-center gap-2 text-[11px] text-[#64748b]">
                                                <span className="h-2 w-2 rounded-full flex-shrink-0" style={{ backgroundColor: langColor }} />
                                                <span>{repo.language || "Code"}</span>
                                                {repo.private && <Lock className="h-2.5 w-2.5 text-[#64748b]" />}
                                                {repo.stars > 0 && (
                                                    <span className="flex items-center gap-0.5 text-amber-400">
                                                        <Star className="h-2.5 w-2.5 fill-current" />
                                                        {repo.stars}
                                                    </span>
                                                )}
                                            </div>
                                        </div>
                                    );
                                })
                            )}
                        </div>
                    </div>
                )}

                {activeTab === "chats" && (
                    <div className="flex-1 flex flex-col overflow-hidden">
                        <button
                            onClick={startNewChat}
                            className="mx-3 mt-3 mb-2 px-3.5 py-2 rounded-lg bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] text-xs font-semibold text-white shadow-md shadow-[#6c63ff]/20 flex items-center gap-2 transition hover:opacity-90 active:scale-[0.98]"
                        >
                            <Plus className="h-3.5 w-3.5" />
                            <span>✦ New Chat</span>
                        </button>

                        <div className="flex-1 overflow-y-auto px-2 space-y-0.5">
                            {sessionsLoading && sessions.length === 0 ? (
                                <div className="py-8 text-center text-xs text-[#64748b]">
                                    <Loader2 className="h-4 w-4 animate-spin mx-auto mb-2 text-[#a78bfa]" />
                                    Loading conversations...
                                </div>
                            ) : sessions.length === 0 ? (
                                <div className="py-8 text-center text-xs text-[#64748b]">No conversations yet.</div>
                            ) : (
                                sessions.map((s) => {
                                    const isActive = currentSessionId === s.session_id;
                                    return (
                                        <div
                                            key={s.session_id}
                                            onClick={() => loadSession(s.session_id)}
                                            className={`group p-2.5 rounded-lg cursor-pointer transition border flex items-center gap-2.5 ${isActive
                                                    ? "bg-[#6c63ff]/15 border-[#6c63ff]/30 text-white"
                                                    : "border-transparent hover:bg-white/[0.07] text-[#e2e8f0]"
                                                }`}
                                        >
                                            <MessageSquare className="h-3.5 w-3.5 text-[#a78bfa] flex-shrink-0" />
                                            <div className="flex-1 overflow-hidden">
                                                <div className="text-xs font-medium truncate">{s.title || "Untitled"}</div>
                                                {s.created_at && (
                                                    <div className="text-[10px] text-[#64748b]">{timeAgo(s.created_at * 1000)}</div>
                                                )}
                                            </div>
                                            <button
                                                onClick={(e) => deleteSession(e, s.session_id, s.title)}
                                                title="Delete session"
                                                className="opacity-0 group-hover:opacity-100 p-1 text-[#64748b] hover:text-[#f87171] transition"
                                            >
                                                <Trash2 className="h-3.5 w-3.5" />
                                            </button>
                                        </div>
                                    );
                                })
                            )}
                        </div>
                    </div>
                )}
            </aside>

            <div className="relative z-10 flex-1 flex flex-col h-full overflow-hidden bg-[#0a0e1a]">
                <div className="px-5 py-3.5 border-b border-white/[0.08] bg-[#0f1524] flex items-center justify-between">
                    <div>
                        {selectedRepo ? (
                            <div className="flex items-center gap-2">
                                <span className="rounded-full border border-[#6c63ff]/30 bg-[#6c63ff]/15 px-3 py-1 font-mono text-xs font-semibold text-[#a78bfa] flex items-center gap-2">
                                    <span>{selectedRepo.full_name}</span>
                                    <button
                                        onClick={() => setSelectedRepo(null)}
                                        title="Deselect repo"
                                        className="hover:text-white transition"
                                    >
                                        ×
                                    </button>
                                </span>
                            </div>
                        ) : (
                            <span className="text-xs text-[#64748b]">← Select a repository to begin</span>
                        )}
                    </div>

                    <div className="flex items-center gap-2 text-xs">
                        <span
                            className={`h-2 w-2 rounded-full ${llmStatus.online ? "bg-[#34d399] shadow-[0_0_6px_rgba(52,211,153,0.6)]" : "bg-[#f87171]"
                                }`}
                        />
                        <span className="text-[#94a3b8] font-mono text-[11px]">{llmStatus.model}</span>
                    </div>
                </div>

                <div ref={chatAreaRef} className="flex-1 overflow-y-auto p-6 flex flex-col gap-5">
                    {messages.length === 0 ? (
                        <div className="my-auto flex flex-col items-center justify-center text-center p-6 max-w-xl mx-auto">
                            <div className="text-5xl mb-4 animate-float">🔬</div>
                            <h2 className="text-xl font-bold text-white mb-2">Ready to improve coverage</h2>
                            <p className="text-sm text-[#94a3b8] leading-relaxed mb-6">
                                Select a repository from the sidebar, then describe what you'd like the agent to do — or try one of the
                                suggestions below.
                            </p>
                            <div className="flex flex-wrap gap-2 justify-center">
                                {SUGGESTIONS.map((item, i) => (
                                    <button
                                        key={i}
                                        onClick={() => sendMessage(item.prompt)}
                                        className="rounded-full border border-white/14 bg-white/[0.07] px-3.5 py-1.5 text-xs text-[#94a3b8] transition hover:border-[#6c63ff]/40 hover:bg-[#6c63ff]/15 hover:text-white flex items-center gap-1.5"
                                    >
                                        <span>{item.icon}</span>
                                        <span>{item.label}</span>
                                    </button>
                                ))}
                            </div>
                        </div>
                    ) : (
                        messages.map((msg) => {
                            if (msg.role === "user") {
                                return (
                                    <div key={msg.id} className="flex gap-3 flex-row-reverse">
                                        <div className="h-8 w-8 rounded-full overflow-hidden bg-gradient-to-br from-[#1e293b] to-[#334155] flex-shrink-0 flex items-center justify-center text-xs font-bold text-white">
                                            {user?.avatar_url ? (
                                                <img src={user.avatar_url} alt="User" className="h-full w-full object-cover" />
                                            ) : (
                                                user?.login[0]?.toUpperCase() || "U"
                                            )}
                                        </div>
                                        <div className="max-w-[75%] flex flex-col items-end">
                                            <div className="rounded-2xl rounded-tr-sm bg-gradient-to-br from-[#6c63ff] to-[#6c63ff]/85 px-4 py-3 text-sm text-white shadow-md leading-relaxed whitespace-pre-wrap">
                                                {msg.content}
                                            </div>
                                        </div>
                                    </div>
                                );
                            }

                            if (msg.role === "assistant") {
                                return (
                                    <div key={msg.id} className="flex gap-3">
                                        <div className="h-8 w-8 rounded-full bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] flex-shrink-0 flex items-center justify-center text-sm shadow-md shadow-[#6c63ff]/20">
                                            🤖
                                        </div>
                                        <div className="max-w-[80%] flex flex-col items-start gap-2">
                                            <div className="rounded-2xl rounded-tl-sm border border-white/[0.08] bg-white/[0.07] px-4 py-3 text-sm text-[#e2e8f0] leading-relaxed whitespace-pre-wrap">
                                                {msg.content}
                                            </div>
                                        </div>
                                    </div>
                                );
                            }

                            if (msg.role === "tool_call") {
                                return (
                                    <div
                                        key={msg.id}
                                        className="rounded-lg border border-white/14 border-l-[3px] border-l-[#6c63ff] bg-[#151d30] p-3 text-xs flex items-start gap-2.5"
                                    >
                                        <span className="text-base flex-shrink-0">⚙️</span>
                                        <div className="flex-1 overflow-hidden">
                                            <div className="font-mono font-semibold text-[#a78bfa] mb-1">
                                                → {msg.toolName}()
                                            </div>
                                            <pre className="font-mono text-[11px] text-[#94a3b8] overflow-x-auto max-h-32">
                                                {JSON.stringify(msg.toolArgs, null, 2)}
                                            </pre>
                                        </div>
                                    </div>
                                );
                            }

                            if (msg.role === "tool_result") {
                                return (
                                    <div key={msg.id} className="space-y-2">
                                        <div className="rounded-lg border border-white/14 border-l-[3px] border-l-[#34d399] bg-[#151d30] p-3 text-xs flex items-start gap-2.5">
                                            <span className="text-base flex-shrink-0">✅</span>
                                            <div className="flex-1 overflow-hidden">
                                                <div className="font-mono font-semibold text-[#34d399] mb-1">← result</div>
                                                <pre className="font-mono text-[11px] text-[#94a3b8] overflow-x-auto max-h-36 whitespace-pre-wrap">
                                                    {msg.toolResult}
                                                </pre>
                                            </div>
                                        </div>

                                        {msg.prUrl && (
                                            <div className="rounded-xl border border-emerald-500/30 bg-emerald-950/40 p-3.5 flex items-center justify-between gap-3 text-xs text-emerald-300">
                                                <div className="flex items-center gap-2">
                                                    <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                                                    <span>Pull Request successfully opened!</span>
                                                </div>
                                                <a
                                                    href={msg.prUrl}
                                                    target="_blank"
                                                    rel="noopener noreferrer"
                                                    className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 transition"
                                                >
                                                    <span>View on GitHub</span>
                                                    <ExternalLink className="h-3 w-3" />
                                                </a>
                                            </div>
                                        )}
                                    </div>
                                );
                            }

                            if (msg.role === "error") {
                                return (
                                    <div
                                        key={msg.id}
                                        className="rounded-lg border border-red-500/30 bg-red-950/40 p-3 text-xs text-red-300 flex items-center gap-2"
                                    >
                                        <AlertCircle className="h-4 w-4 text-red-400 flex-shrink-0" />
                                        <span>{msg.content}</span>
                                    </div>
                                );
                            }

                            return null;
                        })
                    )}

                    {streaming && (
                        <div className="flex gap-3 items-center">
                            <div className="h-8 w-8 rounded-full bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] flex items-center justify-center text-sm shadow-md">
                                🤖
                            </div>
                            <div className="rounded-2xl rounded-tl-sm border border-white/[0.08] bg-white/[0.07] px-4 py-3 flex items-center gap-1.5">
                                <span className="h-1.5 w-1.5 rounded-full bg-[#94a3b8] animate-typing-1" />
                                <span className="h-1.5 w-1.5 rounded-full bg-[#94a3b8] animate-typing-2" />
                                <span className="h-1.5 w-1.5 rounded-full bg-[#94a3b8] animate-typing-3" />
                            </div>
                        </div>
                    )}
                </div>

                <div className="p-4 sm:p-5 border-t border-white/[0.08] bg-[#0f1524]">
                    <div className="flex items-end gap-2.5 rounded-2xl border border-white/14 bg-[#151d30] px-4 py-2.5 focus-within:border-[#6c63ff] focus-within:ring-2 focus-within:ring-[#6c63ff]/20 transition">
                        <textarea
                            ref={textareaRef}
                            rows={1}
                            value={input}
                            onChange={handleTextareaInput}
                            onKeyDown={handleKeyDown}
                            placeholder="Ask the agent to clone, analyse, write tests, create a PR…"
                            className="flex-1 bg-transparent text-sm text-[#e2e8f0] placeholder:text-[#64748b] focus:outline-none resize-none leading-relaxed max-h-[180px]"
                        />
                        <button
                            type="button"
                            onClick={() => sendMessage()}
                            disabled={streaming || !input.trim()}
                            title="Send"
                            className="h-9 w-9 rounded-lg bg-gradient-to-br from-[#6c63ff] to-[#a78bfa] flex items-center justify-center text-white transition hover:scale-105 active:scale-95 disabled:opacity-40 disabled:hover:scale-100 disabled:cursor-not-allowed flex-shrink-0"
                        >
                            <Send className="h-4 w-4 fill-current ml-0.5" />
                        </button>
                    </div>
                    <div className="mt-2 text-center text-[11px] text-[#64748b]">
                        Press Enter to send · Shift+Enter for newline
                    </div>
                </div>
            </div>
        </div>
    );
}
