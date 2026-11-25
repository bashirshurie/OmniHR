import { NavLink } from 'react-router-dom';
import logoOnDark from '../../assets/brand/omniteckno-logo-on-dark.png';
import { useAuth } from '../../auth/AuthProvider';
import { menuForRole } from '../../config/navigation';
import { cx } from '../../lib/cx';
import { CloseIcon, ExternalIcon, NAV_ICONS } from '../ui/icons';

const itemBase =
  'relative flex items-center justify-between gap-3 rounded-omni px-3 py-2 text-sm transition-colors';

/** 16px icon before a menu label; inherits the label colour (blue when active). */
function ItemIcon({ name }) {
  const Glyph = NAV_ICONS[name];
  return Glyph ? <Glyph className="h-4 w-4 shrink-0" /> : null;
}

function navItemClass({ isActive }) {
  return cx(
    itemBase,
    isActive
      ? 'bg-white/10 font-medium text-accent before:absolute before:inset-y-1.5 before:left-0 before:w-1 before:rounded-full before:bg-accent'
      : 'text-white/80 hover:bg-white/5 hover:text-white',
  );
}

/** Navy sidebar with the role-based menu. `onClose` is set when it is shown as the mobile drawer. */
export default function Sidebar({ onClose }) {
  const { user } = useAuth();
  const groups = menuForRole(user.role);

  return (
    <div className="flex h-full flex-col bg-navy-900 text-white">
      <div className="flex h-16 shrink-0 items-center justify-between gap-3 border-b border-navy-border px-5">
        <div className="flex items-center gap-3">
          <img src={logoOnDark} alt="OmniTeckno" className="h-8 w-auto" />
          <span className="border-l border-navy-border pl-3 text-sm font-semibold tracking-wide text-white/80">
            OmniHR
          </span>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            className="rounded-omni p-1.5 text-white/80 hover:bg-white/10 hover:text-white"
            aria-label="Close menu"
          >
            <CloseIcon />
          </button>
        )}
      </div>

      <nav aria-label="Main" className="sidebar-scroll flex-1 overflow-y-auto px-3 py-4">
        {groups.map((group, index) => (
          <div key={group.label} className="mt-4 border-t border-navy-border pt-4 first:mt-0 first:border-t-0 first:pt-0">
            {/* Group heading: plain text, not focusable, no hover state. */}
            <p
              id={`nav-group-${index}`}
              className="cursor-default px-3 pb-2 text-[11px] font-semibold uppercase leading-4 tracking-[0.12em] text-white/50 select-none"
            >
              {group.label}
            </p>
            <ul aria-labelledby={`nav-group-${index}`} className="space-y-0.5">
              {group.items.map((item) => (
                <li key={item.to}>
                  {item.external ? (
                    <a
                      href={item.to === '/careers' && user.company?.slug ? `/careers/${user.company.slug}` : item.to}
                      target="_blank"
                      rel="noopener noreferrer"
                      className={cx(itemBase, 'text-white/80 hover:bg-white/5 hover:text-white')}
                    >
                      <span className="flex items-center gap-3">
                        <ItemIcon name={item.icon} />
                        <span>{item.label}</span>
                      </span>
                      <ExternalIcon className="h-4 w-4 opacity-70" />
                      <span className="sr-only">(opens in a new tab)</span>
                    </a>
                  ) : (
                    <NavLink to={item.to} end={item.to === '/'} className={navItemClass}>
                      <span className="flex items-center gap-3">
                        <ItemIcon name={item.icon} />
                        <span>{item.label}</span>
                      </span>
                    </NavLink>
                  )}
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
    </div>
  );
}
