import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { apiRequest, getStoredToken, setStoredToken } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);
  const [selectedPatientId, setSelectedPatientId] = useState(null);
  const [dataVersion, setDataVersion] = useState(0);
  const [toasts, setToasts] = useState([]);

  const invalidateData = useCallback(() => {
    setDataVersion((v) => v + 1);
  }, []);

  const addToast = useCallback((message, type = 'info') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const refreshMe = useCallback(async () => {
    const token = getStoredToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return null;
    }
    try {
      const data = await apiRequest('/auth/me');
      setUser(data.user);
      if (data.user?.role === 'patient' && data.user?.patient_profile) {
        setSelectedPatientId(data.user.patient_profile.id);
      }
      return data.user;
    } catch {
      setStoredToken(null);
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshMe();
  }, [refreshMe]);

  const login = async (email, password) => {
    const data = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    setStoredToken(data.access_token);
    setUser(data.user);
    if (data.user?.role === 'patient' && data.user?.patient_profile) {
      setSelectedPatientId(data.user.patient_profile.id);
    } else {
      setSelectedPatientId(null);
    }
    addToast(`Welcome back, ${data.user.full_name}`, 'success');
    return data.user;
  };

  const register = async (payload) => {
    const data = await apiRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    setStoredToken(data.access_token);
    setUser(data.user);
    if (data.user?.role === 'patient' && data.user?.patient_profile) {
      setSelectedPatientId(data.user.patient_profile.id);
    }
    addToast('Account created successfully!', 'success');
    return data.user;
  };

  const logout = () => {
    setStoredToken(null);
    setUser(null);
    setSelectedPatientId(null);
    addToast('Signed out securely.', 'info');
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        login,
        register,
        logout,
        refreshMe,
        selectedPatientId,
        setSelectedPatientId,
        dataVersion,
        invalidateData,
        toasts,
        addToast,
        dismissToast,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
