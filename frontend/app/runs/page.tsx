"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Run } from "../../lib/api";
import {
  History,
  GitPullRequest,
  CheckCircle2,
  Clock,
  AlertCircle,
  XCircle,
  ArrowUpRight,
  Loader2,
  RefreshCw,
  Play,
} from "lucide-react";

export function StatusBadge({ status }: { status: string }) {
  switch (status.toLowerCase()) {
    case "running":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full border border-blue-500/30 bg-blue-950/60 px-2.5 py-0.5 text-xs font-semibold text-blue-400">
          <span className="relative flex h-1.5 w-1.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-blue-400 opacity-75"></span>
            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-blue-500"></span>
          </span>
          running
        </span>
      );
    case "completed":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-950/60 px-2.5 py-0.5 text-xs font-semibold text-emerald-400">
          <CheckCircle2 className="h-3 w-3" />
          completed
        </span>
      );
    case "failed":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full border border-red-500/30 bg-red-950/60 px-2.5 py-0.5 text-xs font-semibold text-red-400">
          <AlertCircle className="h-3 w-3" />
          failed
        </span>
      );
    case "cancelled":
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full border border-zinc-700 bg-zinc-800/80 px-2.5 py-0.5 text-xs font-semibold text-zinc-400">
          <XCircle className="h-3 w-3" />
          cancelled
        </span>
      );
    default:
      return (
        <span className="inline-flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-950/60 px-2.5 py-0.5 text-xs font-semibold text-amber-400">
          <Clock className="h-3 w-3" />
          queued
        </span>
      );
  }
}

export default function RunsPage() {
  const [runs, setRuns] = useState<Run[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const fetchRuns = async () => {
    try {
      setRefreshing(true);
      const data = await api.getRuns(50);
      setRuns(data);
    } catch {
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchRuns();
  }, []);

  return (
    <div className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2.5">
            <History className="h-6 w-6 text-emerald-400" />
            Runs History
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Real-time execution log of all autonomous agent tasks, status transitions, and pull requests.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={fetchRuns}
            disabled={refreshing}
            className="flex items-center gap-1.5 rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs font-medium text-zinc-300 hover:bg-zinc-800 transition-colors"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${refreshing ? "animate-spin text-emerald-400" : ""}`} />
            <span>Refresh</span>
          </button>
          <Link
            href="/runs/new"
            className="flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500 transition-colors shadow-sm"
          >
            <Play className="h-3.5 w-3.5 fill-current" />
            <span>New Run</span>
          </Link>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center p-24 text-zinc-400">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
          <span className="ml-3 text-sm">Loading runs from database...</span>
        </div>
      ) : runs.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900/40 p-16 text-center space-y-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-zinc-800 text-zinc-400">
            <History className="h-6 w-6" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-white">No Runs Yet</h3>
            <p className="text-sm text-zinc-400 mt-1">
              Start your first autonomous coding run on a GitHub repository.
            </p>
          </div>
          <Link
            href="/runs/new"
            className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 transition-colors"
          >
            Create New Run
          </Link>
        </div>
      ) : (
        <div className="overflow-hidden rounded-2xl border border-zinc-800 bg-zinc-900/60 shadow-sm backdrop-blur-md">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm text-zinc-300">
              <thead className="border-b border-zinc-800 bg-zinc-950/50 text-xs uppercase tracking-wider text-zinc-400">
                <tr>
                  <th scope="col" className="px-6 py-4">Repository & Task</th>
                  <th scope="col" className="px-6 py-4">Status</th>
                  <th scope="col" className="px-6 py-4">Steps</th>
                  <th scope="col" className="px-6 py-4">Pull Request</th>
                  <th scope="col" className="px-6 py-4">Created At</th>
                  <th scope="col" className="px-6 py-4 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800/80">
                {runs.map((r) => (
                  <tr key={r.id} className="hover:bg-zinc-800/30 transition-colors">
                    <td className="px-6 py-4">
                      <div className="flex flex-col max-w-md">
                        <span className="font-semibold text-white text-xs text-emerald-400">
                          {r.repo || "local/repository"}
                        </span>
                        <span className="text-sm font-medium text-zinc-200 truncate mt-0.5">
                          {r.task}
                        </span>
                        <span className="text-[11px] font-mono text-zinc-500 mt-0.5">
                          ID: {r.id.slice(0, 8)}...
                        </span>
                      </div>
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap font-mono text-xs text-zinc-400">
                      {r.steps}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap">
                      {r.pr_url ? (
                        <a
                          href={r.pr_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-950/40 px-2.5 py-1 text-xs font-medium text-emerald-300 hover:bg-emerald-900/50 transition-colors"
                        >
                          <GitPullRequest className="h-3.5 w-3.5" />
                          <span>View PR</span>
                          <ArrowUpRight className="h-3 w-3" />
                        </a>
                      ) : (
                        <span className="text-zinc-500 text-xs">—</span>
                      )}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-xs text-zinc-400">
                      {new Date(r.created_at).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 whitespace-nowrap text-right">
                      <Link
                        href={`/runs/${r.id}`}
                        className="inline-flex items-center gap-1 rounded-lg bg-zinc-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-600 transition-colors"
                      >
                        <span>Inspect</span>
                        <ArrowUpRight className="h-3.5 w-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
