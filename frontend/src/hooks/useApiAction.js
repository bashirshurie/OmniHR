import { useMutation, useQueryClient } from '@tanstack/react-query';
import { invalidateRecruitment } from '../api/recruitment';
import { useToast } from '../components/ui/Toast';
import { errorMessage } from '../features/recruitment/messages';

/**
 * A server action with the standard UI: success → toast; failure → toast with a clear message;
 * either way the recruitment queries refetch so counts, badges and lists are current.
 * `onError` may return true when it showed the error itself (e.g. field errors in a form).
 */
export function useApiAction(mutationFn, { success, onSuccess, onError } = {}) {
  const queryClient = useQueryClient();
  const toast = useToast();

  return useMutation({
    mutationFn,
    onSuccess: async (result, variables) => {
      await invalidateRecruitment(queryClient);
      const message = typeof success === 'function' ? success(result, variables) : success;
      if (message) toast.success(message);
      onSuccess?.(result, variables);
    },
    onError: (error, variables) => {
      invalidateRecruitment(queryClient);
      if (onError?.(error, variables) === true) return;
      toast.error(errorMessage(error));
    },
  });
}
