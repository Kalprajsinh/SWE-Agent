"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Run, User } from "../lib/api";
import { StatusBadge } from "./runs/page";
import {
  Play,
  GitBranch,
  History,
  ShieldCheck,
  Cpu,
  Layers,
  ArrowRight,
  GitPullRequest,
  CheckCircle2,
  Clock,
  Sparkles,
  Terminal,
} from "lucide-react";

export default function DashboardPage() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.allSettled([api.getAuthStatus(), api.getRuns(6)]).then(([authRes, runsRes]) => {
      if (authRes.status === "fulfilled" && authRes.value.authenticated) {
        setUser(authRes.value.user || null);
      }
      if (runsRes.status === "fulfilled") {
        setRuns(runsRes.value);
      }
      setLoading(false);
    });
  }, []);

  const totalRuns = runs.length;
  const activeRuns = runs.filter((r) => r.status === "running" || r.status === "queued").length;
  const completedRuns = runs.filter((r) => r.status === "completed").length;
  const prsOpened = runs.filter((r) => Boolean(r.pr_url)).length;

  return (
    <div className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-12">
      <section className="relative overflow-hidden rounded-3xl border border-zinc-800 bg-gradient-to-b from-zinc-900/80 via-zinc-900/40 to-zinc-950 p-8 sm:p-12 shadow-2xl backdrop-blur-xl">
        <div className="absolute top-0 right-0 -mr-16 -mt-16 h-64 w-64 rounded-full bg-emerald-500/10 blur-3xl pointer-events-none" />
        <div className="relative z-10 max-w-3xl space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-950/40 px-3 py-1 text-xs font-semibold text-emerald-400">
            <Sparkles className="h-3.5 w-3.5" />
            <span>AI SWE-Agent Engine · Version 6</span>
          </div>

          <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-white leading-tight">
            Autonomous Coding on GitHub with Isolated Sandboxes
          </h1>

          <p className="text-base sm:text-lg text-zinc-300 leading-relaxed max-w-2xl">
            Give the agent a task description. It explores your repository, searches code via pgvector RAG, safely edits files, verifies test suites inside Docker, and opens a verified Pull Request.
          </p>

          <div className="flex flex-wrap items-center gap-4 pt-2">
            <Link
              href="/runs/new"
              className="flex items-center gap-2 rounded-xl bg-emerald-600 px-5 py-3 text-sm font-semibold text-white shadow-lg hover:bg-emerald-500 transition-all hover:shadow-emerald-500/20"
            >
              <Play className="h-4 w-4 fill-current" />
              <span>Launch Autonomous Run</span>
            </Link>

            <Link
              href="/repos"
              className="flex items-center gap-2 rounded-xl border border-zinc-700 bg-zinc-800/80 px-5 py-3 text-sm font-semibold text-zinc-200 hover:bg-zinc-700 transition-all"
            >
              <GitBranch className="h-4 w-4 text-emerald-400" />
              <span>Browse Repositories</span>
            </Link>
          </div>
        </div>

        <div className="mt-10 grid grid-cols-2 sm:grid-cols-4 gap-4 border-t border-zinc-800/80 pt-8">
          <div className="space-y-1">
            <div className="text-2xl font-bold text-white font-mono">{totalRuns}</div>
            <div className="text-xs text-zinc-400 font-medium">Recent Runs Recorded</div>
          </div>
          <div className="space-y-1">
            <div className="text-2xl font-bold text-blue-400 font-mono">{activeRuns}</div>
            <div className="text-xs text-zinc-400 font-medium">Active / Queued Runs</div>
          </div>
          <div className="space-y-1">
            <div className="text-2xl font-bold text-emerald-400 font-mono">{completedRuns}</div>
            <div className="text-xs text-zinc-400 font-medium">Completed Successfully</div>
          </div>
          <div className="space-y-1">
            <div className="text-2xl font-bold text-purple-400 font-mono">{prsOpened}</div>
            <div className="text-xs text-zinc-400 font-medium">Pull Requests Created</div>
          </div>
        </div>
      </section>

      <section className="grid grid-cols-1 md:grid-cols-3 gap-6">
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-6 space-y-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-blue-500/10 border border-blue-500/20 text-blue-400">
            <Cpu className="h-5 w-5" />
          </div>
          <h3 className="text-base font-semibold text-white">Docker Sandbox Isolation</h3>
          <p className="text-xs text-zinc-400 leading-relaxed">
            Every run executes commands and tests in an isolated Linux container. GitHub tokens never enter the container, protecting your host system.
          </p>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-6 space-y-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400">
            <Layers className="h-5 w-5" />
          </div>
          <h3 className="text-base font-semibold text-white">Commit-Aware pgvector RAG</h3>
          <p className="text-xs text-zinc-400 leading-relaxed">
            Incremental code indexing using PostgreSQL pgvector and HNSW cosine distance combined with BM25 full-text keyword search via Reciprocal Rank Fusion.
          </p>
        </div>

        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/50 p-6 space-y-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-500/10 border border-purple-500/20 text-purple-400">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <h3 className="text-base font-semibold text-white">PostgreSQL & Redis Streaming</h3>
          <p className="text-xs text-zinc-400 leading-relaxed">
            All runs and sequenced timeline events are persisted in PostgreSQL and broadcasted in real time via Redis pub/sub and Server-Sent Events (SSE).
          </p>
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-lg font-bold text-white flex items-center gap-2">
              <History className="h-5 w-5 text-emerald-400" />
              Recent Agent Activity
            </h2>
            <p className="text-xs text-zinc-400">Latest runs across configured repositories.</p>
          </div>

          <Link
            href="/runs"
            className="flex items-center gap-1 text-xs font-semibold text-emerald-400 hover:text-emerald-300 transition-colors"
          >
            <span>View All Runs</span>
            <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {runs.length === 0 && !loading ? (
          <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-10 text-center text-xs text-zinc-500">
            No runs recorded yet. Start your first run above!
          </div>
        ) : (
          <div className="overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/60 shadow-sm backdrop-blur-md">
            <div className="divide-y divide-zinc-800/80">
              {runs.slice(0, 5).map((r) => (
                <div
                  key={r.id}
                  className="p-4 sm:p-5 flex flex-col sm:flex-row sm:items-center justify-between gap-4 hover:bg-zinc-800/30 transition-colors"
                >
                  <div className="space-y-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-bold text-emerald-400 truncate">
                        {r.repo || "local/repository"}
                      </span>
                      <StatusBadge status={r.status} />
                    </div>
                    <p className="text-sm font-medium text-white truncate max-w-xl">
                      {r.task}
                    </p>
                    <span className="text-[11px] text-zinc-500 font-mono">
                      Started: {new Date(r.created_at).toLocaleString()} • {r.steps} steps
                    </span>
                  </div>

                  <div className="flex items-center gap-3 shrink-0">
                    {r.pr_url && (
                      <a
                        href={r.pr_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg border border-emerald-500/30 bg-emerald-950/40 px-2.5 py-1 text-xs font-medium text-emerald-300 hover:bg-emerald-900/60 transition-colors"
                      >
                        <GitPullRequest className="h-3 w-3" />
                        <span>PR</span>
                      </a>
                    )}
                    <Link
                      href={`/runs/${r.id}`}
                      className="rounded-lg bg-zinc-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-600 transition-colors"
                    >
                      View Timeline
                    </Link>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
