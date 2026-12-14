"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bookmark,
  CheckCircle2,
  Clock,
  Compass,
  ExternalLink,
  MapPin,
  Sparkles,
  ThumbsDown,
} from "lucide-react";
import { api } from "@/lib/api";
import type { Hackathon } from "@/lib/types";

export default function HackathonRadarPage() {
  const [hackathons, setHackathons] = useState<Hackathon[]>([]);
  const [modeFilter, setModeFilter] = useState<string>("");
  const [clashFilter, setClashFilter] = useState<string>("");
  const [withinRadiusOnly, setWithinRadiusOnly] = useState(false);
  const [includeIgnored, setIncludeIgnored] = useState(false);

  // Agno URL/text parser box
  const [urlInput, setUrlInput] = useState("");
  const [parsingUrl, setParsingUrl] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadHackathons = useCallback(async () => {
    setErrorMsg(null);
    try {
      const data = await api.getHackathons({
        mode: modeFilter || undefined,
        clash_status: clashFilter || undefined,
        within_radius_only: withinRadiusOnly,
        include_ignored: includeIgnored,
      });
      setHackathons(data);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load Hackathon Radar");
    }
  }, [modeFilter, clashFilter, withinRadiusOnly, includeIgnored]);

  useEffect(() => {
    void loadHackathons();
  }, [loadHackathons]);

  const handleParseUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!urlInput.trim()) return;
    setParsingUrl(true);
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.parseHackathonUrl(urlInput.trim(), true);
      setStatusMsg(
        `Parsed & added "${res.saved_hackathon?.title ?? "Hackathon"}" via ${res.model_used}.`
      );
      setUrlInput("");
      await loadHackathons();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "URL parsing failed");
    } finally {
      setParsingUrl(false);
    }
  };

  const handleAction = async (
    hkId: number,
    action: "interested" | "registered" | "ignored"
  ) => {
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const res = await api.performHackathonAction(hkId, action);
      if (action === "registered") {
        setStatusMsg(
          `Registered for "${res.hackathon.title}"! ${
            res.prep_block_summary ?? ""
          }`
        );
      } else if (action === "ignored") {
        setStatusMsg(
          `Marked "${res.hackathon.title}" Not Relevant — similar tracks down-ranked automatically.`
        );
      } else {
        setStatusMsg(`Saved "${res.hackathon.title}" to Interested.`);
      }
      await loadHackathons();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Action failed");
    }
  };

  return (
    <div className="space-y-8">
      <div className="border-b border-line pb-6">
        <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
          Module 7 · Semantic Cosine Match + Haversine Radius + Academic Clash Engine
        </p>
        <h1 className="font-serif text-3xl font-bold mt-1">
          Domain &amp; Location-Aware Hackathon Radar
        </h1>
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

      {/* Paste Event URL / Announcement Parser */}
      <section className="p-5 rounded-xl border border-line bg-paper space-y-3">
        <p className="text-[11px] font-mono uppercase text-muted flex items-center gap-1.5">
          <Sparkles className="w-3.5 h-3.5 text-accent" /> Add Hackathon via Agno URL / Text Parser
        </p>
        <form onSubmit={handleParseUrl} className="flex flex-col sm:flex-row gap-2">
          <input
            type="text"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="Paste Devfolio/Unstop/MLH URL or WhatsApp announcement text..."
            className="flex-1 px-3 py-2 rounded-lg border border-line bg-canvas text-xs"
          />
          <button
            type="submit"
            disabled={parsingUrl || !urlInput.trim()}
            className="px-4 py-2 rounded-lg bg-accent hover:bg-accent-hover text-white text-xs font-mono uppercase disabled:opacity-50"
          >
            {parsingUrl ? "Extracting..." : "Parse & Score"}
          </button>
        </form>
      </section>

      {/* 3-Layer Filter Controls */}
      <div className="flex flex-wrap items-center gap-3 text-xs font-mono">
        <select
          value={modeFilter}
          onChange={(e) => setModeFilter(e.target.value)}
          className="px-3 py-1.5 rounded border border-line bg-paper"
        >
          <option value="">All Modes</option>
          <option value="online">Online Only</option>
          <option value="offline">Offline Only</option>
          <option value="hybrid">Hybrid Only</option>
        </select>

        <select
          value={clashFilter}
          onChange={(e) => setClashFilter(e.target.value)}
          className="px-3 py-1.5 rounded border border-line bg-paper"
        >
          <option value="">All Academic Clash Levels</option>
          <option value="green">Green (Zero Clash)</option>
          <option value="yellow">Yellow (Class / 4–7d Exam)</option>
          <option value="red">Red (Exam Clash)</option>
        </select>

        <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-paper cursor-pointer">
          <input
            type="checkbox"
            checked={withinRadiusOnly}
            onChange={(e) => setWithinRadiusOnly(e.target.checked)}
            className="accent-[#B23A2E]"
          />
          Within Campus Travel Radius
        </label>

        <label className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-line bg-paper cursor-pointer">
          <input
            type="checkbox"
            checked={includeIgnored}
            onChange={(e) => setIncludeIgnored(e.target.checked)}
            className="accent-[#B23A2E]"
          />
          Show Ignored
        </label>
      </div>

      {/* Hackathon Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
        {hackathons.map((hk) => {
          const clashBadge =
            hk.clash_status === "green"
              ? "bg-sage-bg text-sage-text"
              : hk.clash_status === "yellow"
              ? "bg-amber-bg text-amber-text"
              : "bg-crimson-bg text-crimson-text";

          return (
            <article
              key={hk.id}
              className={`p-5 rounded-xl border bg-paper flex flex-col justify-between space-y-4 ${
                hk.user_status === "registered"
                  ? "border-sage-text/60"
                  : hk.user_status === "ignored"
                  ? "border-line opacity-55"
                  : "border-line"
              }`}
            >
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-1.5 font-mono text-[10px] uppercase">
                    <span className="px-2 py-0.5 rounded bg-subtle">
                      {hk.source_platform}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-subtle">{hk.mode}</span>
                    <span className={`px-2 py-0.5 rounded font-bold ${clashBadge}`}>
                      {hk.clash_status} clash
                    </span>
                    {hk.deadline_urgent_48h && (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-crimson-bg text-crimson-text font-bold">
                        <Clock className="w-3 h-3" /> {hk.hours_to_deadline}h left!
                      </span>
                    )}
                  </div>
                  <span className="font-mono text-xs font-bold text-accent">
                    {hk.domain_match_score.toFixed(0)}% Match
                  </span>
                </div>

                <div>
                  <a
                    href={hk.url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-serif text-lg font-bold hover:text-accent inline-flex items-center gap-1.5"
                  >
                    {hk.title} <ExternalLink className="w-3.5 h-3.5 shrink-0" />
                  </a>
                  <p className="text-xs text-muted mt-1 line-clamp-2">{hk.description}</p>
                </div>

                {/* Themes & Geo Distance */}
                <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono">
                  {hk.themes.map((t) => (
                    <span
                      key={t}
                      className="px-2 py-0.5 rounded bg-accent-soft text-accent"
                    >
                      #{t}
                    </span>
                  ))}
                  {hk.mode !== "online" && hk.distance_km !== null && (
                    <span
                      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded ${
                        hk.within_travel_radius
                          ? "bg-sage-bg text-sage-text"
                          : "bg-amber-bg text-amber-text"
                      }`}
                    >
                      <MapPin className="w-3 h-3" />
                      {hk.city ?? "Venue"} ({hk.distance_km} km
                      {!hk.within_travel_radius ? " · Outside radius" : ""})
                    </span>
                  )}
                </div>

                {/* Academic Clash Details */}
                <div className="p-2.5 rounded-lg border border-line bg-canvas text-[11px] space-y-1">
                  <p className="font-mono text-muted">
                    Dates: <strong className="text-ink">{hk.start_date}</strong> →{" "}
                    <strong className="text-ink">{hk.end_date}</strong>
                  </p>
                  <p className="flex items-start gap-1.5">
                    <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5 text-amber-text" />
                    <span>{hk.clash_details}</span>
                  </p>
                </div>
              </div>

              {/* Action Feedback Loop Buttons */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-line">
                <span className="text-[11px] font-mono uppercase text-muted inline-flex items-center gap-1">
                  <Compass className="w-3.5 h-3.5" /> Status: <strong>{hk.user_status}</strong>
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => void handleAction(hk.id, "registered")}
                    className={`px-3 py-1.5 rounded text-xs font-mono font-semibold ${
                      hk.user_status === "registered"
                        ? "bg-sage-bg text-sage-text border border-sage-text/40"
                        : "bg-accent hover:bg-accent-hover text-white"
                    }`}
                  >
                    {hk.user_status === "registered" ? "✓ Registered" : "I'm In"}
                  </button>
                  <button
                    onClick={() => void handleAction(hk.id, "interested")}
                    className="p-1.5 rounded border border-line bg-canvas hover:border-accent"
                    title="Mark Interested"
                  >
                    <Bookmark className="w-3.5 h-3.5" />
                  </button>
                  <button
                    onClick={() => void handleAction(hk.id, "ignored")}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded border border-line bg-canvas hover:border-crimson-text text-xs font-mono text-muted hover:text-crimson-text"
                    title="Down-rank similar tracks"
                  >
                    <ThumbsDown className="w-3 h-3" /> Not Relevant
                  </button>
                </div>
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
