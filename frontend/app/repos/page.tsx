"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api, Repo } from "../../lib/api";
import {
  GitBranch,
  Search,
  Star,
  Lock,
  Globe,
  Play,
  Loader2,
  AlertCircle,
  FolderGit2,
} from "lucide-react";

export default function ReposPage() {
  const [repos, setRepos] = useState<Repo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");

  useEffect(() => {
    api
      .getRepos()
      .then((data) => {
        setRepos(data);
        setError(null);
      })
      .catch((err: any) => {
        setError(err?.message || "Failed to load repositories. Please sign in.");
      })
      .finally(() => setLoading(false));
  }, []);

  const filteredRepos = repos.filter((r) => {
    const q = search.toLowerCase();
    return (
      r.full_name.toLowerCase().includes(q) ||
      (r.description && r.description.toLowerCase().includes(q)) ||
      (r.language && r.language.toLowerCase().includes(q))
    );
  });

  return (
    <div className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2.5">
            <FolderGit2 className="h-6 w-6 text-emerald-400" />
            GitHub Repositories
          </h1>
          <p className="text-sm text-zinc-400 mt-1">
            Select any repository to trigger an autonomous SWE agent run.
          </p>
        </div>

        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-zinc-500" />
          <input
            type="text"
            placeholder="Search repositories..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-xl border border-zinc-800 bg-zinc-900/80 pl-9 pr-4 py-2 text-sm text-white placeholder-zinc-500 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500"
          />
        </div>
      </div>

      {error ? (
        <div className="flex flex-col items-center justify-center rounded-2xl border border-zinc-800 bg-zinc-900/40 p-12 text-center space-y-4">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-red-500/10 text-red-400 border border-red-500/20">
            <AlertCircle className="h-6 w-6" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-white">Authentication Required</h3>
            <p className="text-sm text-zinc-400 mt-1 max-w-md">{error}</p>
          </div>
          <Link
            href="/login"
            className="rounded-xl bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500 transition-colors"
          >
            Sign In with GitHub
          </Link>
        </div>
      ) : loading ? (
        <div className="flex items-center justify-center p-24 text-zinc-400">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
          <span className="ml-3 text-sm">Loading repositories from GitHub...</span>
        </div>
      ) : filteredRepos.length === 0 ? (
        <div className="rounded-2xl border border-zinc-800 bg-zinc-900/40 p-12 text-center text-sm text-zinc-400">
          No repositories found matching &quot;{search}&quot;.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {filteredRepos.map((repo) => (
            <div
              key={repo.id}
              className="group flex flex-col justify-between rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 hover:border-zinc-700 hover:bg-zinc-900 transition-all shadow-sm"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-1.5 font-semibold text-white text-base group-hover:text-emerald-400 transition-colors truncate">
                    <GitBranch className="h-4 w-4 shrink-0 text-zinc-400" />
                    <span className="truncate">{repo.name}</span>
                  </div>
                  <span className="flex items-center gap-1 text-[11px] font-medium text-zinc-400 rounded-md border border-zinc-800 px-2 py-0.5 shrink-0 bg-zinc-950">
                    {repo.private ? <Lock className="h-3 w-3 text-amber-400" /> : <Globe className="h-3 w-3 text-zinc-400" />}
                    {repo.private ? "Private" : "Public"}
                  </span>
                </div>

                <p className="text-xs text-zinc-400 line-clamp-2 min-h-[32px]">
                  {repo.description || "No description provided."}
                </p>
              </div>

              <div className="pt-4 mt-3 border-t border-zinc-800/80 flex items-center justify-between text-xs text-zinc-400">
                <div className="flex items-center gap-3">
                  {repo.language && (
                    <span className="flex items-center gap-1 text-zinc-300">
                      <span className="h-2 w-2 rounded-full bg-emerald-400" />
                      {repo.language}
                    </span>
                  )}
                  {repo.stars > 0 && (
                    <span className="flex items-center gap-1">
                      <Star className="h-3.5 w-3.5 text-zinc-500" />
                      {repo.stars}
                    </span>
                  )}
                </div>

                <Link
                  href={`/runs/new?repo=${encodeURIComponent(repo.full_name)}`}
                  className="flex items-center gap-1.5 rounded-lg bg-zinc-800 px-2.5 py-1.5 font-medium text-white hover:bg-emerald-600 transition-colors shadow-sm"
                >
                  <Play className="h-3 w-3 fill-current" />
                  <span>Start Run</span>
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
