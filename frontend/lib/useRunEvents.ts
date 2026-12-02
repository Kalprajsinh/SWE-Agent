"use client";

import { useEffect, useState } from "react";
import { API_BASE, RunEvent } from "./api";

export interface ToolExecution {
  id: string;
  tool: string;
  args: any;
  result?: string;
  timestamp?: number;
}

export function useRunEvents(runId: string) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [isFinished, setIsFinished] = useState<boolean>(false);
  const [currentStatus, setCurrentStatus] = useState<string>("queued");
  const [tokens, setTokens] = useState<string>("");
  const [toolCalls, setToolCalls] = useState<ToolExecution[]>([]);
  const [checkLogs, setCheckLogs] = useState<string>("");
  const [gitDiff, setGitDiff] = useState<string>("");
  const [prUrl, setPrUrl] = useState<string | null>(null);

  useEffect(() => {
    if (!runId) return;

    let es: EventSource | null = null;
    let isMounted = true;

    try {
      es = new EventSource(`${API_BASE}/runs/${runId}/events`, { withCredentials: true });

      es.onmessage = (messageEvent) => {
        if (!isMounted || !messageEvent.data) return;

        try {
          const ev = JSON.parse(messageEvent.data) as RunEvent;

          setEvents((prev) => {
            if (prev.some((p) => p.seq === ev.seq)) return prev;
            return [...prev, ev].sort((a, b) => a.seq - b.seq);
          });

          if (ev.type === "status") {
            const st = ev.payload?.status || "running";
            setCurrentStatus(st);
            if (["completed", "failed", "cancelled"].includes(st)) {
              setIsFinished(true);
            }
          } else if (ev.type === "token") {
            const text = ev.payload?.content || "";
            setTokens((prev) => prev + text);
          } else if (ev.type === "tool_call") {
            const tc: ToolExecution = {
              id: `tc_${ev.seq}`,
              tool: ev.payload?.tool || "unknown",
              args: ev.payload?.args || {},
              timestamp: typeof ev.created_at === "number" ? ev.created_at : Date.now(),
            };
            setToolCalls((prev) => [...prev, tc]);
          } else if (ev.type === "tool_result") {
            const resultStr = typeof ev.payload?.content === "string" ? ev.payload.content : JSON.stringify(ev.payload);
            setToolCalls((prev) => {
              if (prev.length === 0) return prev;
              const next = [...prev];
              const lastIdx = next.findLastIndex((t) => t.result === undefined);
              if (lastIdx !== -1) {
                next[lastIdx] = { ...next[lastIdx], result: resultStr };
              }
              return next;
            });

            if (resultStr.includes("github.com/") && resultStr.includes("pull")) {
              const match = resultStr.match(/https:\/\/github\.com\/[^\s]+\/pull\/\d+/);
              if (match) setPrUrl(match[0]);
            }
          } else if (ev.type === "diff") {
            setGitDiff(ev.payload?.diff || "");
          } else if (ev.type === "plan") {
            setCheckLogs((prev) => `${prev}\n\n[PLAN]\n${ev.payload?.plan || ""}`);
          } else if (ev.type === "error") {
            setIsFinished(true);
            setCurrentStatus("failed");
            if (es) es.close();
          } else if (ev.type === "done") {
            setIsFinished(true);
            setCurrentStatus("completed");
            if (es) es.close();
          }
        } catch {
        }
      };

      es.onerror = () => {
      };
    } catch {
    }

    return () => {
      isMounted = false;
      if (es) es.close();
    };
  }, [runId]);

  return {
    events,
    isFinished,
    currentStatus,
    tokens,
    toolCalls,
    checkLogs,
    gitDiff,
    prUrl,
  };
}
