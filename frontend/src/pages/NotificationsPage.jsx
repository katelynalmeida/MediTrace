import React, { useEffect, useState } from 'react';
import { Bell, CheckCheck, Eye, FileText, ShieldCheck } from 'lucide-react';
import { apiRequest } from '../api/client';
import DocumentViewerModal from '../components/DocumentViewerModal';
import { useAuth } from '../context/AuthContext';

export default function NotificationsPage() {
  const { addToast, dataVersion } = useAuth();
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState('');
  const [viewingRecord, setViewingRecord] = useState(null);

  const loadNotifications = async () => {
    setLoading(true);
    setLoadError('');
    try {
      const res = await apiRequest('/notifications');
      setNotifications(res.notifications || []);
      setUnreadCount(res.unread_count || 0);
    } catch (err) {
      setLoadError(err.message);
      addToast(err.message, 'error');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadNotifications();
  }, [dataVersion]);

  const markRead = async (id) => {
    try {
      await apiRequest(`/notifications/${id}/read`, { method: 'PUT' });
      loadNotifications();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const markAllRead = async () => {
    try {
      await apiRequest('/notifications/read-all', { method: 'PUT' });
      addToast('All notifications marked as read.', 'success');
      loadNotifications();
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  const openRecord = async (recordId) => {
    if (!recordId) return;
    try {
      const res = await apiRequest(`/records/${recordId}`);
      setViewingRecord(res.record);
    } catch (err) {
      addToast(err.message, 'error');
    }
  };

  return (
    <div className="space-y-6 max-w-4xl mx-auto">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          <h1 className="font-display text-2xl font-bold text-slate-900">
            Notifications & Record Alerts
          </h1>
          <p className="text-sm text-slate-500 mt-0.5">
            Track uploads, doctor record accesses, AI summary readiness, and sharing updates.
          </p>
        </div>

        {unreadCount > 0 && (
          <button
            onClick={markAllRead}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold cursor-pointer"
          >
            <CheckCheck className="h-4 w-4 text-teal-400" /> Mark All Read ({unreadCount})
          </button>
        )}
      </div>

      {loading ? (
        <div className="space-y-3">
          {[1, 2, 3].map((i) => (
            <div key={i} className="h-20 rounded-2xl bg-white border border-slate-200 animate-pulse" />
          ))}
        </div>
      ) : loadError ? (
        <div className="rounded-2xl bg-rose-50 border border-rose-200 p-8 text-center space-y-2">
          <p className="text-sm font-semibold text-rose-800">{loadError}</p>
          <button onClick={loadNotifications} className="px-4 py-2 rounded-xl bg-rose-600 text-white text-xs font-semibold cursor-pointer">
            Retry
          </button>
        </div>
      ) : notifications.length === 0 ? (
        <div className="rounded-2xl bg-white border border-slate-200 p-12 text-center text-slate-500">
          <Bell className="h-10 w-10 text-slate-300 mx-auto mb-2" />
          No notifications yet.
        </div>
      ) : (
        <div className="space-y-3">
          {notifications.map((n) => {
            const isSecurity = n.notification_type.includes('permission') || n.notification_type.includes('accessed');
            return (
              <div
                key={n.id}
                className={`rounded-2xl border p-4 transition-all flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                  n.is_read
                    ? 'bg-white border-slate-200'
                    : 'bg-teal-50/50 border-teal-300 shadow-xs'
                }`}
              >
                <div className="flex items-start gap-3">
                  <div
                    className={`h-9 w-9 rounded-xl flex items-center justify-center shrink-0 ${
                      isSecurity ? 'bg-blue-100 text-blue-700' : 'bg-teal-100 text-teal-700'
                    }`}
                  >
                    {isSecurity ? (
                      <ShieldCheck className="h-4.5 w-4.5" />
                    ) : (
                      <FileText className="h-4.5 w-4.5" />
                    )}
                  </div>
                  <div>
                    <div className="flex items-center gap-2">
                      <p className="font-semibold text-sm text-slate-900">{n.title}</p>
                      {!n.is_read && (
                        <span className="h-2 w-2 rounded-full bg-teal-600" />
                      )}
                    </div>
                    <p className="text-xs text-slate-600 mt-0.5">{n.message}</p>
                    <p className="text-[11px] text-slate-400 mt-1">
                      {n.created_at ? new Date(n.created_at).toLocaleString() : ''}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {n.related_record_id && (
                    <button
                      onClick={() => openRecord(n.related_record_id)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-semibold cursor-pointer"
                    >
                      <Eye className="h-3.5 w-3.5" /> View Record
                    </button>
                  )}
                  {!n.is_read && (
                    <button
                      onClick={() => markRead(n.id)}
                      className="px-3 py-1.5 rounded-lg bg-white border border-slate-200 hover:border-teal-400 text-xs font-semibold text-slate-700 cursor-pointer"
                    >
                      Mark Read
                    </button>
                  )}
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
      />
    </div>
  );
}
