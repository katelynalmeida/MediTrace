import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Bot,
  Calendar,
  Camera,
  CheckCircle2,
  ClipboardList,
  Clock,
  Droplets,
  FileText,
  HeartPulse,
  Pill,
  ShieldCheck,
  Sparkles,
  Upload,
  Users,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import DocumentViewerModal from '../components/DocumentViewerModal';
import { useAuth } from '../context/AuthContext';

export default function DashboardPage() {
  const { user, setSelectedPatientId, addToast, dataVersion } = useAuth();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [viewingRecord, setViewingRecord] = useState(null);

  const loadDashboard = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const res = await apiRequest('/dashboard/overview');
      setData(res);
    } catch (err) {
      setLoadError(err.message);
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadDashboard();
  }, [dataVersion]);

  if (loadError && !data && !loading) {
    return (
      <div className="rounded-2xl bg-rose-50 border border-rose-200 p-8 text-center space-y-3">
        <p className="text-sm font-semibold text-rose-800">{loadError}</p>
        <button
          onClick={loadDashboard}
          className="px-4 py-2 rounded-xl bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold cursor-pointer"
        >
          Retry Loading Dashboard
        </button>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="space-y-6">
        <div className="h-28 rounded-2xl bg-white border border-slate-200 animate-pulse" />
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((i) => (
            <div key={i} className="h-28 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      </div>
    );
  }

  const isDoctor = user?.role === 'doctor';

  if (isDoctor) {
    const stats = data?.stats || {};
    const recentReports = data?.recent_reports || [];
    const appointments = data?.appointments || [];
    const activity = data?.recent_activity || [];

    return (
      <div className="space-y-6">
        {/* Doctor Header Banner */}
        <div className="rounded-2xl bg-gradient-to-r from-slate-900 via-blue-950 to-teal-950 text-white p-6 shadow-lg flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-widest text-teal-300">
              Clinician Intelligence Workspace
            </p>
            <h1 className="font-display text-2xl sm:text-3xl font-bold mt-1">
              Welcome, {user?.full_name}
            </h1>
            <p className="text-sm text-slate-300 mt-1">
              {user?.doctor_profile?.specialization} • {user?.doctor_profile?.hospital_name} (
              {user?.doctor_profile?.doctor_code})
            </p>
          </div>
          <div className="flex flex-wrap gap-2.5">
            <button
              onClick={() => navigate('/app/scanner')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 font-semibold text-sm transition-colors cursor-pointer"
            >
              <Camera className="h-4 w-4" /> Scan Document
            </button>
            <button
              onClick={() => navigate('/app/assistant')}
              className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-semibold text-sm border border-white/15 transition-colors cursor-pointer"
            >
              <Bot className="h-4 w-4 text-teal-300" /> Ask RAG Assistant
            </button>
          </div>
        </div>

        {/* KPI Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {[
            {
              label: 'Authorized Patients',
              value: stats.total_patients ?? 0,
              icon: Users,
              color: 'text-blue-600 bg-blue-50',
              onClick: () => navigate('/app/patients'),
            },
            {
              label: 'Total Medical Records',
              value: stats.total_records ?? 0,
              icon: FileText,
              color: 'text-teal-600 bg-teal-50',
              onClick: () => navigate('/app/records'),
            },
            {
              label: 'Pending Record Reviews',
              value: stats.pending_reviews ?? 0,
              icon: ClipboardList,
              color: 'text-amber-600 bg-amber-50',
              onClick: () => navigate('/app/records'),
            },
            {
              label: 'Upcoming Appointments',
              value: stats.upcoming_appointments ?? 0,
              icon: Calendar,
              color: 'text-indigo-600 bg-indigo-50',
              onClick: () => navigate('/app/patients'),
            },
          ].map((kpi, idx) => {
            const Icon = kpi.icon;
            return (
              <button
                key={idx}
                onClick={kpi.onClick}
                className="text-left rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs hover:shadow-md hover:border-teal-200 transition-all cursor-pointer"
              >
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-slate-500">{kpi.label}</span>
                  <div className={`h-9 w-9 rounded-xl flex items-center justify-center ${kpi.color}`}>
                    <Icon className="h-4.5 w-4.5" />
                  </div>
                </div>
                <p className="font-display text-3xl font-extrabold text-slate-900 mt-2">
                  {kpi.value}
                </p>
              </button>
            );
          })}
        </div>

        {/* Main Doctor Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Recently Uploaded Reports */}
          <div className="lg:col-span-7 rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-display font-bold text-lg text-slate-900">
                Recently Uploaded Reports
              </h2>
              <button
                onClick={() => navigate('/app/records')}
                className="text-xs font-semibold text-teal-700 hover:underline inline-flex items-center gap-1"
              >
                View All <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="space-y-3">
              {recentReports.length === 0 ? (
                <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center space-y-2.5">
                  <FileText className="h-8 w-8 text-slate-300 mx-auto" />
                  <p className="text-sm font-semibold text-slate-700">No shared records yet</p>
                  <p className="text-xs text-slate-500">
                    Patient reports will appear here once a patient grants consent or uploads a document.
                  </p>
                </div>
              ) : (
                recentReports.map((rec) => (
                <div
                  key={rec.id}
                  onClick={() => {
                    setSelectedPatientId(rec.patient_id);
                    setViewingRecord(rec);
                  }}
                  className="rounded-xl border border-slate-200/80 hover:border-teal-300 bg-slate-50/50 hover:bg-teal-50/30 p-3.5 flex items-center justify-between gap-3 cursor-pointer transition-all"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <p className="text-sm font-semibold text-slate-900 truncate">{rec.title}</p>
                      <span
                        className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${
                          rec.review_status === 'verified'
                            ? 'bg-emerald-100 text-emerald-700'
                            : 'bg-amber-100 text-amber-800'
                        }`}
                      >
                        {rec.review_status === 'verified' ? 'Verified' : 'Pending Review'}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 mt-0.5 truncate">
                      {rec.patient_name} ({rec.patient_code}) • {rec.record_date} •{' '}
                      {rec.hospital_or_lab}
                    </p>
                  </div>
                  <span className="text-xs font-semibold text-teal-700 shrink-0">Open →</span>
                </div>
              )))}
            </div>
          </div>

          {/* Right Column: Appointments & Recent Activity */}
          <div className="lg:col-span-5 space-y-6">
            <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
              <h2 className="font-display font-bold text-lg text-slate-900 mb-3">
                Upcoming Appointments
              </h2>
              <div className="space-y-2.5">
                {appointments.length === 0 ? (
                  <p className="text-xs text-slate-500 py-3">No upcoming appointments scheduled.</p>
                ) : (
                  appointments.map((appt) => (
                  <div
                    key={appt.id}
                    onClick={() => {
                      setSelectedPatientId(appt.patient_id);
                      navigate('/app/patients');
                    }}
                    className="rounded-xl bg-blue-50/50 border border-blue-100 p-3 cursor-pointer hover:bg-blue-50 transition-colors"
                  >
                    <div className="flex items-center justify-between text-xs font-semibold text-blue-900">
                      <span>{appt.patient_name}</span>
                      <span className="font-mono text-blue-700">{appt.scheduled_at}</span>
                    </div>
                    <p className="text-sm font-medium text-slate-800 mt-0.5">{appt.title}</p>
                    <p className="text-xs text-slate-500 mt-0.5">{appt.location}</p>
                  </div>
                )))}
              </div>
            </div>

            <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
              <h2 className="font-display font-bold text-lg text-slate-900 mb-3">
                Recent Patient & Record Activity
              </h2>
              <div className="space-y-2.5">
                {activity.length === 0 ? (
                  <p className="text-xs text-slate-500 py-3">No activity recorded yet.</p>
                ) : (
                  activity.slice(0, 5).map((act) => (
                  <div key={act.id} className="flex items-start gap-2.5 text-xs">
                    <div className="h-2 w-2 rounded-full bg-teal-500 mt-1.5 shrink-0" />
                    <div>
                      <p className="text-slate-800 font-medium">{act.details}</p>
                      <p className="text-slate-400 text-[11px]">{act.action}</p>
                    </div>
                  </div>
                )))}
              </div>
            </div>
          </div>
        </div>

        <DocumentViewerModal
          record={viewingRecord}
          recordsList={recentReports}
          onClose={() => setViewingRecord(null)}
          onSelectRecord={setViewingRecord}
          onUpdated={loadDashboard}
        />
      </div>
    );
  }

  // --- PATIENT DASHBOARD ---
  const stats = data?.stats || {};
  const vitals = data?.latest_vitals || {};
  const recentRecords = data?.recent_records || [];
  const prescriptions = data?.active_prescriptions || [];
  const patient = data?.patient || user?.patient_profile;

  const bpDisplay = vitals.blood_pressure
    ? `${Math.round(vitals.blood_pressure.systolic)}/${Math.round(vitals.blood_pressure.diastolic)} mmHg`
    : 'No reading';
  const hrDisplay = vitals.heart_rate ? `${Math.round(vitals.heart_rate.value)} bpm` : 'No reading';
  const gluDisplay = vitals.blood_glucose
    ? `${vitals.blood_glucose.value} ${vitals.blood_glucose.unit}`
    : 'No reading';

  return (
    <div className="space-y-6">
      {/* Patient Welcome Banner */}
      <div className="rounded-2xl bg-gradient-to-r from-teal-600 via-teal-700 to-blue-800 text-white p-6 shadow-lg flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="inline-flex items-center gap-2 px-2.5 py-1 rounded-full bg-white/15 text-xs font-semibold mb-2">
            <span>Unique Patient ID: {patient?.patient_code}</span>
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold">
            Hello, {user?.full_name}
          </h1>
          <p className="text-sm text-teal-100 mt-1">
            All your lab reports, prescriptions, and health readings organized in plain language.
          </p>
        </div>

        <div className="flex flex-wrap gap-2.5">
          <button
            onClick={() => navigate('/app/scanner')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white text-teal-900 hover:bg-teal-50 font-semibold text-sm shadow-sm cursor-pointer"
          >
            <Camera className="h-4 w-4 text-teal-600" /> Scan Document
          </button>
          <button
            onClick={() => navigate('/app/records')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-semibold text-sm border border-white/20 cursor-pointer"
          >
            <Upload className="h-4 w-4" /> Upload Report
          </button>
          <button
            onClick={() => navigate('/app/settings')}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white/15 hover:bg-white/25 text-white font-semibold text-sm border border-white/20 cursor-pointer"
          >
            <ShieldCheck className="h-4 w-4" /> Share with Doctor
          </button>
        </div>
      </div>

      {/* Latest Health Measurements */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Blood Pressure</span>
            <Activity className="h-4 w-4 text-rose-500" />
          </div>
          <p className="font-display text-2xl font-bold text-slate-900 mt-2">{bpDisplay}</p>
          <p className="text-xs text-slate-400 mt-1">
            {vitals.blood_pressure?.recorded_at || 'Log a reading in Analytics'}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Heart Rate</span>
            <HeartPulse className="h-4 w-4 text-teal-600" />
          </div>
          <p className="font-display text-2xl font-bold text-slate-900 mt-2">{hrDisplay}</p>
          <p className="text-xs text-slate-400 mt-1">
            {vitals.heart_rate?.recorded_at || 'No recent reading'}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Blood Glucose</span>
            <Droplets className="h-4 w-4 text-blue-600" />
          </div>
          <p className="font-display text-2xl font-bold text-slate-900 mt-2">{gluDisplay}</p>
          <p className="text-xs text-slate-400 mt-1">
            {vitals.blood_glucose?.recorded_at || 'No recent reading'}
          </p>
        </div>

        <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
          <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
            <span>Authorized Doctors</span>
            <ShieldCheck className="h-4 w-4 text-emerald-600" />
          </div>
          <p className="font-display text-2xl font-bold text-slate-900 mt-2">
            {stats.shared_doctors ?? 0}
          </p>
          <button
            onClick={() => navigate('/app/settings')}
            className="text-xs font-semibold text-teal-700 hover:underline mt-1"
          >
            Manage Sharing Permissions →
          </button>
        </div>
      </div>

      {/* Simplified Explanations & Active Medications */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Sparkles className="h-5 w-5 text-teal-600" />
              <h2 className="font-display font-bold text-lg text-slate-900">
                Simplified Explanations of Your Reports
              </h2>
            </div>
            <button
              onClick={() => navigate('/app/records')}
              className="text-xs font-semibold text-teal-700 hover:underline"
            >
              All Reports ({stats.total_records ?? 0})
            </button>
          </div>

          <div className="space-y-3">
            {recentRecords.length === 0 ? (
              <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center space-y-3">
                <FileText className="h-9 w-9 text-slate-300 mx-auto" />
                <div>
                  <p className="text-sm font-semibold text-slate-800">
                    No records yet. Upload your first report
                  </p>
                  <p className="text-xs text-slate-500 mt-0.5">
                    Upload a PDF lab report, photo, or prescription to extract real clinical data and charts.
                  </p>
                </div>
                <div className="flex items-center justify-center gap-2">
                  <button
                    onClick={() => navigate('/app/records')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    <Upload className="h-3.5 w-3.5" /> Upload First Report
                  </button>
                  <button
                    onClick={() => navigate('/app/scanner')}
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold cursor-pointer"
                  >
                    <Camera className="h-3.5 w-3.5" /> Scan Document
                  </button>
                </div>
              </div>
            ) : (
              recentRecords.map((rec) => (
              <div
                key={rec.id}
                onClick={() => setViewingRecord(rec)}
                className="rounded-xl border border-slate-200 hover:border-teal-300 bg-slate-50/70 hover:bg-teal-50/30 p-4 cursor-pointer transition-all"
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="font-semibold text-sm text-slate-900">{rec.title}</h3>
                  <span className="text-xs text-slate-500">{rec.record_date}</span>
                </div>
                <p className="text-xs text-slate-600 mt-1.5 leading-relaxed">
                  {rec.ai_summary?.patient_friendly_explanation ||
                    rec.ai_summary?.overview ||
                    'Click to view document and AI summary.'}
                </p>
                <div className="mt-2 flex items-center justify-between text-[11px] text-teal-700 font-semibold">
                  <span>{rec.hospital_or_lab || 'Uploaded Record'}</span>
                  <span>View Document & Details →</span>
                </div>
              </div>
            )))}
          </div>
        </div>

        <div className="lg:col-span-5 space-y-6">
          <div className="rounded-2xl bg-white border border-slate-200/80 p-5 shadow-xs">
            <div className="flex items-center gap-2 mb-3">
              <Pill className="h-5 w-5 text-blue-600" />
              <h2 className="font-display font-bold text-lg text-slate-900">
                Active Medications
              </h2>
            </div>
            {prescriptions.length === 0 ? (
              <p className="text-sm text-slate-500">No active prescriptions recorded.</p>
            ) : (
              <div className="space-y-2.5">
                {prescriptions.map((rx) => (
                  <div key={rx.id} className="rounded-xl bg-blue-50/50 border border-blue-100 p-3">
                    <div className="flex items-center justify-between">
                      <p className="font-semibold text-sm text-slate-900">
                        {rx.medication_name} {rx.dosage}
                      </p>
                      <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-700">
                        Active
                      </span>
                    </div>
                    <p className="text-xs text-slate-600 mt-0.5">{rx.frequency}</p>
                    <p className="text-[11px] text-slate-400 mt-0.5">
                      By {rx.prescribing_doctor} • {rx.prescribed_date}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-gradient-to-br from-slate-900 to-blue-950 text-white p-5 shadow-md">
            <div className="flex items-center gap-2 text-teal-300 font-semibold text-sm mb-2">
              <Bot className="h-4.5 w-4.5" /> Ask About Your Records
            </div>
            <p className="text-xs text-slate-300 leading-relaxed mb-3">
              Have questions about a lab value or medical term in your reports? Ask the MediTrace AI
              Assistant for a plain-language explanation grounded in your uploaded documents.
            </p>
            <button
              onClick={() => navigate('/app/assistant')}
              className="w-full py-2.5 rounded-xl bg-teal-500 hover:bg-teal-400 text-slate-950 text-xs font-bold transition-colors cursor-pointer"
            >
              Open AI Medical Assistant →
            </button>
          </div>
        </div>
      </div>

      <DocumentViewerModal
        record={viewingRecord}
        recordsList={recentRecords}
        onClose={() => setViewingRecord(null)}
        onSelectRecord={setViewingRecord}
        onUpdated={loadDashboard}
      />
    </div>
  );
}
