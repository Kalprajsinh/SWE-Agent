"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { api, API_BASE } from "../../lib/api";
import { KeyRound, ShieldCheck, ArrowRight, Loader2, AlertCircle } from "lucide-react";
import { GithubIcon } from "../../components/GithubIcon";

export default function LoginPage() {
  const router = useRouter();
  const [pat, setPat] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleOAuthLogin = () => {
    window.location.href = `${API_BASE}/auth/login`;
  };

  const handlePatLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pat.trim()) {
      setError("Please enter a GitHub Personal Access Token.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await api.patLogin(pat.trim());
      if (res.ok) {
        router.push("/repos");
      } else {
        setError("Login failed. Check your PAT and try again.");
      }
    } catch (err: any) {
      setError(err?.message || "Failed to authenticate with GitHub PAT.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex flex-1 items-center justify-center p-4 sm:p-6 lg:p-8">
      <div className="w-full max-w-md space-y-8 rounded-2xl border border-zinc-800 bg-zinc-900/60 p-8 shadow-2xl backdrop-blur-xl">
        <div className="text-center space-y-2">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 shadow-inner">
            <GithubIcon className="h-6 w-6" />
          </div>
          <h2 className="text-2xl font-bold tracking-tight text-white">Sign In to SWE-Agent</h2>
          <p className="text-sm text-zinc-400">
            Connect your GitHub account to execute autonomous coding tasks, verify tests, and open PRs.
          </p>
        </div>

        {error && (
          <div className="flex items-start gap-2.5 rounded-lg border border-red-500/30 bg-red-950/40 p-3 text-sm text-red-300">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5 text-red-400" />
            <span>{error}</span>
          </div>
        )}

        <div className="space-y-6">
          <button
            onClick={handleOAuthLogin}
            className="flex w-full items-center justify-center gap-3 rounded-xl bg-zinc-800 px-4 py-3 text-sm font-semibold text-white shadow-sm hover:bg-zinc-700 transition-all border border-zinc-700 group"
          >
            <GithubIcon className="h-4 w-4" />
            <span>Continue with GitHub OAuth</span>
            <ArrowRight className="h-3.5 w-3.5 text-zinc-400 group-hover:translate-x-0.5 transition-transform" />
          </button>

          <div className="relative flex items-center justify-center">
            <div className="w-full border-t border-zinc-800"></div>
            <span className="relative bg-zinc-900 px-3 text-xs uppercase tracking-wider text-zinc-500">
              Or with Personal Access Token
            </span>
          </div>

          <form onSubmit={handlePatLogin} className="space-y-4">
            <div>
              <label htmlFor="pat" className="block text-xs font-medium text-zinc-300 mb-1.5 flex items-center justify-between">
                <span className="flex items-center gap-1.5">
                  <KeyRound className="h-3.5 w-3.5 text-zinc-400" />
                  GitHub Personal Access Token (classic or fine-grained)
                </span>
              </label>
              <input
                id="pat"
                type="password"
                placeholder="ghp_xxxxxxxxxxxxxxxxxxxx"
                value={pat}
                onChange={(e) => setPat(e.target.value)}
                className="w-full rounded-xl border border-zinc-800 bg-zinc-950 px-3.5 py-2.5 text-sm text-white placeholder-zinc-600 focus:border-emerald-500 focus:outline-none focus:ring-1 focus:ring-emerald-500 font-mono"
              />
            </div>

            <button
              type="submit"
              disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-500 disabled:opacity-50 transition-colors"
            >
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />}
              <span>Authenticate with Token</span>
            </button>
          </form>

          <div className="rounded-xl border border-zinc-800/80 bg-zinc-950/60 p-3.5 text-xs text-zinc-400 space-y-1">
            <div className="font-medium text-zinc-300 flex items-center gap-1.5">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
              Token Requirements
            </div>
            <p>
              Requires <code className="text-zinc-200">repo</code> scope for cloning private repositories and creating pull requests. Tokens are never shared with container sandboxes.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
