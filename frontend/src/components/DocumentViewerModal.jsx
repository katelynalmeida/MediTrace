import React, { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  Edit3,
  ExternalLink,
  FileText,
  Loader2,
  Maximize2,
  Minimize2,
  RefreshCw,
  RotateCw,
  Sliders,
  Sparkles,
  Trash2,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import {
  apiRequest,
  fetchSignedRecordFileUrl,
  getRecordStatus,
  reprocessRecord,
} from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function DocumentViewerModal({
  record,
  recordsList = [],
  onClose,
  onSelectRecord,
  onUpdated,
}) {
  const { user, addToast, invalidateData } = useAuth();
  const [detail, setDetail] = useState(record);
  const [activeTab, setActiveTab] = useState('extracted'); // extracted | summary | raw
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  const [brightness, setBrightness] = useState(100);
  const [contrast, setContrast] = useState(100);
  const [grayscale, setGrayscale] = useState(false);
  const [fullscreen, setFullscreen] = useState(false);
  const [signedFileUrl, setSignedFileUrl] = useState('');
  const [previewBlobUrl, setPreviewBlobUrl] = useState('');
  const [loadingPreview, setLoadingPreview] = useState(false);
  const [previewError, setPreviewError] = useState('');
  const [previewNonce, setPreviewNonce] = useState(0);
  const [textContent, setTextContent] = useState('');
  const [loadingSummary, setLoadingSummary] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [reprocessing, setReprocessing] = useState(false);
  const [editingIdx, setEditingIdx] = useState(null);
  const [editDraft, setEditDraft] = useState({ entity_name: '', entity_value: '', unit: '', reference_range: '' });

  useEffect(() => {
    if (!record) return;
    let active = true;
    let objectUrl = '';
    setDetail(record);
    setZoom(1);
    setRotation(0);
    setBrightness(100);
    setContrast(100);
    setGrayscale(false);
    setEditingIdx(null);
    setSignedFileUrl('');
    setPreviewBlobUrl('');
    setTextContent('');
    setPreviewError('');
    setLoadingPreview(true);

    apiRequest(`/records/${record.id}`)
      .then((d) => active && setDetail(d.record))
      .catch(() => {});

    fetchSignedRecordFileUrl(record.id, false)
      .then(async (url) => {
        if (!active) return;
        setSignedFileUrl(url);

        const resp = await fetch(url);
        if (!resp.ok) {
          let errMsg = `Failed to load file (${resp.status})`;
          try {
            const j = await resp.json();
            if (j?.detail) errMsg = j.detail;
          } catch {
            // ignore non-json error body
          }
          throw new Error(errMsg);
        }

        if (record.document_type === 'text' || record.document_type === 'signal') {
          const t = await resp.text();
          if (active) setTextContent(t);
        } else {
          const rawBlob = await resp.blob();
          let typedBlob = rawBlob;
          if (
            record.document_type === 'pdf' &&
            (!rawBlob.type || rawBlob.type === 'application/octet-stream')
          ) {
            typedBlob = new Blob([rawBlob], { type: 'application/pdf' });
          }
          objectUrl = URL.createObjectURL(typedBlob);
          if (active) setPreviewBlobUrl(objectUrl);
        }
      })
      .catch((err) => {
        if (!active) return;
        setPreviewError(err.message || 'Unable to load document preview.');
        if (record.document_type === 'text' || record.document_type === 'signal') {
          setTextContent(record.raw_text || '');
        }
      })
      .finally(() => {
        if (active) setLoadingPreview(false);
      });

    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [record, previewNonce]);

  useEffect(() => {
    if (!detail || !['queued', 'processing'].includes(detail.processing_status)) return;
    let active = true;
    const timer = setInterval(async () => {
      try {
        const st = await getRecordStatus(detail.id);
        if (!active) return;
        if (['completed', 'needs_review', 'failed'].includes(st.processing_status)) {
          const full = await apiRequest(`/records/${detail.id}`);
          if (active) {
            setDetail(full.record);
            invalidateData();
            if (onUpdated) onUpdated();
          }
        } else {
          setDetail((prev) => (prev ? { ...prev, ...st } : prev));
        }
      } catch {
        // ignore transient poll errors
      }
    }, 2000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [detail?.id, detail?.processing_status]);

  if (!record || !detail) return null;

  const currentIdx = recordsList.findIndex((r) => r.id === detail.id);
  const hasPrev = currentIdx > 0;
  const hasNext = currentIdx >= 0 && currentIdx < recordsList.length - 1;

  const isImage = detail.document_type === 'image';
  const isPdf = detail.document_type === 'pdf';

  const handleOpenInNewTab = async () => {
    try {
      const url = previewBlobUrl || signedFileUrl || (await fetchSignedRecordFileUrl(detail.id, false));
      window.open(url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleDownload = async () => {
    try {
      const url = await fetchSignedRecordFileUrl(detail.id, true);
      window.open(url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleReprocess = async () => {
    setReprocessing(true);
    try {
      await reprocessRecord(detail.id);
      setDetail((prev) => ({
        ...prev,
        processing_status: 'queued',
        status_message: 'Re-queued for document reading & extraction...',
        error_message: '',
      }));
      addToast('Document re-queued for extraction.', 'info');
      invalidateData();
      if (onUpdated) onUpdated();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setReprocessing(false);
    }
  };

  const handleRegenerateSummary = async () => {
    setLoadingSummary(true);
    try {
      const res = await apiRequest('/ai/summarize', {
        method: 'POST',
        body: JSON.stringify({ record_id: detail.id, regenerate: true }),
      });
      setDetail((prev) => ({ ...prev, ai_summary: res.summary }));
      addToast('AI summary generated.', 'success');
      invalidateData();
      if (onUpdated) onUpdated();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoadingSummary(false);
    }
  };

  const submitEntitiesUpdate = async (updatedEntities, nextReviewStatus) => {
    setVerifying(true);
    try {
      const res = await apiRequest('/ai/verify', {
        method: 'POST',
        body: JSON.stringify({
          record_id: detail.id,
          entities: updatedEntities.map((e) => ({
            id: e.id || null,
            entity_type: e.entity_type,
            entity_name: e.entity_name,
            entity_value: e.entity_value || '',
            unit: e.unit || '',
            reference_range: e.reference_range || '',
            page_number: e.page_number || 1,
            verified_by_user: Boolean(e.verified_by_user),
            action: e.action || (e.verified_by_user ? 'confirm' : 'confirm'),
          })),
          review_status: nextReviewStatus,
        }),
      });
      setDetail(res.record);
      setEditingIdx(null);
      invalidateData();
      if (onUpdated) onUpdated();
      addToast('Extracted values updated.', 'success');
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setVerifying(false);
    }
  };

  const handleEntityAction = (idx, action) => {
    const list = [...(detail.extracted_entities || [])];
    if (action === 'reject') {
      const remaining = list.filter((_, i) => i !== idx);
      const allVerified = remaining.length > 0 && remaining.every((e) => e.verified_by_user);
      submitEntitiesUpdate(remaining, allVerified ? 'verified' : detail.review_status);
      return;
    }
    if (action === 'confirm') {
      list[idx] = { ...list[idx], verified_by_user: true, action: 'confirm' };
      const allVerified = list.every((e) => e.verified_by_user);
      submitEntitiesUpdate(list, allVerified ? 'verified' : 'pending_review');
      return;
    }
    if (action === 'save_edit') {
      list[idx] = {
        ...list[idx],
        ...editDraft,
        verified_by_user: true,
        action: 'edit',
      };
      const allVerified = list.every((e) => e.verified_by_user);
      submitEntitiesUpdate(list, allVerified ? 'verified' : 'pending_review');
    }
  };

  const handleMarkVerified = async () => {
    const list = (detail.extracted_entities || []).map((e) => ({
      ...e,
      verified_by_user: true,
      action: 'confirm',
    }));
    await submitEntitiesUpdate(list, 'verified');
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
            <button
              onClick={handleOpenInNewTab}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
              title="Open in New Tab"
            >
              <ExternalLink className="h-4 w-4" />
            </button>
            <button
              onClick={handleDownload}
              className="p-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 transition-colors cursor-pointer"
              title="Download Original File"
            >
              <Download className="h-4 w-4" />
            </button>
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
              {loadingPreview ? (
                <div className="flex flex-col items-center gap-2 text-slate-400 text-xs">
                  <Loader2 className="h-6 w-6 text-teal-400 animate-spin" />
                  <span>Loading document preview...</span>
                </div>
              ) : previewError ? (
                <div className="max-w-sm text-center space-y-3 bg-slate-900 border border-slate-800 rounded-2xl p-6">
                  <AlertTriangle className="h-8 w-8 text-amber-400 mx-auto" />
                  <p className="text-sm font-semibold text-white">Document Preview Unavailable</p>
                  <p className="text-xs text-slate-400">{previewError}</p>
                  <div className="flex items-center justify-center gap-2 pt-1">
                    <button
                      onClick={() => setPreviewNonce((n) => n + 1)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-500 text-white text-xs font-semibold cursor-pointer"
                    >
                      <RefreshCw className="h-3.5 w-3.5" /> Retry
                    </button>
                    <button
                      onClick={handleDownload}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-semibold cursor-pointer"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </div>
                </div>
              ) : isImage ? (
                previewBlobUrl || signedFileUrl ? (
                  <img
                    src={previewBlobUrl || signedFileUrl}
                    alt={detail.title}
                    className="max-w-full max-h-full object-contain rounded-lg shadow-lg transition-transform duration-150"
                    style={{
                      transform: `scale(${zoom}) rotate(${rotation}deg)`,
                      filter: `brightness(${brightness}%) contrast(${contrast}%) ${
                        grayscale ? 'grayscale(100%)' : ''
                      }`,
                    }}
                  />
                ) : (
                  <Loader2 className="h-6 w-6 text-teal-400 animate-spin" />
                )
              ) : isPdf ? (
                previewBlobUrl || signedFileUrl ? (
                  <div className="w-full h-full flex flex-col gap-2 min-h-[420px]">
                    <object
                      data={previewBlobUrl || signedFileUrl}
                      type="application/pdf"
                      className="w-full flex-1 min-h-[420px] rounded-lg bg-white"
                    >
                      <iframe
                        src={previewBlobUrl || signedFileUrl}
                        title={detail.title}
                        className="w-full h-full min-h-[420px] rounded-lg bg-white"
                      />
                    </object>
                  </div>
                ) : (
                  <Loader2 className="h-6 w-6 text-teal-400 animate-spin" />
                )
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
              {['queued', 'processing'].includes(detail.processing_status) && (
                <div className="rounded-xl bg-blue-50 border border-blue-200 p-3 flex items-center gap-2.5 text-xs text-blue-900">
                  <Loader2 className="h-4 w-4 text-blue-600 animate-spin shrink-0" />
                  <span>{detail.status_message || 'Reading document & extracting clinical fields...'}</span>
                </div>
              )}

              {['needs_review', 'failed'].includes(detail.processing_status) && (
                <div className="rounded-xl bg-rose-50 border border-rose-200 p-3.5 text-xs text-rose-900 space-y-2">
                  <div className="flex items-start gap-2">
                    <AlertTriangle className="h-4 w-4 text-rose-600 shrink-0 mt-0.5" />
                    <div>
                      <p className="font-bold uppercase tracking-wider text-[11px]">
                        {detail.processing_status === 'failed' ? 'Extraction Failed' : 'Needs Manual Review'}
                      </p>
                      <p className="mt-0.5 text-rose-800">
                        {detail.error_message || detail.status_message || 'Document could not be read reliably.'}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={handleReprocess}
                    disabled={reprocessing}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-700 text-white font-semibold cursor-pointer"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>{reprocessing ? 'Re-queuing...' : 'Retry Extraction'}</span>
                  </button>
                </div>
              )}

              {detail.patient_name_warning && (
                <div className="rounded-xl bg-amber-50 border border-amber-300 p-3 flex items-start gap-2 text-xs text-amber-950">
                  <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                  <span>{detail.patient_name_warning}</span>
                </div>
              )}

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
                            <li key={i}>
                              {typeof f === 'string'
                                ? f
                                : `${f.label}: ${f.value}${f.reference_range ? ` (Ref: ${f.reference_range})` : ''}`}
                            </li>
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
                                {typeof m === 'string'
                                  ? m
                                  : `${m.name}: ${m.value} ${m.unit || ''}`.trim()}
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
                    <div className="text-center py-8 space-y-2">
                      <p className="text-sm text-slate-500">
                        No structured entities extracted from this file.
                      </p>
                      <button
                        onClick={handleReprocess}
                        disabled={reprocessing}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold cursor-pointer"
                      >
                        <RefreshCw className="h-3.5 w-3.5" /> Retry Extraction
                      </button>
                    </div>
                  ) : (
                    detail.extracted_entities.map((ent, idx) => (
                      <div
                        key={ent.id || idx}
                        className="rounded-xl bg-white border border-slate-200 p-3 space-y-2"
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-slate-100 text-slate-600">
                                {ent.entity_type}
                              </span>
                              <span className="text-[10px] font-mono text-slate-400">
                                p.{ent.page_number || 1} • {Math.round((ent.confidence || 0.8) * 100)}%
                              </span>
                              {ent.verified_by_user ? (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200">
                                  Verified
                                </span>
                              ) : (
                                <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                                  AI-extracted, please verify
                                </span>
                              )}
                            </div>

                            {editingIdx === idx ? (
                              <div className="grid grid-cols-2 gap-1.5 mt-2">
                                <input
                                  value={editDraft.entity_name}
                                  onChange={(e) => setEditDraft((d) => ({ ...d, entity_name: e.target.value }))}
                                  placeholder="Field Name"
                                  className="rounded border border-slate-300 px-2 py-1 text-xs"
                                />
                                <input
                                  value={editDraft.entity_value}
                                  onChange={(e) => setEditDraft((d) => ({ ...d, entity_value: e.target.value }))}
                                  placeholder="Value"
                                  className="rounded border border-slate-300 px-2 py-1 text-xs"
                                />
                                <input
                                  value={editDraft.unit}
                                  onChange={(e) => setEditDraft((d) => ({ ...d, unit: e.target.value }))}
                                  placeholder="Unit"
                                  className="rounded border border-slate-300 px-2 py-1 text-xs"
                                />
                                <input
                                  value={editDraft.reference_range}
                                  onChange={(e) => setEditDraft((d) => ({ ...d, reference_range: e.target.value }))}
                                  placeholder="Reference Range"
                                  className="rounded border border-slate-300 px-2 py-1 text-xs"
                                />
                              </div>
                            ) : (
                              <>
                                <p className="text-sm font-semibold text-slate-900 mt-1">
                                  {ent.entity_name}:{' '}
                                  <span className="text-teal-700 font-bold">
                                    {ent.entity_value} {ent.unit}
                                  </span>
                                </p>
                                {ent.reference_range && (
                                  <p className="text-xs text-slate-500">Ref: {ent.reference_range}</p>
                                )}
                              </>
                            )}
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 pt-1 border-t border-slate-100">
                          {editingIdx === idx ? (
                            <>
                              <button
                                onClick={() => handleEntityAction(idx, 'save_edit')}
                                disabled={verifying}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold cursor-pointer"
                              >
                                <Check className="h-3 w-3" /> Save
                              </button>
                              <button
                                onClick={() => setEditingIdx(null)}
                                className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 text-[11px] font-semibold cursor-pointer"
                              >
                                Cancel
                              </button>
                            </>
                          ) : (
                            <>
                              {!ent.verified_by_user && (
                                <button
                                  onClick={() => handleEntityAction(idx, 'confirm')}
                                  disabled={verifying}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 text-[11px] font-semibold cursor-pointer"
                                >
                                  <Check className="h-3 w-3" /> Confirm
                                </button>
                              )}
                              <button
                                onClick={() => {
                                  setEditingIdx(idx);
                                  setEditDraft({
                                    entity_name: ent.entity_name || '',
                                    entity_value: ent.entity_value || '',
                                    unit: ent.unit || '',
                                    reference_range: ent.reference_range || '',
                                  });
                                }}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-semibold cursor-pointer"
                              >
                                <Edit3 className="h-3 w-3" /> Edit
                              </button>
                              <button
                                onClick={() => handleEntityAction(idx, 'reject')}
                                disabled={verifying}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-[11px] font-semibold cursor-pointer"
                              >
                                <Trash2 className="h-3 w-3" /> Reject
                              </button>
                            </>
                          )}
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
