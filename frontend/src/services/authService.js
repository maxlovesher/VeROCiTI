// VeROCiTI team sign-in. The backend checks the password and holds the session in an HttpOnly cookie, which the
// browser sends with every request by itself; nothing about the session is kept in page storage.

// A frontend-only deployment (deploy-firebase.bat) has no backend, so there is no data to protect or session to hold.
const STATIC_DEMO = import.meta.env.VITE_STATIC_DEMO === "1";
const STATIC_USER = { email: "", name: "Demo Operator", role: "System Operator" };

export async function login(email, password) {
  try {
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    const data = await res.json();
    if (data.success) return { success: true, user: data.user };
    return { success: false, error: data.error || "Access Denied: Unrecognized email or incorrect security passcode." };
  } catch {
    return { success: false, error: "Cannot reach the sign-in service. Is the backend running?" };
  }
}

/**
 * { user, demo }: who is signed in (user is null when nobody is), plus the public demo account when no team
 * accounts are set up. Returns null when the backend can't be reached.
 */
export async function fetchSession() {
  if (STATIC_DEMO) return { user: STATIC_USER };
  try {
    const res = await fetch("/api/auth/session");
    return res.ok ? await res.json() : null;
  } catch {
    return null;
  }
}

export async function logout() {
  try {
    await fetch("/api/auth/logout", { method: "POST" });
  } catch {
    // Backend is down: there is nothing to sign out of until it is back.
  }
}
