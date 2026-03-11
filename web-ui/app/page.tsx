"use client";

import { useState, useRef, useEffect } from "react";

type ToolTrace = { name: string; arguments: Record<string, unknown>; result: string; isError?: boolean };

type Message = {
  role: "user" | "assistant";
  content: string;
  toolCalls?: ToolTrace[];
};

const DEFAULT_MCP = typeof window !== "undefined" ? (process.env.NEXT_PUBLIC_MCP_SERVER_URL || "http://localhost:8000") : "http://localhost:8000";

export default function Home() {
  const [prompt, setPrompt] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [loading, setLoading] = useState(false);
  const [apiKey, setApiKey] = useState("");
  const [mcpUrl, setMcpUrl] = useState(DEFAULT_MCP);
  const [dryRun, setDryRun] = useState(true);
  const [configOpen, setConfigOpen] = useState(true);
  const bottomRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim() || loading) return;
    const userMessage = prompt.trim();
    setPrompt("");
    setMessages((prev) => [...prev, { role: "user", content: userMessage }]);
    setLoading(true);
    try {
      const res = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          prompt: userMessage,
          apiKey: apiKey || undefined,
          mcpServerUrl: mcpUrl || undefined,
          dryRun: dryRun,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setMessages((prev) => [
          ...prev,
          { role: "assistant", content: `Error: ${data.error || res.statusText}` },
        ]);
        return;
      }
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: data.message || "Done.",
          toolCalls: data.toolCalls,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: `Request failed: ${err instanceof Error ? err.message : "Unknown error"}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex flex-col h-screen max-w-4xl mx-auto">
      <header className="border-b border-slate-700 px-4 py-3 flex items-center justify-between">
        <h1 className="text-lg font-semibold text-sky-400">Symphony Azure Agent</h1>
        <button
          type="button"
          onClick={() => setConfigOpen((o) => !o)}
          className="text-sm text-slate-400 hover:text-slate-200"
        >
          {configOpen ? "Hide config" : "Show config"}
        </button>
      </header>

      {configOpen && (
        <div className="border-b border-slate-700 bg-slate-900/50 px-4 py-3 space-y-3">
          <div>
            <label className="block text-xs text-slate-400 mb-1">GPT API key</label>
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="sk-... or leave empty to use server env"
              className="w-full rounded bg-slate-800 border border-slate-600 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">MCP server URL</label>
            <input
              type="url"
              value={mcpUrl}
              onChange={(e) => setMcpUrl(e.target.value)}
              placeholder="http://localhost:8000"
              className="w-full rounded bg-slate-800 border border-slate-600 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none"
            />
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={dryRun}
              onChange={(e) => setDryRun(e.target.checked)}
              className="rounded border-slate-600 bg-slate-800 text-sky-500 focus:ring-sky-500"
            />
            Dry run (pass dry_run to mutating tools; no real changes)
          </label>
        </div>
      )}

      <div className="flex-1 overflow-y-auto p-4 space-y-4">
        {messages.length === 0 && (
          <p className="text-slate-500 text-sm">
            Example: &quot;List all AKS clusters in prod subscriptions with tag env=prod&quot; or
            &quot;Generate a Bicep template for an App Service and deploy it to RG X in dry-run mode&quot;
          </p>
        )}
        {messages.map((m, i) => (
          <div
            key={i}
            className={
              m.role === "user"
                ? "ml-0 mr-8 rounded-lg bg-slate-800 px-3 py-2"
                : "mr-0 ml-8 rounded-lg bg-slate-800/70 px-3 py-2 border border-slate-700"
            }
          >
            <p className="text-sm whitespace-pre-wrap">{m.content}</p>
            {m.toolCalls && m.toolCalls.length > 0 && (
              <div className="mt-2 pt-2 border-t border-slate-600">
                <p className="text-xs text-slate-400 font-medium mb-1">Tool calls</p>
                {m.toolCalls.map((t, j) => (
                  <div key={j} className="text-xs font-mono bg-slate-900 rounded p-2 mb-1">
                    <span className="text-sky-400">{t.name}</span>
                    {Object.keys(t.arguments).length > 0 && (
                      <pre className="mt-1 text-slate-400 overflow-x-auto">
                        {JSON.stringify(t.arguments)}
                      </pre>
                    )}
                    <pre className={`mt-1 break-all ${t.isError ? "text-red-400" : "text-slate-300"}`}>
                      {t.result.length > 400 ? t.result.slice(0, 400) + "…" : t.result}
                    </pre>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
        {loading && (
          <div className="ml-8 rounded-lg bg-slate-800/70 px-3 py-2 border border-slate-700 text-slate-400 text-sm">
            Calling agent…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={handleSubmit} className="p-4 border-t border-slate-700">
        <div className="flex gap-2">
          <input
            type="text"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Ask about Azure resources, cost, or deployments…"
            className="flex-1 rounded-lg bg-slate-800 border border-slate-600 px-3 py-2 text-sm focus:border-sky-500 focus:outline-none"
            disabled={loading}
          />
          <button
            type="submit"
            disabled={loading || !prompt.trim()}
            className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            Send
          </button>
        </div>
      </form>
    </div>
  );
}
