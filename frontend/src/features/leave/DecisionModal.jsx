import { useState } from 'react';
import { leaveRequestsApi } from '../../api/leave';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import { DetailList } from '../../components/ui/Card';
import FormField from '../../components/ui/FormField';
import Modal, { ModalActions } from '../../components/ui/Modal';
import { useApiAction } from '../../hooks/useApiAction';
import { formatDate } from '../../lib/format';
import { errorMessage } from '../recruitment/messages';
import { plural } from './lookups';
import RequestBalance from './RequestBalance';

/** Approve or reject one pending request with an optional decision note (BR-20, D-38). */
export default function DecisionModal({ request, decision, onClose }) {
  const [note, setNote] = useState('');
  const [banner, setBanner] = useState(null);
  const approving = decision === 'approve';

  const mutation = useApiAction(
    () => (approving ? leaveRequestsApi.approve(request.id, note.trim()) : leaveRequestsApi.reject(request.id, note.trim())),
    {
      success: (leave) => `${leave.employee_name}'s leave ${approving ? 'approved' : 'rejected'}.`,
      onSuccess: () => onClose(),
      onError: (error) => {
        setBanner(errorMessage(error));
        return true;
      },
    },
  );

  return (
    <Modal
      open
      onClose={onClose}
      busy={mutation.isPending}
      title={approving ? 'Approve leave' : 'Reject leave'}
      description={
        approving
          ? 'The days move from pending to used.'
          : 'The reserved days go back to the employee’s balance.'
      }
    >
      <form
        noValidate
        onSubmit={(event) => {
          event.preventDefault();
          setBanner(null);
          mutation.mutate();
        }}
      >
        {banner && (
          <Alert tone="danger" className="mb-4">
            {banner}
          </Alert>
        )}
        <DetailList
          className="mb-4 rounded-omni border border-line bg-canvas p-4"
          items={[
            { label: 'Employee', value: `${request.employee_name} (${request.employee_no})` },
            { label: 'Type', value: request.leave_type_name },
            { label: 'Dates', value: `${formatDate(request.start_date)} → ${formatDate(request.end_date)}` },
            { label: 'Working days', value: plural(request.days) },
            { label: 'Balance', value: <RequestBalance request={request} /> },
            { label: 'Reason', value: request.reason || '—' },
          ]}
        />
        <FormField
          as="textarea"
          label="Decision note"
          hint="Optional. The employee sees it."
          maxLength={2000}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
        <ModalActions>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant={approving ? 'primary' : 'danger'} loading={mutation.isPending}>
            {approving ? 'Approve' : 'Reject'}
          </Button>
        </ModalActions>
      </form>
    </Modal>
  );
}
