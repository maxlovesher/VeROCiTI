import "./TopBar.css";

const VIEW_TITLES = {
  overview:  { title:"Traffic Command Matrix",      sub:"Bhubaneswar Metropolitan Area — 10x10 Node Telemetry" },
  map:       { title:"Live Geographic GIS Map",     sub:"Bhubaneswar Arterial Road Network & Heatmap" },
  emergency: { title:"Emergency Green Corridor",    sub:"Priority Signal Pre-emption Dispatch" },
  analytics: { title:"Traffic Analytics",           sub:"Fleet distribution & congestion forecasting" },
  incidents: { title:"Incidents & Operations",      sub:"AI real-time dispatch alerts & operations log" },
  detail:    { title:"Intersection Console",        sub:"" },
  signalai:  { title:"Signal AI Controller",        sub:"Live multi-agent signal control, 5-junction CityFlow network" },
  board:     { title:"LED Board",                   sub:"The Signal AI's lights on the real board" },
  insights:  { title:"Network Insights",            sub:"Camera analytics, enforcement & privacy" },
};

// Pages fed by the browser's own city simulation rather than the signal controller, a camera or the board.
const SIMULATED_VIEWS = new Set(["overview", "map", "emergency", "analytics", "incidents", "detail"]);

export default function TopBar({ currentView, intersection, stats, currentUser, onLogout, onSwitchToTracking, onOpenHub, onMenu, menuOpen }) {
  const { title, sub } = VIEW_TITLES[currentView] || VIEW_TITLES.overview;
  const congColor = stats.avgCongestion > 70 ? "red" : stats.avgCongestion > 40 ? "amber" : "green";

  function toggleFS() {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
    else document.exitFullscreen?.();
  }

  return (
    <header className="topbar">
      <div className="tb-left">
        {onMenu && (
          <button
            className={`tb-menu-btn${menuOpen ? " active" : ""}`}
            onClick={onMenu}
            aria-label="Open navigation"
            aria-expanded={!!menuOpen}
            title="Menu"
          >
            <i className="fas fa-bars" />
          </button>
        )}
        <div className="tb-brand">
          <img className="tb-brand-logo" src="/verociti-logo.jpg" alt="" />
          <span className="tb-brand-name">VeRO<span>CiTI</span></span>
        </div>
        <div className="tb-title">
          <h1>{currentView==="detail" && intersection ? intersection.name : title}</h1>
          <div className="tb-sub">{currentView==="detail" && intersection ? `ID: ${intersection.id}` : sub}</div>
        </div>
      </div>
      <div className="tb-right">
        {onSwitchToTracking && (
          <button className="tb-portal-switch-btn" onClick={onSwitchToTracking} title="Switch to Citywide ANPR & Vehicle Tracking">
            <i className="fas fa-satellite" />
            <span>Vehicle Tracking</span>
          </button>
        )}
        {onOpenHub && (
          <button className="tb-hub-switch-btn" onClick={onOpenHub} title="Return to Portal Selection Command Hub">
            <i className="fas fa-cubes" />
            <span>Command Hub</span>
          </button>
        )}
        {SIMULATED_VIEWS.has(currentView) && (
          <div className="tb-pill" title="The figures on this page are generated for the demo, not measured from real traffic">
            <span className="tb-pill-label">Simulated data</span>
          </div>
        )}
        <div className="tb-pill">
          <span className="tb-pill-label">Congestion</span>
          <span className={`tb-pill-val ${congColor}`}>{stats.avgCongestion}%</span>
        </div>
        <div className="tb-pill">
          <span className="tb-pill-label">Avg Speed</span>
          <span className="tb-pill-val">{stats.avgSpeed} km/h</span>
        </div>
        <div className="tb-divider" />
        <button className="tb-icon-btn" onClick={toggleFS} title="Fullscreen">
          <i className="fas fa-expand" />
        </button>
        {onLogout && (
          <button className="tb-logout-btn" onClick={onLogout} title="Sign Out & Lock Terminal">
            <i className="fas fa-arrow-right-from-bracket" />
            <span>Lock</span>
          </button>
        )}
      </div>
    </header>
  );
}

