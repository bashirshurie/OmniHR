import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { KEYS, offersApi } from '../../api/recruitment';
import logoOnLight from '../../assets/brand/omniteckno-logo-on-light.png';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import EmptyState from '../../components/ui/EmptyState';
import { AlertIcon, ChevronLeftIcon, SearchIcon } from '../../components/ui/icons';
import { formatDate, formatDateTime, formatMoney } from '../../lib/format';

/** Offer letter print view (D-10: HTML + window.print(), no PDF). Outside the app layout. */
export default function OfferLetterPage() {
  const { id } = useParams();
  const query = useQuery({ queryKey: [KEYS.offers, id, 'letter'], queryFn: () => offersApi.letter(id) });

  const back = (
    <Link to={`/ats/offers/${id}`} className="inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline">
      <ChevronLeftIcon className="h-4 w-4" />
      Back to the offer
    </Link>
  );

  if (query.isLoading) {
    return <div className="mx-auto mt-10 h-[600px] max-w-3xl animate-pulse rounded-omni-lg bg-surface" role="status" aria-label="Loading" />;
  }
  if (query.isError) {
    const notFound = query.error?.status === 404;
    return (
      <div className="mx-auto max-w-3xl p-4 sm:p-8">
        <div className="rounded-omni-lg border border-line bg-surface">
          <EmptyState
            icon={notFound ? SearchIcon : AlertIcon}
            title={notFound ? 'Offer not found' : 'Could not load the offer letter'}
            description={notFound ? 'It does not exist or you do not have access to it.' : query.error?.message}
            action={
              <Link to="/ats/offers" className="text-sm font-medium text-primary hover:underline">
                Go to offers
              </Link>
            }
          />
        </div>
      </div>
    );
  }

  const letter = query.data;
  const draft = !['approved', 'sent', 'accepted'].includes(letter.status);

  return (
    <div className="min-h-full bg-canvas print:bg-white">
      <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-8 print:hidden">
        {back}
        <Button onClick={() => window.print()}>Print / Save as PDF</Button>
      </div>
      {draft && (
        <div className="mx-auto max-w-3xl px-4 pb-4 sm:px-8 print:hidden">
          <Alert tone="warning" title="Not final">
            This offer is “{letter.status.replace(/_/g, ' ')}”. The printed letter is marked as a draft.
          </Alert>
        </div>
      )}

      <article className="mx-auto max-w-3xl bg-surface px-6 py-10 shadow-sm sm:rounded-omni-lg sm:px-12 print:max-w-none print:rounded-none print:px-0 print:py-0 print:shadow-none">
        <header className="flex items-start justify-between gap-6 border-b border-line pb-6">
          <img src={logoOnLight} alt="OmniTeckno" className="h-10 w-auto" />
          <div className="text-right text-sm text-muted">
            <p className="font-semibold text-ink">{letter.company_name}</p>
            <p>Offer ref. #{letter.offer_id}</p>
            <p>{formatDate(letter.sent_at || new Date().toISOString())}</p>
          </div>
        </header>

        {draft && <p className="mt-6 text-center text-sm font-semibold uppercase tracking-widest text-danger">Draft — not an offer</p>}

        <div className="mt-8 space-y-5 text-[15px] leading-relaxed text-ink">
          <p>
            Dear {letter.candidate_name},
            <br />
            <span className="text-sm text-muted">{letter.candidate_email}</span>
          </p>
          <p>
            We are delighted to offer you the position of <strong>{letter.job_title}</strong> in our{' '}
            <strong>{letter.department}</strong> department at {letter.company_name}.
          </p>

          <table className="w-full border border-line text-left text-sm">
            <tbody className="divide-y divide-line">
              {[
                ['Position', letter.job_title],
                ['Department', letter.department],
                ['Monthly salary', formatMoney(letter.salary, letter.currency)],
                ['Start date', formatDate(letter.start_date)],
                ['Offer valid until', letter.expires_at ? formatDateTime(letter.expires_at) + ' (EAT)' : '7 days after it is sent'],
              ].map(([label, value]) => (
                <tr key={label}>
                  <th scope="row" className="w-1/3 bg-canvas px-4 py-2.5 font-medium text-muted print:bg-white">
                    {label}
                  </th>
                  <td className="px-4 py-2.5 font-medium">{value}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <p>
            This offer is subject to the verification of your documents. Please confirm your acceptance before the
            date above; after that, the offer lapses.
          </p>
          <p>We look forward to welcoming you to the team.</p>
          <div className="pt-8">
            <p>Yours sincerely,</p>
            <div className="mt-12 w-56 border-t border-ink pt-1 text-sm">HR, {letter.company_name}</div>
          </div>
          <div className="pt-8">
            <p className="text-sm text-muted">Accepted by the candidate:</p>
            <div className="mt-12 flex flex-wrap gap-10 text-sm">
              <div className="w-56 border-t border-ink pt-1">Signature</div>
              <div className="w-40 border-t border-ink pt-1">Date</div>
            </div>
          </div>
        </div>
      </article>
      <div className="h-10 print:hidden" />
    </div>
  );
}
