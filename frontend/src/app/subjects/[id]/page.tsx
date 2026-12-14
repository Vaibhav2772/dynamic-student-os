"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  ArrowLeft,
  Download,
  ExternalLink,
  Eye,
  FileText,
  Link2,
  Plus,
  Search,
  Trash2,
  UploadCloud,
} from "lucide-react";
import { api, getVaultFileUrl } from "@/lib/api";
import type { StudyMaterial, SubjectDetail } from "@/lib/types";

export default function SubjectWorkspacePage() {
  const params = useParams<{ id: string }>();
  const subjectId = Number(params.id);

  const [detail, setDetail] = useState<SubjectDetail | null>(null);
  const [vaultSearch, setVaultSearch] = useState("");
  const [filteredMaterials, setFilteredMaterials] = useState<StudyMaterial[]>([]);
  const [previewMaterial, setPreviewMaterial] = useState<StudyMaterial | null>(null);
  const [markdownContent, setMarkdownContent] = useState<string>("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);

  // Add Unit Form
  const [unitNum, setUnitNum] = useState("1");
  const [unitTitle, setUnitTitle] = useState("");

  // Add Topic Form per unit
  const [topicUnitId, setTopicUnitId] = useState<number>(0);
  const [topicTitle, setTopicTitle] = useState("");
  const [topicWeight, setTopicWeight] = useState<"high_pyq" | "medium" | "low">(
    "high_pyq"
  );

  // Add Lecture Link Form
  const [linkTitle, setLinkTitle] = useState("");
  const [linkUrl, setLinkUrl] = useState("");
  const [linkPlatform, setLinkPlatform] = useState("youtube");
  const [linkNotes, setLinkNotes] = useState("");

  // Vault Upload Form
  const [uploadUnitId, setUploadUnitId] = useState<number>(0);
  const [uploadTags, setUploadTags] = useState("");
  const [dragActive, setDragActive] = useState(false);

  const loadDetail = useCallback(async () => {
    if (!subjectId) return;
    setErrorMsg(null);
    try {
      const res = await api.getSubjectDetail(subjectId);
      setDetail(res);
      setFilteredMaterials(res.study_materials);
      if (res.units.length > 0) {
        setTopicUnitId((prev) => prev || res.units[0].id);
        setUploadUnitId((prev) => prev || res.units[0].id);
        setUnitNum(String(res.units.length + 1));
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load subject");
    }
  }, [subjectId]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  useEffect(() => {
    if (!detail) return;
    const q = vaultSearch.trim().toLowerCase();
    if (!q) {
      setFilteredMaterials(detail.study_materials);
      return;
    }
    setFilteredMaterials(
      detail.study_materials.filter(
        (m) =>
          m.filename.toLowerCase().includes(q) ||
          m.tags.some((t) => t.toLowerCase().includes(q)) ||
          m.unit_title.toLowerCase().includes(q)
      )
    );
  }, [vaultSearch, detail]);

  const openPreview = async (mat: StudyMaterial) => {
    setPreviewMaterial(mat);
    if (mat.file_type === "markdown") {
      try {
        const res = await fetch(getVaultFileUrl(mat.id, false));
        const text = await res.text();
        setMarkdownContent(text);
      } catch {
        setMarkdownContent("*Failed to load Markdown preview.*");
      }
    } else {
      setMarkdownContent("");
    }
  };

  const handleToggleTopic = async (topicId: number, current: boolean) => {
    try {
      await api.updateTopic(topicId, { is_completed: !current });
      await loadDetail();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Topic update failed");
    }
  };

  const handleAddUnit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!unitTitle.trim()) return;
    try {
      await api.createUnit(subjectId, {
        unit_number: Number(unitNum) || 1,
        title: unitTitle.trim(),
      });
      setUnitTitle("");
      await loadDetail();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to add unit");
    }
  };

  const handleAddTopic = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!topicUnitId || !topicTitle.trim()) return;
    try {
      await api.createTopic(topicUnitId, {
        title: topicTitle.trim(),
        exam_weight: topicWeight,
      });
      setTopicTitle("");
      await loadDetail();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to add topic");
    }
  };

  const handleAddLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!linkTitle.trim() || !linkUrl.trim()) return;
    try {
      await api.createLink(subjectId, {
        unit_id: topicUnitId || null,
        title: linkTitle.trim(),
        url: linkUrl.trim(),
        platform: linkPlatform,
        notes: linkNotes.trim() || undefined,
      });
      setLinkTitle("");
      setLinkUrl("");
      setLinkNotes("");
      await loadDetail();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to add lecture link");
    }
  };

  const performFileUpload = async (file: File) => {
    if (!uploadUnitId) {
      setErrorMsg("Create or select a syllabus unit before uploading files.");
      return;
    }
    setUploading(true);
    setErrorMsg(null);
    try {
      const fd = new FormData();
      fd.append("subject_id", String(subjectId));
      fd.append("unit_id", String(uploadUnitId));
      fd.append("tags", uploadTags);
      fd.append("file", file);
      const created = await api.uploadMaterial(fd);
      setUploadTags("");
      await loadDetail();
      await openPreview(created);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "File upload failed");
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteMaterial = async (id: number) => {
    try {
      await api.deleteMaterial(id);
      if (previewMaterial?.id === id) {
        setPreviewMaterial(null);
      }
      await loadDetail();
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Delete failed");
    }
  };

  if (!detail) {
    return (
      <div className="space-y-4">
        <Link
          href="/subjects"
          className="inline-flex items-center gap-1.5 text-xs font-mono text-accent hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Subject Hub
        </Link>
        <p className="text-sm text-muted">{errorMsg ?? "Loading subject workspace..."}</p>
      </div>
    );
  }

  const { summary } = detail;

  return (
    <div className="space-y-8">
      {/* Top Subject Header */}
      <div className="space-y-4 border-b border-line pb-6">
        <Link
          href="/subjects"
          className="inline-flex items-center gap-1.5 text-xs font-mono text-accent hover:underline"
        >
          <ArrowLeft className="w-3.5 h-3.5" /> Back to Subject Hub
        </Link>

        <div className="flex flex-col md:flex-row md:items-end justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-xs font-bold px-2.5 py-0.5 rounded bg-accent text-white">
                {summary.code}
              </span>
              <span className="font-mono text-xs text-muted">
                {summary.credits} Credits · Target {summary.target_grade}
              </span>
            </div>
            <h1 className="font-serif text-3xl font-bold mt-1.5">{summary.name}</h1>
          </div>

          <div className="flex flex-wrap items-center gap-4">
            <div className="px-4 py-2.5 rounded-lg border border-line bg-paper">
              <p className="text-[11px] font-mono uppercase text-muted">
                Syllabus Completion
              </p>
              <p className="font-mono text-xl font-bold text-accent">
                {summary.completion_pct}%{" "}
                <span className="text-xs font-normal text-muted">
                  (PYQ: {summary.weighted_completion_pct}%)
                </span>
              </p>
            </div>
            <div className="px-4 py-2.5 rounded-lg border border-line bg-paper">
              <p className="text-[11px] font-mono uppercase text-muted">Attendance</p>
              <p className="font-mono text-xl font-bold">
                {detail.attendance.attendance_pct}%{" "}
                <span className="text-xs font-normal text-muted">
                  ({detail.attendance.safe_skips} safe skips)
                </span>
              </p>
            </div>
          </div>
        </div>
      </div>

      {errorMsg && (
        <div className="p-3.5 rounded-lg border border-crimson-text/30 bg-crimson-bg text-crimson-text text-sm">
          {errorMsg}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left Column: Hierarchical Units & Weighted PYQ Topics + Lecture Links */}
        <div className="lg:col-span-6 space-y-6">
          <section className="p-6 rounded-xl border border-line bg-paper space-y-5">
            <div className="border-b border-line pb-3">
              <h2 className="font-serif text-xl font-bold">
                Syllabus Units &amp; PYQ-Weighted Topics
              </h2>
              <p className="text-xs text-muted mt-0.5">
                Check off topics to recompute real-time subject completion.
              </p>
            </div>

            {detail.units.map((unit) => (
              <div
                key={unit.id}
                className="p-4 rounded-lg border border-line bg-canvas space-y-3"
              >
                <div className="flex items-center justify-between">
                  <h3 className="font-serif font-bold text-base">
                    Unit {unit.unit_number}: {unit.title}
                  </h3>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-muted">
                      {unit.completion_pct}%
                    </span>
                    <button
                      type="button"
                      onClick={() =>
                        void api
                          .deleteUnit(unit.id)
                          .then(() => loadDetail())
                          .catch((err) =>
                            setErrorMsg(
                              err instanceof Error ? err.message : "Failed to delete unit"
                            )
                          )
                      }
                      className="text-muted hover:text-crimson-text p-0.5"
                      title="Delete unit"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>

                <div className="space-y-2">
                  {unit.topics.map((topic) => (
                    <div
                      key={topic.id}
                      className="flex items-start justify-between gap-3 p-2.5 rounded border border-line bg-paper hover:border-accent/60 transition"
                    >
                      <label className="flex items-start gap-2.5 cursor-pointer flex-1 min-w-0">
                        <input
                          type="checkbox"
                          checked={topic.is_completed}
                          onChange={() =>
                            void handleToggleTopic(topic.id, topic.is_completed)
                          }
                          className="mt-1 accent-[#B23A2E]"
                        />
                        <span
                          className={`text-sm ${
                            topic.is_completed ? "line-through text-muted" : ""
                          }`}
                        >
                          {topic.title}
                        </span>
                      </label>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <span
                          className={`text-[10px] font-mono uppercase px-2 py-0.5 rounded font-semibold ${
                            topic.exam_weight === "high_pyq"
                              ? "bg-crimson-bg text-crimson-text"
                              : topic.exam_weight === "medium"
                              ? "bg-amber-bg text-amber-text"
                              : "bg-subtle text-muted"
                          }`}
                        >
                          {topic.exam_weight === "high_pyq"
                            ? "High / PYQ"
                            : topic.exam_weight}
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            void api
                              .deleteTopic(topic.id)
                              .then(() => loadDetail())
                              .catch((err) =>
                                setErrorMsg(
                                  err instanceof Error
                                    ? err.message
                                    : "Failed to delete topic"
                                )
                              )
                          }
                          className="text-muted hover:text-crimson-text p-0.5"
                          title="Delete topic"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}

            {/* Add Unit + Add Topic Controls */}
            <div className="pt-3 border-t border-line space-y-3">
              <form onSubmit={handleAddUnit} className="flex gap-2">
                <input
                  type="number"
                  min={1}
                  max={20}
                  value={unitNum}
                  onChange={(e) => setUnitNum(e.target.value)}
                  className="w-16 px-2.5 py-1.5 rounded border border-line bg-canvas font-mono text-xs"
                  placeholder="#"
                />
                <input
                  type="text"
                  value={unitTitle}
                  onChange={(e) => setUnitTitle(e.target.value)}
                  placeholder="New Unit Title..."
                  className="flex-1 px-3 py-1.5 rounded border border-line bg-canvas text-xs"
                />
                <button
                  type="submit"
                  className="px-3 py-1.5 rounded bg-subtle hover:bg-line text-xs font-mono"
                >
                  + Unit
                </button>
              </form>

              {detail.units.length > 0 && (
                <form
                  onSubmit={handleAddTopic}
                  className="grid grid-cols-1 sm:grid-cols-4 gap-2"
                >
                  <select
                    value={topicUnitId}
                    onChange={(e) => setTopicUnitId(Number(e.target.value))}
                    className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs font-mono"
                  >
                    {detail.units.map((u) => (
                      <option key={u.id} value={u.id}>
                        Unit {u.unit_number}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={topicTitle}
                    onChange={(e) => setTopicTitle(e.target.value)}
                    placeholder="Add syllabus topic..."
                    className="sm:col-span-2 px-3 py-1.5 rounded border border-line bg-canvas text-xs"
                  />
                  <div className="flex gap-1">
                    <select
                      value={topicWeight}
                      onChange={(e) =>
                        setTopicWeight(
                          e.target.value as "high_pyq" | "medium" | "low"
                        )
                      }
                      className="w-24 px-1.5 py-1.5 rounded border border-line bg-canvas text-[11px] font-mono"
                    >
                      <option value="high_pyq">High PYQ</option>
                      <option value="medium">Medium</option>
                      <option value="low">Low</option>
                    </select>
                    <button
                      type="submit"
                      className="flex-1 px-2.5 py-1.5 rounded bg-accent text-white text-xs font-mono"
                    >
                      <Plus className="w-3.5 h-3.5 inline" />
                    </button>
                  </div>
                </form>
              )}
            </div>
          </section>

          {/* Topic-Mapped Lecture Hyperlinks */}
          <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
            <div className="flex items-center gap-2 border-b border-line pb-3">
              <Link2 className="w-4 h-4 text-accent" />
              <h2 className="font-serif text-lg font-bold">
                Topic-Mapped Lecture Hyperlinks
              </h2>
            </div>

            {detail.lecture_links.length === 0 ? (
              <p className="text-xs text-muted">
                Attach NPTEL playlists, YouTube timestamps, or reference slides here.
              </p>
            ) : (
              <div className="space-y-2.5">
                {detail.lecture_links.map((lk) => (
                  <div
                    key={lk.id}
                    className="p-3 rounded-lg border border-line bg-canvas flex items-start justify-between gap-3"
                  >
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-subtle">
                          {lk.platform}
                        </span>
                        <a
                          href={lk.url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-sm font-medium text-accent hover:underline inline-flex items-center gap-1 truncate"
                        >
                          {lk.title} <ExternalLink className="w-3 h-3 shrink-0" />
                        </a>
                      </div>
                      {lk.notes && (
                        <p className="text-xs text-muted">{lk.notes}</p>
                      )}
                    </div>
                    <button
                      onClick={() =>
                        void api.deleteLink(lk.id).then(() => loadDetail())
                      }
                      className="text-crimson-text p-1"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <form onSubmit={handleAddLink} className="space-y-2 pt-2 border-t border-line">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <input
                  type="text"
                  placeholder="Lecture / Playlist Title"
                  value={linkTitle}
                  onChange={(e) => setLinkTitle(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs"
                />
                <input
                  type="url"
                  placeholder="https://youtube.com/..."
                  value={linkUrl}
                  onChange={(e) => setLinkUrl(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs font-mono"
                />
                <select
                  value={linkPlatform}
                  onChange={(e) => setLinkPlatform(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-canvas text-xs font-mono"
                >
                  <option value="youtube">YouTube</option>
                  <option value="nptel">NPTEL</option>
                  <option value="slides">Slides</option>
                  <option value="other">Other</option>
                </select>
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Timestamp or revision note (optional)"
                  value={linkNotes}
                  onChange={(e) => setLinkNotes(e.target.value)}
                  className="flex-1 px-2.5 py-1.5 rounded border border-line bg-canvas text-xs"
                />
                <button
                  type="submit"
                  className="px-3.5 py-1.5 rounded bg-accent text-white text-xs font-mono"
                >
                  Attach Link
                </button>
              </div>
            </form>
          </section>
        </div>

        {/* Right Column: Local Material Vault + Inline Previewer */}
        <div className="lg:col-span-6 space-y-6">
          <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
            <div className="flex items-center justify-between border-b border-line pb-3">
              <div>
                <p className="text-[11px] font-mono uppercase text-muted">
                  ./local_data/vault/{summary.slug}/
                </p>
                <h2 className="font-serif text-xl font-bold">Local Material Vault</h2>
              </div>
            </div>

            {/* Drag-and-Drop Uploader */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                const droppedFile = e.dataTransfer.files?.[0];
                if (droppedFile) void performFileUpload(droppedFile);
              }}
              className={`p-5 rounded-lg border-2 border-dashed transition text-center space-y-3 ${
                dragActive
                  ? "border-accent bg-accent-soft"
                  : "border-line bg-canvas"
              }`}
            >
              <UploadCloud className="w-7 h-7 text-accent mx-auto" />
              <p className="text-xs text-muted">
                Drag &amp; drop PDFs, Markdown notes, images, or slides directly into your
                local vault
              </p>
              <div className="flex flex-wrap items-center justify-center gap-2">
                <select
                  value={uploadUnitId}
                  onChange={(e) => setUploadUnitId(Number(e.target.value))}
                  className="px-2.5 py-1.5 rounded border border-line bg-paper text-xs font-mono"
                >
                  {detail.units.map((u) => (
                    <option key={u.id} value={u.id}>
                      Unit {u.unit_number}: {u.title}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Tags (comma-separated: PYQ, Slides)"
                  value={uploadTags}
                  onChange={(e) => setUploadTags(e.target.value)}
                  className="px-2.5 py-1.5 rounded border border-line bg-paper text-xs w-52"
                />
                <label className="px-3.5 py-1.5 rounded bg-accent hover:bg-accent-hover text-white text-xs font-mono cursor-pointer">
                  {uploading ? "Saving..." : "Choose File"}
                  <input
                    type="file"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) void performFileUpload(f);
                      e.target.value = "";
                    }}
                  />
                </label>
              </div>
            </div>

            {/* Search Filter */}
            <div className="relative">
              <Search className="w-4 h-4 text-muted absolute left-3 top-2.5" />
              <input
                type="text"
                placeholder="Search vault by filename, tag, or unit..."
                value={vaultSearch}
                onChange={(e) => setVaultSearch(e.target.value)}
                className="w-full pl-9 pr-3 py-2 rounded-lg border border-line bg-canvas text-xs"
              />
            </div>

            {/* Vault File List */}
            <div className="space-y-2">
              {filteredMaterials.length === 0 ? (
                <p className="text-xs text-muted py-3 text-center">
                  No matching files in local vault.
                </p>
              ) : (
                filteredMaterials.map((mat) => (
                  <div
                    key={mat.id}
                    className="p-3 rounded-lg border border-line bg-canvas flex items-center justify-between gap-3"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-2">
                        <FileText className="w-4 h-4 text-accent shrink-0" />
                        <span className="font-mono text-xs font-semibold truncate">
                          {mat.filename}
                        </span>
                        <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-subtle">
                          {mat.file_type}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 text-[11px] font-mono text-muted">
                        <span>{mat.unit_title}</span>
                        <span>·</span>
                        <span>{(mat.file_size_bytes / 1024).toFixed(1)} KB</span>
                        {mat.tags.map((tg) => (
                          <span
                            key={tg}
                            className="px-1.5 py-0.2 rounded bg-accent-soft text-accent"
                          >
                            #{tg}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        onClick={() => void openPreview(mat)}
                        className="p-1.5 rounded border border-line bg-paper hover:border-accent"
                        title="Inline Preview"
                      >
                        <Eye className="w-3.5 h-3.5" />
                      </button>
                      <a
                        href={getVaultFileUrl(mat.id, true)}
                        className="p-1.5 rounded border border-line bg-paper hover:border-accent"
                        title="Download"
                      >
                        <Download className="w-3.5 h-3.5" />
                      </a>
                      <button
                        onClick={() => void handleDeleteMaterial(mat.id)}
                        className="p-1.5 rounded border border-line bg-paper text-crimson-text hover:border-crimson-text"
                        title="Delete"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </section>

          {/* Inline PDF / Markdown / Image Preview Pane */}
          {previewMaterial && (
            <section className="p-6 rounded-xl border border-line bg-paper space-y-4">
              <div className="flex items-center justify-between border-b border-line pb-3">
                <div>
                  <p className="text-[11px] font-mono uppercase text-muted">
                    Inline Vault Preview
                  </p>
                  <h3 className="font-mono text-sm font-bold">
                    {previewMaterial.filename}
                  </h3>
                </div>
                <button
                  onClick={() => setPreviewMaterial(null)}
                  className="text-xs font-mono text-muted hover:text-ink"
                >
                  Close ✕
                </button>
              </div>

              {previewMaterial.file_type === "pdf" && (
                <iframe
                  src={getVaultFileUrl(previewMaterial.id, false)}
                  title={previewMaterial.filename}
                  className="w-full h-[520px] rounded-lg border border-line bg-white"
                />
              )}

              {previewMaterial.file_type === "image" && (
                /* eslint-disable-next-line @next/next/no-img-element */
                <img
                  src={getVaultFileUrl(previewMaterial.id, false)}
                  alt={previewMaterial.filename}
                  className="max-h-[520px] mx-auto rounded-lg border border-line"
                />
              )}

              {previewMaterial.file_type === "markdown" && (
                <div className="p-4 rounded-lg border border-line bg-canvas md-preview max-w-none space-y-2 text-sm leading-relaxed">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>
                    {markdownContent}
                  </ReactMarkdown>
                </div>
              )}

              {!["pdf", "image", "markdown"].includes(previewMaterial.file_type) && (
                <div className="p-6 text-center text-xs text-muted space-y-2">
                  <p>
                    Inline preview is supported for PDF, Markdown/Text, and Image files.
                  </p>
                  <a
                    href={getVaultFileUrl(previewMaterial.id, true)}
                    className="inline-block px-3 py-1.5 rounded bg-accent text-white font-mono"
                  >
                    Download {previewMaterial.filename}
                  </a>
                </div>
              )}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
