"use client";

import React, { useCallback, useEffect, useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import {
  CheckCircle2,
  Copy,
  Download,
  ImagePlus,
  QrCode,
  ReceiptText,
  RefreshCw,
  Scale,
  Send,
  Sparkles,
  Trash2,
  UserCheck,
  UserPlus,
  X,
} from "lucide-react";
import { API_BASE, api, formatLocalISODate } from "@/lib/api";
import type {
  DebtSimplifyResponse,
  LedgerSummary,
  ReceiptCardResponse,
  SplitProposal,
  UPILinkResponse,
} from "@/lib/types";

export default function HostelLedgerPage() {
  const [summary, setSummary] = useState<LedgerSummary | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  // Add Contact
  const [cName, setCName] = useState("");
  const [cNick, setCNick] = useState("");
  const [cUpi, setCUpi] = useState("");

  // Quick 1-on-1 / Recurring IOU
  const [eContactId, setEContactId] = useState<string>("");
  const [eAmount, setEAmount] = useState("");
  const [eDir, setEDir] = useState<"they_owe" | "i_owe">("they_owe");
  const [eCat, setECat] = useState("food");
  const [eNote, setENote] = useState("");
  const [eRecurring, setERecurring] = useState(false);
  const [eRecDay, setERecDay] = useState("5");

  // Settlement Form
  const [sContactId, setSContactId] = useState<string>("");
  const [sAmount, setSAmount] = useState("");
  const [sDir, setSDir] = useState<"i_paid" | "they_paid">("they_paid");
  const [sMethod, setSMethod] = useState<"upi" | "cash" | "offset">("upi");
  const [sNote, setSNote] = useState("");

  // AI Split Parser
  const [rawText, setRawText] = useState("");
  const [receiptFile, setReceiptFile] = useState<File | null>(null);
  const [parsing, setParsing] = useState(false);
  const [proposal, setProposal] = useState<SplitProposal | null>(null);

  // Modals: UPI QR, Receipt Card, Debt Simplifier
  const [upiModal, setUpiModal] = useState<UPILinkResponse | null>(null);
  const [receiptModal, setReceiptModal] = useState<ReceiptCardResponse | null>(null);
  const [simplifyResult, setSimplifyResult] = useState<DebtSimplifyResponse | null>(null);
  const [tripEdgesText, setTripEdgesText] = useState(
    "Aarav -> Kabir: 200\nKabir -> Dev: 200\nAarav -> Dev: 100"
  );

  const loadSummary = useCallback(async () => {
    setErrorMsg(null);
    try {
      const res = await api.getLedgerSummary();
      setSummary(res);
      if (res.contacts.length > 0) {
        const firstId = String(res.contacts[0].contact.id);
        const validIds = new Set(res.contacts.map((c) => String(c.contact.id)));
        setEContactId((prev) => (prev && validIds.has(prev) ? prev : firstId));
        setSContactId((prev) => (prev && validIds.has(prev) ? prev : firstId));
      } else {
        setEContactId("");
        setSContactId("");
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load ledger");
    }
  }, []);

  useEffect(() => {
    void loadSummary();
    const handler = () => void loadSummary();
    window.addEventListener("student-os:ledger-updated", handler);
    window.addEventListener("student-os:workspace-updated", handler);
    return () => {
      window.removeEventListener("student-os:ledger-updated", handler);
      window.removeEventListener("student-os:workspace-updated", handler);
    };
  }, [loadSummary]);

  const handleAddContact = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cName.trim()) return;
    setErrorMsg(null);
    try {
      await api.createLedgerContact({
        name: cName.trim(),
        nickname: cNick.trim() || null,
        upi_id: cUpi.trim() || null,
      });
      setCName("");
      setCNick("");
      setCUpi("");
      setStatusMsg("Added hostel contact.");
      await loadSummary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to create contact");
    }
  };

  const handleAddEntry = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!eContactId || !Number(eAmount)) return;
    setErrorMsg(null);
    try {
      await api.createIouEntry({
        contact_id: Number(eContactId),
        amount_inr: Number(eAmount),
        direction: eDir,
        category: eCat,
        note: eNote.trim() || null,
        is_recurring: eRecurring,
        recurrence_day: eRecurring ? Number(eRecDay) : null,
      });
      setEAmount("");
      setENote("");
      setERecurring(false);
      setStatusMsg("IOU entry logged.");
      await loadSummary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Entry creation failed");
    }
  };

  const handleRecordSettlement = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sContactId || !Number(sAmount)) return;
    setErrorMsg(null);
    try {
      await api.createSettlement({
        contact_id: Number(sContactId),
        amount_inr: Number(sAmount),
        direction: sDir,
        method: sMethod,
        note: sNote.trim() || null,
      });
      setSAmount("");
      setSNote("");
      setStatusMsg(`Recorded ${sMethod.toUpperCase()} settlement.`);
      await loadSummary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Settlement failed");
    }
  };

  const handleParseAI = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rawText.trim() && !receiptFile) return;
    setParsing(true);
    setErrorMsg(null);
    setProposal(null);
    try {
      const fd = new FormData();
      fd.append("raw_text", rawText.trim());
      fd.append("reference_date", formatLocalISODate());
      if (receiptFile) fd.append("image", receiptFile);
      const res = await api.parseIou(fd);
      setProposal(res.proposal);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "AI split parse failed");
    } finally {
      setParsing(false);
    }
  };

  const handleSaveAISplit = async () => {
    if (!proposal || proposal.splits.length === 0) return;
    setErrorMsg(null);
    try {
      const res = await api.createGroupSplit({
        category: proposal.category,
        note: proposal.note || proposal.summary,
        entry_date: proposal.entry_date || formatLocalISODate(),
        splits: proposal.splits.map((s) => ({
          contact_id: s.matched_contact_id,
          contact_name: s.contact_name,
          amount_inr: s.amount_inr,
          direction: s.direction,
          note: s.note,
        })),
      });
      setStatusMsg(`Saved ${res.entries_created} entries under split ${res.group_split_id}.`);
      setProposal(null);
      setRawText("");
      setReceiptFile(null);
      await loadSummary();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to save AI split");
    }
  };

  const handleSimplify = async () => {
    setErrorMsg(null);
    const debts: Array<{ from_person: string; to_person: string; amount_inr: number }> = [];
    for (const line of tripEdgesText.split("\n")) {
      const match = line.trim().match(/^(.+?)\s*->\s*(.+?)\s*:\s*(\d+(?:\.\d+)?)$/);
      if (match) {
        debts.push({
          from_person: match[1].trim(),
          to_person: match[2].trim(),
          amount_inr: Number(match[3]),
        });
      }
    }
    try {
      const res = await api.simplifyDebts(debts.length > 0 ? { debts } : {});
      setSimplifyResult(res);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Debt simplification failed");
    }
  };

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 border-b border-line pb-6">
        <div>
          <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
            Module 6 · Single-Player First · Offline IndexedDB Sync
          </p>
          <h1 className="font-serif text-3xl font-bold mt-1">
            Hostel IOU &amp; Split Ledger
          </h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() =>
              void api
                .processRecurringSplits()
                .then((r) => {
                  setStatusMsg(
                    `Processed ${r.processed_month}: generated ${r.generated_count} recurring bill(s).`
                  );
                  return loadSummary();
                })
                .catch((e) => setErrorMsg(String(e)))
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-paper hover:bg-subtle text-xs font-mono"
          >
            <RefreshCw className="w-3.5 h-3.5 text-accent" /> Run Monthly Recurring Bills
          </button>
          <button
            onClick={() =>
              void api
                .dispatchWeeklyIouDigest()
                .then((r) =>
                  setStatusMsg(
                    r.webhook.dispatched
                      ? "Weekly IOU digest dispatched to n8n."
                      : "Weekly digest built (n8n webhook URL not configured — graceful no-op)."
                  )
                )
            }
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-paper hover:bg-subtle text-xs font-mono"
          >
            <Send className="w-3.5 h-3.5" /> Weekly Digest Webhook
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-sm">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="p-3.5 rounded-lg border border-sage-text/30 bg-sage-bg text-sage-text text-sm flex items-center gap-1.5">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Net Summary Strip */}
      {summary && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div className="p-5 rounded-xl border border-line bg-paper">
            <p className="text-[11px] font-mono uppercase text-muted">Friends Owe You</p>
            <p className="font-serif text-3xl font-bold text-sage-text mt-1">
              +₹{summary.total_they_owe_inr.toFixed(2)}
            </p>
          </div>
          <div className="p-5 rounded-xl border border-line bg-paper">
            <p className="text-[11px] font-mono uppercase text-muted">You Owe Friends</p>
            <p className="font-serif text-3xl font-bold text-crimson-text mt-1">
              -₹{summary.total_i_owe_inr.toFixed(2)}
            </p>
          </div>
          <div className="p-5 rounded-xl border border-line bg-paper">
            <p className="text-[11px] font-mono uppercase text-muted">Net Ledger Position</p>
            <p className="font-serif text-3xl font-bold mt-1">
              {summary.net_overall_inr >= 0 ? "+" : "-"}₹
              {Math.abs(summary.net_overall_inr).toFixed(2)}
            </p>
          </div>
        </div>
      )}

      {/* Agno AI Natural-Language & Receipt Split Parser (Wired to 1-Tap Save!) */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
        <div className="flex items-center gap-2 border-b border-line pb-3">
          <Sparkles className="w-4 h-4 text-accent" />
          <div>
            <p className="text-[10px] font-mono uppercase text-muted">
              Agno Contact-Aware Parser · 1-Tap Confirm to Ledger
            </p>
            <h2 className="font-serif text-xl font-bold">
              Natural-Language &amp; Receipt Split
            </h2>
          </div>
        </div>

        <form onSubmit={handleParseAI} className="space-y-3">
          <textarea
            rows={2}
            value={rawText}
            onChange={(e) => setRawText(e.target.value)}
            placeholder='e.g. "Paid 420 for biryani, split between me, Kabir, and Dev"'
            className="w-full px-3 py-2 rounded-lg border border-line bg-canvas text-xs"
          />
          <div className="flex flex-wrap items-center justify-between gap-2">
            <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-canvas hover:bg-subtle text-xs font-mono cursor-pointer">
              <ImagePlus className="w-3.5 h-3.5 text-accent" />
              <span>{receiptFile ? receiptFile.name : "Attach Receipt Image"}</span>
              <input
                type="file"
                accept="image/*"
                className="hidden"
                onChange={(e) => setReceiptFile(e.target.files?.[0] ?? null)}
              />
            </label>
            <button
              type="submit"
              disabled={parsing}
              className="px-4 py-1.5 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase disabled:opacity-50"
            >
              {parsing ? "Parsing..." : "Parse Split"}
            </button>
          </div>
        </form>

        {proposal && (
          <div className="p-4 rounded-lg border border-accent/40 bg-accent-soft/25 space-y-3">
            <div className="flex justify-between items-center">
              <p className="font-serif font-bold">
                ₹{proposal.total_amount_inr.toFixed(2)} · {proposal.note || proposal.category}
              </p>
              <button
                onClick={() => setProposal(null)}
                className="text-xs font-mono text-muted"
              >
                Discard
              </button>
            </div>
            <div className="space-y-1.5">
              {proposal.splits.map((sp, i) => (
                <div
                  key={i}
                  className="p-2.5 rounded border border-line bg-paper flex justify-between items-center text-xs"
                >
                  <span className="flex items-center gap-2">
                    <strong>{sp.contact_name}</strong>
                    {sp.matched_contact_id && (
                      <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-sage-bg text-sage-text text-[10px] font-mono">
                        <UserCheck className="w-3 h-3" /> Matched
                      </span>
                    )}
                  </span>
                  <span className="font-mono font-bold">
                    {sp.direction === "they_owe" ? "Owes you" : "You owe"} ₹
                    {sp.amount_inr.toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
            <button
              onClick={() => void handleSaveAISplit()}
              className="px-4 py-2 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase"
            >
              1-Tap Confirm &amp; Save Group Split
            </button>
          </div>
        )}
      </section>

      {/* Per-Friend Net Balances + UPI QR + Receipt Card */}
      <section className="space-y-4">
        <h2 className="font-serif text-xl font-bold">
          Friends &amp; Itemized Balances ({summary?.contacts_count ?? 0})
        </h2>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {summary?.contacts.map((cs) => (
            <div
              key={cs.contact.id}
              className="p-5 rounded-xl border border-line bg-paper space-y-4"
            >
              <div className="flex items-start justify-between gap-3 border-b border-line pb-3">
                <div>
                  <h3 className="font-serif text-lg font-bold">
                    {cs.contact.name}{" "}
                    {cs.contact.nickname && (
                      <span className="text-xs font-mono text-muted">
                        ({cs.contact.nickname})
                      </span>
                    )}
                  </h3>
                  <p className="text-[11px] font-mono text-muted">
                    UPI: {cs.contact.upi_id ?? "Not set"}
                  </p>
                </div>
                <span
                  className={`px-2.5 py-1 rounded font-mono text-xs font-bold ${
                    cs.net_balance_inr > 0
                      ? "bg-sage-bg text-sage-text"
                      : cs.net_balance_inr < 0
                      ? "bg-crimson-bg text-crimson-text"
                      : "bg-subtle text-muted"
                  }`}
                >
                  {cs.balance_label}
                </span>
              </div>

              {/* Action Buttons: UPI QR & Receipt Card */}
              <div className="flex flex-wrap gap-2">
                <button
                  onClick={() =>
                    void api
                      .getUpiLink(cs.contact.id)
                      .then(setUpiModal)
                      .catch((e) => setErrorMsg(String(e)))
                  }
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-canvas hover:border-accent text-xs font-mono"
                >
                  <QrCode className="w-3.5 h-3.5 text-accent" /> UPI Pay / QR
                </button>
                <button
                  onClick={() =>
                    void api
                      .getReceiptCard(cs.contact.id)
                      .then(setReceiptModal)
                      .catch((e) => setErrorMsg(String(e)))
                  }
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-canvas hover:border-accent text-xs font-mono"
                >
                  <ReceiptText className="w-3.5 h-3.5" /> Receipt Card (Text/PNG)
                </button>
              </div>

              {/* Recent Itemized Entries */}
              <div className="space-y-1.5 max-h-40 overflow-y-auto text-xs">
                {cs.entries.map((ent) => (
                  <div
                    key={ent.id}
                    className="p-2 rounded border border-line bg-canvas flex items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-mono text-[10px] uppercase px-1.5 py-0.2 rounded bg-subtle mr-1.5">
                        {ent.category}
                      </span>
                      <span className="truncate">{ent.note || "IOU Entry"}</span>
                      {ent.is_recurring && (
                        <span className="ml-1.5 text-[10px] font-mono text-accent">
                          (Monthly day {ent.recurrence_day})
                        </span>
                      )}
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0 font-mono">
                      <span
                        className={
                          ent.direction === "they_owe"
                            ? "text-sage-text font-semibold"
                            : "text-crimson-text font-semibold"
                        }
                      >
                        {ent.direction === "they_owe" ? "+" : "-"}₹{ent.amount_inr.toFixed(0)}
                      </span>
                      <button
                        onClick={() =>
                          void api.deleteIouEntry(ent.id).then(() => loadSummary())
                        }
                        className="text-muted hover:text-crimson-text"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>
                ))}
                {cs.settlements.map((st) => (
                  <div
                    key={`set-${st.id}`}
                    className="p-2 rounded border border-dashed border-line bg-paper flex justify-between text-[11px] font-mono text-muted"
                  >
                    <span>
                      Settled ({st.method.toUpperCase()} ·{" "}
                      {st.direction === "i_paid" ? "You paid" : "They paid"})
                    </span>
                    <span>₹{st.amount_inr.toFixed(0)}</span>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Manual Controls: Add Contact, Log IOU / Recurring, Record Settlement, Debt Simplifier */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <section className="lg:col-span-4 p-5 rounded-xl border border-line bg-paper space-y-3 text-xs">
          <h3 className="font-serif text-lg font-bold flex items-center gap-1.5">
            <UserPlus className="w-4 h-4 text-accent" /> Add Contact
          </h3>
          <form onSubmit={handleAddContact} className="space-y-2">
            <input
              type="text"
              placeholder="Full Name"
              value={cName}
              onChange={(e) => setCName(e.target.value)}
              className="w-full px-3 py-1.5 rounded border border-line bg-canvas"
            />
            <input
              type="text"
              placeholder="Nickname (for AI matching)"
              value={cNick}
              onChange={(e) => setCNick(e.target.value)}
              className="w-full px-3 py-1.5 rounded border border-line bg-canvas"
            />
            <input
              type="text"
              placeholder="UPI ID (e.g. friend@okaxis)"
              value={cUpi}
              onChange={(e) => setCUpi(e.target.value)}
              className="w-full px-3 py-1.5 rounded border border-line bg-canvas font-mono"
            />
            <button
              type="submit"
              className="w-full py-2 rounded bg-accent text-white font-mono uppercase"
            >
              Add Friend
            </button>
          </form>
        </section>

        <section className="lg:col-span-4 p-5 rounded-xl border border-line bg-paper space-y-3 text-xs">
          <h3 className="font-serif text-lg font-bold">Log IOU / Recurring Bill</h3>
          <form onSubmit={handleAddEntry} className="space-y-2">
            <select
              value={eContactId}
              onChange={(e) => setEContactId(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border border-line bg-canvas"
            >
              {summary?.contacts.map((c) => (
                <option key={c.contact.id} value={String(c.contact.id)}>
                  {c.contact.name}
                </option>
              ))}
            </select>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                step="0.01"
                placeholder="₹ Amount"
                value={eAmount}
                onChange={(e) => setEAmount(e.target.value)}
                className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono"
              />
              <select
                value={eDir}
                onChange={(e) => setEDir(e.target.value as "they_owe" | "i_owe")}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="they_owe">They owe me</option>
                <option value="i_owe">I owe them</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={eCat}
                onChange={(e) => setECat(e.target.value)}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="food">Food</option>
                <option value="utilities">Utilities</option>
                <option value="groceries">Groceries</option>
                <option value="transport">Transport</option>
                <option value="trip">Trip</option>
              </select>
              <input
                type="text"
                placeholder="Note"
                value={eNote}
                onChange={(e) => setENote(e.target.value)}
                className="px-2.5 py-1.5 rounded border border-line bg-canvas"
              />
            </div>
            <label className="flex items-center gap-2 font-mono">
              <input
                type="checkbox"
                checked={eRecurring}
                onChange={(e) => setERecurring(e.target.checked)}
                className="accent-[#B23A2E]"
              />
              Monthly recurring on day
              <input
                type="number"
                min={1}
                max={28}
                value={eRecDay}
                onChange={(e) => setERecDay(e.target.value)}
                className="w-12 px-1.5 py-0.5 rounded border border-line bg-canvas"
              />
            </label>
            <button
              type="submit"
              className="w-full py-2 rounded bg-accent text-white font-mono uppercase"
            >
              Record Entry
            </button>
          </form>
        </section>

        <section className="lg:col-span-4 p-5 rounded-xl border border-line bg-paper space-y-3 text-xs">
          <h3 className="font-serif text-lg font-bold">Record Settlement</h3>
          <form onSubmit={handleRecordSettlement} className="space-y-2">
            <select
              value={sContactId}
              onChange={(e) => setSContactId(e.target.value)}
              className="w-full px-2.5 py-1.5 rounded border border-line bg-canvas"
            >
              {summary?.contacts.map((c) => (
                <option key={c.contact.id} value={String(c.contact.id)}>
                  {c.contact.name}
                </option>
              ))}
            </select>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="number"
                step="0.01"
                placeholder="₹ Amount"
                value={sAmount}
                onChange={(e) => setSAmount(e.target.value)}
                className="px-2.5 py-1.5 rounded border border-line bg-canvas font-mono"
              />
              <select
                value={sDir}
                onChange={(e) => setSDir(e.target.value as "i_paid" | "they_paid")}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="they_paid">They paid me</option>
                <option value="i_paid">I paid them</option>
              </select>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <select
                value={sMethod}
                onChange={(e) => setSMethod(e.target.value as "upi" | "cash" | "offset")}
                className="px-2 py-1.5 rounded border border-line bg-canvas font-mono"
              >
                <option value="upi">UPI</option>
                <option value="cash">Cash</option>
                <option value="offset">Offset</option>
              </select>
              <input
                type="text"
                placeholder="Note"
                value={sNote}
                onChange={(e) => setSNote(e.target.value)}
                className="px-2.5 py-1.5 rounded border border-line bg-canvas"
              />
            </div>
            <button
              type="submit"
              className="w-full py-2 rounded bg-sage-bg text-sage-text border border-sage-text/40 font-mono uppercase font-semibold"
            >
              Settle Balance
            </button>
          </form>
        </section>
      </div>

      {/* Greedy Cash-Flow Debt Simplifier */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
        <div className="flex items-center gap-2 border-b border-line pb-3">
          <Scale className="w-4 h-4 text-accent" />
          <div>
            <p className="text-[10px] font-mono uppercase text-muted">
              POST /api/ledger/simplify · Greedy Min-Cash-Flow Algorithm
            </p>
            <h2 className="font-serif text-xl font-bold">
              Hostel Wing / Trip Debt Simplifier
            </h2>
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-2">
            <label className="text-xs font-mono text-muted block">
              Enter group debts (one per line: <code>From -&gt; To: Amount</code>)
            </label>
            <textarea
              rows={4}
              value={tripEdgesText}
              onChange={(e) => setTripEdgesText(e.target.value)}
              className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-xs"
            />
            <button
              onClick={() => void handleSimplify()}
              className="px-4 py-2 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase"
            >
              Minimize Transfers
            </button>
          </div>
          <div className="p-4 rounded-lg border border-line bg-canvas space-y-2 text-xs">
            <p className="font-mono uppercase text-[11px] text-muted">
              Minimized Settlement Plan
            </p>
            {simplifyResult ? (
              <>
                <p className="font-mono text-sage-text font-semibold">
                  Reduced {simplifyResult.original_count} debts →{" "}
                  {simplifyResult.minimized_count} transfer(s)
                </p>
                {simplifyResult.transfers.map((tr, i) => (
                  <div
                    key={i}
                    className="p-2.5 rounded border border-line bg-paper font-mono flex justify-between"
                  >
                    <span>
                      <strong>{tr.from_person}</strong> → <strong>{tr.to_person}</strong>
                    </span>
                    <span className="text-accent font-bold">₹{tr.amount_inr.toFixed(2)}</span>
                  </div>
                ))}
              </>
            ) : (
              <p className="text-muted">Click &ldquo;Minimize Transfers&rdquo; to compute.</p>
            )}
          </div>
        </div>
      </section>

      {/* UPI Deep Link & QR Modal */}
      {upiModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-black/50" onClick={() => setUpiModal(null)} />
          <div className="relative z-10 max-w-sm w-full p-6 rounded-xl border border-line bg-paper space-y-4 text-center">
            <div className="flex justify-between items-center border-b border-line pb-2">
              <h3 className="font-serif font-bold text-lg">UPI Settlement QR</h3>
              <button onClick={() => setUpiModal(null)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <p className="text-sm font-medium">
              {upiModal.contact_name} · ₹{upiModal.amount_inr.toFixed(2)}
            </p>
            {upiModal.upi_uri ? (
              <>
                <div className="p-4 bg-white rounded-lg inline-block mx-auto border border-line">
                  <QRCodeSVG value={upiModal.upi_uri} size={184} />
                </div>
                <p className="text-[11px] font-mono text-muted break-all">
                  {upiModal.upi_uri}
                </p>
                <a
                  href={upiModal.upi_uri}
                  className="block w-full py-2 rounded bg-accent text-white text-xs font-mono uppercase"
                >
                  Open in UPI App
                </a>
              </>
            ) : (
              <p className="text-xs text-muted">
                Add a UPI ID for {upiModal.contact_name} (and have a non-zero balance) to
                generate a scannable QR code.
              </p>
            )}
          </div>
        </div>
      )}

      {/* Shareable Receipt Card Modal */}
      {receiptModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="fixed inset-0 bg-black/50" onClick={() => setReceiptModal(null)} />
          <div className="relative z-10 max-w-lg w-full p-6 rounded-xl border border-line bg-paper space-y-4">
            <div className="flex justify-between items-center border-b border-line pb-2">
              <h3 className="font-serif font-bold text-lg">
                Receipt Card — {receiptModal.contact_name}
              </h3>
              <button onClick={() => setReceiptModal(null)}>
                <X className="w-4 h-4" />
              </button>
            </div>
            <pre className="p-3.5 rounded-lg border border-line bg-canvas text-[11px] font-mono whitespace-pre-wrap max-h-64 overflow-y-auto">
              {receiptModal.itemized_text}
            </pre>
            <div className="flex flex-wrap gap-2 justify-end">
              <button
                onClick={() => {
                  void navigator.clipboard.writeText(receiptModal.itemized_text);
                  setStatusMsg("Copied itemized receipt text to clipboard.");
                }}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded border border-line bg-canvas text-xs font-mono"
              >
                <Copy className="w-3.5 h-3.5" /> Copy Text Block
              </button>
              <a
                href={`${API_BASE}${receiptModal.png_download_url}`}
                download={receiptModal.exported_png_filename}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded bg-accent text-white text-xs font-mono"
              >
                <Download className="w-3.5 h-3.5" /> Download PNG Card
              </a>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
