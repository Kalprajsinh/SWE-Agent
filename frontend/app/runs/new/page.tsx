"use client";

import { useState, useEffect, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { api, Repo } from "../../../lib/api";
import {
  Play,
  GitBranch,
  FileCode2,
  Sparkles,
  Loader2,
  AlertCircle,
  Terminal,
} from "lucide-react";

const SAMPLE_TASKS = [
  "Add unit tests for auth module and edge case validation",
  "Fix Dockerfile layer caching and reduce image size",
  "Refactor database connection pooler to prevent closed event loop connections",
  "Implement incremental RAG retrieval for changed git files",
];

function NewRunForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const prefillRepo = searchParams.get("repo") || "";

  const [repo, setRepo] = useState(prefillRepo);
  const [task, setTask] = useState("");
  const [repos, setRepos] = useState<Repo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getRepos()
      .then((data) => setRepos(data))
      .catch(() => {
      });
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!task.trim()) {
      setError("Please describe the coding task for the agent.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await api.createRun(repo.trim(), task.trim());
      router.push(`/runs/${res.run_id}`);
    } catch (err: any) {
      setError(err?.message || "Failed to initiate agent run.");
      setLoading(false);
    }
  };

  return (
    <div className="flex-1 max-w-3xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2.5">
          <Play className="h-6 w-6 text-emerald-400 fill-current" />
          Start New Autonomous Run
        </h1>
        <p className="text-sm text-zinc-400 mt-1">
          Specify a repository and task. The SWE agent will clone, index via RAG, edit safely, verify tests in a Docker sandbox, and open a Pull Request.
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-2.5 rounded-xl border border-red-500/30 bg-red-950/40 p-3.5 text-sm text-red-300">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-red-400" />
          <span>{error}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-6 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-6 sm:p-8 backdrop-blur-xl shadow-xl">
        <div className="space-y-2">
          <label className="block text-xs font-semibold uppercase tracking-wider text-zinc-300 flex items-center gap-1.5">
            <GitBranch className="h-4 w-4 text-emerald-400" />
            GitHub Repository
          </label>
          {repos.length > 0 ? (
            <div className="space-y-2">
              <input
                type="text"
                list="repos-datalist"
                placeholder="owner/repository (e.g. facebook/react or choose below)"
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
                className="w-full rounded-xl border border-zinc-800 bg-zinc-950 px-4 py-2.5 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
              />
              <datalist id="repos-datalist">
                {repos.map((r) => (
                  <option key={r.id} value={r.full_name}>
                    {r.full_name} ({r.language || "code"})
                  </option>
                ))}
              </datalist>
            </div>
          ) : (
            <input
              type="text"
              placeholder="owner/repository (e.g. my-org/web-service)"
              value={repo}
              onChange={(e) => setRepo(e.target.value)}
              className="w-full rounded-xl border border-zinc-800 bg-zinc-950 px-4 py-2.5 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
            />
          )}
          <span className="text-[11px] text-zinc-500">
            For local runs without remote GitHub push, you can leave empty or pass a local workspace name.
          </span>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-semibold uppercase tracking-wider text-zinc-300 flex items-center gap-1.5">
            <FileCode2 className="h-4 w-4 text-emerald-400" />
            Task Instructions & Desired Outcome
          </label>
          <textarea
            rows={5}
            placeholder="Describe what the agent should do in detail (e.g. 'Add unit tests for auth module, verify that invalid tokens raise 401, run pytest to prove it works')..."
            value={task}
            onChange={(e) => setTask(e.target.value)}
            className="w-full rounded-xl border border-zinc-800 bg-zinc-950 p-4 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 leading-relaxed font-sans"
          />
        </div>

        <div className="space-y-2">
          <span className="text-xs font-medium text-zinc-400 flex items-center gap-1">
            <Sparkles className="h-3.5 w-3.5 text-amber-400" />
            Quick Suggestions:
          </span>
          <div className="flex flex-wrap gap-2">
            {SAMPLE_TASKS.map((st, i) => (
              <button
                key={i}
                type="button"
                onClick={() => setTask(st)}
                className="rounded-lg border border-zinc-800 bg-zinc-950/70 px-2.5 py-1 text-xs text-zinc-300 hover:border-zinc-700 hover:text-white transition-colors text-left"
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        <div className="pt-4 border-t border-zinc-800 flex items-center justify-between">
          <div className="flex items-center gap-2 text-xs text-zinc-500">
            <Terminal className="h-3.5 w-3.5 text-emerald-400" />
            <span>Executes asynchronously via Background Worker + Redis</span>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="flex items-center gap-2 rounded-xl bg-emerald-600 px-6 py-2.5 text-sm font-semibold text-white shadow-md hover:bg-emerald-500 disabled:opacity-50 transition-colors"
          >
            {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4 fill-current" />}
            <span>Launch Run</span>
          </button>
        </div>
      </form>
    </div>
  );
}

export default function NewRunPage() {
  return (
    <Suspense fallback={
      <div className="flex flex-1 items-center justify-center p-24 text-zinc-400">
        <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        <span className="ml-3 text-sm">Loading run form...</span>
      </div>
    }>
      <NewRunForm />
    </Suspense>
  );
}
