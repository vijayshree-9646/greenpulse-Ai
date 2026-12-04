/**
 * Sticky in-page index for long pages (Models & Validation, Air Quality). Reports the section in view
 * so the Copilot knows what the user is reading. sections: [{ id, label }].
 */
export default function SectionIndex({ sections, active, onJump, route, label = "Sections on this page" }) {
  return (
    <nav className="section-index" aria-label={label}>
      <ol>
        {sections.map((section, i) => (
          <li key={section.id}>
            <a
              href={`#/${route}?section=${section.id}`}
              className={active === section.id ? "is-active" : undefined}
              aria-current={active === section.id ? "location" : undefined}
              onClick={(event) => {
                event.preventDefault();
                onJump(section.id);
              }}
            >
              <span className="section-index__n">{section.n ?? String(i).padStart(2, "0")}</span>
              {section.label}
            </a>
          </li>
        ))}
      </ol>
    </nav>
  );
}
