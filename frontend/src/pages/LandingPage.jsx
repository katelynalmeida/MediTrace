import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  ArrowRight,
  Bot,
  Camera,
  CheckCircle2,
  Clock,
  FileSearch,
  Lock,
  ShieldCheck,
  Sparkles,
  Stethoscope,
  TrendingUp,
  User,
} from 'lucide-react';
import MediTraceLogo from '../components/MediTraceLogo';
import { useAuth } from '../context/AuthContext';

export default function LandingPage() {
  const { user, login, addToast } = useAuth();
  const navigate = useNavigate();
  const [demoLoading, setDemoLoading] = useState(null);

  const handleQuickDemo = async (role) => {
    setDemoLoading(role);
    try {
      if (role === 'doctor') {
        await login('dr.sharma@meditrace.demo', 'Doctor@123');
      } else {
        await login('arjun.mehta@meditrace.demo', 'Patient@123');
      }
      navigate('/app/dashboard');
    } catch (err) {
      addToast(err.message, 'error');
    } finally {
      setDemoLoading(null);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-b from-slate-50 via-blue-50/40 to-white text-slate-900">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 bg-white/85 backdrop-blur-md border-b border-slate-200/70">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
          <MediTraceLogo />
          <nav className="hidden md:flex items-center gap-7 text-sm font-medium text-slate-600">
            <a href="#features" className="hover:text-teal-700 transition-colors">
              Features
            </a>
            <a href="#how-it-works" className="hover:text-teal-700 transition-colors">
              AI Architecture
            </a>
            <a href="#security" className="hover:text-teal-700 transition-colors">
              Privacy & Consent
            </a>
          </nav>
          <div className="flex items-center gap-3">
            {user ? (
              <Link
                to="/app/dashboard"
                className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold shadow-sm transition-all"
              >
                <span>Go to Dashboard</span>
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link
                  to="/auth?role=patient"
                  className="hidden sm:inline-flex items-center px-3.5 py-2 rounded-xl text-sm font-semibold text-slate-700 hover:bg-slate-100 transition-colors"
                >
                  Patient Login
                </Link>
                <Link
                  to="/auth?role=doctor"
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold shadow-sm transition-all"
                >
                  <span>Doctor Portal</span>
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden pt-14 pb-20 lg:pt-20 lg:pb-28">
        <div className="absolute -top-24 -right-24 h-96 w-96 rounded-full bg-teal-200/30 blur-3xl pointer-events-none" />
        <div className="absolute top-32 -left-24 h-96 w-96 rounded-full bg-blue-200/30 blur-3xl pointer-events-none" />

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-12 items-center relative">
          <div className="lg:col-span-6 space-y-6">
            <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-xs font-semibold">
              <Sparkles className="h-3.5 w-3.5 text-teal-600" />
              <span>Multimodal AI Medical Record Intelligence</span>
            </div>

            <h1 className="font-display text-4xl sm:text-5xl font-extrabold tracking-tight text-slate-950 leading-[1.12]">
              Turn Scattered Medical Records into{' '}
              <span className="bg-gradient-to-r from-teal-600 to-blue-700 bg-clip-text text-transparent">
                Unified Clinical Clarity
              </span>
            </h1>

            <p className="text-base sm:text-lg text-slate-600 leading-relaxed max-w-xl">
              MediTrace centralizes lab reports, prescriptions, clinical notes, diagnostic images,
              and vital trends using OCR, clinical NLP, and Retrieval-Augmented Generation (RAG)
              — empowering both physicians and patients with consent-driven intelligence.
            </p>

            {/* Primary Access Buttons */}
            <div className="flex flex-wrap gap-3.5 pt-1">
              <button
                onClick={() => handleQuickDemo('doctor')}
                disabled={demoLoading !== null}
                className="inline-flex items-center gap-2.5 px-5 py-3.5 rounded-xl bg-gradient-to-r from-slate-900 to-blue-950 hover:from-slate-800 hover:to-blue-900 text-white font-semibold text-sm shadow-lg shadow-slate-900/15 transition-all cursor-pointer"
              >
                <Stethoscope className="h-4.5 w-4.5 text-teal-400" />
                <span>
                  {demoLoading === 'doctor' ? 'Signing in...' : 'Launch Doctor Demo Portal'}
                </span>
              </button>

              <button
                onClick={() => handleQuickDemo('patient')}
                disabled={demoLoading !== null}
                className="inline-flex items-center gap-2.5 px-5 py-3.5 rounded-xl bg-white hover:bg-teal-50 text-slate-900 border border-slate-200 hover:border-teal-300 font-semibold text-sm shadow-sm transition-all cursor-pointer"
              >
                <User className="h-4.5 w-4.5 text-teal-600" />
                <span>
                  {demoLoading === 'patient' ? 'Signing in...' : 'Launch Patient Demo Portal'}
                </span>
              </button>
            </div>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 pt-2 text-xs text-slate-500">
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-teal-600" /> Camera OCR Scanner
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-teal-600" /> Citation-Backed RAG Chat
              </span>
              <span className="inline-flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 text-teal-600" /> Consent-Based Sharing
              </span>
            </div>
          </div>

          {/* Healthcare Platform Illustration Card */}
          <div className="lg:col-span-6">
            <div className="relative rounded-3xl bg-white border border-slate-200/90 shadow-2xl shadow-blue-950/10 p-6 sm:p-8">
              <div className="flex items-center justify-between border-b border-slate-100 pb-4 mb-5">
                <div className="flex items-center gap-3">
                  <div className="h-10 w-10 rounded-xl bg-teal-50 border border-teal-100 flex items-center justify-center">
                    <Activity className="h-5 w-5 text-teal-600" />
                  </div>
                  <div>
                    <p className="text-sm font-bold text-slate-900">
                      Arjun Mehta • <span className="text-teal-700 font-mono">MT-PT-1001</span>
                    </p>
                    <p className="text-xs text-slate-500">
                      Chronological Multimodal Clinical Intelligence
                    </p>
                  </div>
                </div>
                <span className="px-2.5 py-1 rounded-full bg-emerald-50 text-emerald-700 text-[11px] font-semibold border border-emerald-200">
                  Consent Active
                </span>
              </div>

              {/* Simulated Interactive Pipeline Visual */}
              <div className="grid grid-cols-2 gap-3 mb-4">
                <div className="rounded-2xl bg-slate-50 border border-slate-200/80 p-3.5">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Blood Pressure Trend
                  </p>
                  <p className="text-xl font-bold text-slate-900 mt-1">128 / 80 mmHg</p>
                  <p className="text-xs text-emerald-600 font-medium mt-0.5">
                    Improved from 144/92 (Aug)
                  </p>
                </div>
                <div className="rounded-2xl bg-slate-50 border border-slate-200/80 p-3.5">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    Latest HbA1c
                  </p>
                  <p className="text-xl font-bold text-slate-900 mt-1">6.9%</p>
                  <p className="text-xs text-teal-700 font-medium mt-0.5">
                    OCR Verified • Apollo Labs
                  </p>
                </div>
              </div>

              <div className="rounded-2xl bg-gradient-to-r from-slate-900 to-blue-950 text-white p-4 space-y-2.5">
                <div className="flex items-center justify-between text-xs text-teal-300 font-semibold">
                  <span className="inline-flex items-center gap-1.5">
                    <Bot className="h-4 w-4" /> RAG Assistant Synthesis
                  </span>
                  <span className="px-2 py-0.5 rounded bg-white/10 text-[10px]">
                    3 Sources Grounded
                  </span>
                </div>
                <p className="text-xs text-slate-200 leading-relaxed">
                  “Patient is prescribed Metformin 500mg BD, Amlodipine 5mg OD, and Atorvastatin
                  10mg HS. Fasting glucose improved from 156 mg/dL to 126 mg/dL across recent
                  records.”
                </p>
                <p className="text-[10px] text-slate-400 border-t border-white/10 pt-2">
                  Clinical support tool — verify against original reports before medical decisions.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section id="features" className="py-16 bg-white border-t border-slate-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <p className="text-xs font-bold uppercase tracking-widest text-teal-600">
              Platform Capabilities
            </p>
            <h2 className="font-display text-3xl font-bold text-slate-950 mt-2">
              Built for Real Clinical Workflows & Patient Comprehension
            </h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {[
              {
                icon: Camera,
                title: 'Smart Camera Document Scanner',
                desc: 'Capture prescriptions and lab reports live with boundary guides, manual crop, rotation, brightness/contrast enhancement, and instant OCR verification.',
              },
              {
                icon: FileSearch,
                title: 'Multimodal Record Management',
                desc: 'Supports structured vitals, unstructured PDFs, scanned prescriptions, medical images (ECG/X-Ray), and time-series CSV telemetry.',
              },
              {
                icon: Bot,
                title: 'Citation-Backed RAG Assistant',
                desc: 'Ask natural-language clinical or patient questions over authorized vector-indexed records with exact source document citations.',
              },
              {
                icon: Clock,
                title: 'Chronological Health Timeline',
                desc: 'Unifies hospital visits, lab tests, prescriptions, clinical notes, and vital readings into a filterable longitudinal history.',
              },
              {
                icon: TrendingUp,
                title: 'Longitudinal Health Analytics',
                desc: 'Interactive Recharts visualizations for blood pressure, heart rate, and blood glucose with clear sample-vs-actual data labeling.',
              },
              {
                icon: ShieldCheck,
                title: 'Consent-Driven Access Control',
                desc: 'Patients own their records, grant or revoke doctor access anytime, receive access notifications, and maintain full audit logs.',
              },
            ].map((f, i) => {
              const Icon = f.icon;
              return (
                <div
                  key={i}
                  className="group rounded-2xl bg-slate-50/70 hover:bg-white border border-slate-200/80 hover:border-teal-200 p-6 hover:shadow-lg hover:shadow-teal-500/5 transition-all"
                >
                  <div className="h-11 w-11 rounded-xl bg-gradient-to-br from-teal-500 to-blue-600 text-white flex items-center justify-center mb-4 shadow-sm group-hover:scale-105 transition-transform">
                    <Icon className="h-5 w-5" />
                  </div>
                  <h3 className="font-display font-bold text-lg text-slate-900 mb-2">{f.title}</h3>
                  <p className="text-sm text-slate-600 leading-relaxed">{f.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* How It Works Section */}
      <section id="how-it-works" className="py-16 bg-gradient-to-b from-slate-50 to-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-12">
            <p className="text-xs font-bold uppercase tracking-widest text-blue-600">
              AI Processing Architecture
            </p>
            <h2 className="font-display text-3xl font-bold text-slate-950 mt-2">
              End-to-End Multimodal Intelligence Pipeline
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
            {[
              { step: '01', title: 'Capture / Upload', desc: 'Camera scanner or multi-file PDF, image & CSV upload.' },
              { step: '02', title: 'Enhance & OCR', desc: 'Canvas enhancement + text extraction with user verification.' },
              { step: '03', title: 'Clinical NLP', desc: 'Extracts medications, vitals, labs, conditions, and dates.' },
              { step: '04', title: 'Vector Indexing', desc: 'Chunks text into normalized embeddings for patient-scoped retrieval.' },
              { step: '05', title: 'RAG & Summaries', desc: 'Generates clinician briefings & simple patient explanations.' },
            ].map((s) => (
              <div
                key={s.step}
                className="rounded-2xl bg-white border border-slate-200 p-5 shadow-xs flex flex-col justify-between"
              >
                <div>
                  <span className="inline-block text-xs font-extrabold px-2.5 py-1 rounded-lg bg-teal-50 text-teal-700 border border-teal-200 mb-3">
                    STEP {s.step}
                  </span>
                  <h4 className="font-display font-bold text-slate-900 mb-1.5">{s.title}</h4>
                  <p className="text-xs text-slate-600 leading-relaxed">{s.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Privacy & Security Section */}
      <section id="security" className="py-16 bg-slate-900 text-white">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          <div className="lg:col-span-7 space-y-4">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-500/15 border border-teal-500/30 text-teal-300 text-xs font-semibold">
              <Lock className="h-3.5 w-3.5" /> Security, Consent & Responsible Medical AI
            </div>
            <h2 className="font-display text-3xl font-bold">
              Patient-Controlled Permissions & Full Audit Accountability
            </h2>
            <p className="text-sm text-slate-300 leading-relaxed max-w-2xl">
              MediTrace enforces role-based access control (RBAC), bcrypt password hashing,
              consent-based patient-doctor record sharing, and immutable audit logging. All AI
              summaries and RAG answers are strictly restricted to authorized records and explicitly
              require clinician verification.
            </p>
          </div>
          <div className="lg:col-span-5 grid grid-cols-2 gap-3">
            {[
              { label: 'RBAC & JWT Auth', val: 'Strict Role Isolation' },
              { label: 'Consent Sharing', val: '1-Click Grant / Revoke' },
              { label: 'Audit Trail', val: 'Every Access Logged' },
              { label: 'Safety Guardrail', val: 'Non-Diagnostic Support' },
            ].map((item, i) => (
              <div key={i} className="rounded-2xl bg-slate-800/80 border border-slate-700 p-4">
                <p className="text-xs text-teal-400 font-semibold">{item.label}</p>
                <p className="text-sm font-bold text-white mt-1">{item.val}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="bg-slate-950 text-slate-400 py-8 border-t border-slate-800">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 flex flex-col sm:flex-row items-center justify-between gap-4 text-xs">
          <MediTraceLogo size={28} darkText={false} />
          <p className="text-center">
            Academic AI & Data Science Showcase • Uses synthetic demonstration data only. Not a
            substitute for licensed medical advice.
          </p>
          <Link to="/auth" className="text-teal-400 hover:underline font-medium">
            Sign In / Register →
          </Link>
        </div>
      </footer>
    </div>
  );
}
