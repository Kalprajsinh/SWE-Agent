"use client";

import { Suspense, use, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api, Run } from "../../../lib/api";
import { useRunEvents } from "../../../lib/useRunEvents";
import { StatusBadge } from "../page";
import {
  GitPullRequest,
  StopCircle,
  Play,
  RotateCw,
  Terminal,
  FileCode2,
  FileText,
  Clock,
  Sparkles,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  Loader2,
  AlertCircle,
  CheckCircle2,
  GitCommit,
  GitBranch,
} from "lucide-react";

function RunDetailsContent({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const resolvedParams = use(params);
  const runId = resolvedParams.id;
  const router = useRouter();

  const [run, setRun] = useState<Run | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [activeTab, setActiveTab] = useState<"diff" | "checks" | "plan">("checks");
  const [cancelling, setCancelling] = useState<boolean>(false);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});

  const [showContinueModal, setShowContinueModal] = useState<boolean>(false);
  const [continueTaskPrompt, setContinueTaskPrompt] = useState<string>("");
  const [continuing, setContinuing] = useState<boolean>(false);

  const {
    events,
    isFinished,
    currentStatus,
    tokens,
    toolCalls,
    checkLogs,
    gitDiff,
    prUrl: ssePrUrl,
  } = useRunEvents(runId);

  const fetchRun = async () => {
    try {
      const data = await api.getRunDetails(runId);
      setRun(data);
    } catch {
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchRun();
  }, [runId]);

  const effectiveStatus = isFinished ? currentStatus : (run?.status || currentStatus);
  const effectivePrUrl = run?.pr_url || ssePrUrl;

  const handleCancel = async () => {
    if (!confirm("Are you sure you want to stop this agent run?")) return;
    try {
      setCancelling(true);
      await api.cancelRun(runId);
      setRun((prev) => (prev ? { ...prev, status: "cancelled" } : null));
    } catch (err: any) {
      alert(`Failed to cancel run: ${err?.message}`);
    } finally {
      setCancelling(false);
    }
  };

  const handleContinue = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!continueTaskPrompt.trim()) return;

    try {
      setContinuing(true);
      const res = await api.continueRun(runId, continueTaskPrompt.trim());
      setShowContinueModal(false);
      router.push(`/runs/${res.run_id}`);
    } catch (err: any) {
      alert(`Failed to continue run: ${err?.message}`);
    } finally {
      setContinuing(false);
    }
  };

  const toggleToolExpand = (id: string) => {
    setExpandedTools((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  if (loading && !run) {
    return (
      <div className="flex flex-1 items-center justify-center p-24 text-zinc-400">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        <span className="ml-3 text-sm">Connecting to run timeline...</span>
      </div>
    );
  }

  return (
    <div className="flex-1 flex flex-col w-full h-[calc(100vh-64px)] overflow-hidden">
      <header className="border-b border-zinc-800 bg-zinc-900/80 px-6 py-4 flex flex-col sm:flex-row sm:items-center justify-between gap-4 backdrop-blur-md shrink-0">
        <div className="flex flex-col gap-1 min-w-0">
          <div className="flex items-center gap-2.5 flex-wrap">
            <span className="text-xs font-bold uppercase tracking-wider text-emerald-400 flex items-center gap-1">
              <GitBranch className="h-3.5 w-3.5" />
              {run?.repo || "local/repository"}
            </span>
            <span className="text-zinc-600">•</span>
            <StatusBadge status={effectiveStatus} />
            <span className="text-zinc-600 font-mono text-xs">#{runId.slice(0, 8)}</span>
          </div>
          <h1 className="text-base sm:text-lg font-bold text-white truncate max-w-3xl">
            {run?.task || "Autonomous Task Execution"}
          </h1>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          {effectivePrUrl && (
            <a
              href={effectivePrUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl border border-emerald-500/40 bg-emerald-950/60 px-3.5 py-1.5 text-xs font-semibold text-emerald-300 hover:bg-emerald-900/60 shadow-sm transition-all"
            >
              <GitPullRequest className="h-3.5 w-3.5 text-emerald-400" />
              <span>View PR on GitHub</span>
              <ExternalLink className="h-3 w-3" />
            </a>
          )}

          {run?.parent_run_id && (
            <Link
              href={`/runs/${run.parent_run_id}`}
              className="inline-flex items-center gap-1.5 rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-300 hover:bg-zinc-800 transition-colors"
            >
              <span>Parent Run</span>
            </Link>
          )}

          {effectiveStatus === "running" && (
            <button
              onClick={handleCancel}
              disabled={cancelling}
              className="inline-flex items-center gap-1.5 rounded-xl border border-red-500/30 bg-red-950/40 px-3 py-1.5 text-xs font-semibold text-red-300 hover:bg-red-900/50 transition-colors"
            >
              <StopCircle className="h-3.5 w-3.5 text-red-400" />
              <span>{cancelling ? "Stopping..." : "Cancel Run"}</span>
            </button>
          )}

          <button
            onClick={() => setShowContinueModal(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-zinc-800 px-3 py-1.5 text-xs font-semibold text-zinc-200 hover:bg-zinc-700 transition-colors"
          >
            <RotateCw className="h-3.5 w-3.5 text-emerald-400" />
            <span>Continue Task</span>
          </button>
        </div>
      </header>

      <div className="flex-1 flex flex-col md:flex-row overflow-hidden">
        <div className="w-full md:w-1/2 flex flex-col border-b md:border-b-0 md:border-r border-zinc-800 bg-zinc-950/50 overflow-hidden">
          <div className="px-5 py-3 border-b border-zinc-800/80 bg-zinc-900/40 flex items-center justify-between text-xs text-zinc-400 shrink-0">
            <span className="font-semibold uppercase tracking-wider text-zinc-300 flex items-center gap-2">
              <Sparkles className="h-4 w-4 text-emerald-400" />
              Execution Timeline ({events.length} events)
            </span>
            <div className="flex items-center gap-2 font-mono text-[11px] text-zinc-500">
              <span>Steps: {toolCalls.length}</span>
              <span>•</span>
              <span className="capitalize">{effectiveStatus}</span>
            </div>
          </div>

          <div className="flex-1 p-5 overflow-y-auto space-y-4 font-sans text-sm">
            {events.length === 0 ? (
              <div className="flex flex-col items-center justify-center p-16 text-center text-zinc-500 space-y-2">
                <Clock className="h-6 w-6 text-zinc-600 animate-pulse" />
                <p>Waiting for events from agent loop...</p>
              </div>
            ) : null}

            {tokens && (
              <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 space-y-2">
                <div className="text-xs font-semibold uppercase tracking-wider text-zinc-400 flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-amber-400" />
                  Agent Reasoning & Plan
                </div>
                <div className="text-xs text-zinc-300 whitespace-pre-wrap leading-relaxed font-mono">
                  {tokens}
                </div>
              </div>
            )}

            {toolCalls.map((tc) => {
              const isExpanded = expandedTools[tc.id] ?? false;
              const hasResult = tc.result !== undefined;

              return (
                <div
                  key={tc.id}
                  className="rounded-xl border border-zinc-800 bg-zinc-900/70 overflow-hidden shadow-sm"
                >
                  <button
                    onClick={() => toggleToolExpand(tc.id)}
                    className="w-full flex items-center justify-between px-4 py-2.5 bg-zinc-900 hover:bg-zinc-800/60 transition-colors text-left"
                  >
                    <div className="flex items-center gap-2 font-mono text-xs">
                      {isExpanded ? (
                        <ChevronDown className="h-4 w-4 text-zinc-400" />
                      ) : (
                        <ChevronRight className="h-4 w-4 text-zinc-400" />
                      )}
                      <span className="font-semibold text-emerald-400">{tc.tool}</span>
                      <span className="text-zinc-500 truncate max-w-[200px] sm:max-w-xs">
                        ({Object.keys(tc.args).join(", ")})
                      </span>
                    </div>

                    <div className="flex items-center gap-2 text-[11px]">
                      {hasResult ? (
                        <span className="flex items-center gap-1 text-emerald-400">
                          <CheckCircle2 className="h-3 w-3" />
                          <span>done</span>
                        </span>
                      ) : (
                        <span className="flex items-center gap-1 text-amber-400 animate-pulse">
                          <Loader2 className="h-3 w-3 animate-spin" />
                          <span>executing</span>
                        </span>
                      )}
                    </div>
                  </button>

                  {isExpanded && (
                    <div className="p-4 space-y-3 border-t border-zinc-800/80 bg-zinc-950 font-mono text-xs">
                      <div>
                        <div className="text-[11px] uppercase tracking-wider text-zinc-500 mb-1">
                          Arguments:
                        </div>
                        <pre className="p-2.5 rounded-lg bg-zinc-900/80 text-zinc-300 overflow-x-auto">
                          {JSON.stringify(tc.args, null, 2)}
                        </pre>
                      </div>

                      {hasResult && (
                        <div>
                          <div className="text-[11px] uppercase tracking-wider text-zinc-500 mb-1">
                            Result:
                          </div>
                          <pre className="p-2.5 rounded-lg bg-zinc-900/80 text-zinc-300 overflow-x-auto max-h-60 overflow-y-auto whitespace-pre-wrap">
                            {tc.result}
                          </pre>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="w-full md:w-1/2 flex flex-col bg-zinc-950 overflow-hidden">
          <div className="px-5 py-2.5 border-b border-zinc-800 bg-zinc-900/60 flex items-center justify-between shrink-0">
            <div className="flex items-center gap-2">
              <button
                onClick={() => setActiveTab("checks")}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  activeTab === "checks"
                    ? "bg-zinc-800 text-white shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <Terminal className="h-3.5 w-3.5 text-emerald-400" />
                <span>Checks & Terminal</span>
              </button>

              <button
                onClick={() => setActiveTab("diff")}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  activeTab === "diff"
                    ? "bg-zinc-800 text-white shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <FileCode2 className="h-3.5 w-3.5 text-blue-400" />
                <span>Git Diff</span>
              </button>

              <button
                onClick={() => setActiveTab("plan")}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                  activeTab === "plan"
                    ? "bg-zinc-800 text-white shadow"
                    : "text-zinc-400 hover:text-white"
                }`}
              >
                <FileText className="h-3.5 w-3.5 text-purple-400" />
                <span>Plan</span>
              </button>
            </div>
          </div>

          <div className="flex-1 p-5 overflow-auto font-mono text-xs text-zinc-300">
            {activeTab === "checks" && (
              <div className="space-y-4">
                <div className="text-zinc-400 text-xs flex items-center gap-2">
                  <Terminal className="h-4 w-4 text-emerald-400" />
                  <span>Sandbox Environment Command Outputs & Tests</span>
                </div>
                <pre className="p-4 rounded-xl border border-zinc-800 bg-zinc-900/80 text-zinc-200 overflow-x-auto whitespace-pre-wrap leading-relaxed">
                  {checkLogs || "No command or verification logs recorded yet."}
                </pre>
              </div>
            )}

            {activeTab === "diff" && (
              <div className="space-y-4">
                <div className="text-zinc-400 text-xs flex items-center gap-2">
                  <GitCommit className="h-4 w-4 text-blue-400" />
                  <span>Proposed Git Diff vs HEAD</span>
                </div>
                {gitDiff ? (
                  <pre className="p-4 rounded-xl border border-zinc-800 bg-zinc-900/80 overflow-x-auto whitespace-pre-wrap leading-relaxed">
                    {gitDiff.split("\n").map((line, idx) => {
                      if (line.startsWith("+")) {
                        return <span key={idx} className="block text-emerald-400 bg-emerald-950/30">{line}</span>;
                      } else if (line.startsWith("-")) {
                        return <span key={idx} className="block text-red-400 bg-red-950/30">{line}</span>;
                      } else if (line.startsWith("@@")) {
                        return <span key={idx} className="block text-purple-400 font-bold">{line}</span>;
                      }
                      return <span key={idx} className="block text-zinc-400">{line}</span>;
                    })}
                  </pre>
                ) : (
                  <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-8 text-center text-zinc-500">
                    No uncommitted git diff detected yet.
                  </div>
                )}
              </div>
            )}

            {activeTab === "plan" && (
              <div className="space-y-4">
                <div className="text-zinc-400 text-xs flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-purple-400" />
                  <span>Agent Task Strategy & Step Breakdown</span>
                </div>
                <div className="p-4 rounded-xl border border-zinc-800 bg-zinc-900/80 font-sans text-sm text-zinc-200 whitespace-pre-wrap leading-relaxed">
                  {tokens || "The agent will write its plan after exploring repository files."}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>

      {showContinueModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
          <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl space-y-4">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <RotateCw className="h-4 w-4 text-emerald-400" />
              Continue this run with follow-up instructions
            </h3>
            <p className="text-xs text-zinc-400">
              Creates a child run inheriting the context, repository state, and workspace of run #{runId.slice(0, 8)}.
            </p>
            <form onSubmit={handleContinue} className="space-y-4">
              <textarea
                rows={4}
                placeholder="What follow-up adjustments or fixes should the agent perform?..."
                value={continueTaskPrompt}
                onChange={(e) => setContinueTaskPrompt(e.target.value)}
                className="w-full rounded-xl border border-zinc-800 bg-zinc-950 p-3 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-sans"
              />
              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowContinueModal(false)}
                  className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-2 text-xs font-semibold text-zinc-300 hover:bg-zinc-800"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={continuing || !continueTaskPrompt.trim()}
                  className="flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
                >
                  {continuing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5 fill-current" />}
                  <span>Launch Child Run</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default function RunDetailsPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  return (
    <Suspense
      fallback={
        <div className="flex-1 flex items-center justify-center p-12 text-zinc-400">
          <Loader2 className="h-6 w-6 animate-spin mr-2 text-emerald-400" />
          <span>Loading run environment...</span>
        </div>
      }
    >
      <RunDetailsContent params={params} />
    </Suspense>
  );
}
