"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Download, RotateCcw, Save, Upload } from "lucide-react";
import { api, formatHHMM, notifyWorkspaceUpdated } from "@/lib/api";
import type { UserProfile } from "@/lib/types";

const MODULE_LABELS: Record<string, string> = {
  timeline: "Today's Schedule & Dynamic Wake-Up",
  beat_ai: "Beat the AI Study Challenge & Focus Timer",
  attendance: "Attendance & Safe-Skip Alerts",
  exams: "SGPA Trajectory & Upcoming Exams",
  ledger: "Hostel Net IOU Summary (hide for Day Scholars)",
  hackathons: "Hackathon Radar Matches",
};

export default function SettingsPage() {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [fullName, setFullName] = useState("");
  const [collegeName, setCollegeName] = useState("");
  const [semester, setSemester] = useState("");
  const [prepBuffer, setPrepBuffer] = useState("45");
  const [sleepCap, setSleepCap] = useState("09:00");
  const [chronotype, setChronotype] = useState<"morning" | "afternoon" | "night">(
    "morning"
  );
  const [threshold, setThreshold] = useState("75");
  const [labBatch, setLabBatch] = useState("B1");
  const [campusCity, setCampusCity] = useState("Bengaluru");
  const [campusLat, setCampusLat] = useState("12.9716");
  const [campusLng, setCampusLng] = useState("77.5946");
  const [hackathonDomains, setHackathonDomains] = useState(
    "AI/ML, Systems, Developer Tools"
  );
  const [radiusKm, setRadiusKm] = useState("50");
  const [modules, setModules] = useState<Record<string, boolean>>({});
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const importRef = useRef<HTMLInputElement | null>(null);

  const loadProfile = useCallback(async () => {
    try {
      const p = await api.getProfile();
      setProfile(p);
      setFullName(p.full_name);
      setCollegeName(p.college_name);
      setSemester(p.semester);
      setPrepBuffer(String(p.wake_up_prep_buffer_mins));
      setSleepCap(p.sleep_anchor_cap_time ? formatHHMM(p.sleep_anchor_cap_time) : "");
      setChronotype(p.chronotype);
      setThreshold(String(p.attendance_threshold));
      setLabBatch(p.enrolled_lab_batch ?? "");
      setCampusCity(p.campus_city);
      setCampusLat(p.campus_lat !== null && p.campus_lat !== undefined ? String(p.campus_lat) : "");
      setCampusLng(p.campus_lng !== null && p.campus_lng !== undefined ? String(p.campus_lng) : "");
      setHackathonDomains((p.hackathon_domains ?? []).join(", "));
      setRadiusKm(String(p.offline_travel_radius_km));
      setModules(p.enabled_dashboard_modules ?? {});
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load profile");
    }
  }, []);

  useEffect(() => {
    void loadProfile();
  }, [loadProfile]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMsg(null);
    setStatusMsg(null);
    try {
      const parsedDomains = hackathonDomains
        .split(",")
        .map((d) => d.trim())
        .filter(Boolean);
      await api.updateProfile({
        full_name: fullName,
        college_name: collegeName,
        semester,
        wake_up_prep_buffer_mins: Number(prepBuffer),
        sleep_anchor_cap_time: sleepCap ? `${sleepCap}:00` : null,
        clear_sleep_anchor_cap: !sleepCap,
        chronotype,
        attendance_threshold: Number(threshold),
        enrolled_lab_batch: labBatch.trim() || null,
        campus_city: campusCity,
        campus_lat: campusLat.trim() ? Number(campusLat) : null,
        campus_lng: campusLng.trim() ? Number(campusLng) : null,
        hackathon_domains: parsedDomains,
        offline_travel_radius_km: Number(radiusKm),
        enabled_dashboard_modules: modules,
      });
      setStatusMsg("Preferences saved to local SQLite database.");
      notifyWorkspaceUpdated();
      await loadProfile();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Save failed");
    }
  };

  const handleExport = async () => {
    try {
      const data = await api.exportSemesterJson();
      const blob = new Blob([JSON.stringify(data, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "student_os_semester_template.json";
      a.click();
      URL.revokeObjectURL(url);
      setStatusMsg(
        "Exported JSON template (and archived copy in ./local_data/exports/)."
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Export failed");
    }
  };

  const handleImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    try {
      const parsed = JSON.parse(await f.text()) as Record<string, unknown>;
      await api.importSemesterJson(parsed, true);
      setStatusMsg("Imported semester JSON template cleanly.");
      notifyWorkspaceUpdated();
      await loadProfile();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Import failed");
    } finally {
      if (importRef.current) importRef.current.value = "";
    }
  };

  const handleResetDemo = async () => {
    try {
      await api.seedDemo(true);
      setStatusMsg("Reset and re-seeded Semester 5 CSE demo workspace.");
      notifyWorkspaceUpdated();
      await loadProfile();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Reset failed");
    }
  };

  return (
    <div className="space-y-8 max-w-4xl">
      <div className="border-b border-line pb-6">
        <p className="text-xs font-mono uppercase tracking-[0.18em] text-muted">
          Local-First Configuration
        </p>
        <h1 className="font-serif text-3xl font-bold mt-1">
          Settings, Circadian Buffers &amp; Module Toggles
        </h1>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-sm">
          {errorMsg}
        </div>
      )}
      {statusMsg && (
        <div className="p-3.5 rounded-lg border border-sage-text/30 bg-sage-bg text-sage-text text-sm">
          {statusMsg}
        </div>
      )}

      {profile && (
        <form onSubmit={handleSave} className="space-y-6">
          <section className="p-6 rounded-xl border border-line bg-paper grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-mono text-muted mb-1">Full Name</label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">College</label>
              <input
                type="text"
                value={collegeName}
                onChange={(e) => setCollegeName(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">Semester</label>
              <input
                type="text"
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Enrolled Lab Batch
              </label>
              <input
                type="text"
                value={labBatch}
                onChange={(e) => setLabBatch(e.target.value)}
                placeholder="B1"
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Wake-Up Prep / Commute Buffer (mins)
              </label>
              <input
                type="number"
                min={0}
                max={240}
                value={prepBuffer}
                onChange={(e) => setPrepBuffer(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Sleep Anchor Cap Time (optional circadian ceiling)
              </label>
              <input
                type="time"
                value={sleepCap}
                onChange={(e) => setSleepCap(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Attendance Threshold (%)
              </label>
              <input
                type="number"
                step="0.5"
                min={1}
                max={100}
                value={threshold}
                onChange={(e) => setThreshold(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">Chronotype</label>
              <select
                value={chronotype}
                onChange={(e) =>
                  setChronotype(
                    e.target.value as "morning" | "afternoon" | "night"
                  )
                }
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              >
                <option value="morning">Morning Lark</option>
                <option value="afternoon">Afternoon Peak</option>
                <option value="night">Night Owl</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">Campus City</label>
              <input
                type="text"
                value={campusCity}
                onChange={(e) => setCampusCity(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Offline Hackathon Travel Radius (km)
              </label>
              <input
                type="number"
                min={0}
                max={5000}
                value={radiusKm}
                onChange={(e) => setRadiusKm(e.target.value)}
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Campus Latitude (for Haversine distance)
              </label>
              <input
                type="number"
                step="0.0001"
                value={campusLat}
                onChange={(e) => setCampusLat(e.target.value)}
                placeholder="12.9716"
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-mono text-muted mb-1">
                Campus Longitude (for Haversine distance)
              </label>
              <input
                type="number"
                step="0.0001"
                value={campusLng}
                onChange={(e) => setCampusLng(e.target.value)}
                placeholder="77.5946"
                className="w-full px-3 py-2 rounded border border-line bg-canvas font-mono text-sm"
              />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-mono text-muted mb-1">
                Hackathon Interest Domains (comma-separated, used for semantic scoring)
              </label>
              <input
                type="text"
                value={hackathonDomains}
                onChange={(e) => setHackathonDomains(e.target.value)}
                placeholder="AI/ML, Systems, Developer Tools, FinTech"
                className="w-full px-3 py-2 rounded border border-line bg-canvas text-sm"
              />
            </div>
          </section>

          {/* Modular Dashboard Toggles */}
          <section className="p-6 rounded-xl border border-line bg-paper space-y-3">
            <h2 className="font-serif text-lg font-bold">
              Modular Dashboard Widget Visibility
            </h2>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {Object.entries(MODULE_LABELS).map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center gap-2.5 p-3 rounded-lg border border-line bg-canvas cursor-pointer text-sm"
                >
                  <input
                    type="checkbox"
                    checked={modules[key] !== false}
                    onChange={(e) =>
                      setModules((prev) => ({ ...prev, [key]: e.target.checked }))
                    }
                    className="accent-[#B23A2E]"
                  />
                  <span>{label}</span>
                </label>
              ))}
            </div>
          </section>

          <button
            type="submit"
            className="inline-flex items-center gap-2 px-5 py-2.5 rounded-md bg-accent hover:bg-accent-hover text-white text-sm font-medium"
          >
            <Save className="w-4 h-4" /> Save Preferences
          </button>
        </form>
      )}

      {/* Shareable Templates & Demo Data */}
      <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
        <h2 className="font-serif text-lg font-bold">
          Shareable Semester Templates &amp; Demo Workspace
        </h2>
        <div className="flex flex-wrap gap-3">
          <button
            onClick={() => void handleExport()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md border border-line bg-canvas hover:bg-subtle text-xs font-mono"
          >
            <Download className="w-4 h-4" /> Export Timetable &amp; Syllabus JSON
          </button>

          <input
            ref={importRef}
            type="file"
            accept=".json"
            onChange={handleImport}
            className="hidden"
          />
          <button
            onClick={() => importRef.current?.click()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md border border-line bg-canvas hover:bg-subtle text-xs font-mono"
          >
            <Upload className="w-4 h-4" /> Import JSON Template
          </button>

          <button
            onClick={() => void handleResetDemo()}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-md border border-crimson-text/40 bg-crimson-bg text-crimson-text text-xs font-mono"
          >
            <RotateCcw className="w-4 h-4" /> Reset to CSE Demo Dataset
          </button>
        </div>
      </section>
    </div>
  );
}
