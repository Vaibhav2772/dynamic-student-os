"use client";

import React, { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, FileUp, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import type { TimetableParseProposal } from "@/lib/types";

const DAY_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

interface TimetableAIImporterProps {
  onImported?: () => void | Promise<void>;
}

export function TimetableAIImporter({ onImported }: TimetableAIImporterProps) {
  const [open, setOpen] = useState(false);
  const [rawText, setRawText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [parsing, setParsing] = useState(false);
  const [applying, setApplying] = useState(false);
  const [proposal, setProposal] = useState<TimetableParseProposal | null>(null);
  const [modelUsed, setModelUsed] = useState<string | null>(null);
  const [selectedCodes, setSelectedCodes] = useState<string[]>([]);
  const [labBatch, setLabBatch] = useState("B1");
  const [replaceSlots, setReplaceSlots] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const handleParse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rawText.trim() && !file) {
      setErrorMsg("Paste timetable text or attach a PDF / image / CSV timetable.");
      return;
    }
    setParsing(true);
    setErrorMsg(null);
    setStatusMsg(null);
    setProposal(null);
    try {
      const fd = new FormData();
      fd.append("raw_text", rawText.trim());
      if (file) {
        fd.append("file", file);
      }
      const res = await api.parseTimetable(fd);
      setModelUsed(res.model_used);
      setProposal(res.proposal);
      setSelectedCodes(res.proposal.subjects.map((s) => s.code));
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Timetable AI parsing failed."
      );
    } finally {
      setParsing(false);
    }
  };

  const toggleCode = (code: string) => {
    setSelectedCodes((prev) =>
      prev.includes(code) ? prev.filter((c) => c !== code) : [...prev, code]
    );
  };

  const handleApply = async () => {
    if (!proposal) return;
    setApplying(true);
    setErrorMsg(null);
    try {
      const res = await api.applyParsedTimetable({
        subjects: proposal.subjects,
        slots: proposal.slots,
        enrolled_subject_codes: selectedCodes,
        enrolled_lab_batch: labBatch.trim() || null,
        replace_existing_slots: replaceSlots,
      });
      setStatusMsg(
        `Imported ${res.created_subjects} new subject(s), updated ${res.updated_subjects}, added ${res.created_slots} slot(s)` +
          (res.skipped_conflicts.length > 0
            ? ` (${res.skipped_conflicts.length} conflict(s) skipped).`
            : ".")
      );
      setProposal(null);
      setRawText("");
      setFile(null);
      if (onImported) {
        await onImported();
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to import timetable.");
    } finally {
      setApplying(false);
    }
  };

  return (
    <section className="rounded-xl border border-line bg-paper overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full px-6 py-4 flex items-center justify-between hover:bg-subtle/50 transition text-left"
      >
        <div className="flex items-center gap-2.5">
          <Sparkles className="w-4 h-4 text-accent" />
          <div>
            <p className="text-[10px] font-mono uppercase tracking-wider text-muted">
              Agno Multimodal Parser · PDF / Image / Text
            </p>
            <h3 className="font-serif text-lg font-bold">
              AI Master Timetable Importer
            </h3>
          </div>
        </div>
        {open ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
      </button>

      {open && (
        <div className="px-6 pb-6 pt-2 border-t border-line space-y-4">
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

          <form onSubmit={handleParse} className="space-y-3">
            <textarea
              rows={3}
              value={rawText}
              onChange={(e) => setRawText(e.target.value)}
              placeholder="Paste raw department timetable rows or upload a timetable PDF/screenshot below..."
              className="w-full px-3 py-2 rounded-lg border border-line bg-canvas text-xs"
            />
            <div className="flex flex-wrap items-center justify-between gap-3">
              <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-line bg-canvas hover:bg-subtle text-xs font-mono cursor-pointer">
                <FileUp className="w-3.5 h-3.5 text-accent" />
                <span>{file ? file.name : "Upload PDF / Image / Text"}</span>
                <input
                  type="file"
                  accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,.csv,.json"
                  className="hidden"
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
              </label>

              <button
                type="submit"
                disabled={parsing}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase disabled:opacity-50"
              >
                <Sparkles className="w-3.5 h-3.5" />
                {parsing ? "Extracting..." : "Extract Master Timetable"}
              </button>
            </div>
          </form>

          {proposal && (
            <div className="p-4 rounded-lg border border-accent/40 bg-accent-soft/20 space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs font-semibold">
                  {proposal.summary}{" "}
                  {modelUsed && (
                    <span className="font-mono text-[10px] text-muted">({modelUsed})</span>
                  )}
                </p>
              </div>

              {proposal.warnings.length > 0 && (
                <div className="p-2.5 rounded bg-amber-bg text-amber-text text-[11px] font-mono space-y-0.5">
                  {proposal.warnings.map((w, i) => (
                    <p key={i}>⚠ {w}</p>
                  ))}
                </div>
              )}

              <div className="space-y-2">
                <p className="text-[11px] font-mono uppercase text-muted">
                  Select Enrolled Subjects &amp; Electives
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {proposal.subjects.map((sub) => (
                    <label
                      key={sub.code}
                      className="flex items-center justify-between p-2 rounded border border-line bg-paper text-xs cursor-pointer"
                    >
                      <div className="flex items-center gap-2 min-w-0">
                        <input
                          type="checkbox"
                          checked={selectedCodes.includes(sub.code)}
                          onChange={() => toggleCode(sub.code)}
                          className="accent-[#B23A2E]"
                        />
                        <span className="font-mono font-bold text-accent">{sub.code}</span>
                        <span className="truncate">{sub.name}</span>
                      </div>
                      <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-subtle">
                        {sub.is_elective ? "Elective" : "Core"}
                      </span>
                    </label>
                  ))}
                </div>
              </div>

              <div className="max-h-40 overflow-y-auto border border-line rounded bg-paper p-2.5 space-y-1 text-[11px] font-mono">
                {proposal.slots.map((sl, i) => (
                  <div key={i} className="flex justify-between gap-2">
                    <span>
                      <strong>{DAY_SHORT[sl.day_of_week] ?? sl.day_of_week}</strong>{" "}
                      {sl.start_time}–{sl.end_time} ·{" "}
                      <span className="text-accent">{sl.subject_code}</span> ({sl.slot_type})
                    </span>
                    <span className="text-muted">
                      {sl.room || "—"} {sl.batch_filter ? `[${sl.batch_filter}]` : ""}
                    </span>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
                  <label className="flex items-center gap-1.5">
                    <span className="text-muted">Lab Batch:</span>
                    <input
                      type="text"
                      value={labBatch}
                      onChange={(e) => setLabBatch(e.target.value)}
                      className="w-20 px-2 py-1 rounded border border-line bg-paper text-xs"
                    />
                  </label>
                  <label className="flex items-center gap-1.5 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={replaceSlots}
                      onChange={(e) => setReplaceSlots(e.target.checked)}
                      className="accent-[#B23A2E]"
                    />
                    <span>Replace existing slots</span>
                  </label>
                </div>

                <button
                  type="button"
                  disabled={applying}
                  onClick={() => void handleApply()}
                  className="px-4 py-2 rounded-md bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase disabled:opacity-50"
                >
                  {applying ? "Importing..." : "Import Selected into Timetable"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
