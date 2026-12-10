import React, { useEffect, useState } from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Droplets, HeartPulse, Info, Plus, X } from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function AnalyticsPage() {
  const { user, selectedPatientId, addToast } = useAuth();
  const isDoctor = user?.role === 'doctor';
  const targetPatientId = isDoctor ? selectedPatientId : user?.patient_profile?.id;

  const [measurements, setMeasurements] = useState([]);
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filterType, setFilterType] = useState('all');
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState({
    measurement_type: 'blood_pressure',
    systolic: '126',
    diastolic: '80',
    value: '74',
    unit: 'mmHg',
    recorded_at: new Date().toISOString().slice(0, 10),
    notes: '',
  });

  const loadAnalytics = async () => {
    if (!targetPatientId) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const [mRes, rRes] = await Promise.all([
        apiRequest(`/measurements/${targetPatientId}`),
        apiRequest(`/records${isDoctor ? `?patient_id=${targetPatientId}` : ''}`),
      ]);
      setMeasurements(mRes.measurements || []);
      setRecords(rRes.records || []);
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics();
  }, [targetPatientId]);

  const handleAddMeasurement = async (e) => {
    e.preventDefault();
    if (!targetPatientId) return;
    try {
      const isBP = form.measurement_type === 'blood_pressure';
      await apiRequest('/measurements', {
        method: 'POST',
        body: JSON.stringify({
          patient_id: targetPatientId,
          measurement_type: form.measurement_type,
          systolic: isBP ? Number(form.systolic) : null,
          diastolic: isBP ? Number(form.diastolic) : null,
          value: isBP ? null : Number(form.value),
          unit:
            form.measurement_type === 'blood_pressure'
              ? 'mmHg'
              : form.measurement_type === 'heart_rate'
              ? 'bpm'
              : form.measurement_type === 'blood_glucose'
              ? 'mg/dL'
              : '%',
          recorded_at: form.recorded_at,
          notes: form.notes,
        }),
      });
      addToast('Measurement saved to analytics.', 'success');
      setShowAdd(false);
      loadAnalytics();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const bpData = measurements
    .filter((m) => m.measurement_type === 'blood_pressure')
    .map((m) => ({
      date: m.recorded_at,
      systolic: m.systolic,
      diastolic: m.diastolic,
      source: m.is_sample_demo ? 'Sample Demo' : 'Recorded',
    }));

  const hrData = measurements
    .filter((m) => m.measurement_type === 'heart_rate')
    .map((m) => ({
      date: m.recorded_at,
      value: m.value,
      source: m.is_sample_demo ? 'Sample Demo' : 'Recorded',
    }));

  const glucoseData = measurements
    .filter((m) => m.measurement_type === 'blood_glucose')
    .map((m) => ({
      date: m.recorded_at,
      value: m.value,
      source: m.is_sample_demo ? 'Sample Demo' : 'Recorded',
    }));

  // Record uploads grouped by category
  const categoryCounts = Object.entries(
    records.reduce((acc, r) => {
      const k = r.category.replace('_', ' ');
      acc[k] = (acc[k] || 0) + 1;
      return acc;
    }, {})
  ).map(([category, count]) => ({ category, count }));

  const hasDemoOnly = measurements.some((m) => m.is_sample_demo);

  const latestVsPrev = (arr, formatter) => {
    if (!arr.length) return { latest: '—', prev: '—', date: 'No data' };
    const last = arr[arr.length - 1];
    const prev = arr.length > 1 ? arr[arr.length - 2] : null;
    return {
      latest: formatter(last),
      prev: prev ? formatter(prev) : 'No prior reading',
      date: `${last.date} (${last.source})`,
    };
  };

  const bpSummary = latestVsPrev(bpData, (x) => `${x.systolic}/${x.diastolic} mmHg`);
  const hrSummary = latestVsPrev(hrData, (x) => `${x.value} bpm`);
  const gluSummary = latestVsPrev(glucoseData, (x) => `${x.value} mg/dL`);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            Health Analytics & Trend Visualization
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Longitudinal charts generated strictly from stored measurements and verified extractions.
          </p>
        </div>
        <div className="flex items-center gap-2.5">
          <select
            value={filterType}
            onChange={(e) => setFilterType(e.target.value)}
            className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
          >
            <option value="all">All Charts</option>
            <option value="blood_pressure">Blood Pressure</option>
            <option value="heart_rate">Heart Rate</option>
            <option value="blood_glucose">Blood Glucose</option>
          </select>
          <button
            onClick={() => setShowAdd(true)}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold cursor-pointer"
          >
            <Plus className="h-4 w-4" /> Log Measurement
          </button>
        </div>
      </div>

      {hasDemoOnly && (
        <div className="rounded-xl bg-blue-50 border border-blue-200 px-4 py-2.5 text-xs text-blue-900 flex items-center gap-2">
          <Info className="h-4 w-4 text-blue-600 shrink-0" />
          <span>
            Charts include clearly labeled <strong>Synthetic Sample Demonstration Data</strong>{' '}
            alongside any newly recorded patient measurements.
          </span>
        </div>
      )}

      {/* Latest vs Previous Comparison Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {[
          { title: 'Blood Pressure', icon: Activity, color: 'text-rose-600', data: bpSummary },
          { title: 'Heart Rate', icon: HeartPulse, color: 'text-teal-600', data: hrSummary },
          { title: 'Blood Glucose', icon: Droplets, color: 'text-blue-600', data: gluSummary },
        ].map((card) => {
          const Icon = card.icon;
          return (
            <div key={card.title} className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500">
                <span>{card.title}</span>
                <Icon className={`h-4 w-4 ${card.color}`} />
              </div>
              <p className="font-display text-2xl font-bold text-slate-900 mt-2">
                {card.data.latest}
              </p>
              <p className="text-xs text-slate-500 mt-1">Previous: {card.data.prev}</p>
              <p className="text-[11px] text-teal-700 font-medium mt-0.5">{card.data.date}</p>
            </div>
          );
        })}
      </div>

      {loading ? (
        <div className="h-72 rounded-2xl bg-white border border-slate-200 animate-pulse" />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {(filterType === 'all' || filterType === 'blood_pressure') && (
            <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs">
              <h3 className="font-display font-bold text-base text-slate-900 mb-4">
                Blood Pressure Trend (mmHg)
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={bpData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis domain={[60, 170]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Line
                      type="monotone"
                      dataKey="systolic"
                      name="Systolic"
                      stroke="#0f766e"
                      strokeWidth={2.5}
                      dot={{ r: 4 }}
                    />
                    <Line
                      type="monotone"
                      dataKey="diastolic"
                      name="Diastolic"
                      stroke="#2563eb"
                      strokeWidth={2.5}
                      dot={{ r: 4 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {(filterType === 'all' || filterType === 'blood_glucose') && (
            <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs">
              <h3 className="font-display font-bold text-base text-slate-900 mb-4">
                Blood Glucose Trend (mg/dL)
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={glucoseData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="value"
                      name="Glucose (mg/dL)"
                      stroke="#2563eb"
                      fill="#bfdbfe"
                      strokeWidth={2.5}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {(filterType === 'all' || filterType === 'heart_rate') && (
            <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs">
              <h3 className="font-display font-bold text-base text-slate-900 mb-4">
                Heart Rate Trend (bpm)
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={hrData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="date" tick={{ fontSize: 11 }} />
                    <YAxis domain={[50, 110]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="value"
                      name="Heart Rate (bpm)"
                      stroke="#0d9488"
                      strokeWidth={2.5}
                      dot={{ r: 4 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}

          {filterType === 'all' && (
            <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs">
              <h3 className="font-display font-bold text-base text-slate-900 mb-4">
                Medical Records by Category
              </h3>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={categoryCounts}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="category" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Records" fill="#0f766e" radius={[8, 8, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Add Measurement Modal */}
      {showAdd && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleAddMeasurement}
            className="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-lg">Log Health Measurement</h3>
              <button type="button" onClick={() => setShowAdd(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <select
              value={form.measurement_type}
              onChange={(e) => setForm({ ...form, measurement_type: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            >
              <option value="blood_pressure">Blood Pressure (mmHg)</option>
              <option value="heart_rate">Heart Rate (bpm)</option>
              <option value="blood_glucose">Blood Glucose (mg/dL)</option>
              <option value="spo2">Oxygen Saturation SpO2 (%)</option>
            </select>

            {form.measurement_type === 'blood_pressure' ? (
              <div className="grid grid-cols-2 gap-3">
                <input
                  type="number"
                  required
                  placeholder="Systolic (e.g., 124)"
                  value={form.systolic}
                  onChange={(e) => setForm({ ...form, systolic: e.target.value })}
                  className="rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
                <input
                  type="number"
                  required
                  placeholder="Diastolic (e.g., 80)"
                  value={form.diastolic}
                  onChange={(e) => setForm({ ...form, diastolic: e.target.value })}
                  className="rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
            ) : (
              <input
                type="number"
                step="0.1"
                required
                placeholder="Measured Value"
                value={form.value}
                onChange={(e) => setForm({ ...form, value: e.target.value })}
                className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
              />
            )}

            <input
              type="date"
              value={form.recorded_at}
              onChange={(e) => setForm({ ...form, recorded_at: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <input
              placeholder="Notes (e.g., Morning fasting)"
              value={form.notes}
              onChange={(e) => setForm({ ...form, notes: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm"
            >
              Save Measurement
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
