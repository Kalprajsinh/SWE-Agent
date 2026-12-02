"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, User } from "../lib/api";
import { Bot, GitBranch, Play, History, LogOut, LogIn } from "lucide-react";
import { GithubIcon } from "./GithubIcon";

export default function Navbar() {
    const pathname = usePathname();
    const router = useRouter();
    const [user, setUser] = useState<User | null>(null);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        api
            .getAuthStatus()
            .then((res) => {
                if (res.authenticated && res.user) {
                    setUser(res.user);
                } else {
                    setUser(null);
                }
            })
            .catch(() => setUser(null))
            .finally(() => setLoading(false));
    }, [pathname]);

    const handleLogout = async () => {
        try {
            await api.logout();
            setUser(null);
            router.push("/login");
        } catch {
        }
    };

    const navLinks = [
        { href: "/", label: "Dashboard", icon: Bot },
        { href: "/repos", label: "Repositories", icon: GitBranch },
        { href: "/runs", label: "Runs History", icon: History },
    ];

    return (
        <nav className="sticky top-0 z-50 border-b border-zinc-800 bg-zinc-950/80 backdrop-blur-md">
            <div className="mx-auto flex max-w-7xl items-center justify-between px-4 sm:px-6 lg:px-8 h-16">
                <div className="flex items-center gap-8">
                    <Link href="/" className="flex items-center gap-2.5 group">
                        <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-400 group-hover:bg-emerald-500/20 transition-all">
                            <Bot className="h-5 w-5" />
                        </div>
                        <div className="flex flex-col">
                            <span className="font-bold tracking-tight text-white flex items-center gap-1.5">
                                AI SWE-Agent
                                <span className="rounded bg-emerald-950/60 border border-emerald-500/30 px-1.5 py-0.2 text-[10px] font-semibold text-emerald-400">
                                    v6
                                </span>
                            </span>
                            <span className="text-[11px] text-zinc-400">Autonomous Coding Engine</span>
                        </div>
                    </Link>

                    <div className="hidden md:flex items-center gap-1">
                        {navLinks.map((item) => {
                            const Icon = item.icon;
                            const isActive = pathname === item.href;
                            return (
                                <Link
                                    key={item.href}
                                    href={item.href}
                                    className={`flex items-center gap-2 px-3 py-1.5 text-sm font-medium rounded-md transition-colors ${isActive
                                        ? "bg-zinc-800 text-white font-semibold"
                                        : "text-zinc-400 hover:text-white hover:bg-zinc-900"
                                        }`}
                                >
                                    <Icon className="h-4 w-4" />
                                    {item.label}
                                </Link>
                            );
                        })}
                    </div>
                </div>

                <div className="flex items-center gap-3">
                    <Link
                        href="/runs/new"
                        className="flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-1.5 text-sm font-semibold text-white shadow-sm hover:bg-emerald-500 transition-colors"
                    >
                        <Play className="h-3.5 w-3.5 fill-current" />
                        <span>New Run</span>
                    </Link>

                    {!loading && user ? (
                        <div className="flex items-center gap-3 pl-2 border-l border-zinc-800">
                            <div className="flex items-center gap-2">
                                {user.avatar_url ? (
                                    <img
                                        src={user.avatar_url}
                                        alt={user.login}
                                        className="h-7 w-7 rounded-full border border-zinc-700 object-cover"
                                    />
                                ) : (
                                    <div className="flex h-7 w-7 items-center justify-center rounded-full bg-zinc-800 text-xs font-bold text-zinc-300">
                                        {user.login[0].toUpperCase()}
                                    </div>
                                )}
                                <span className="hidden sm:inline-block text-xs font-medium text-zinc-300">
                                    {user.login}
                                </span>
                            </div>
                            <button
                                onClick={handleLogout}
                                title="Log out"
                                className="rounded-md p-1.5 text-zinc-400 hover:bg-zinc-800 hover:text-zinc-200 transition-colors"
                            >
                                <LogOut className="h-4 w-4" />
                            </button>
                        </div>
                    ) : !loading ? (
                        <Link
                            href="/login"
                            className="flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-sm font-medium text-zinc-300 hover:bg-zinc-800 hover:text-white transition-colors"
                        >
                            <GithubIcon className="h-4 w-4" />
                            <span>Sign In</span>
                        </Link>
                    ) : null}
                </div>
            </div>
        </nav>
    );
}
