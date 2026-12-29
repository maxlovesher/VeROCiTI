import React, { useEffect, useState } from 'react';
import { fetchSession, login } from '../../../services/authService';
import './LoginScreen.css';

export default function LoginScreen({ onLoginSuccess }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [demo, setDemo] = useState(null); // offered by the backend only when no team accounts are set up

  useEffect(() => {
    let alive = true;
    fetchSession().then((session) => { if (alive) setDemo(session?.demo || null); });
    return () => { alive = false; };
  }, []);

  function handleSubmit(e) {
    e.preventDefault();
    if (!email.trim() || !password.trim()) {
      setError('Please provide both authorized email and security passcode.');
      return;
    }
    signIn(email, password);
  }

  async function signIn(withEmail, withPassword) {
    setError('');
    setIsLoading(true);

    const res = await login(withEmail, withPassword);
    setIsLoading(false);

    if (res.success) {
      onLoginSuccess(res.user);
    } else {
      setError(res.error);
    }
  }

  return (
    <div className="login-wrapper">
      {/* Background Ambience & Cyber Grid */}
      <div className="login-bg-grid" />
      <div className="login-ambient-orb" />
      <div className="login-scanline" />

      {/* Main Glassmorphic Security Card */}
      <div className="login-card">
        {/* Top Emblem & Header */}
        <div className="login-header">
          <img className="brand-logo" src="/verociti-logo.jpg" alt="VeROCiTI logo" width="88" height="88" style={{ marginBottom: 14 }} />
          <div className="login-badge-pill">
            <span className="live-dot" />
            <span>SECURE RESTRICTED TERMINAL</span>
          </div>
          <h1 className="login-title">VeROCiTI Command HQ</h1>
          <p className="login-subtitle">
            Smart Urban Mobility & AI-Driven Green Corridor Platform
          </p>
        </div>

        {/* Security Warning Notice */}
        <div className="login-security-notice">
          <i className="fas fa-lock" />
          <span>Access Restricted to Authorized Team Members & SIH Evaluation Jury</span>
        </div>

        {/* Error Alert */}
        {error && (
          <div className="login-error-banner">
            <i className="fas fa-circle-exclamation" />
            <span>{error}</span>
          </div>
        )}

        {/* Form */}
        <form onSubmit={handleSubmit} className="login-form">
          <div className="login-input-group">
            <label>Authorized Personnel Email</label>
            <div className="login-input-box">
              <i className="fas fa-user-shield" />
              <input
                type="email"
                placeholder="Enter personnel email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                autoComplete="email"
                required
              />
            </div>
          </div>

          <div className="login-input-group">
            <label>Security Passcode</label>
            <div className="login-input-box">
              <i className="fas fa-key" />
              <input
                type={showPassword ? 'text' : 'password'}
                placeholder="Enter security passcode"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                autoComplete="current-password"
                required
              />
              <button
                type="button"
                className="login-eye-btn"
                onClick={() => setShowPassword(!showPassword)}
                title={showPassword ? "Hide password" : "Show password"}
              >
                <i className={`fas ${showPassword ? 'fa-eye-slash' : 'fa-eye'}`} />
              </button>
            </div>
          </div>

          <button
            type="submit"
            className="login-submit-btn"
            disabled={isLoading}
          >
            {isLoading ? (
              <>
                <i className="fas fa-circle-notch fa-spin" />
                <span>Signing in...</span>
              </>
            ) : (
              <>
                <i className="fas fa-fingerprint" />
                <span>Authorize & Enter Command Center</span>
              </>
            )}
          </button>
          {demo && (
            <button type="button" className="login-drawer-toggle" disabled={isLoading}
              onClick={() => signIn(demo.email, demo.password)}>
              <i className="fas fa-play" />
              <span>Use the demo account</span>
            </button>
          )}
        </form>

        <div className="login-sub-footer">
          <span>KIIT Smart India Hackathon Team</span>
        </div>
      </div>
    </div>
  );
}
