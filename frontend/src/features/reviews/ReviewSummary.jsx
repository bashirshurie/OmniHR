import { Link } from 'react-router-dom';
import Card, { DetailList } from '../../components/ui/Card';
import StatusBadge from '../../components/ui/StatusBadge';
import { formatDateTime } from '../../lib/format';
import { CRITERIA, formatOverall, formatPeriod, RATING_LABELS } from './constants';

function Rating({ value }) {
  if (!value) return <span className="text-muted">Not rated</span>;
  return (
    <span>
      <span className="font-semibold">{value}</span>
      <span className="text-muted"> / 5 · {RATING_LABELS[value]}</span>
    </span>
  );
}

function TextBlock({ label, text }) {
  return (
    <div>
      <h3 className="text-xs font-medium uppercase tracking-wide text-muted">{label}</h3>
      <p className="mt-1 whitespace-pre-line break-words text-sm text-ink">{text?.trim() || '—'}</p>
    </div>
  );
}

/** Full read-only review: ratings, overall, texts and the employee's acknowledgement. */
export function ReviewDetails({ review }) {
  return (
    <div className="space-y-6">
      <Card
        title="Ratings"
        actions={<span className="text-sm font-semibold text-ink">Overall {formatOverall(review.overall)}</span>}
      >
        <DetailList
          className="lg:grid-cols-4"
          items={CRITERIA.map((c) => ({ label: c.label, value: <Rating value={review[c.key]} /> }))}
        />
      </Card>
      <Card title="Feedback">
        <div className="space-y-5">
          <TextBlock label="Goals" text={review.goals} />
          <TextBlock label="Strengths" text={review.strengths} />
          <TextBlock label="Areas to improve" text={review.improvements} />
        </div>
      </Card>
      {review.status === 'acknowledged' && (
        <Card title="Employee acknowledgement">
          <p className="text-sm text-muted">Acknowledged {formatDateTime(review.acknowledged_at)}</p>
          <p className="mt-2 whitespace-pre-line break-words text-sm text-ink">
            {review.employee_comment?.trim() || <span className="text-muted">No comment.</span>}
          </p>
        </Card>
      )}
    </div>
  );
}

/** Compact card for the employee profile: the latest review the viewer may see, or "No review yet". */
export function LatestReviewCard({ review, loading }) {
  return (
    <Card
      title="Latest performance review"
      actions={
        review && (
          <Link to={`/reviews/${review.id}`} className="text-sm font-medium text-primary hover:underline">
            View review
          </Link>
        )
      }
    >
      {loading ? (
        <div className="h-12 animate-pulse rounded-omni bg-canvas" role="status" aria-label="Loading" />
      ) : review ? (
        <DetailList
          className="lg:grid-cols-4"
          items={[
            { label: 'Period', value: formatPeriod(review.period) },
            { label: 'Overall', value: formatOverall(review.overall) },
            { label: 'Status', value: <StatusBadge status={review.status} /> },
            { label: 'Reviewer', value: review.reviewer_name },
          ]}
        />
      ) : (
        <p className="text-sm text-muted">No review yet.</p>
      )}
    </Card>
  );
}
