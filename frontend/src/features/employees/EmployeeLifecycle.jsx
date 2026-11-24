import { useQuery } from '@tanstack/react-query';
import { OFFBOARDING_KEYS, offboardingsApi } from '../../api/offboarding';
import { REVIEW_KEYS, reviewsApi } from '../../api/performance';
import OffboardingBanner from '../offboarding/OffboardingBanner';
import { LatestReviewCard } from '../reviews/ReviewSummary';

/** The employee's offboarding (1:1) or null; scoped by the server (404-free: an empty list). */
export function useEmployeeOffboarding(employeeId) {
  return useQuery({
    queryKey: [OFFBOARDING_KEYS.offboardings, 'employee', employeeId],
    queryFn: () => offboardingsApi.forEmployee(employeeId),
    enabled: employeeId != null,
  });
}

/** Latest review of the employee that the viewer may see (newest period first, server order). */
function useLatestReview(employeeId) {
  return useQuery({
    queryKey: [REVIEW_KEYS.reviews, 'latest', employeeId],
    queryFn: () =>
      reviewsApi.list({ employee: employeeId, page_size: 1 }).then((page) => page.results[0] ?? null),
    enabled: employeeId != null,
  });
}

/** Offboarding banner, shown on the employee profile and on My profile. */
export function EmployeeOffboardingBanner({ employeeId, linkToDetail }) {
  const query = useEmployeeOffboarding(employeeId);
  return <OffboardingBanner offboarding={query.data} linkToDetail={linkToDetail} />;
}

/** Latest performance review card (F11) for the profile pages. */
export function EmployeeLatestReview({ employeeId }) {
  const query = useLatestReview(employeeId);
  return <LatestReviewCard review={query.data} loading={query.isLoading} />;
}
