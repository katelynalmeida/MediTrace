import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Eye,
  FileText,
  Maximize2,
  Minimize2,
  RotateCw,
  Sliders,
  Sparkles,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import { apiRequest, getRecordFileUrl } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function DocumentViewerModal({
  record,
  recordsList = [],
  onClose,
  onSelectRecord,
  onUpdated,
}) {
  const { user, addToast } = useAuth();
  const [detail, setDetail] = useState(record);
  const [activeTab, setActiveTab] = useState('summary'); // summary | extracted | raw
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [brightness, setBrightness] = useState(100);
  const [contrast, setContrast] = useState(100);
  const [grayscale, setGrayscale] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [textContent, setTextContent] = useState('');
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    if (!record) return;
    setDetail(record);
    setZoom(1);
    setRotation(0);
    setBrightness(100);
    setContrast(100);
    setGrayscale(false);

    apiRequest(`/records/${record.id}`)
      .then((d) => setDetail(d.record))
      .catch(() => {});

    if (record.document_type === 'text' || record.document_type === 'signal') {
      fetch(getRecordFileUrl(record.id, false))
        .then((r) => r.text())
        .then((t) => setTextContent(t))
        .catch(() => setTextContent(record.raw_text || ''));
    }
  }, [record]);

  if (!record || !detail) return null;

  const currentIdx = recordsList.findIndex((r) => r.id === detail.id);
  const hasPrev = currentIdx > 0;
  const hasNext = currentIdx >= 0 && currentIdx < recordsList.length - 1;

  const fileUrl = getRecordFileUrl(detail.id, false);
  const downloadUrl = getRecordFileUrl(detail.id, true);
  const isImage = detail.document_type === 'image';
  const isPdf = detail.document_type === 'pdf';

  const handleRegenerateSummary = async () => {
    setLoadingSummary(true);
    try {
      const res = await apiRequest('/ai/summarize', {
        method: 'POST',
        body: JSON.stringify({ record_id: detail.id, regenerate: true }),
      });
      setDetail((prev) => ({ ...prev, ai_summary: res.summary }));
      addToast('AI summary regenerated.', 'success');
      if (onUpdated) onUpdated();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoadingSummary(false);
    }
  };

  const handleMarkVerified = async () => {
    setVerifying(true);
    try {
      const res = await apiRequest(`/records/${detail.id}`, {
        method: 'PUT',
        body: JSON.stringify({ review_status: 'verified' }),
      });
      setDetail(res.record);
      addToast('Record marked as verified.', 'success');
      if (onUpdated) onUpdated();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/75 backdrop-blur-xs flex items-center justify-center p-2 sm:p-4">
      <div
        className={`bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden transition-all ${
          fullscreen ? 'w-full h-full' : 'w-full max-w-6xl h-[90vh]'
        }`}
      >
        {/* Top Modal Header */}
        <div className="px-5 py-3.5 bg-slate-900 text-white flex items-center justify-between gap-4">
          <div className="min-w-0">
            <div className="flex items-center gap-2.5">
              <FileText className="h-5 w-5 text-teal-400 shrink-0" />
              <h3 className="font-display font-bold text-base sm:text-lg truncate">
                {detail.title}
              </h3>
              <span
                className={`text-[11px] font-semibold px-2.5 py-0.5 rounded-full ${
                  detail.review_status === 'verified'
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                    : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                }`}
              >
                {detail.review_status === 'verified' ? 'Verified' : 'Pending Review'}
              </span>
            </div>
            <p className="text-xs text-slate-400 mt-0.5 truncate">
              {detail.patient_name} ({detail.patient_code}) • {detail.record_date} •{' '}
              {detail.hospital_or_lab || 'Uploaded Record'}
            </p>
          </div>

          <div className="flex items-center gap-1.5 shrink-0">
            {recordsList.length > 1 && (
              <>
                <button
                  disabled={!hasPrev}
                  onClick={() => hasPrev && onSelectRecord(recordsList[currentIdx - 1])}
                  className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-35 transition-colors"
                  title="Previous Document"
                >
                  <ChevronLeft className="h-4 w-4" />
                </button>
                <button
                  disabled={!hasNext}
                  onClick={() => hasNext && onSelectRecord(recordsList[currentIdx + 1])}
                  className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 disabled:opacity-35 transition-colors"
                  title="Next Document"
                >
                  <ChevronRight className="h-4 w-4" />
                </button>
              </>
            )}
            <a
              href={downloadUrl}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors"
              title="Download Original File"
            >
              <Download className="h-4 w-4" />
            </a>
            <button
              onClick={() => setFullscreen((f) => !f)}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 transition-colors"
              title="Toggle Fullscreen"
            >
              {fullscreen ? <Minimize2 className="h-4 w-4" /> : <Maximize2 className="h-4 w-4" />}
            </button>
            <button
              onClick={onClose}
              className="p-2 rounded-lg bg-slate-800 hover:bg-rose-600 transition-colors"
              title="Close Viewer"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Split Content Body */}
        <div className="flex-1 grid grid-cols-1 lg:grid-cols-12 min-h-0">
          {/* Left: Document & Image Viewer */}
          <div className="lg:col-span-7 flex flex-col bg-slate-950 min-h-0 border-b lg:border-b-0 lg:border-r border-slate-800">
            {/* Viewer Controls Toolbar */}
            <div className="px-4 py-2.5 bg-slate-900/90 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
              <div className="flex items-center gap-1.5">
                <button
                  onClick={() => setZoom((z) => Math.max(0.4, +(z - 0.15).toFixed(2)))}
                  className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700"
                  title="Zoom Out"
                >
                  <ZoomOut className="h-4 w-4" />
                </button>
                <span className="px-2 font-mono text-slate-200">{Math.round(zoom * 100)}%</span>
                <button
                  onClick={() => setZoom((z) => Math.min(2.8, +(z + 0.15).toFixed(2)))}
                  className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700"
                  title="Zoom In"
                >
                  <ZoomIn className="h-4 w-4" />
                </button>
                <button
                  onClick={() => setRotation((r) => (r + 90) % 360)}
                  className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 ml-1"
                  title="Rotate 90°"
                >
                  <RotateCw className="h-4 w-4" />
                </button>
              </div>

              {isImage && (
                <div className="flex flex-wrap items-center gap-3">
                  <label className="flex items-center gap-1.5">
                    <Sliders className="h-3.5 w-3.5 text-teal-400" />
                    <span>Bright</span>
                    <input
                      type="range"
                      min="60"
                      max="160"
                      value={brightness}
                      onChange={(e) => setBrightness(Number(e.target.value))}
                      className="w-16 accent-teal-400"
                    />
                  </label>
                  <label className="flex items-center gap-1.5">
                    <span>Contrast</span>
                    <input
                      type="range"
                      min="70"
                      max="180"
                      value={contrast}
                      onChange={(e) => setContrast(Number(e.target.value))}
                      className="w-16 accent-teal-400"
                    />
                  </label>
                  <button
                    onClick={() => setGrayscale((g) => !g)}
                    className={`px-2.5 py-1 rounded-lg border text-[11px] font-medium transition-colors ${
                      grayscale
                        ? 'bg-teal-500 text-slate-950 border-teal-400'
                        : 'bg-slate-800 text-slate-300 border-slate-700'
                    }`}
                  >
                    Grayscale
                  </button>
                  <button
                    onClick={() => {
                      setBrightness(100);
                      setContrast(100);
                      setGrayscale(false);
                      setZoom(1);
                      setRotation(0);
                    }}
                    className="text-slate-400 hover:text-white underline"
                  >
                    Reset
                  </button>
                </div>
              )}
            </div>

            {/* Viewport */}
            <div className="flex-1 overflow-auto flex items-center justify-center p-4">
              {isImage ? (
                <img
                  src={fileUrl}
                  alt={detail.title}
                  className="max-w-full max-h-full object-contain rounded-lg shadow-lg transition-transform duration-150"
                  style={{
                    transform: `scale(${zoom}) rotate(${rotation}deg)`,
                    filter: `brightness(${brightness}%) contrast(${contrast}%) ${
                      grayscale ? 'grayscale(100%)' : ''
                    }`,
                  }}
                />
              ) : isPdf ? (
                <iframe
                  src={fileUrl}
                  title={detail.title}
                  className="w-full h-full min-h-[420px] rounded-lg bg-white"
                />
              ) : (
                <pre className="w-full h-full p-4 rounded-xl bg-slate-900 text-teal-100 text-xs font-mono overflow-auto whitespace-pre-wrap border border-slate-800">
                  {textContent || detail.raw_text || 'No previewable text content.'}
                </pre>
              )}
            </div>

            {isImage && (
              <div className="px-4 py-2 bg-slate-900/90 border-t border-slate-800 text-[11px] text-slate-400 flex items-center justify-between">
                <span>Original uploaded image remains unmodified; display adjustments are non-destructive.</span>
                <span>{detail.modality === 'medical_image' ? 'No automated diagnostic model applied' : 'Document Image'}</span>
              </div>
            )}
          </div>

          {/* Right: Extracted Text + AI Summary Panel */}
          <div className="lg:col-span-5 flex flex-col bg-slate-50 min-h-0">
            <div className="px-4 pt-3 border-b border-slate-200 bg-white flex items-center justify-between">
              <div className="flex gap-1">
                {[
                  { id: 'summary', label: 'AI Summary' },
                  { id: 'extracted', label: `Entities (${detail.extracted_entities?.length || 0})` },
                  { id: 'raw', label: 'OCR Text' },
                ].map((t) => (
                  <button
                    key={t.id}
                    onClick={() => setActiveTab(t.id)}
                    className={`px-3 py-2 text-xs font-semibold border-b-2 transition-colors ${
                      activeTab === t.id
                        ? 'border-teal-600 text-teal-700'
                        : 'border-transparent text-slate-500 hover:text-slate-800'
                    }`}
                  >
                    {t.label}
                  </button>
                ))}
              </div>

              {detail.review_status !== 'verified' && (
                <button
                  onClick={handleMarkVerified}
                  disabled={verifying}
                  className="mb-1.5 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-medium"
                >
                  <CheckCircle2 className="h-3.5 w-3.5" />
                  <span>{verifying ? 'Saving...' : 'Verify'}</span>
                </button>
              )}
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              {activeTab === 'summary' && (
                <>
                  {detail.ai_summary ? (
                    <div className="space-y-3.5">
                      <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 flex items-start gap-2.5 text-xs text-amber-900">
                        <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                        <div>
                          <p className="font-semibold">AI-Generated Clinical Support Notice</p>
                          <p className="mt-0.5 text-amber-800">{detail.ai_summary.disclaimer}</p>
                        </div>
                      </div>

                      {user?.role === 'patient' && (
                        <div className="rounded-xl bg-gradient-to-br from-teal-50 to-blue-50 border border-teal-200 p-4">
                          <div className="flex items-center gap-2 text-teal-800 font-semibold text-sm mb-1.5">
                            <Sparkles className="h-4 w-4 text-teal-600" />
                            <span>Simple Explanation for You</span>
                          </div>
                          <p className="text-sm text-slate-700 leading-relaxed">
                            {detail.ai_summary.patient_friendly_explanation}
                          </p>
                        </div>
                      )}

                      <div className="rounded-xl bg-white border border-slate-200 p-4 shadow-xs">
                        <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1.5">
                          Report Overview
                        </h4>
                        <p className="text-sm text-slate-800 leading-relaxed">
                          {detail.ai_summary.overview}
                        </p>
                      </div>

                      <div className="rounded-xl bg-white border border-slate-200 p-4 shadow-xs">
                        <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                          Important Findings
                        </h4>
                        <ul className="space-y-1.5 text-sm text-slate-700 list-disc pl-4">
                          {(detail.ai_summary.key_findings || []).map((f, i) => (
                            <li key={i}>{f}</li>
                          ))}
                        </ul>
                      </div>

                      {(detail.ai_summary.recorded_measurements || []).length > 0 && (
                        <div className="rounded-xl bg-white border border-slate-200 p-4 shadow-xs">
                          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-2">
                            Recorded Measurements
                          </h4>
                          <div className="flex flex-wrap gap-1.5">
                            {detail.ai_summary.recorded_measurements.map((m, i) => (
                              <span
                                key={i}
                                className="px-2.5 py-1 rounded-lg bg-blue-50 text-blue-800 border border-blue-200 text-xs font-medium"
                              >
                                {m}
                              </span>
                            ))}
                          </div>
                        </div>
                      )}

                      {user?.role === 'doctor' && (
                        <div className="rounded-xl bg-white border border-slate-200 p-4 shadow-xs">
                          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500 mb-1.5">
                            Patient-Friendly Summary Preview
                          </h4>
                          <p className="text-xs text-slate-600 leading-relaxed">
                            {detail.ai_summary.patient_friendly_explanation}
                          </p>
                        </div>
                      )}

                      <div className="rounded-xl bg-slate-100 border border-slate-200 p-3.5 text-xs text-slate-600 space-y-1">
                        <p>
                          <strong className="text-slate-800">Clinician Review Note:</strong>{' '}
                          {detail.ai_summary.professional_review_notes}
                        </p>
                        <p className="text-[11px] text-slate-500">
                          Engine: {detail.ai_summary.model_used}
                        </p>
                      </div>

                      <button
                        onClick={handleRegenerateSummary}
                        disabled={loadingSummary}
                        className="w-full py-2 px-3 rounded-xl border border-teal-200 bg-white hover:bg-teal-50 text-teal-700 text-xs font-semibold transition-colors"
                      >
                        {loadingSummary ? 'Regenerating Summary...' : 'Regenerate AI Summary'}
                      </button>
                    </div>
                  ) : (
                    <div className="text-center py-8">
                      <p className="text-sm text-slate-500 mb-3">
                        No AI summary generated for this document yet.
                      </p>
                      <button
                        onClick={handleRegenerateSummary}
                        disabled={loadingSummary}
                        className="px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold"
                      >
                        {loadingSummary ? 'Generating...' : 'Generate AI Summary'}
                      </button>
                    </div>
                  )}
                </>
              )}

              {activeTab === 'extracted' && (
                <div className="space-y-2.5">
                  {(detail.extracted_entities || []).length === 0 ? (
                    <p className="text-sm text-slate-500 text-center py-8">
                      No structured entities extracted from this file.
                    </p>
                  ) : (
                    detail.extracted_entities.map((ent, idx) => (
                      <div
                        key={ent.id || idx}
                        className="rounded-xl bg-white border border-slate-200 p-3 flex items-center justify-between gap-3"
                      >
                        <div>
                          <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                            {ent.entity_type}
                          </span>
                          <p className="text-sm font-semibold text-slate-900 mt-1">
                            {ent.entity_name}
                          </p>
                          {ent.reference_range && (
                            <p className="text-xs text-slate-500">Ref: {ent.reference_range}</p>
                          )}
                        </div>
                        <div className="text-right">
                          <p className="text-sm font-bold text-teal-700">
                            {ent.entity_value} {ent.unit}
                          </p>
                          <p className="text-[11px] text-slate-400">
                            Conf: {Math.round((ent.confidence || 0.85) * 100)}%
                          </p>
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}

              {activeTab === 'raw' && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span>OCR Engine: {detail.ocr_engine || 'N/A'}</span>
                    <span>Confidence: {Math.round((detail.ocr_confidence || 0) * 100)}%</span>
                  </div>
                  <pre className="p-3.5 rounded-xl bg-white border border-slate-200 text-xs text-slate-800 font-mono whitespace-pre-wrap leading-relaxed">
                    {detail.raw_text || 'No extracted text available.'}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
