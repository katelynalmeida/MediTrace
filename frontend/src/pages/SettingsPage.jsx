import React, { useEffect, useState } from 'react';
import {
  CheckCircle2,
  Lock,
  Save,
  ShieldCheck,
  ShieldOff,
  UserPlus,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';

export default function SettingsPage() {
  const { user, refreshMe, addToast } = useAuth();
  const isDoctor = user?.role === 'doctor';

  const [profileForm, setProfileForm] = useState({
    full_name: user?.full_name || '',
    phone: user?.phone || '',
    specialization: user?.doctor_profile?.specialization || '',
    hospital_name: user?.doctor_profile?.hospital_name || '',
    department: user?.doctor_profile?.department || '',
    bio: user?.doctor_profile?.bio || '',
    age: user?.patient_profile?.age || 30,
    blood_group: user?.patient_profile?.blood_group || 'O+',
    emergency_contact: user?.patient_profile?.emergency_contact || '',
    address: user?.patient_profile?.address || '',
  });
  const [savingProfile, setSavingProfile] = useState(false);

  const [permissions, setPermissions] = useState([]);
  const [doctors, setDoctors] = useState([]);
  const [selectedDoctorId, setSelectedDoctorId] = useState('');
  const [shareScope, setShareScope] = useState('full_history');
  const [shareNotes, setShareNotes] = useState('');
  const [auditLogs, setAuditLogs] = useState([]);

  const loadSharingAndLogs = async () => {
    try {
      const [pRes, dRes, aRes] = await Promise.all([
        apiRequest('/sharing/permissions'),
        apiRequest('/sharing/doctors'),
        apiRequest('/audit-logs'),
      ]);
      setPermissions(pRes.permissions || []);
      const docList = dRes.doctors || [];
      setDoctors(docList);
      if (docList.length && !selectedDoctorId) {
        setSelectedDoctorId(String(docList[0].id));
      }
      setAuditLogs(aRes.audit_logs || []);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  useEffect(() => {
    loadSharingAndLogs();
  }, []);

  const handleSaveProfile = async (e) => {
    e.preventDefault();
    setSavingProfile(true);
    try {
      await apiRequest('/auth/profile', {
        method: 'PUT',
        body: JSON.stringify({
          ...profileForm,
          age: Number(profileForm.age),
        }),
      });
      await refreshMe();
      addToast('Profile settings saved.', 'success');
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleGrantConsent = async (e) => {
    e.preventDefault();
    if (!selectedDoctorId) return;
    try {
      const res = await apiRequest('/sharing/grant', {
        method: 'POST',
        body: JSON.stringify({
          doctor_id: Number(selectedDoctorId),
          scope: shareScope,
          notes: shareNotes,
        }),
      });
      addToast(res.message || 'Consent granted!', 'success');
      setShareNotes('');
      loadSharingAndLogs();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const handleRevoke = async (permId) => {
    try {
      await apiRequest(`/sharing/revoke/${permId}`, { method: 'DELETE' });
      addToast('Doctor access revoked immediately.', 'info');
      loadSharingAndLogs();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      <div>
        <h1 className="font-display text-2xl font-bold text-slate-900">
          Settings, Consent Sharing & Audit Trail
        </h1>
        <p className="text-sm text-slate-500 mt-0.5">
          Manage your profile, consent-based medical record sharing permissions, and security logs.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        {/* Profile Settings */}
        <form
          onSubmit={handleSaveProfile}
          className="lg:col-span-5 rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4 h-fit"
        >
          <h2 className="font-display font-bold text-lg text-slate-900">Account Profile</h2>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Full Name</label>
            <input
              value={profileForm.full_name}
              onChange={(e) => setProfileForm({ ...profileForm, full_name: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1">Phone</label>
            <input
              value={profileForm.phone}
              onChange={(e) => setProfileForm({ ...profileForm, phone: e.target.value })}
              className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
            />
          </div>

          {isDoctor ? (
            <>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Specialization
                </label>
                <input
                  value={profileForm.specialization}
                  onChange={(e) =>
                    setProfileForm({ ...profileForm, specialization: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Hospital / Clinic
                </label>
                <input
                  value={profileForm.hospital_name}
                  onChange={(e) =>
                    setProfileForm({ ...profileForm, hospital_name: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
            </>
          ) : (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">Age</label>
                <input
                  type="number"
                  value={profileForm.age}
                  onChange={(e) => setProfileForm({ ...profileForm, age: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Blood Group
                </label>
                <input
                  value={profileForm.blood_group}
                  onChange={(e) => setProfileForm({ ...profileForm, blood_group: e.target.value })}
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
              <div className="col-span-2">
                <label className="block text-xs font-semibold text-slate-600 mb-1">
                  Emergency Contact
                </label>
                <input
                  value={profileForm.emergency_contact}
                  onChange={(e) =>
                    setProfileForm({ ...profileForm, emergency_contact: e.target.value })
                  }
                  className="w-full rounded-xl border border-slate-200 px-3.5 py-2 text-sm"
                />
              </div>
            </div>
          )}

          <button
            type="submit"
            disabled={savingProfile}
            className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold inline-flex items-center justify-center gap-2 cursor-pointer"
          >
            <Save className="h-4 w-4 text-teal-400" />
            <span>{savingProfile ? 'Saving...' : 'Save Profile'}</span>
          </button>
        </form>

        {/* Consent-Based Sharing Management */}
        <div className="lg:col-span-7 space-y-6">
          <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-4">
            <div className="flex items-center gap-2">
              <ShieldCheck className="h-5 w-5 text-teal-600" />
              <h2 className="font-display font-bold text-lg text-slate-900">
                Consent-Based Record Sharing
              </h2>
            </div>

            {!isDoctor && (
              <form
                onSubmit={handleGrantConsent}
                className="rounded-xl bg-teal-50/70 border border-teal-200 p-4 space-y-3"
              >
                <p className="text-xs font-bold text-teal-900 uppercase tracking-wider">
                  Share Records with an Authorized Doctor
                </p>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  <select
                    value={selectedDoctorId}
                    onChange={(e) => setSelectedDoctorId(e.target.value)}
                    className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                  >
                    {doctors.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.full_name} ({d.doctor_code}) — {d.specialization}
                      </option>
                    ))}
                  </select>
                  <select
                    value={shareScope}
                    onChange={(e) => setShareScope(e.target.value)}
                    className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                  >
                    <option value="full_history">Full Medical History & Reports</option>
                    <option value="records_only">Uploaded Reports Only</option>
                    <option value="summaries_only">AI Summaries Only</option>
                  </select>
                </div>
                <div className="flex gap-2">
                  <input
                    placeholder="Reason / Note (e.g., Endocrinology consult)"
                    value={shareNotes}
                    onChange={(e) => setShareNotes(e.target.value)}
                    className="flex-1 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm"
                  />
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold cursor-pointer"
                  >
                    <UserPlus className="h-4 w-4" /> Grant Access
                  </button>
                </div>
              </form>
            )}

            <div className="space-y-2.5">
              {permissions.length === 0 ? (
                <p className="text-sm text-slate-500">No sharing permissions recorded.</p>
              ) : (
                permissions.map((perm) => (
                  <div
                    key={perm.id}
                    className="rounded-xl border border-slate-200 p-3.5 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                  >
                    <div>
                      <div className="flex items-center gap-2">
                        <p className="font-semibold text-sm text-slate-900">
                          {isDoctor
                            ? `${perm.patient_name} (${perm.patient_code})`
                            : `${perm.doctor_name} (${perm.doctor_code})`}
                        </p>
                        <span
                          className={`inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded-full ${
                            perm.status === 'active'
                              ? 'bg-emerald-100 text-emerald-700'
                              : 'bg-slate-100 text-slate-500'
                          }`}
                        >
                          {perm.status === 'active' && <CheckCircle2 className="h-3 w-3" />}
                          {perm.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-500 mt-0.5">
                        {isDoctor
                          ? `Scope: ${perm.scope.replace('_', ' ')}`
                          : `${perm.doctor_specialization} • ${perm.doctor_hospital} • Scope: ${perm.scope.replace('_', ' ')}`}
                      </p>
                    </div>

                    {!isDoctor && perm.status === 'active' && (
                      <button
                        onClick={() => handleRevoke(perm.id)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-rose-50 hover:bg-rose-100 text-rose-700 border border-rose-200 text-xs font-semibold cursor-pointer"
                      >
                        <ShieldOff className="h-3.5 w-3.5" /> Revoke Access
                      </button>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Security Audit Logs */}
          <div className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs space-y-3">
            <div className="flex items-center gap-2">
              <Lock className="h-4.5 w-4.5 text-slate-700" />
              <h2 className="font-display font-bold text-base text-slate-900">
                Security & Access Audit Log
              </h2>
            </div>
            <div className="max-h-64 overflow-y-auto space-y-2">
              {auditLogs.map((log) => (
                <div
                  key={log.id}
                  className="rounded-xl bg-slate-50 border border-slate-200/80 px-3 py-2 text-xs flex items-center justify-between gap-3"
                >
                  <div>
                    <span className="font-mono font-bold text-teal-800">{log.action}</span>
                    <p className="text-slate-600 mt-0.5">{log.details}</p>
                  </div>
                  <span className="text-[11px] text-slate-400 shrink-0">
                    {log.created_at ? new Date(log.created_at).toLocaleString() : ''}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
