"use client";

import React, { useState } from "react";
import { CheckCircle2, ImagePlus, MessageSquareWarning, Sparkles, X } from "lucide-react";
import { api, formatLocalISODate } from "@/lib/api";
import type { NoticeOverrideProposal } from "@/lib/types";

interface NoticeQuickDropCardProps {
  referenceDate?: string;
  compact?: boolean;
  onApplied?: (affectedDates: string[]) => void | Promise<void>;
}

export function NoticeQuickDropCard({
  referenceDate,
  compact = false,
  onApplied,
}: NoticeQuickDropCardProps) {
  const [noticeText, setNoticeText] = useState("");
  const [imageFile, setImageFile] = useState<File | null>(null);
  const [parsing, setParsing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [modelUsed, setModelUsed] = useState<string | null>(null);
  const [proposal, setProposal] = useState<NoticeOverrideProposal | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const handleParse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!noticeText.trim() && !imageFile) {
      setErrorMsg("Paste a WhatsApp/email notice or attach a screenshot first.");
      return;
    }
    setParsing(true);
    setErrorMsg(null);
    setStatusMsg(null);
    setProposal(null);
    try {
      const fd = new FormData();
      fd.append("notice_text", noticeText.trim());
      fd.append("reference_date", referenceDate || formatLocalISODate());
      if (imageFile) {
        fd.append("image", imageFile);
      }
      const res = await api.parseNotice(fd);
      setModelUsed(res.model_used);
      setProposal(res.proposal);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Could not parse notice via Agno agent."
      );
    } finally {
      setParsing(false);
    }
  };

  const handleConfirmApply = async () => {
    if (!proposal || proposal.overrides.length === 0) return;
    setApplying(true);
    setErrorMsg(null);
    try {
      const res = await api.applyNoticeOverrides({
        overrides: proposal.overrides,
        source_notice_text: noticeText.trim() || "Uploaded notice screenshot",
      });
      setStatusMsg(
        `Applied ${res.applied_count} override(s) across ${res.affected_dates.join(
          ", "
        )} and recomputed schedule.`
      );
      setProposal(null);
      setNoticeText("");
      setImageFile(null);
      if (onApplied) {
        await onApplied(res.affected_dates);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to apply overrides.");
    } finally {
      setApplying(false);
    }
  };

  return (
    <section
      className={`rounded-xl border border-line bg-paper ${
        compact ? "p-4 space-y-3" : "p-6 space-y-4"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line pb-2.5">
        <div className="flex items-center gap-2">
          <MessageSquareWarning className="w-4 h-4 text-accent shrink-0" />
          <div>
            <p className="text-[10px] font-mono uppercase tracking-wider text-muted">
              Agno Quick-Drop · WhatsApp / Email / Screenshot
            </p>
            <h3 className={`font-serif font-bold ${compact ? "text-base" : "text-lg"}`}>
              Notice &amp; Circular Override Parser
            </h3>
          </div>
        </div>
        {modelUsed && (
          <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-subtle text-muted">
            Model: {modelUsed}
          </span>
        )}
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-xs">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="p-3 rounded-lg border border-sage-text/30 bg-sage-bg text-sage-text text-xs flex items-center gap-1.5">
          <CheckCircle2 className="w-3.5 h-3.5 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      <form onSubmit={handleParse} className="space-y-2.5">
        <textarea
          rows={compact ? 2 : 3}
          value={noticeText}
          onChange={(e) => setNoticeText(e.target.value)}
          placeholder='Paste notice text, e.g. "Tomorrow&apos;s COA 9am lecture is cancelled; extra DBMS lab shifted to 4pm in LH-204."'
          className="w-full px-3 py-2 rounded-lg border border-line bg-canvas text-xs focus:outline-none focus:border-accent"
        />

        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-line bg-canvas hover:bg-subtle text-xs font-mono cursor-pointer">
              <ImagePlus className="w-3.5 h-3.5 text-accent" />
              <span>{imageFile ? imageFile.name : "Attach Screenshot"}</span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => setImageFile(e.target.files?.[0] ?? null)}
              />
            </label>
            {imageFile && (
              <button
                type="button"
                onClick={() => setImageFile(null)}
                className="p-1 text-muted hover:text-ink"
                aria-label="Remove screenshot"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <button
            type="submit"
            disabled={parsing}
            className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase tracking-wider disabled:opacity-50"
          >
            <Sparkles className="w-3.5 h-3.5" />
            {parsing ? "Parsing..." : "Parse Notice"}
          </button>
        </div>
      </form>

      {proposal && (
        <div className="p-4 rounded-lg border border-accent/40 bg-accent-soft/30 space-y-3">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold">
              {proposal.summary || "Proposed Schedule Overrides"}
            </p>
            <button
              type="button"
              onClick={() => setProposal(null)}
              className="text-xs font-mono text-muted hover:text-ink"
            >
              Discard
            </button>
          </div>

          {proposal.overrides.length === 0 ? (
            <p className="text-xs text-muted">
              No actionable class cancellations, reschedules, or holidays detected.
            </p>
          ) : (
            <>
              <div className="space-y-2">
                {proposal.overrides.map((ov, idx) => (
                  <div
                    key={`${ov.override_date}-${ov.action}-${idx}`}
                    className="p-2.5 rounded border border-line bg-paper text-xs flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="space-y-0.5">
                      <div className="flex flex-wrap items-center gap-1.5 font-mono">
                        <span className="px-1.5 py-0.5 rounded bg-amber-bg text-amber-text uppercase text-[10px] font-semibold">
                          {ov.action}
                        </span>
                        <span className="font-bold">{ov.override_date}</span>
                        {ov.subject_code && (
                          <span className="text-accent font-bold">{ov.subject_code}</span>
                        )}
                        {ov.new_start_time && ov.new_end_time && (
                          <span className="text-muted">
                            → {ov.new_start_time}–{ov.new_end_time}
                          </span>
                        )}
                        {ov.new_room && (
                          <span className="text-muted">Room {ov.new_room}</span>
                        )}
                      </div>
                      {ov.reason && <p className="text-muted text-[11px]">{ov.reason}</p>}
                    </div>
                  </div>
                ))}
              </div>

              <button
                type="button"
                disabled={applying}
                onClick={() => void handleConfirmApply()}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase tracking-wider disabled:opacity-50"
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                {applying
                  ? "Applying..."
                  : `Confirm & Apply ${proposal.overrides.length} Override(s)`}
              </button>
            </>
          )}
        </div>
      )}
    </section>
  );
}
