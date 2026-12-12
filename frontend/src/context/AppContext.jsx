import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import api, { extractErrorMessage } from '../api/client';

const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [token, setToken] = useState(() => localStorage.getItem('recallguard_token'));
  const [user, setUser] = useState(() => {
    try {
      const raw = localStorage.getItem('recallguard_user');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [cases, setCases] = useState([]);
  const [currentCaseId, setCurrentCaseId] = useState(() => localStorage.getItem('recallguard_case_id') || '');
  const [health, setHealth] = useState(null);
  const [notifications, setNotifications] = useState([]);
  const [globalSearch, setGlobalSearch] = useState('');

  const notify = useCallback((message, type = 'info') => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setNotifications((prev) => [{ id, message, type, time: new Date().toLocaleTimeString() }, ...prev].slice(0, 12));
  }, []);

  const dismissNotification = useCallback((id) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem('recallguard_token');
    localStorage.removeItem('recallguard_user');
    setToken(null);
    setUser(null);
    setCases([]);
  }, []);

  const fetchHealth = useCallback(async () => {
    try {
      const { data } = await api.get('/health');
      setHealth(data);
    } catch {
      setHealth({ status: 'unreachable', mongodb_connected: false, groq_ready: false });
    }
  }, []);

  const refreshCases = useCallback(async () => {
    if (!token) return [];
    try {
      const { data } = await api.get('/cases');
      const list = data.cases || [];
      setCases(list);
      if (list.length > 0 && (!currentCaseId || !list.some((c) => c.case_id === currentCaseId))) {
        const firstId = list[0].case_id;
        setCurrentCaseId(firstId);
        localStorage.setItem('recallguard_case_id', firstId);
      }
      return list;
    } catch {
      return [];
    }
  }, [token, currentCaseId]);

  const selectCase = useCallback((caseId) => {
    setCurrentCaseId(caseId);
    if (caseId) localStorage.setItem('recallguard_case_id', caseId);
    else localStorage.removeItem('recallguard_case_id');
  }, []);

  const login = async (username, password) => {
    const { data } = await api.post('/auth/login', { username, password });
    localStorage.setItem('recallguard_token', data.access_token);
    localStorage.setItem('recallguard_user', JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
    notify(`Signed in as ${data.user.full_name || data.user.username} (${data.user.role})`, 'success');
    return data.user;
  };

  const register = async (payload) => {
    const { data } = await api.post('/auth/register', payload);
    localStorage.setItem('recallguard_token', data.access_token);
    localStorage.setItem('recallguard_user', JSON.stringify(data.user));
    setToken(data.access_token);
    setUser(data.user);
    notify(`Registered laboratory profile for ${data.user.full_name || data.user.username}`, 'success');
    return data.user;
  };

  const loadDemoCase = async () => {
    try {
      const { data } = await api.post('/demo/load-case');
      await refreshCases();
      selectCase(data.case_id);
      notify(data.message, 'success');
      return data;
    } catch (err) {
      notify(extractErrorMessage(err, 'Failed to load demonstration case.'), 'error');
      throw err;
    }
  };

  useEffect(() => {
    fetchHealth();
    const handler = () => logout();
    window.addEventListener('recallguard:unauthorized', handler);
    return () => window.removeEventListener('recallguard:unauthorized', handler);
  }, [fetchHealth, logout]);

  useEffect(() => {
    let active = true;
    if (token) {
      api.get('/auth/me')
        .then((res) => {
          if (!active) return;
          setUser(res.data);
          localStorage.setItem('recallguard_user', JSON.stringify(res.data));
        })
        .catch(() => {
          if (active) logout();
        });
      refreshCases();
    } else {
      setUser(null);
    }
    return () => {
      active = false;
    };
  }, [token]);

  const currentCase = cases.find((c) => c.case_id === currentCaseId) || null;

  return (
    <AppContext.Provider
      value={{
        token,
        user,
        cases,
        currentCaseId,
        currentCase,
        selectCase,
        refreshCases,
        login,
        register,
        logout,
        health,
        fetchHealth,
        notifications,
        notify,
        dismissNotification,
        globalSearch,
        setGlobalSearch,
        loadDemoCase,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export const useApp = () => useContext(AppContext);
