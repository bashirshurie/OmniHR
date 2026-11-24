import { Link } from 'react-router-dom';
import Alert from '../../components/ui/Alert';
import { businessDate, formatDate } from '../../lib/format';
import { reasonLabel } from './constants';

/**
 * Employee profile banner (F12): offboarding in progress → last day; completed → terminated.
 * `linkToDetail` for roles with the Offboarding module.
 */
export default function OffboardingBanner({ offboarding, linkToDetail }) {
  if (!offboarding || offboarding.status === 'cancelled') return null;
  const link = linkToDetail && (
    <Link to={`/admin/offboarding/${offboarding.id}`} className="ml-1 font-medium underline">
      Open offboarding
    </Link>
  );

  if (offboarding.status === 'completed') {
    return (
      <Alert tone="info" className="mb-6" title="Employment ended">
        Last day was {formatDate(offboarding.last_day)} ({reasonLabel(offboarding.reason)}). The account is
        deactivated; records stay available. {link}
      </Alert>
    );
  }

  const today = businessDate();
  const when =
    offboarding.last_day > today
      ? `Last working day: ${formatDate(offboarding.last_day)}.`
      : offboarding.last_day === today
        ? 'Today is the last working day.'
        : `Last working day was ${formatDate(offboarding.last_day)}; waiting for HR to complete the offboarding.`;
  return (
    <Alert tone="warning" className="mb-6" title="Offboarding in progress">
      {when} Reason: {reasonLabel(offboarding.reason)}. {link}
    </Alert>
  );
}
