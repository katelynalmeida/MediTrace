import React, { useEffect, useState } from 'react';
import {
  AlertCircle,
  ClipboardPlus,
  Download,
  FileText,
  GitCompare,
  Pill,
  Plus,
  Search,
  UserCheck,
  UserPlus,
  X,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import DocumentViewerModal from '../components/DocumentViewerModal';
import { useAuth } from '../context/AuthContext';

export default function PatientsPage() {
  const { user, selectedPatientId, setSelectedPatientId, addToast } = useAuth();
  const isDoctor = user?.role === 'doctor';

  const [patients, setPatients] = useState([]);
  const [search, setSearch] = useState('');
  const [detail, setDetail] = useState(null);
  const [loading, setLoading] = useState(true);
  const [viewingRecord, setViewingRecord] = useState(null);

  // Modals
  const [showAddPatient, setShowAddPatient] = useState(false);
  const [showAddNote, setShowAddNote] = useState(false);
  const [showAddRx, setShowAddRx] = useState(false);
  const [compareIds, setCompareIds] = useState([]);
  const [reportModal, setReportModal] = useState(null);

  // Forms
  const [newPat, setNewPat] = useState({
    full_name: '',
    email: '',
    age: 40,
    gender: 'Female',
    blood_group: 'O+',
    phone: '',
  });
  const [noteForm, setNoteForm] = useState({ title: '', note_type: 'consultation', content: '' });
  const [rxForm, setRxForm] = useState({
    medication_name: '',
    dosage: '',
    frequency: '',
    duration: '30 days',
    prescribed_date: new Date().toISOString().slice(0, 10),
    instructions: '',
  });

  const loadPatients = async (q = '') => {
    try {
      const res = await apiRequest(`/patients${q ? `?search=${encodeURIComponent(q)}` : ''}`);
      const list = res.patients || [];
      setPatients(list);
      const targetId =
        isDoctor
          ? selectedPatientId && list.some((p) => p.id === selectedPatientId)
            ? selectedPatientId
            : list[0]?.id
          : user?.patient_profile?.id;
      if (targetId) {
        if (isDoctor && targetId !== selectedPatientId) setSelectedPatientId(targetId);
        const det = await apiRequest(`/patients/${targetId}`);
        setDetail(det);
      } else {
        setDetail(null);
      }
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadPatients(search);
  }, []);

  const handleSelectPatient = async (pid) => {
    setSelectedPatientId(pid);
    setCompareIds([]);
    try {
      const det = await apiRequest(`/patients/${pid}`);
      setDetail(det);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleCreatePatient = async (e) => {
    e.preventDefault();
    try {
      const res = await apiRequest('/patients', {
        method: 'POST',
        body: JSON.stringify({ ...newPat, age: Number(newPat.age) }),
      });
      addToast(`Registered ${res.patient.full_name} (${res.patient.patient_code})`, 'success');
      setShowAddPatient(false);
      setNewPat({ full_name: '', email: '', age: 40, gender: 'Female', blood_group: 'O+', phone: '' });
      await loadPatients('');
      handleSelectPatient(res.patient.id);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleAddNote = async (e) => {
    e.preventDefault();
    if (!detail?.patient) return;
    try {
      await apiRequest('/notes', {
        method: 'POST',
        body: JSON.stringify({ patient_id: detail.patient.id, ...noteForm }),
      });
      addToast('Clinical note saved.', 'success');
      setShowAddNote(false);
      setNoteForm({ title: '', note_type: 'consultation', content: '' });
      handleSelectPatient(detail.patient.id);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleAddPrescription = async (e) => {
    e.preventDefault();
    if (!detail?.patient) return;
    try {
      await apiRequest('/prescriptions', {
        method: 'POST',
        body: JSON.stringify({ patient_id: detail.patient.id, ...rxForm }),
      });
      addToast('Prescription added.', 'success');
      setShowAddRx(false);
      setRxForm({
        medication_name: '',
        dosage: '',
        frequency: '',
        duration: '30 days',
        prescribed_date: new Date().toISOString().slice(0, 10),
        instructions: '',
      });
      handleSelectPatient(detail.patient.id);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleGenerateReport = async () => {
    if (!detail?.patient) return;
    try {
      const res = await apiRequest(`/patients/${detail.patient.id}/report`);
      setReportModal(res.report);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const toggleCompare = (rid) => {
    setCompareIds((prev) =>
      prev.includes(rid) ? prev.filter((id) => id !== rid) : prev.length < 2 ? [...prev, rid] : [prev[1], rid]
    );
  };

  const pat = detail?.patient;
  const comparedRecords = (detail?.records || []).filter((r) => compareIds.includes(r.id));

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            {isDoctor ? 'Patient Management & Clinical Profiles' : 'My Health Profile'}
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            {isDoctor
              ? 'Search authorized patients, review longitudinal histories, add clinical notes, and compare reports.'
              : 'Your demographics, allergies, chronic conditions, active medications, and clinician notes.'}
          </p>
        </div>
        {isDoctor && (
          <button
            onClick={() => setShowAddPatient(true)}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold shadow-sm cursor-pointer"
          >
            <UserPlus className="h-4 w-4" /> Register Patient
          </button>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Left: Patient List for Doctors */}
        {isDoctor && (
          <div className="lg:col-span-4 rounded-2xl bg-white border border-slate-200 p-4 shadow-xs space-y-3 h-fit">
            <div className="relative">
              <Search className="h-4 w-4 text-slate-400 absolute left-3 top-3" />
              <input
                type="text"
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  loadPatients(e.target.value);
                }}
                placeholder="Search name or MT-PT ID..."
                className="w-full rounded-xl border border-slate-200 pl-9 pr-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
            </div>

            {loading ? (
              <div className="h-40 rounded-xl bg-slate-100 animate-pulse" />
            ) : patients.length === 0 ? (
              <p className="text-sm text-slate-500 text-center py-6">
                No authorized patients match your search.
              </p>
            ) : (
              <div className="space-y-2 max-h-[600px] overflow-y-auto pr-1">
                {patients.map((p) => (
                  <button
                    key={p.id}
                    onClick={() => handleSelectPatient(p.id)}
                    className={`w-full text-left rounded-xl p-3 border transition-all cursor-pointer ${
                      pat?.id === p.id
                        ? 'bg-teal-50/80 border-teal-400 shadow-xs'
                        : 'bg-slate-50/50 border-slate-200/80 hover:bg-slate-50'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <p className="font-semibold text-sm text-slate-900">{p.full_name}</p>
                      <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
                        {p.patient_code}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      {p.age}y • {p.gender} • {p.blood_group} • {p.record_count || 0} records
                    </p>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Right: Selected Patient Profile */}
        <div className={isDoctor ? 'lg:col-span-8 space-y-6' : 'lg:col-span-12 space-y-6'}>
          {!pat ? (
            <div className="rounded-2xl bg-white border border-slate-200 p-10 text-center text-slate-500">
              Select a patient to inspect their longitudinal clinical profile.
            </div>
          ) : (
            <>
              {/* Summary Header Card */}
              <div className="rounded-2xl bg-white border border-slate-200 p-6 shadow-xs">
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
                  <div className="flex items-center gap-3.5">
                    <div className="h-12 w-12 rounded-2xl bg-gradient-to-br from-teal-500 to-blue-700 text-white font-bold flex items-center justify-center text-lg">
                      {pat.full_name?.slice(0, 2).toUpperCase()}
                    </div>
                    <div>
                      <div className="flex items-center gap-2.5 flex-wrap">
                        <h2 className="font-display text-xl font-bold text-slate-900">
                          {pat.full_name}
                        </h2>
                        <span className="text-xs font-mono px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200">
                          {pat.patient_code}
                        </span>
                        {pat.is_sample_demo && (
                          <span className="text-[10px] font-bold uppercase px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                            Synthetic Demo Profile
                          </span>
                        )}
                      </div>
                      <p className="text-xs text-slate-500 mt-1">
                        Age {pat.age} • {pat.gender} • Blood Group {pat.blood_group} •{' '}
                        {pat.address || 'Location on file'}
                      </p>
                    </div>
                  </div>

                  {isDoctor && (
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={() => setShowAddNote(true)}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold cursor-pointer"
                      >
                        <ClipboardPlus className="h-3.5 w-3.5" /> Add Note
                      </button>
                      <button
                        onClick={() => setShowAddRx(true)}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold cursor-pointer"
                      >
                        <Pill className="h-3.5 w-3.5" /> Add Rx
                      </button>
                      <button
                        onClick={handleGenerateReport}
                        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
                      >
                        <FileText className="h-3.5 w-3.5 text-teal-400" /> Structured Report
                      </button>
                    </div>
                  )}
                </div>

                {/* Allergies & Conditions */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-4">
                  <div className="rounded-xl bg-rose-50/70 border border-rose-200/80 p-3.5">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-rose-700 flex items-center gap-1.5">
                      <AlertCircle className="h-3.5 w-3.5" /> Recorded Allergies
                    </p>
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {(pat.allergies || []).length > 0 ? (
                        pat.allergies.map((a, i) => (
                          <span
                            key={i}
                            className="px-2.5 py-0.5 rounded-full bg-white border border-rose-200 text-xs font-medium text-rose-800"
                          >
                            {a}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs text-slate-500">None recorded</span>
                      )}
                    </div>
                  </div>

                  <div className="rounded-xl bg-blue-50/70 border border-blue-200/80 p-3.5">
                    <p className="text-[11px] font-bold uppercase tracking-wider text-blue-800 flex items-center gap-1.5">
                      <UserCheck className="h-3.5 w-3.5" /> Documented Conditions
                    </p>
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {(pat.chronic_conditions || []).length > 0 ? (
                        pat.chronic_conditions.map((c, i) => (
                          <span
                            key={i}
                            className="px-2.5 py-0.5 rounded-full bg-white border border-blue-200 text-xs font-medium text-blue-900"
                          >
                            {c}
                          </span>
                        ))
                      ) : (
                        <span className="text-xs text-slate-500">None documented</span>
                      )}
                    </div>
                  </div>
                </div>
              </div>

              {/* Historical Report Comparison Helper */}
              {comparedRecords.length === 2 && (
                <div className="rounded-2xl bg-slate-900 text-white p-5 space-y-4">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2 text-teal-300 font-semibold text-sm">
                      <GitCompare className="h-4 w-4" /> Historical Report Comparison
                    </div>
                    <button
                      onClick={() => setCompareIds([])}
                      className="text-xs text-slate-400 hover:text-white"
                    >
                      Clear Comparison
                    </button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    {comparedRecords.map((cr) => (
                      <div key={cr.id} className="rounded-xl bg-slate-800 border border-slate-700 p-4 space-y-2">
                        <p className="font-bold text-sm text-white">{cr.title}</p>
                        <p className="text-xs text-teal-300">
                          {cr.record_date} • {cr.hospital_or_lab}
                        </p>
                        <p className="text-xs text-slate-300 leading-relaxed">
                          {cr.ai_summary?.overview || cr.raw_text?.slice(0, 220)}
                        </p>
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {(cr.ai_summary?.recorded_measurements || []).map((m, i) => (
                            <span
                              key={i}
                              className="text-[11px] px-2 py-0.5 rounded bg-slate-700 text-teal-200"
                            >
                              {m}
                            </span>
                          ))}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Records & Prescriptions & Clinical Notes */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="font-display font-bold text-base text-slate-900">
                      Medical Records ({detail.records?.length || 0})
                    </h3>
                    <span className="text-[11px] text-slate-500">Select 2 to compare</span>
                  </div>
                  <div className="space-y-2.5">
                    {(detail.records || []).map((r) => (
                      <div
                        key={r.id}
                        className="rounded-xl border border-slate-200 p-3 flex items-center justify-between gap-2 hover:border-teal-300"
                      >
                        <div className="min-w-0">
                          <p className="text-sm font-semibold text-slate-900 truncate">{r.title}</p>
                          <p className="text-xs text-slate-500">
                            {r.record_date} • {r.category.replace('_', ' ')}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <button
                            onClick={() => toggleCompare(r.id)}
                            className={`px-2 py-1 rounded-lg text-[11px] font-semibold border ${
                              compareIds.includes(r.id)
                                ? 'bg-teal-600 text-white border-teal-600'
                                : 'bg-slate-50 text-slate-600 border-slate-200'
                            }`}
                          >
                            Compare
                          </button>
                          <button
                            onClick={() => setViewingRecord(r)}
                            className="px-2.5 py-1 rounded-lg bg-slate-900 text-white text-[11px] font-semibold"
                          >
                            View
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="space-y-6">
                  <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-3">
                    <h3 className="font-display font-bold text-base text-slate-900">
                      Prescriptions ({detail.prescriptions?.length || 0})
                    </h3>
                    <div className="space-y-2">
                      {(detail.prescriptions || []).map((rx) => (
                        <div key={rx.id} className="rounded-xl bg-slate-50 border border-slate-200 p-3">
                          <div className="flex items-center justify-between text-sm font-semibold text-slate-900">
                            <span>
                              {rx.medication_name} {rx.dosage}
                            </span>
                            <span className="text-[11px] text-emerald-700 font-bold uppercase">
                              {rx.status}
                            </span>
                          </div>
                          <p className="text-xs text-slate-600 mt-0.5">
                            {rx.frequency} • {rx.duration}
                          </p>
                          <p className="text-[11px] text-slate-400 mt-0.5">
                            {rx.prescribed_date} • {rx.prescribing_doctor}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-3">
                    <h3 className="font-display font-bold text-base text-slate-900">
                      Clinical Notes ({detail.clinical_notes?.length || 0})
                    </h3>
                    {(detail.clinical_notes || []).length === 0 ? (
                      <p className="text-xs text-slate-500">No clinical notes added yet.</p>
                    ) : (
                      <div className="space-y-2">
                        {detail.clinical_notes.map((n) => (
                          <div key={n.id} className="rounded-xl bg-blue-50/50 border border-blue-100 p-3">
                            <p className="text-sm font-semibold text-slate-900">{n.title}</p>
                            <p className="text-xs text-slate-700 mt-1">{n.content}</p>
                            <p className="text-[11px] text-slate-400 mt-1">
                              {n.doctor_name} • {n.note_type}
                            </p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {/* Add Patient Modal */}
      {showAddPatient && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleCreatePatient}
            className="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-lg">Register New Patient</h3>
              <button type="button" onClick={() => setShowAddPatient(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              required
              placeholder="Patient Full Name"
              value={newPat.full_name}
              onChange={(e) => setNewPat({ ...newPat, full_name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <input
              required
              type="email"
              placeholder="Patient Email"
              value={newPat.email}
              onChange={(e) => setNewPat({ ...newPat, email: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <div className="grid grid-cols-3 gap-2.5">
              <input
                type="number"
                placeholder="Age"
                value={newPat.age}
                onChange={(e) => setNewPat({ ...newPat, age: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
              <select
                value={newPat.gender}
                onChange={(e) => setNewPat({ ...newPat, gender: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              >
                <option>Female</option>
                <option>Male</option>
                <option>Other</option>
              </select>
              <select
                value={newPat.blood_group}
                onChange={(e) => setNewPat({ ...newPat, blood_group: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              >
                {['O+', 'O-', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-'].map((bg) => (
                  <option key={bg}>{bg}</option>
                ))}
              </select>
            </div>
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm"
            >
              Create Patient & Link Care Consent
            </button>
          </form>
        </div>
      )}

      {/* Add Note Modal */}
      {showAddNote && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleAddNote}
            className="bg-white rounded-2xl max-w-md w-full p-6 space-y-4 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-lg">Add Clinical Note</h3>
              <button type="button" onClick={() => setShowAddNote(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              required
              placeholder="Note Title (e.g., Cardiology Follow-up)"
              value={noteForm.title}
              onChange={(e) => setNoteForm({ ...noteForm, title: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <select
              value={noteForm.note_type}
              onChange={(e) => setNoteForm({ ...noteForm, note_type: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            >
              <option value="consultation">Consultation</option>
              <option value="report_review">Report Review</option>
              <option value="follow_up">Follow-up</option>
              <option value="observation">Clinical Observation</option>
            </select>
            <textarea
              required
              rows={4}
              placeholder="Enter clinical observations and review plan..."
              value={noteForm.content}
              onChange={(e) => setNoteForm({ ...noteForm, content: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white font-semibold text-sm"
            >
              Save Clinical Note
            </button>
          </form>
        </div>
      )}

      {/* Add Prescription Modal */}
      {showAddRx && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <form
            onSubmit={handleAddPrescription}
            className="bg-white rounded-2xl max-w-md w-full p-6 space-y-3.5 shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-display font-bold text-lg">Record Prescription</h3>
              <button type="button" onClick={() => setShowAddRx(false)}>
                <X className="h-5 w-5 text-slate-400" />
              </button>
            </div>
            <input
              required
              placeholder="Medication Name"
              value={rxForm.medication_name}
              onChange={(e) => setRxForm({ ...rxForm, medication_name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-2.5">
              <input
                placeholder="Dosage (e.g., 500 mg)"
                value={rxForm.dosage}
                onChange={(e) => setRxForm({ ...rxForm, dosage: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
              <input
                placeholder="Frequency (e.g., Twice daily)"
                value={rxForm.frequency}
                onChange={(e) => setRxForm({ ...rxForm, frequency: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <input
                placeholder="Duration"
                value={rxForm.duration}
                onChange={(e) => setRxForm({ ...rxForm, duration: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
              <input
                type="date"
                value={rxForm.prescribed_date}
                onChange={(e) => setRxForm({ ...rxForm, prescribed_date: e.target.value })}
                className="rounded-xl border border-slate-200 px-3 py-2 text-sm"
              />
            </div>
            <textarea
              rows={2}
              placeholder="Patient instructions"
              value={rxForm.instructions}
              onChange={(e) => setRxForm({ ...rxForm, instructions: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
            <button
              type="submit"
              className="w-full py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm"
            >
              Save Prescription
            </button>
          </form>
        </div>
      )}

      {/* Structured Report Modal */}
      {reportModal && (
        <div className="fixed inset-0 z-50 bg-slate-950/60 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-2xl w-full max-h-[85vh] flex flex-col overflow-hidden shadow-2xl">
            <div className="px-6 py-4 bg-slate-900 text-white flex items-center justify-between">
              <h3 className="font-display font-bold text-base">{reportModal.report_title}</h3>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    const blob = new Blob([JSON.stringify(reportModal, null, 2)], {
                      type: 'application/json',
                    });
                    const url = URL.createObjectURL(blob);
                    const a = document.createElement('a');
                    a.href = url;
                    a.download = `${reportModal.patient.patient_code}_clinical_report.json`;
                    a.click();
                  }}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-500 text-slate-950 text-xs font-bold"
                >
                  <Download className="h-3.5 w-3.5" /> Export JSON
                </button>
                <button onClick={() => setReportModal(null)}>
                  <X className="h-5 w-5 text-slate-400" />
                </button>
              </div>
            </div>
            <div className="p-6 overflow-y-auto space-y-4 text-sm">
              <p className="text-xs text-slate-500">Generated by: {reportModal.generated_by}</p>
              <div>
                <h4 className="font-bold text-slate-900 mb-1.5">Active Medications</h4>
                <ul className="list-disc pl-5 text-xs text-slate-700 space-y-1">
                  {reportModal.active_medications.map((m, i) => (
                    <li key={i}>
                      {m.medication_name} {m.dosage} — {m.frequency}
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="font-bold text-slate-900 mb-1.5">Record Summaries</h4>
                <div className="space-y-2">
                  {reportModal.record_summaries.map((rs) => (
                    <div key={rs.record_id} className="rounded-xl bg-slate-50 border p-3">
                      <p className="font-semibold text-xs text-slate-900">
                        {rs.title} ({rs.date})
                      </p>
                      <p className="text-xs text-slate-600 mt-1">{rs.summary}</p>
                    </div>
                  ))}
                </div>
              </div>
              <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-xl p-3">
                {reportModal.disclaimer}
              </p>
            </div>
          </div>
        </div>
      )}

      <DocumentViewerModal
        record={viewingRecord}
        recordsList={detail?.records || []}
        onClose={() => setViewingRecord(null)}
        onSelectRecord={setViewingRecord}
        onUpdated={() => pat && handleSelectPatient(pat.id)}
      />
    </div>
  );
}
