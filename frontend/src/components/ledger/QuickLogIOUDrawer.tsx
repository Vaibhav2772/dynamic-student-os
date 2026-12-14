"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Plus,
  ReceiptIndianRupee,
  Sparkles,
  WifiOff,
  X,
} from "lucide-react";
import { ApiHttpError, api, formatLocalISODate } from "@/lib/api";
import {
  clearSyncedOfflineIOUs,
  enqueueOfflineIOU,
  listPendingOfflineIOUs,
} from "@/lib/offline-db";
import type { LedgerContact, SplitProposal } from "@/lib/types";

export function QuickLogIOUDrawer() {
  const [open, setOpen] = useState(false);
  const [contacts, setContacts] = useState<LedgerContact[]>([]);
  const [pendingOfflineCount, setPendingOfflineCount] = useState(0);

  // Quick manual form
  const [contactName, setContactName] = useState("");
  const [amount, setAmount] = useState("");
  const [direction, setDirection] = useState<"they_owe" | "i_owe">("they_owe");
  const [category, setCategory] = useState("food");
  const [note, setNote] = useState("");

  // AI Quick Split tab
  const [nlText, setNlText] = useState("");
  const [aiProposal, setAiProposal] = useState<SplitProposal | null>(null);
  const [busy, setBusy] = useState(false);
  const [toast, setToast] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const syncOfflineQueue = useCallback(async () => {
    const queued = await listPendingOfflineIOUs();
    setPendingOfflineCount(queued.length);
    if (queued.length === 0) return;

    try {
      await api.batchSyncOfflineIous(
        queued.map((q) => ({
          contact_id: q.contact_id,
          contact_name: q.contact_name,
          amount_inr: q.amount_inr,
          direction: q.direction,
          category: q.category,
          note: q.note,
          entry_date: q.entry_date,
          client_offline_id: q.client_offline_id,
        }))
      );
      await clearSyncedOfflineIOUs(queued.map((q) => q.client_offline_id));
      setPendingOfflineCount(0);
      window.dispatchEvent(new CustomEvent("student-os:ledger-updated"));
    } catch {
      // Still offline — keep queued safely in IndexedDB
    }
  }, []);

  useEffect(() => {
    void syncOfflineQueue();
    const onOnline = () => void syncOfflineQueue();
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, [syncOfflineQueue]);

  useEffect(() => {
    if (!open) return;
    void api
      .getLedgerContacts()
      .then(setContacts)
      .catch(() => null);
    void listPendingOfflineIOUs().then((q) => setPendingOfflineCount(q.length));
  }, [open]);

  const handleQuickLog = async (e: React.FormEvent) => {
    e.preventDefault();
    const numAmt = Number(amount);
    if (!contactName.trim() || !numAmt || numAmt <= 0) {
      setErrorMsg("Enter a friend name and valid amount in ₹.");
      return;
    }
    setBusy(true);
    setErrorMsg(null);
    setToast(null);

    const matched = contacts.find(
      (c) =>
        c.name.toLowerCase() === contactName.trim().toLowerCase() ||
        c.nickname?.toLowerCase() === contactName.trim().toLowerCase()
    );

    const payload = {
      contact_id: matched ? matched.id : null,
      contact_name: matched ? matched.name : contactName.trim(),
      amount_inr: numAmt,
      direction,
      category,
      note: note.trim() || null,
      entry_date: formatLocalISODate(),
    };

    try {
      await api.createIouEntry(payload);
      setToast(`Logged ₹${numAmt.toFixed(2)} (${direction === "they_owe" ? "Owes you" : "You owe"})`);
      setAmount("");
      setNote("");
      window.dispatchEvent(new CustomEvent("student-os:ledger-updated"));
    } catch (err) {
      if (err instanceof ApiHttpError) {
        setErrorMsg(err.message);
      } else {
        // Network/backend offline -> queue cleanly in Dexie IndexedDB!
        await enqueueOfflineIOU(payload);
        const q = await listPendingOfflineIOUs();
        setPendingOfflineCount(q.length);
        setToast("Offline: saved to IndexedDB queue — will sync automatically when reconnected.");
        setAmount("");
        setNote("");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleParseNL = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!nlText.trim()) return;
    setBusy(true);
    setErrorMsg(null);
    setAiProposal(null);
    try {
      const fd = new FormData();
      fd.append("raw_text", nlText.trim());
      fd.append("reference_date", formatLocalISODate());
      const res = await api.parseIou(fd);
      setAiProposal(res.proposal);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "AI split parser unavailable.");
    } finally {
      setBusy(false);
    }
  };

  const handleConfirmAISplit = async () => {
    if (!aiProposal || aiProposal.splits.length === 0) return;
    setBusy(true);
    setErrorMsg(null);
    try {
      await api.createGroupSplit({
        category: aiProposal.category,
        note: aiProposal.note || aiProposal.summary,
        entry_date: aiProposal.entry_date || formatLocalISODate(),
        splits: aiProposal.splits.map((s) => ({
          contact_id: s.matched_contact_id,
          contact_name: s.contact_name,
          amount_inr: s.amount_inr,
          direction: s.direction,
          note: s.note,
        })),
      });
      setToast(`Saved ${aiProposal.splits.length} split entries to Hostel Ledger.`);
      setAiProposal(null);
      setNlText("");
      window.dispatchEvent(new CustomEvent("student-os:ledger-updated"));
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Could not save split.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      {/* Global Floating Trigger Pill */}
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="fixed bottom-5 right-5 z-40 inline-flex items-center gap-2 px-4 py-3 rounded-full bg-accent hover:bg-accent-hover text-white shadow-lg text-xs font-mono uppercase tracking-wider transition"
      >
        <Plus className="w-4 h-4" />
        <span>Quick Log IOU</span>
        {pendingOfflineCount > 0 && (
          <span className="px-1.5 py-0.5 rounded-full bg-paper text-accent text-[10px] font-bold">
            {pendingOfflineCount}
          </span>
        )}
      </button>

      {/* Slide-Over Drawer */}
      {open && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="fixed inset-0 bg-black/45" onClick={() => setOpen(false)} />
          <div className="relative z-10 w-full max-w-md bg-paper border-l border-line h-full overflow-y-auto p-6 space-y-5 shadow-2xl">
            <div className="flex items-center justify-between border-b border-line pb-4">
              <div className="flex items-center gap-2">
                <ReceiptIndianRupee className="w-5 h-5 text-accent" />
                <div>
                  <p className="text-[10px] font-mono uppercase text-muted">
                    Sub-5-Second Offline-Ready Entry
                  </p>
                  <h2 className="font-serif text-xl font-bold">Quick Log IOU</h2>
                </div>
              </div>
              <button
                onClick={() => setOpen(false)}
                className="p-1.5 rounded border border-line hover:bg-subtle"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {pendingOfflineCount > 0 && (
              <div className="p-3 rounded-lg bg-amber-bg text-amber-text text-xs font-mono flex items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5">
                  <WifiOff className="w-3.5 h-3.5" /> {pendingOfflineCount} offline IOU(s) queued
                </span>
                <button
                  onClick={() => void syncOfflineQueue()}
                  className="underline font-bold"
                >
                  Sync Now
                </button>
              </div>
            )}

            {errorMsg && (
              <div className="p-3 rounded-lg bg-crimson-bg text-crimson-text text-xs">
                {errorMsg}
              </div>
            )}
            {toast && (
              <div className="p-3 rounded-lg bg-sage-bg text-sage-text text-xs flex items-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                <span>{toast}</span>
              </div>
            )}

            {/* 1. Fast Manual 1-on-1 Form (Works Offline!) */}
            <form onSubmit={handleQuickLog} className="space-y-3 text-xs">
              <p className="font-mono uppercase text-[11px] text-muted">
                Instant 1-on-1 Entry (Works Offline)
              </p>
              <div>
                <input
                  list="student-os-contacts-datalist"
                  value={contactName}
                  onChange={(e) => setContactName(e.target.value)}
                  placeholder="Friend name (e.g. Kabir Verma)"
                  className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
                />
                <datalist id="student-os-contacts-datalist">
                  {contacts.map((c) => (
                    <option key={c.id} value={c.name} />
                  ))}
                </datalist>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <input
                  type="number"
                  step="0.01"
                  min="1"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  placeholder="Amount (₹)"
                  className="px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
                />
                <select
                  value={direction}
                  onChange={(e) =>
                    setDirection(e.target.value as "they_owe" | "i_owe")
                  }
                  className="px-2.5 py-2 rounded border border-line bg-canvas font-mono text-xs"
                >
                  <option value="they_owe">They owe me</option>
                  <option value="i_owe">I owe them</option>
                </select>
              </div>

              <div className="grid grid-cols-3 gap-2">
                <select
                  value={category}
                  onChange={(e) => setCategory(e.target.value)}
                  className="px-2 py-2 rounded border border-line bg-canvas font-mono text-xs"
                >
                  <option value="food">Food</option>
                  <option value="groceries">Groceries</option>
                  <option value="utilities">Utilities</option>
                  <option value="transport">Transport</option>
                  <option value="printouts">Printouts</option>
                  <option value="trip">Trip</option>
                  <option value="other">Other</option>
                </select>
                <input
                  type="text"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Short note (e.g. Chai & Maggi)"
                  className="col-span-2 px-3 py-2 rounded border border-line bg-canvas text-xs"
                />
              </div>

              <button
                type="submit"
                disabled={busy}
                className="w-full py-2.5 rounded-md bg-accent hover:bg-accent-hover text-white font-mono uppercase tracking-wider disabled:opacity-50"
              >
                Save IOU Entry
              </button>
            </form>

            {/* 2. Natural-Language AI Group Split */}
            <div className="pt-4 border-t border-line space-y-3 text-xs">
              <p className="font-mono uppercase text-[11px] text-muted flex items-center gap-1.5">
                <Sparkles className="w-3.5 h-3.5 text-accent" /> AI Natural-Language Split
              </p>
              <form onSubmit={handleParseNL} className="space-y-2">
                <textarea
                  rows={2}
                  value={nlText}
                  onChange={(e) => setNlText(e.target.value)}
                  placeholder='e.g. "Paid 420 for biryani, split between me, Kabir, and Dev"'
                  className="w-full px-3 py-2 rounded border border-line bg-canvas text-xs"
                />
                <button
                  type="submit"
                  disabled={busy || !nlText.trim()}
                  className="w-full py-2 rounded-md border border-line bg-canvas hover:bg-subtle font-mono uppercase"
                >
                  Parse Split with Agno
                </button>
              </form>

              {aiProposal && (
                <div className="p-3 rounded-lg border border-accent/40 bg-accent-soft/25 space-y-2">
                  <p className="font-semibold">
                    ₹{aiProposal.total_amount_inr.toFixed(2)} — {aiProposal.note}
                  </p>
                  {aiProposal.splits.map((sp, idx) => (
                    <div key={idx} className="flex justify-between font-mono text-[11px]">
                      <span>{sp.contact_name}</span>
                      <span>
                        {sp.direction === "they_owe" ? "+" : "-"}₹{sp.amount_inr.toFixed(2)}
                      </span>
                    </div>
                  ))}
                  <button
                    type="button"
                    onClick={() => void handleConfirmAISplit()}
                    className="w-full py-2 rounded bg-accent text-white font-mono uppercase"
                  >
                    1-Tap Confirm &amp; Save Split
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
