import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  Building2,
  Calendar,
  Clock,
  Eye,
  FileText,
  Filter,
  Pill,
  Stethoscope,
  Upload,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import DocumentViewerModal from '../components/DocumentViewerModal';
import { useAuth } from '../context/AuthContext';

export default function TimelinePage() {
  const { user, selectedPatientId, addToast, dataVersion } = useAuth();
  const navigate = useNavigate();
  const isDoctor = user?.role === 'doctor';
  const targetPatientId = isDoctor ? selectedPatientId : user?.patient_profile?.id;

  const [timeline, setTimeline] = useState([]);
  const [patient, setPatient] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [category, setCategory] = useState('all');
  const [hospital, setHospital] = useState('');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [viewingRecord, setViewingRecord] = useState(null);

  const loadTimeline = async () => {
    if (!targetPatientId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setLoadError('');
    try {
      const params = new URLSearchParams();
      if (category !== 'all') params.set('category', category);
      if (hospital.trim()) params.set('hospital', hospital.trim());
      if (startDate) params.set('start_date', startDate);
      if (endDate) params.set('end_date', endDate);
      const res = await apiRequest(`/patients/${targetPatientId}/timeline?${params.toString()}`);
      setTimeline(res.timeline || []);
      setPatient(res.patient);
    } catch (err) {
      setLoadError(err.message);
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTimeline();
  }, [targetPatientId, category, dataVersion]);

  const handleOpenRecord = async (recordId) => {
    if (!recordId) return;
    try {
      const res = await apiRequest(`/records/${recordId}`);
      setViewingRecord(res.record);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const getIcon = (type) => {
    if (type === 'prescription') return Pill;
    if (type === 'measurement') return Activity;
    if (type === 'clinical_note') return Stethoscope;
    return FileText;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-display text-2xl font-bold text-slate-900">
          Chronological Health Timeline
        </h1>
        <p className="text-sm text-slate-500 mt-0.5">
          {patient
            ? `Longitudinal history for ${patient.full_name} (${patient.patient_code})`
            : 'Unified timeline of lab reports, hospital visits, prescriptions, notes, and vitals.'}
        </p>
      </div>

      {/* Filters */}
      <div className="rounded-2xl bg-white border border-slate-200 p-4 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
        <div className="flex items-center gap-2">
          <Filter className="h-4 w-4 text-slate-400 shrink-0" />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value)}
            className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm bg-slate-50"
          >
            <option value="all">All Event Types</option>
            <option value="lab_report">Lab Reports</option>
            <option value="prescription">Prescriptions</option>
            <option value="imaging">Diagnostic Imaging</option>
            <option value="ecg">ECG Records</option>
            <option value="clinical_note">Doctor Notes</option>
            <option value="measurement">Health Measurements</option>
          </select>
        </div>

        <input
          placeholder="Filter Hospital / Lab..."
          value={hospital}
          onChange={(e) => setHospital(e.target.value)}
          className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
        />
        <input
          type="date"
          value={startDate}
          onChange={(e) => setStartDate(e.target.value)}
          className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
          title="Start Date"
        />
        <input
          type="date"
          value={endDate}
          onChange={(e) => setEndDate(e.target.value)}
          className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
          title="End Date"
        />
        <button
          onClick={loadTimeline}
          className="rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold px-4 py-2 cursor-pointer"
        >
          Apply Filters
        </button>
      </div>

      {/* Timeline Feed */}
      {loading ? (
        <div className="space-y-4">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-28 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : loadError ? (
        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-8 text-center space-y-3">
          <p className="text-sm font-semibold text-rose-800">{loadError}</p>
          <button
            onClick={loadTimeline}
            className="px-4 py-2 rounded-xl bg-rose-600 text-white text-xs font-semibold cursor-pointer"
          >
            Retry
          </button>
        </div>
      ) : timeline.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-12 text-center text-slate-500 space-y-3">
          <Clock className="h-10 w-10 text-slate-300 mx-auto" />
          <p className="font-semibold text-slate-700">
            {category === 'all' && !hospital && !startDate && !endDate
              ? 'No records yet. Upload your first report'
              : 'No chronological events match the selected filters.'}
          </p>
          {!isDoctor && (
            <button
              onClick={() => navigate('/app/records')}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold cursor-pointer"
            >
              <Upload className="h-3.5 w-3.5" /> Upload Medical Report
            </button>
          )}
        </div>
      ) : (
        <div className="relative pl-6 sm:pl-8 space-y-5 before:absolute before:left-3 sm:before:left-4 before:top-2 before:bottom-2 before:w-0.5 before:bg-gradient-to-b before:from-teal-500 before:via-blue-400 before:to-slate-200">
          {timeline.map((ev) => {
            const Icon = getIcon(ev.type);
            return (
              <div key={ev.id} className="relative">
                <div className="absolute -left-6 sm:-left-8 top-4 h-6 w-6 rounded-full bg-white border-2 border-teal-500 flex items-center justify-center shadow-xs">
                  <Icon className="h-3.5 w-3.5 text-teal-700" />
                </div>

                <div className="rounded-2xl bg-white border border-slate-200/90 hover:border-teal-300 p-5 shadow-xs hover:shadow-md transition-all">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5 flex-wrap">
                      <span className="inline-flex items-center gap-1 text-xs font-mono font-bold text-teal-700 bg-teal-50 px-2.5 py-0.5 rounded-full border border-teal-200">
                        <Calendar className="h-3 w-3" /> {ev.date}
                      </span>
                      <span className="text-[11px] font-bold uppercase tracking-wider px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700">
                        {ev.type.replace('_', ' ')}
                      </span>
                    </div>

                    {ev.record_id && (
                      <button
                        onClick={() => handleOpenRecord(ev.record_id)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer w-fit"
                      >
                        <Eye className="h-3.5 w-3.5" /> View Details
                      </button>
                    )}
                  </div>

                  <h3 className="font-display font-bold text-base text-slate-900 mt-2.5">
                    {ev.title}
                  </h3>
                  <p className="inline-flex items-center gap-1.5 text-xs text-slate-500 mt-0.5">
                    <Building2 className="h-3.5 w-3.5 text-slate-400" /> {ev.hospital_or_lab}
                  </p>
                  <p className="text-sm text-slate-600 mt-2 leading-relaxed">{ev.description}</p>
                </div>
              </div>
            );
          })}
        </div>
      )}

      <DocumentViewerModal
        record={viewingRecord}
        recordsList={viewingRecord ? [viewingRecord] : []}
        onClose={() => setViewingRecord(null)}
        onSelectRecord={setViewingRecord}
        onUpdated={loadTimeline}
      />
    </div>
  );
}
