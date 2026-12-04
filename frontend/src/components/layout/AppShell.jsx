import { useEffect, useRef, useState } from "react";
import { ChevronDown, Compass, Menu, Settings, X } from "lucide-react";
import { useFocusTrap } from "../../hooks/useFocusTrap";
import { useMediaQuery } from "../../hooks/useUtilities";
import ExportMenu from "./ExportMenu";
import { NAV_ITEMS, navGroup, navSection, subNavFor, VIEW_TITLES } from "./navigation";
import StatusPill from "./StatusPill";
import ThemeToggle from "./ThemeToggle";

/** Leaf-in-contour mark: the campus seen as elevation lines, drawn inline so it themes with currentColor. */
export function BrandMark({ size = 30 }) {
  return (
    <svg className="brand__mark" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <rect x="0.5" y="0.5" width="31" height="31" rx="9" className="brand__mark-bg" />
      <path d="M8 22c0-7.5 5.2-13 15-13.5C22.6 18 17 23.5 8 22Z" className="brand__mark-leaf" />
      <path d="M8.6 21.4 18.6 12.4" className="brand__mark-vein" />
      <path d="M5.5 26.2c4.2-1.3 7.4-1.2 10.5 0s6.6 1.4 10.5 0" className="brand__mark-line" />
    </svg>
  );
}

function Brand() {
  return (
    <a className="brand" href="#/overview" title="Go to the overview">
      <BrandMark />
      <span className="brand__text">
        <strong>GreenPulse<span className="sr-only"> </span><span className="brand__ai">AI</span></strong>
        <span className="sr-only">, </span>
        <small>TIET campus · Patiala</small>
      </span>
    </a>
  );
}

function GroupMenu({ item, active, view }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  const Icon = item.icon;
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => event.key === "Escape" && (setOpen(false), ref.current?.querySelector("button")?.focus());
    const onDown = (event) => !ref.current?.contains(event.target) && setOpen(false);
    document.addEventListener("keydown", onKey);
    document.addEventListener("mousedown", onDown);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("mousedown", onDown);
    };
  }, [open]);
  return (
    <li className="navbar__group" ref={ref}>
      <button
        type="button"
        className={`navbar__link${active ? " is-active" : ""}`}
        aria-expanded={open}
        aria-controls={`menu-${item.id}`}
        onClick={() => setOpen((value) => !value)}
      >
        <Icon size={16} aria-hidden="true" />
        <span>{item.label}</span>
        <ChevronDown size={14} aria-hidden="true" className="navbar__chevron" />
      </button>
      {open && (
        <div className="navbar__menu" id={`menu-${item.id}`}>
          {item.children.map((child) => {
            const ChildIcon = child.icon;
            const current = navSection(view) === child.id;
            return (
              <a key={child.id} href={`#/${child.id}`} className={`navbar__menu-item${current ? " is-active" : ""}`}
                aria-current={current ? "page" : undefined} onClick={() => setOpen(false)}>
                <ChildIcon size={18} aria-hidden="true" />
                <span>
                  <strong>{child.label}</strong>
                  <small>{child.hint}</small>
                </span>
              </a>
            );
          })}
        </div>
      )}
    </li>
  );
}

function PrimaryNav({ view }) {
  const group = navGroup(view);
  return (
    <ul className="navbar__list">
      {NAV_ITEMS.map((item) => {
        // Keyed by view so an open menu closes whenever the page changes.
        if (item.children) return <GroupMenu key={`${item.id}:${view}`} item={item} active={group === item.id} view={view} />;
        const Icon = item.icon;
        const active = group === item.id;
        return (
          <li key={item.id}>
            <a href={`#/${item.id}`} className={`navbar__link${active ? " is-active" : ""}`} aria-current={active ? "page" : undefined}
              title={item.hint}>
              <Icon size={16} aria-hidden="true" />
              <span>{item.label}</span>
            </a>
          </li>
        );
      })}
    </ul>
  );
}

function SubNav({ view }) {
  const group = subNavFor(view);
  if (!group) return null;
  const section = navSection(view);
  return (
    <nav className="subnav" aria-label={`${group.label} pages`}>
      <div className="subnav__inner">
        <span className="subnav__group">{group.label}</span>
        <ul className="subnav__list">
          {group.children.map((child) => {
            const Icon = child.icon;
            const active = section === child.id;
            return (
              <li key={child.id}>
                <a href={`#/${child.id}`} className={`subnav__link${active ? " is-active" : ""}`} aria-current={active ? "page" : undefined}>
                  <Icon size={15} aria-hidden="true" />
                  <span>{child.label}</span>
                </a>
              </li>
            );
          })}
        </ul>
      </div>
    </nav>
  );
}

function DrawerNav({ view, onNavigate }) {
  const section = navSection(view);
  const link = (item, nested = false) => {
    const Icon = item.icon;
    const active = section === item.id;
    return (
      <li key={item.id}>
        <a href={`#/${item.id}`} className={`drawer-link${nested ? " drawer-link--nested" : ""}${active ? " is-active" : ""}`}
          aria-current={active ? "page" : undefined} onClick={onNavigate}>
          <Icon size={18} aria-hidden="true" />
          <span>
            <strong>{item.label}</strong>
            <small>{item.hint}</small>
          </span>
        </a>
      </li>
    );
  };
  return (
    <ul className="drawer-list">
      {NAV_ITEMS.map((item) => (item.children ? (
        <li key={item.id} className="drawer-group">
          <span className="drawer-group__label">{item.label}</span>
          <ul>{item.children.map((child) => link(child, true))}</ul>
        </li>
      ) : link(item)))}
    </ul>
  );
}

export default function AppShell({ view, children, freshness, refreshing, online, onOpenSettings, onStartTour, exportActions, satelliteLabel, announcement = "" }) {
  const [drawerOpen, setDrawerOpen] = useState(false);
  const drawerRef = useRef(null);
  const wide = useMediaQuery("(min-width: 1024px)");
  const drawerVisible = drawerOpen && !wide;
  const closeDrawer = () => setDrawerOpen(false);
  useFocusTrap(drawerRef, drawerVisible, closeDrawer);

  return (
    <div className="app" data-view={view}>
      <a className="skip-link" href="#main-content">Skip to content</a>
      <p className="sr-only" role="status">{announcement}</p>

      <header className="masthead">
        <div className="masthead__bar">
          <button
            type="button"
            className="icon-button masthead__menu"
            onClick={() => setDrawerOpen(true)}
            aria-label="Open navigation"
            aria-expanded={drawerVisible}
            aria-controls="mobile-navigation"
          >
            <Menu size={19} aria-hidden="true" />
          </button>
          <Brand />
          <span className="masthead__page" aria-hidden="true">{VIEW_TITLES[view] || "Overview"}</span>
          <p className="masthead__data" title={satelliteLabel}>{satelliteLabel}</p>
          <div className="masthead__actions">
            <StatusPill freshness={freshness} refreshing={refreshing} online={online} />
            <ExportMenu actions={exportActions} />
            <button type="button" className="icon-button" onClick={onStartTour} aria-label="Start guided tour" title="Guided tour">
              <Compass size={18} aria-hidden="true" />
            </button>
            <button type="button" className="icon-button" onClick={onOpenSettings} aria-label="Open settings" title="Settings">
              <Settings size={18} aria-hidden="true" />
            </button>
            <ThemeToggle />
          </div>
        </div>
        <nav className="navbar" aria-label="Primary navigation">
          <PrimaryNav view={view} />
        </nav>
        <SubNav view={view} />
      </header>

      {drawerVisible && (
        <div className="drawer-backdrop" onMouseDown={(event) => event.target === event.currentTarget && closeDrawer()}>
          <div className="drawer" role="dialog" aria-modal="true" aria-label="Navigation menu" ref={drawerRef} id="mobile-navigation">
            <div className="drawer__head">
              <Brand />
              <button type="button" className="icon-button" onClick={closeDrawer} aria-label="Close navigation">
                <X size={18} aria-hidden="true" />
              </button>
            </div>
            <nav aria-label="Mobile navigation">
              <DrawerNav view={view} onNavigate={closeDrawer} />
            </nav>
            <div className="drawer__footer">
              <p>{satelliteLabel}</p>
              <p>Decision support for ground review, not ground truth.</p>
            </div>
          </div>
        </div>
      )}

      <main id="main-content" className="main" tabIndex={-1}>
        {children}
      </main>
      <footer className="site-footer">
        <p>
          <strong>GreenPulse AI</strong> · Decision support for ground review at Thapar Institute of Engineering and Technology.
          Satellite indicators and model outputs are not ground truth; PM2.5/PM10 are modelled regional context and never change priority.
        </p>
      </footer>
    </div>
  );
}
