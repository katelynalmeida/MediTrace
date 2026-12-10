import React, { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  Bell,
  Bot,
  Camera,
  Clock,
  FileText,
  LayoutDashboard,
  LogOut,
  Menu,
  Settings,
  ShieldCheck,
  UserCheck,
  Users,
  X,
} from 'lucide-react';
import { apiRequest } from '../api/client';
import { useAuth } from '../context/AuthContext';
import MediTraceLogo from './MediTraceLogo';

export default function Layout() {
  const { user, logout, selectedPatientId, setSelectedPatientId } = useAuth();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [unreadCount, setUnreadCount] = useState(0);
  const [patients, setPatients] = useState([]);

  useEffect(() => {
    let active = true;
    const loadMeta = async () => {
      try {
        const notifData = await apiRequest('/notifications');
        if (active) setUnreadCount(notifData.unread_count || 0);
      } catch {
        // ignore transient polling error
      }
      if (user?.role === 'doctor') {
        try {
          const pData = await apiRequest('/patients');
          if (active) {
            const list = pData.patients || [];
            setPatients(list);
            if (!selectedPatientId && list.length > 0) {
              setSelectedPatientId(list[0].id);
            }
          }
        } catch {
          // ignore
        }
      }
    };
    if (user) loadMeta();
    const timer = setInterval(() => {
      if (user) {
        apiRequest('/notifications')
          .then((d) => active && setUnreadCount(d.unread_count || 0))
          .catch(() => {});
      }
    }, 15000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [user, selectedPatientId, setSelectedPatientId]);

  const isDoctor = user?.role === 'doctor';

  const navItems = [
    { to: '/app/dashboard', label: 'Dashboard', icon: LayoutDashboard },
    {
      to: '/app/patients',
      label: isDoctor ? 'Patients' : 'My Health Profile',
      icon: isDoctor ? Users : UserCheck,
    },
    { to: '/app/records', label: 'Medical Records', icon: FileText },
    { to: '/app/scanner', label: 'Camera Scanner', icon: Camera, highlight: true },
    { to: '/app/timeline', label: 'Health Timeline', icon: Clock },
    { to: '/app/assistant', label: 'AI Medical Assistant', icon: Bot },
    { to: '/app/analytics', label: 'Analytics', icon: BarChart3 },
    { to: '/app/notifications', label: 'Notifications', icon: Bell, badge: unreadCount },
    { to: '/app/settings', label: 'Settings & Sharing', icon: Settings },
  ];

  const handleLogout = () => {
    logout();
    navigate('/');
  };

  const SidebarContent = () => (
    <div className="flex flex-col h-full bg-slate-900 text-slate-100">
      <div className="px-5 py-5 border-b border-slate-800 flex items-center justify-between">
        <MediTraceLogo darkText={false} />
        <button
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden text-slate-400 hover:text-white"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      {/* Role Pill */}
      <div className="px-4 pt-4 pb-2">
        <div className="rounded-xl bg-slate-800/80 border border-slate-700/70 p-3">
          <div className="flex items-center gap-2.5">
            <div
              className="h-9 w-9 rounded-lg flex items-center justify-center text-white font-bold text-sm shrink-0"
              style={{ backgroundColor: user?.avatar_color || '#0d9488' }}
            >
              {user?.full_name?.slice(0, 2).toUpperCase()}
            </div>
            <div className="min-w-0 flex-1">
              <p className="text-sm font-semibold text-white truncate">{user?.full_name}</p>
              <p className="text-xs text-teal-400 font-medium capitalize">
                {isDoctor
                  ? `${user?.doctor_profile?.specialization || 'Clinician'}`
                  : `Patient ID: ${user?.patient_profile?.patient_code || 'MT-PT'}`}
              </p>
            </div>
          </div>
        </div>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 overflow-y-auto px-3 py-2 space-y-1">
        {navItems.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={() => setSidebarOpen(false)}
              className={({ isActive }) =>
                `group flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all duration-150 ${
                  isActive
                    ? 'bg-gradient-to-r from-teal-500/20 to-blue-600/20 text-teal-300 border border-teal-500/30 shadow-sm'
                    : 'text-slate-300 hover:bg-slate-800/70 hover:text-white border border-transparent'
                }`
              }
            >
              <div className="flex items-center gap-3">
                <Icon
                  className={`h-4.5 w-4.5 ${
                    item.highlight ? 'text-teal-400' : 'text-slate-400 group-hover:text-teal-300'
                  }`}
                />
                <span>{item.label}</span>
              </div>
              {item.badge > 0 && (
                <span className="px-2 py-0.5 text-[11px] font-bold rounded-full bg-teal-500 text-slate-950">
                  {item.badge}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Bottom Notice & Logout */}
      <div className="p-4 border-t border-slate-800 space-y-3">
        <div className="rounded-xl bg-slate-800/60 px-3 py-2.5 text-[11px] text-slate-400 leading-relaxed flex items-start gap-2">
          <ShieldCheck className="h-4 w-4 text-teal-400 shrink-0 mt-0.5" />
          <span>Clinical decision support only. Not an independent diagnostic system.</span>
        </div>
        <button
          onClick={handleLogout}
          className="w-full flex items-center justify-center gap-2 px-3.5 py-2.5 rounded-xl text-sm font-medium text-rose-300 hover:bg-rose-500/10 hover:text-rose-200 border border-slate-800 hover:border-rose-500/30 transition-colors"
        >
          <LogOut className="h-4 w-4" />
          <span>Sign Out</span>
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-[#f4f8fc]">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block w-68 shrink-0 sticky top-0 h-screen">
        <SidebarContent />
      </aside>

      {/* Mobile Sidebar Overlay */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-40 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-xs"
            onClick={() => setSidebarOpen(false)}
          />
          <div className="relative w-72 max-w-[85vw] h-full z-50">
            <SidebarContent />
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Bar */}
        <header className="sticky top-0 z-20 bg-white/85 backdrop-blur-md border-b border-slate-200/80 px-4 sm:px-6 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs font-medium px-3 py-1.5 rounded-full bg-teal-50 text-teal-800 border border-teal-200/70">
              <Activity className="h-3.5 w-3.5 text-teal-600" />
              <span>{isDoctor ? 'Clinician Portal' : 'Patient Portal'}</span>
              <span className="text-teal-400">•</span>
              <span className="text-slate-600">Local Demo Mode</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {isDoctor && patients.length > 0 && (
              <div className="flex items-center gap-2">
                <span className="hidden md:inline text-xs font-medium text-slate-500">
                  Active Patient:
                </span>
                <select
                  value={selectedPatientId || ''}
                  onChange={(e) => setSelectedPatientId(Number(e.target.value))}
                  className="text-sm font-medium bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                >
                  {patients.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.full_name} ({p.patient_code})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <button
              onClick={() => navigate('/app/notifications')}
              className="relative p-2 rounded-xl text-slate-600 hover:bg-slate-100 transition-colors"
              title="Notifications"
            >
              <Bell className="h-5 w-5" />
              {unreadCount > 0 && (
                <span className="absolute top-1 right-1 h-2.5 w-2.5 rounded-full bg-teal-500 ring-2 ring-white" />
              )}
            </button>
          </div>
        </header>

        {/* Page Body */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-7xl w-full mx-auto animate-fade-in">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
