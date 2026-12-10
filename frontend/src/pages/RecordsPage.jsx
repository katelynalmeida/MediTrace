import React, { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileImage,
  FileSpreadsheet,
  FileText,
  Filter,
  Loader2,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import {
  apiRequest,
  fetchSignedRecordFileUrl,
  getRecordStatus,
  reprocessRecord,
} from '../api/client';
import DocumentViewerModal from '../components/DocumentViewerModal';
import { useAuth } from '../context/AuthContext';

const CATEGORIES = [
  { id: 'all', label: 'All Categories' },
  { id: 'lab_report', label: 'Lab Reports' },
  { id: 'prescription', label: 'Prescriptions' },
  { id: 'imaging', label: 'Diagnostic Imaging (X-Ray/MRI/CT)' },
  { id: 'ecg', label: 'ECG Records' },
  { id: 'discharge_summary', label: 'Discharge Summaries' },
  { id: 'vitals_log', label: 'Signal / Telemetry Logs' },
];

export default function RecordsPage() {
  const { user, selectedPatientId, addToast, dataVersion, invalidateData } = useAuth();
  const isDoctor = user?.role === 'doctor';

  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [viewingRecord, setViewingRecord] = useState(null);
  const previousStatusRef = useRef({});

  // Upload state
  const [showUpload, setShowUpload] = useState(false);
  const [files, setFiles] = useState([]);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('lab_report');
  const [hospital, setHospital] = useState('');
  const [recordDate, setRecordDate] = useState(new Date().toISOString().slice(0, 10));
  const [uploading, setUploading] = useState(false);

  const loadRecords = async (silent = false) => {
    if (!silent) setLoading(true);
    setLoadError('');
    try {
      const params = new URLSearchParams();
      if (isDoctor && selectedPatientId) params.set('patient_id', selectedPatientId);
      if (categoryFilter !== 'all') params.set('category', categoryFilter);
      if (search.trim()) params.set('search', search.trim());
      const res = await apiRequest(`/records?${params.toString()}`);
      const list = res.records || [];
      list.forEach((r) => {
        previousStatusRef.current[r.id] = r.processing_status;
      });
      setRecords(list);
    } catch (err) {
      setLoadError(err.message);
      addToast(err.message, 'error');
    } finally {
      if (!silent) setLoading(false);
    }
  };

  useEffect(() => {
    loadRecords();
  }, [selectedPatientId, categoryFilter, dataVersion]);

  // Poll any queued or processing records every 2 seconds until terminal
  useEffect(() => {
    const activeIds = records
      .filter((r) => ['queued', 'processing'].includes(r.processing_status))
      .map((r) => r.id);
    if (activeIds.length === 0) return;

    const timer = setInterval(async () => {
      let finishedAny = false;
      const updates = {};
      await Promise.all(
        activeIds.map(async (rid) => {
          try {
            const st = await getRecordStatus(rid);
            updates[rid] = st;
            const prev = previousStatusRef.current[rid];
            if (prev !== st.processing_status && ['completed', 'needs_review', 'failed'].includes(st.processing_status)) {
              finishedAny = true;
              previousStatusRef.current[rid] = st.processing_status;
              if (st.processing_status === 'completed') {
                addToast(`Document #${rid} processed (${st.entity_count} fields extracted).`, 'success');
              } else {
                addToast(st.error_message || st.status_message || `Document #${rid} needs review.`, 'error');
              }
            }
          } catch {
            // ignore transient polling failure
          }
        })
      );

      if (Object.keys(updates).length > 0) {
        setRecords((prev) =>
          prev.map((rec) => (updates[rec.id] ? { ...rec, ...updates[rec.id] } : rec))
        );
      }
      if (finishedAny) {
        await loadRecords(true);
        invalidateData();
      }
    }, 2000);

    return () => clearInterval(timer);
  }, [records]);

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!files.length) {
      addToast('Please select one or more medical files.', 'error');
      return;
    }
    setUploading(true);
    try {
      const fd = new FormData();
      files.forEach((f) => fd.append('files', f));
      if (isDoctor && selectedPatientId) fd.append('patient_id', String(selectedPatientId));
      if (title.trim()) fd.append('title', title.trim());
      fd.append('category', category);
      fd.append('record_date', recordDate);
      fd.append('hospital_or_lab', hospital.trim());
      fd.append('run_ai', 'true');

      const res = await apiRequest('/records/upload', {
        method: 'POST',
        body: fd,
      });
      if (res.duplicate_warnings?.length) {
        res.duplicate_warnings.forEach((w) => addToast(w, 'info'));
      }
      addToast(res.message || 'Uploaded and queued for extraction.', 'success');
      setShowUpload(false);
      setFiles([]);
      setTitle('');
      setHospital('');
      if (res.records?.length) {
        res.records.forEach((r) => {
          previousStatusRef.current[r.id] = r.processing_status;
        });
        setRecords((prev) => [...res.records, ...prev.filter((p) => !res.records.some((n) => n.id === p.id))]);
      }
      invalidateData();
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleReprocess = async (rec) => {
    try {
      await reprocessRecord(rec.id);
      previousStatusRef.current[rec.id] = 'queued';
      setRecords((prev) =>
        prev.map((r) =>
          r.id === rec.id
            ? {
                ...r,
                processing_status: 'queued',
                status_message: 'Re-queued for document reading & extraction...',
                error_message: '',
              }
            : r
        )
      );
      addToast(`Queued '${rec.title}' for reprocessing.`, 'info');
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleDownload = async (rec) => {
    try {
      const url = await fetchSignedRecordFileUrl(rec.id, true);
      window.open(url, '_blank', 'noopener,noreferrer');
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleDelete = async (rec) => {
    if (!window.confirm(`Delete "${rec.title}"? This action cannot be undone.`)) return;
    try {
      await apiRequest(`/records/${rec.id}`, { method: 'DELETE' });
      addToast('Medical record deleted.', 'info');
      invalidateData();
      loadRecords();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const getIconForDoc = (docType) => {
    if (docType === 'image') return FileImage;
    if (docType === 'signal') return FileSpreadsheet;
    return FileText;
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            Multimodal Medical Records
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Upload, preview, verify, and analyze PDFs, scanned prescriptions, medical images, and
            telemetry logs.
          </p>
        </div>
        <button
          onClick={() => setShowUpload((s) => !s)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-teal-600 to-blue-700 hover:from-teal-700 hover:to-blue-800 text-white text-sm font-semibold shadow-sm cursor-pointer"
        >
          <Upload className="h-4 w-4" />
          <span>{showUpload ? 'Close Upload Panel' : 'Upload Medical Records'}</span>
        </button>
      </div>

      {/* Multi-file Upload Panel */}
      {showUpload && (
        <form
          onSubmit={handleUploadSubmit}
          className="rounded-2xl bg-white border-2 border-dashed border-teal-300 p-6 shadow-sm space-y-4 animate-fade-in"
        >
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              placeholder="Record Title (optional)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            />
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            >
              {CATEGORIES.filter((c) => c.id !== 'all').map((c) => (
                <option key={c.id} value={c.id}>
                  {c.label}
                </option>
              ))}
            </select>
            <input
              placeholder="Hospital or Lab Name"
              value={hospital}
              onChange={(e) => setHospital(e.target.value)}
              className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            />
            <input
              type="date"
              value={recordDate}
              onChange={(e) => setRecordDate(e.target.value)}
              className="rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm"
            />
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 rounded-xl bg-teal-50/60 border border-teal-200 p-4">
            <div className="text-sm text-slate-700">
              <p className="font-semibold">
                Select PDF, PNG/JPG/WEBP, TXT, CSV, or JSON files (up to 20 MB each)
              </p>
              <p className="text-xs text-slate-500 mt-0.5">
                {files.length > 0
                  ? `${files.length} file(s) selected: ${files.map((f) => f.name).join(', ')}`
                  : 'Automatic OCR, entity extraction, vector indexing & AI summary run on upload.'}
              </p>
            </div>
            <div className="flex items-center gap-3 shrink-0">
              <label className="px-4 py-2 rounded-xl bg-white border border-slate-300 hover:border-teal-500 text-xs font-semibold text-slate-800 cursor-pointer">
                Choose Files
                <input
                  type="file"
                  multiple
                  accept=".pdf,.png,.jpg,.jpeg,.webp,.txt,.csv,.json"
                  onChange={(e) => setFiles(Array.from(e.target.files || []))}
                  className="hidden"
                />
              </label>
              <button
                type="submit"
                disabled={uploading}
                className="px-5 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-sm cursor-pointer disabled:opacity-50"
              >
                {uploading ? 'Processing AI Pipeline...' : 'Upload & Process'}
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Filters Bar */}
      <div className="rounded-2xl bg-white border border-slate-200 p-4 shadow-xs flex flex-col md:flex-row gap-3 items-stretch md:items-center justify-between">
        <div className="flex items-center gap-2 flex-1">
          <Search className="h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && loadRecords()}
            placeholder="Search by title, hospital, or extracted text..."
            className="flex-1 text-sm focus:outline-none"
          />
          <button
            onClick={loadRecords}
            className="px-3 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-xs font-semibold text-slate-700"
          >
            Search
          </button>
        </div>

        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-slate-400" />
          <select
            value={categoryFilter}
            onChange={(e) => setCategoryFilter(e.target.value)}
            className="rounded-xl border border-slate-200 px-3 py-1.5 text-sm bg-slate-50"
          >
            {CATEGORIES.map((c) => (
              <option key={c.id} value={c.id}>
                {c.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Records Card Grid */}
      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-48 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : loadError ? (
        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-8 text-center space-y-2">
          <p className="text-sm font-semibold text-rose-800">{loadError}</p>
          <button
            onClick={() => loadRecords()}
            className="px-4 py-2 rounded-xl bg-rose-600 text-white text-xs font-semibold cursor-pointer"
          >
            Retry Loading Records
          </button>
        </div>
      ) : records.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-12 text-center space-y-3">
          <FileText className="h-10 w-10 text-slate-300 mx-auto" />
          <p className="font-semibold text-slate-700">No records yet. Upload your first report</p>
          <p className="text-sm text-slate-500">
            Upload a PDF, photo, or CSV file or use the Camera Scanner to extract verified values.
          </p>
          <button
            onClick={() => setShowUpload(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold cursor-pointer"
          >
            <Upload className="h-3.5 w-3.5" /> Upload First Report
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {records.map((rec) => {
            const Icon = getIconForDoc(rec.document_type);
            const procStatus = rec.processing_status || 'completed';
            const statusLabel =
              procStatus === 'queued'
                ? 'Queued'
                : procStatus === 'processing'
                ? 'Reading document'
                : procStatus === 'needs_review'
                ? 'Needs review'
                : procStatus === 'failed'
                ? 'Failed'
                : 'Completed';
            const statusClass =
              procStatus === 'completed'
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : procStatus === 'queued' || procStatus === 'processing'
                ? 'bg-blue-50 text-blue-700 border border-blue-200'
                : 'bg-rose-50 text-rose-700 border border-rose-200';
            return (
              <div
                key={rec.id}
                className="group rounded-2xl bg-white border border-slate-200/90 hover:border-teal-300 p-5 shadow-xs hover:shadow-md transition-all flex flex-col justify-between gap-4"
              >
                <div>
                  <div className="flex items-start justify-between gap-2">
                    <div className="h-10 w-10 rounded-xl bg-teal-50 border border-teal-100 text-teal-700 flex items-center justify-center shrink-0">
                      <Icon className="h-5 w-5" />
                    </div>
                    <div className="flex flex-wrap gap-1.5 justify-end">
                      <span className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full ${statusClass}`}>
                        {['queued', 'processing'].includes(procStatus) ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : procStatus === 'completed' ? (
                          <CheckCircle2 className="h-3 w-3" />
                        ) : (
                          <AlertTriangle className="h-3 w-3" />
                        )}
                        {statusLabel}
                      </span>
                      {procStatus === 'completed' && (
                        <span
                          className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full ${
                            rec.review_status === 'verified'
                              ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                              : 'bg-amber-50 text-amber-800 border border-amber-200'
                          }`}
                        >
                          {rec.review_status === 'verified' ? 'Verified' : 'Verify Fields'}
                        </span>
                      )}
                    </div>
                  </div>

                  <h3 className="font-display font-bold text-base text-slate-900 mt-3 line-clamp-1">
                    {rec.title}
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {rec.record_date} • {rec.hospital_or_lab || 'Uploaded File'}
                  </p>
                  <p className="text-xs text-slate-600 mt-2.5 line-clamp-2 leading-relaxed">
                    {['needs_review', 'failed'].includes(procStatus)
                      ? rec.error_message || rec.status_message || 'Document could not be read reliably.'
                      : ['queued', 'processing'].includes(procStatus)
                      ? rec.status_message || 'Processing document...'
                      : rec.ai_summary?.overview || rec.raw_text || 'Ready for inspection.'}
                  </p>

                  {rec.patient_name_warning && (
                    <p className="mt-2 text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2 py-1">
                      {rec.patient_name_warning}
                    </p>
                  )}
                </div>

                <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-[11px] font-medium text-teal-700">
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>{rec.entity_count || 0} entities</span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    {['needs_review', 'failed'].includes(procStatus) && (
                      <>
                        <button
                          onClick={() => handleReprocess(rec)}
                          className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg bg-amber-100 hover:bg-amber-200 text-amber-900 text-xs font-semibold cursor-pointer"
                          title="Retry Extraction"
                        >
                          <RefreshCw className="h-3 w-3" /> Retry
                        </button>
                        <button
                          onClick={() => setShowUpload(true)}
                          className="inline-flex items-center gap-1 px-2 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold cursor-pointer"
                          title="Re-upload clearer file"
                        >
                          Re-upload
                        </button>
                      </>
                    )}
                    <button
                      onClick={() => setViewingRecord(rec)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Eye className="h-3.5 w-3.5" /> Open
                    </button>
                    <button
                      onClick={() => handleDownload(rec)}
                      className="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer"
                      title="Download"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => handleDelete(rec)}
                      className="p-1.5 rounded-lg bg-slate-100 hover:bg-rose-100 text-slate-500 hover:text-rose-700 cursor-pointer"
                      title="Delete"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <DocumentViewerModal
        record={viewingRecord}
        recordsList={records}
        onClose={() => setViewingRecord(null)}
        onSelectRecord={setViewingRecord}
        onUpdated={() => loadRecords(true)}
      />
    </div>
  );
}
