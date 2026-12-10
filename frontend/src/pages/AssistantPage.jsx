import React, { useState } from 'react';
import {
  AlertTriangle,
  Bot,
  FileText,
  Send,
  Sparkles,
  User,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import DocumentViewerModal from '../components/DocumentViewerModal';
import { useAuth } from '../context/AuthContext';

const DOCTOR_SUGGESTIONS = [
  "Summarize this patient's available medical history.",
  'What medications are recorded in the uploaded documents?',
  "Show the patient's previous blood pressure readings.",
  'What important findings were documented in the latest report?',
  'What changes are visible across the available health measurements?',
];

const PATIENT_SUGGESTIONS = [
  'Explain my latest blood test report in simple language.',
  'What medications am I currently prescribed?',
  'Show my previous blood pressure readings.',
  'Summarize my medical history.',
  'What does HbA1c and LDL cholesterol in my report mean?',
];

export default function AssistantPage() {
  const { user, selectedPatientId, addToast } = useAuth();
  const isDoctor = user?.role === 'doctor';
  const suggestions = isDoctor ? DOCTOR_SUGGESTIONS : PATIENT_SUGGESTIONS;

  const [messages, setMessages] = useState([
    {
      role: 'assistant',
      content: isDoctor
        ? 'Hello Doctor. Ask any clinical question about the currently selected patient. I retrieve answers strictly from their authorized medical records and cite the source documents.'
        : 'Hello! Ask me anything about your uploaded medical reports, prescriptions, or lab measurements. I will explain them in simple language using only your saved records.',
      sources: [],
    },
  ]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [viewingRecord, setViewingRecord] = useState(null);

  const sendQuestion = async (questionText) => {
    const q = (questionText || input).trim();
    if (!q || loading) return;
    if (isDoctor && !selectedPatientId) {
      addToast('Select an Active Patient in the top bar first.', 'error');
      return;
    }

    setInput('');
    setMessages((prev) => [...prev, { role: 'user', content: q }]);
    setLoading(true);

    try {
      const res = await apiRequest('/ai/chat', {
        method: 'POST',
        body: JSON.stringify({
          question: q,
          patient_id: isDoctor ? selectedPatientId : user?.patient_profile?.id,
          top_k: 5,
        }),
      });
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: res.answer,
          sources: res.sources || [],
          model_used: res.model_used,
          disclaimer: res.disclaimer,
        },
      ]);
    } catch (err) {
      addToast(err.message, 'error');
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: `Unable to retrieve records: ${err.message}`,
          sources: [],
        },
      ]);
    } finally {
      setLoading(false);
    }
  };

  const openSourceRecord = async (recordId) => {
    try {
      const res = await apiRequest(`/records/${recordId}`);
      setViewingRecord(res.record);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-5 max-w-5xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            RAG-Powered Medical Record Assistant
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Grounded Retrieval-Augmented Generation with patient-level authorization and source
            citations.
          </p>
        </div>

        <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
          <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />
          <span>Information retrieval only — requires clinician verification.</span>
        </div>
      </div>

      {/* Suggested Questions */}
      <div className="flex flex-wrap gap-2">
        {suggestions.map((q) => (
          <button
            key={q}
            onClick={() => sendQuestion(q)}
            disabled={loading}
            className="px-3 py-1.5 rounded-full bg-white hover:bg-teal-50 border border-slate-200 hover:border-teal-300 text-xs font-medium text-slate-700 transition-colors cursor-pointer"
          >
            <Sparkles className="h-3 w-3 inline mr-1 text-teal-600" />
            {q}
          </button>
        ))}
      </div>

      {/* Chat Container */}
      <div className="rounded-3xl bg-white border border-slate-200 shadow-sm flex flex-col h-[62vh] min-h-[440px] overflow-hidden">
        <div className="flex-1 overflow-y-auto p-5 space-y-5">
          {messages.map((msg, idx) => {
            const isUser = msg.role === 'user';
            return (
              <div
                key={idx}
                className={`flex gap-3 ${isUser ? 'justify-end' : 'justify-start'}`}
              >
                {!isUser && (
                  <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-teal-500 to-blue-700 text-white flex items-center justify-center shrink-0">
                    <Bot className="h-5 w-5" />
                  </div>
                )}

                <div
                  className={`max-w-[82%] rounded-2xl px-4 py-3 text-sm leading-relaxed space-y-3 ${
                    isUser
                      ? 'bg-slate-900 text-white rounded-br-xs'
                      : 'bg-slate-50 border border-slate-200/80 text-slate-800 rounded-bl-xs'
                  }`}
                >
                  <div className="whitespace-pre-wrap">{msg.content}</div>

                  {/* Source Document Citations */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div className="pt-2.5 border-t border-slate-200/80 space-y-2">
                      <p className="text-[11px] font-bold uppercase tracking-wider text-teal-700">
                        Cited Source Records ({msg.sources.length})
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                        {msg.sources.map((src, sIdx) => (
                          <button
                            key={`${src.record_id}-${src.page_number || 1}-${sIdx}`}
                            onClick={() => openSourceRecord(src.record_id)}
                            className="text-left rounded-xl bg-white hover:bg-teal-50 border border-slate-200 hover:border-teal-300 p-2.5 transition-colors cursor-pointer"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-900 truncate">
                                <FileText className="h-3.5 w-3.5 text-teal-600 shrink-0" />
                                {src.title} (p.{src.page_number || 1})
                              </span>
                              <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-teal-50 text-teal-700">
                                {Math.round((src.score || 0) * 100)}%
                              </span>
                            </div>
                            <p className="text-[11px] text-slate-500 mt-1 line-clamp-2">
                              {src.record_date} • {src.excerpt}
                            </p>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}

                  {msg.model_used && (
                    <p className="text-[10px] text-slate-400">
                      {msg.model_used} • {msg.disclaimer}
                    </p>
                  )}
                </div>

                {isUser && (
                  <div className="h-9 w-9 rounded-xl bg-slate-200 text-slate-700 flex items-center justify-center shrink-0">
                    <User className="h-4.5 w-4.5" />
                  </div>
                )}
              </div>
            );
          })}

          {loading && (
            <div className="flex items-center gap-3">
              <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-teal-500 to-blue-700 text-white flex items-center justify-center">
                <Bot className="h-5 w-5" />
              </div>
              <div className="rounded-2xl bg-slate-100 px-4 py-3 flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-teal-600 typing-dot" />
                <span className="h-2 w-2 rounded-full bg-teal-600 typing-dot" />
                <span className="h-2 w-2 rounded-full bg-teal-600 typing-dot" />
              </div>
            </div>
          )}
        </div>

        {/* Input Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuestion();
          }}
          className="p-3.5 bg-slate-50 border-t border-slate-200 flex items-center gap-2.5"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask a question grounded in the patient's medical records..."
            className="flex-1 rounded-xl bg-white border border-slate-200 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-40 text-white text-sm font-semibold cursor-pointer"
          >
            <Send className="h-4 w-4" /> Send
          </button>
        </form>
      </div>

      <DocumentViewerModal
        record={viewingRecord}
        recordsList={viewingRecord ? [viewingRecord] : []}
        onClose={() => setViewingRecord(null)}
        onSelectRecord={setViewingRecord}
      />
    </div>
  );
}
