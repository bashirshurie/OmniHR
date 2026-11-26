import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useAuth } from './AuthProvider';
import { RequireAuth, RequireRole } from './guards';

vi.mock('./AuthProvider', () => ({ useAuth: vi.fn() }));

const user = (role, extra = {}) => ({ id: 1, full_name: 'Test User', role, must_change_password: false, ...extra });

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/login" element={<p>Login page</p>} />
        <Route path="/change-password" element={<p>Change password page</p>} />
        <Route element={<RequireAuth />}>
          <Route path="/" element={<p>Dashboard</p>} />
          <Route element={<RequireRole roles={['HR_ADMIN', 'PAYROLL_OFFICER']} />}>
            <Route path="/payroll" element={<p>Payroll periods</p>} />
          </Route>
        </Route>
      </Routes>
    </MemoryRouter>,
  );
}

describe('route guards', () => {
  beforeEach(() => vi.mocked(useAuth).mockReset());

  it('unauthenticated → login page', () => {
    vi.mocked(useAuth).mockReturnValue({ status: 'anonymous', user: null });
    renderAt('/payroll');
    expect(screen.getByText('Login page')).toBeInTheDocument();
    expect(screen.queryByText('Payroll periods')).not.toBeInTheDocument();
  });

  it('while the session loads → splash screen, no content', () => {
    vi.mocked(useAuth).mockReturnValue({ status: 'loading', user: null });
    renderAt('/');
    expect(screen.queryByText('Dashboard')).not.toBeInTheDocument();
    expect(screen.queryByText('Login page')).not.toBeInTheDocument();
  });

  it('must_change_password → only the change-password page (BR-34)', () => {
    vi.mocked(useAuth).mockReturnValue({ status: 'authenticated', user: user('EMPLOYEE', { must_change_password: true }) });
    renderAt('/');
    expect(screen.getByText('Change password page')).toBeInTheDocument();
  });

  it('wrong role → permission-denied page at the same URL', () => {
    vi.mocked(useAuth).mockReturnValue({ status: 'authenticated', user: user('EMPLOYEE') });
    renderAt('/payroll');
    expect(screen.queryByText('Payroll periods')).not.toBeInTheDocument();
    expect(screen.getByRole('heading', { name: /permission|access|denied/i })).toBeInTheDocument();
  });

  it.each(['HR_ADMIN', 'PAYROLL_OFFICER'])('allowed role %s renders the page', (role) => {
    vi.mocked(useAuth).mockReturnValue({ status: 'authenticated', user: user(role) });
    renderAt('/payroll');
    expect(screen.getByText('Payroll periods')).toBeInTheDocument();
  });
});
