"use client";

import React, { useState } from "react";
import { Bot, Send, Wrench } from "lucide-react";
import { api, formatLocalISODate } from "@/lib/api";
import type { ToolActionLog } from "@/lib/types";

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  model?: string;
  actions?: ToolActionLog[];
}

interface ReschedulerChatBarProps {
  referenceDate?: string;
  onScheduleUpdated?: (affectedDates: string[]) => void | Promise<void>;
}

export function ReschedulerChatBar({
  referenceDate,
  onScheduleUpdated,
}: ReschedulerChatBarProps) {
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed || busy) return;

    setBusy(true);
    setErrorMsg(null);
    setMessages((prev) => [...prev, { role: "user", text: trimmed }]);
    setInput("");

    try {
      const res = await api.rescheduleChat({
        message: trimmed,
        reference_date: referenceDate || formatLocalISODate(),
        session_id: "student-os-rescheduler",
      });
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.reply,
          model: res.model_used,
          actions: res.actions_executed,
        },
      ]);
      if (res.affected_dates.length > 0 && onScheduleUpdated) {
        await onScheduleUpdated(res.affected_dates);
      }
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Rescheduler agent request failed."
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="p-5 rounded-xl border border-line bg-paper space-y-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2.5">
        <div className="flex items-center gap-2">
          <Bot className="w-4 h-4 text-accent" />
          <div>
            <p className="text-[10px] font-mono uppercase tracking-wider text-muted">
              Agno Tool-Calling Assistant · Deterministic DB Writes
            </p>
            <h3 className="font-serif text-lg font-bold">
              Natural-Language Routine Rescheduler
            </h3>
          </div>
        </div>
        <span className="text-[10px] font-mono text-muted">
          Tools: get_day_schedule · move_task_block · rebalance_week
        </span>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-xs">
          {errorMsg}
        </div>
      )}

      {messages.length > 0 && (
        <div className="space-y-2.5 max-h-60 overflow-y-auto pr-1">
          {messages.map((msg, idx) => (
            <div
              key={idx}
              className={`p-3 rounded-lg text-xs space-y-1.5 border ${
                msg.role === "user"
                  ? "bg-subtle border-line ml-8"
                  : "bg-canvas border-line mr-8"
              }`}
            >
              <div className="flex items-center justify-between font-mono text-[10px] uppercase text-muted">
                <span>{msg.role === "user" ? "You" : "Rescheduler Agent"}</span>
                {msg.model && <span>{msg.model}</span>}
              </div>
              <p className="whitespace-pre-wrap leading-relaxed">{msg.text}</p>
              {msg.actions && msg.actions.length > 0 && (
                <div className="pt-1.5 flex flex-wrap gap-1.5">
                  {msg.actions.map((act, i) => (
                    <span
                      key={i}
                      title={act.result_summary}
                      className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-sage-bg text-sage-text font-mono text-[10px]"
                    >
                      <Wrench className="w-2.5 h-2.5" />
                      {act.tool_name}
                    </span>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      <form onSubmit={handleSend} className="flex gap-2">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder='e.g. "I&apos;m drained after today&apos;s lab, move Computer Organization to Friday evening"'
          className="flex-1 px-3 py-2 rounded-lg border border-line bg-canvas text-xs focus:outline-none focus:border-accent"
        />
        <button
          type="submit"
          disabled={busy || !input.trim()}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" />
          {busy ? "Working..." : "Run"}
        </button>
      </form>
    </section>
  );
}
