import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Clock,
  Download,
  Eye,
  FileImage,
  FileSpreadsheet,
  FileText,
  Filter,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import { apiRequest, getRecordFileUrl } from '../api/client';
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
  const { user, selectedPatientId, addToast } = useAuth();
  const isDoctor = user?.role === 'doctor';

  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);
  const [categoryFilter, setCategoryFilter] = useState('all');
  const [search, setSearch] = useState('');
  const [viewingRecord, setViewingRecord] = useState(null);

  // Upload state
  const [showUpload, setShowUpload] = useState(false);
  const [files, setFiles] = useState([]);
  const [title, setTitle] = useState('');
  const [category, setCategory] = useState('lab_report');
  const [hospital, setHospital] = useState('');
  const [recordDate, setRecordDate] = useState(new Date().toISOString().slice(0, 10));
  const [uploading, setUploading] = useState(false);

  const loadRecords = async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams();
      if (isDoctor && selectedPatientId) params.set('patient_id', selectedPatientId);
      if (categoryFilter !== 'all') params.set('category', categoryFilter);
      if (search.trim()) params.set('search', search.trim());
      const res = await apiRequest(`/records?${params.toString()}`);
      setRecords(res.records || []);
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRecords();
  }, [selectedPatientId, categoryFilter]);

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
      addToast(res.message || 'Uploaded and processed!', 'success');
      setShowUpload(false);
      setFiles([]);
      setTitle('');
      setHospital('');
      await loadRecords();
      if (res.record) setViewingRecord(res.record);
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setUploading(false);
    }
  };

  const handleDelete = async (rec) => {
    if (!window.confirm(`Delete "${rec.title}"? This action cannot be undone.`)) return;
    try {
      await apiRequest(`/records/${rec.id}`, { method: 'DELETE' });
      addToast('Medical record deleted.', 'info');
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
      ) : records.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-12 text-center">
          <FileText className="h-10 w-10 text-slate-300 mx-auto mb-3" />
          <p className="font-semibold text-slate-700">No medical records found</p>
          <p className="text-sm text-slate-500 mt-1">
            Upload a document or use the Camera Scanner to digitize a prescription or report.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {records.map((rec) => {
            const Icon = getIconForDoc(rec.document_type);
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
                      <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                        {rec.modality.replace('_', ' ')}
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          rec.review_status === 'verified'
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                            : 'bg-amber-50 text-amber-800 border border-amber-200'
                        }`}
                      >
                        {rec.review_status === 'verified' ? (
                          <CheckCircle2 className="h-3 w-3" />
                        ) : (
                          <Clock className="h-3 w-3" />
                        )}
                        {rec.review_status === 'verified' ? 'Verified' : 'Pending Review'}
                      </span>
                    </div>
                  </div>

                  <h3 className="font-display font-bold text-base text-slate-900 mt-3 line-clamp-1">
                    {rec.title}
                  </h3>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {rec.record_date} • {rec.hospital_or_lab || 'Uploaded File'}
                  </p>
                  <p className="text-xs text-slate-600 mt-2.5 line-clamp-2 leading-relaxed">
                    {rec.ai_summary?.overview || rec.raw_text || 'Ready for inspection.'}
                  </p>
                </div>

                <div className="pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-[11px] font-medium text-teal-700">
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>{rec.entity_count || 0} entities</span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      onClick={() => setViewingRecord(rec)}
                      className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Eye className="h-3.5 w-3.5" /> Open
                    </button>
                    <a
                      href={getRecordFileUrl(rec.id, true)}
                      className="p-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700"
                      title="Download"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </a>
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
        onUpdated={loadRecords}
      />
    </div>
  );
}
