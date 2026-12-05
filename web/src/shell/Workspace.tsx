import { Lighthouse, Moon, Sun } from 'lucide-react';
import { NavLink, Outlet } from 'react-router';
import { MODULES } from '../modules';
import { useTheme } from '../theme';

/** The workspace frame: the module rail on the left, the active module on the right. */
export function Workspace() {
  return (
    <div className="workspace">
      <Rail />
      <Outlet />
    </div>
  );
}

function Rail() {
  const [theme, toggleTheme] = useTheme();
  const nextTheme = theme === 'dark' ? 'Light theme' : 'Dark theme';

  return (
    <nav className="rail" aria-label="Modules">
      <div className="rail-logo" title="Lighthouse Lab">
        <Lighthouse size={20} strokeWidth={1.75} aria-hidden="true" />
      </div>
      {MODULES.map(({ id, label, path, icon: Icon }) => (
        <NavLink
          key={id}
          to={path}
          className={({ isActive }) => (isActive ? 'rail-link active' : 'rail-link')}
          aria-label={label}
          data-tooltip={label}
        >
          <Icon size={20} strokeWidth={1.75} aria-hidden="true" />
        </NavLink>
      ))}
      <div className="rail-spacer" />
      <button
        type="button"
        className="rail-link"
        onClick={toggleTheme}
        aria-label={nextTheme}
        data-tooltip={nextTheme}
      >
        {theme === 'dark'
          ? <Sun size={19} strokeWidth={1.75} aria-hidden="true" />
          : <Moon size={19} strokeWidth={1.75} aria-hidden="true" />}
      </button>
    </nav>
  );
}
