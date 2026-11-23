import logoOnDark from '../assets/brand/omniteckno-logo-on-dark.png';

/** Login / change-password frame: navy gradient brand panel + white form panel. */
export default function AuthShell({ children }) {
  return (
    <div className="grid min-h-full grid-rows-[auto_1fr] lg:grid-cols-2 lg:grid-rows-1">
      <section className="flex flex-col justify-between gap-8 bg-linear-to-b from-navy-950 to-navy-900 px-6 py-6 text-white sm:px-10 lg:p-12">
        <img src={logoOnDark} alt="OmniTeckno" className="h-9 w-auto self-start lg:h-12" />
        <div className="hidden max-w-md lg:block">
          <h1 className="text-4xl font-semibold leading-tight">
            People operations, from first application to final payslip.
          </h1>
          <p className="mt-4 text-white/70">
            Recruitment, onboarding, leave, attendance, payroll, reviews and offboarding — in one place.
          </p>
        </div>
        <p className="hidden text-sm text-white/60 lg:block">OmniHR · OmniTeckno</p>
      </section>
      <section className="flex items-start justify-center bg-surface px-6 py-10 sm:items-center sm:py-12">
        <div className="w-full max-w-sm">{children}</div>
      </section>
    </div>
  );
}
