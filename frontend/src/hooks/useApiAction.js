import { useMutation, useQueryClient } from '@tanstack/react-query';
import { invalidatePeople } from '../api/employees';
import { invalidateLeave } from '../api/leave';
import { invalidatePayroll } from '../api/payroll';
import { invalidateRecruitment } from '../api/recruitment';
import { useToast } from '../components/ui/Toast';
import { errorMessage } from '../features/recruitment/messages';

/**
 * A server action with the standard UI: success → toast; failure → toast with a clear message;
 * either way the recruitment, people, leave and payroll queries refetch so counts, badges and lists are current.
 * `onError` may return true when it showed the error itself (e.g. field errors in a form).
 */
export function useApiAction(mutationFn, { success, onSuccess, onError } = {}) {
  const queryClient = useQueryClient();
  const toast = useToast();
  const refresh = () =>
    Promise.all([
      invalidateRecruitment(queryClient),
      invalidatePeople(queryClient),
      invalidateLeave(queryClient),
      invalidatePayroll(queryClient),
    ]);

  return useMutation({
    mutationFn,
    onSuccess: async (result, variables) => {
      await refresh();
      const message = typeof success === 'function' ? success(result, variables) : success;
      if (message) toast.success(message);
      onSuccess?.(result, variables);
    },
    onError: (error, variables) => {
      refresh();
      if (onError?.(error, variables) === true) return;
      toast.error(errorMessage(error));
    },
  });
}
