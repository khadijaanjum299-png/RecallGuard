import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  timeout: 120000,
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('recallguard_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err?.response?.status === 401 && !err.config?.url?.includes('/auth/login')) {
      localStorage.removeItem('recallguard_token');
      localStorage.removeItem('recallguard_user');
      window.dispatchEvent(new Event('recallguard:unauthorized'));
    }
    return Promise.reject(err);
  }
);

export const extractErrorMessage = (err, fallback = 'An unexpected error occurred.') => {
  return (
    err?.response?.data?.detail ||
    err?.response?.data?.message ||
    err?.message ||
    fallback
  );
};

export default api;
