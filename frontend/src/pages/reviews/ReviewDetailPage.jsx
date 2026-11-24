import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { REVIEW_KEYS, reviewsApi } from '../../api/performance';
import { useAuth } from '../../auth/AuthProvider';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Card, { DetailList } from '../../components/ui/Card';
import PageHeader from '../../components/ui/PageHeader';
import QueryState from '../../components/ui/QueryState';
import StatusBadge from '../../components/ui/StatusBadge';
import AcknowledgeModal from '../../features/reviews/AcknowledgeModal';
import { formatPeriod } from '../../features/reviews/constants';
import { ReviewDetails } from '../../features/reviews/ReviewSummary';
import { formatDateTime } from '../../lib/format';

const WRITERS = ['HR_ADMIN', 'HIRING_MANAGER'];

/**
 * One review, for every role (/reviews/:id): the server scopes it and answers 404 out of scope or
 * for a draft of yourself (D-49). Draft → Edit (HR / manager); submitted + mine → Acknowledge.
 */
export default function ReviewDetailPage() {
  const { id } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [acknowledging, setAcknowledging] = useState(false);
  const query = useQuery({ queryKey: [REVIEW_KEYS.reviews, id], queryFn: () => reviewsApi.get(id) });

  return (
    <QueryState query={query}>
      {(review) => {
        const mine = user.employee_id != null && review.employee === user.employee_id;
        const canEdit = review.status === 'draft' && !mine && WRITERS.includes(user.role);
        const canAcknowledge = review.status === 'submitted' && mine;
        return (
          <>
            <PageHeader
              title={mine ? `My review · ${formatPeriod(review.period)}` : `Review: ${review.employee_name}`}
              description={`${formatPeriod(review.period)} · reviewed by ${review.reviewer_name}`}
              breadcrumbs={
                mine
                  ? [{ label: 'Self-service' }, { label: 'My reviews', to: '/me/reviews' }, { label: review.period }]
                  : [{ label: 'HR admin' }, { label: 'Reviews', to: '/admin/reviews' }, { label: review.employee_name }]
              }
              actions={
                <>
                  <StatusBadge status={review.status} className="self-center" />
                  {canEdit && <Button onClick={() => navigate(`/admin/reviews/${review.id}/edit`)}>Edit draft</Button>}
                  {canAcknowledge && <Button onClick={() => setAcknowledging(true)}>Acknowledge</Button>}
                </>
              }
            />

            {canAcknowledge && (
              <Alert tone="info" className="mb-6" title="Please read and acknowledge this review">
                Acknowledging confirms you have read it; you can add a comment for your manager and HR.
              </Alert>
            )}
            {review.status === 'draft' && (
              <Alert tone="info" className="mb-6">
                This review is a draft. The employee cannot see it until it is submitted.
              </Alert>
            )}

            <div className="space-y-6">
              <Card title="Details">
                <DetailList
                  className="lg:grid-cols-4"
                  items={[
                    {
                      label: 'Employee',
                      value: mine ? (
                        review.employee_name
                      ) : (
                        <Link to={`/admin/employees/${review.employee}`} className="text-primary hover:underline">
                          {review.employee_name}
                        </Link>
                      ),
                    },
                    { label: 'Department', value: review.department_name },
                    { label: 'Submitted', value: formatDateTime(review.submitted_at) },
                    { label: 'Acknowledged', value: formatDateTime(review.acknowledged_at) },
                  ]}
                />
              </Card>
              <ReviewDetails review={review} />
            </div>

            {acknowledging && (
              <AcknowledgeModal review={review} open onClose={() => setAcknowledging(false)} />
            )}
          </>
        );
      }}
    </QueryState>
  );
}
