import { useState } from 'react';
import { firstMessage } from '../../api/errors';
import { reviewsApi } from '../../api/performance';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { errorMessage } from '../recruitment/messages';

/** The reviewed employee acknowledges a submitted review, with an optional comment (D-49). */
export default function AcknowledgeModal({ review, open, onClose }) {
  const [comment, setComment] = useState('');
  const [commentError, setCommentError] = useState(null);
  const [banner, setBanner] = useState(null);
  const mutation = useApiAction(() => reviewsApi.acknowledge(review.id, comment.trim()), {
    success: 'Review acknowledged.',
    onSuccess: onClose,
    onError: (error) => {
      if (error.fields?.comment) setCommentError(firstMessage(error.fields.comment));
      else setBanner(errorMessage(error));
      return true;
    },
  });

  return (
    <Modal
      open={open}
      onClose={onClose}
      busy={mutation.isPending}
      title="Acknowledge review"
      description="Confirms you have read this review. Acknowledging does not mean you agree — add a comment if you like."
    >
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          setBanner(null);
          setCommentError(null);
          mutation.mutate();
        }}
      >
        {banner && (
          <Alert tone="danger" className="mb-4">
            {banner}
          </Alert>
        )}
        <FormField
          as="textarea"
          label="Comment (optional)"
          maxLength={5000}
          value={comment}
          error={commentError}
          onChange={(event) => setComment(event.target.value)}
          hint="Your manager and HR will see this comment."
        />
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" loading={mutation.isPending}>
            Acknowledge
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
