import { forwardRef, useImperativeHandle, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import Alert from '../../components/ui/Alert';
import Button from '../../components/ui/Button';
import Modal, { ModalActions } from '../../components/ui/Modal';
import PasswordToggle from '../../components/ui/PasswordToggle';
import { useToast } from '../../components/ui/Toast';

/**
 * Hire handoff: "<name> is now employee OMN-0011" + the temporary password, shown once.
 *
 * The password lives ONLY in this component's state (BR-36): the opener calls
 * `ref.current.show({ name, employee, password })` straight from the mutation function
 * (see withoutTempPassword), so it never reaches the query cache, the URL, storage or logs.
 * Closing the modal clears it. A repeat (idempotent accept) passes password = null.
 */
const TempPasswordModal = forwardRef(function TempPasswordModal(_props, ref) {
  const [handoff, setHandoff] = useState(null);
  const [copied, setCopied] = useState(false);
  const [revealed, setRevealed] = useState(false);
  const inputRef = useRef(null);
  const toast = useToast();

  useImperativeHandle(ref, () => ({
    show: ({ name, employee, password }) => {
      setCopied(false);
      setRevealed(false);
      setHandoff({ name, employee, password: password || null });
    },
  }));

  function close() {
    setHandoff(null);
    setCopied(false);
    setRevealed(false);
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(handoff.password);
      setCopied(true);
      toast.success('Temporary password copied.');
    } catch {
      // Clipboard blocked: reveal and select the text so the user can copy it by hand.
      setRevealed(true);
      window.setTimeout(() => inputRef.current?.select(), 0);
      toast.info('Press Ctrl+C to copy the selected password.');
    }
  }

  if (!handoff) return null;
  const { name, employee, password } = handoff;

  return (
    <Modal open onClose={close} title={`${name} is now employee ${employee.employee_no}`}>
      <div className="space-y-4">
        {password ? (
          <>
            <p className="text-sm text-muted">
              An account was created. Give the employee this temporary password; they must change it at first sign-in.
            </p>
            <div>
              <label htmlFor="temp-password" className="mb-1.5 block text-sm font-medium text-ink">
                Temporary password
              </label>
              <div className="flex flex-col gap-2 sm:flex-row">
                <div className="relative min-w-0 flex-1">
                  <input
                    ref={inputRef}
                    id="temp-password"
                    type={revealed ? 'text' : 'password'}
                    readOnly
                    value={password}
                    autoComplete="off"
                    spellCheck={false}
                    onFocus={(event) => event.target.select()}
                    className="h-10 w-full min-w-0 rounded-omni border border-line bg-canvas px-3 pr-10 font-mono text-sm text-ink"
                  />
                  <PasswordToggle
                    visible={revealed}
                    onToggle={() => setRevealed((v) => !v)}
                    controls="temp-password"
                  />
                </div>
                <Button variant="secondary" onClick={copy}>
                  {copied ? 'Copied' : 'Copy'}
                </Button>
              </div>
            </div>
            <Alert tone="warning" title="Shown once">
              Give it to the employee securely. It cannot be shown again after you close this dialog.
            </Alert>
          </>
        ) : (
          <Alert tone="info">
            No new password was issued: the account already existed (or this offer was accepted before).
          </Alert>
        )}
        <ModalActions>
          <Button variant="secondary" onClick={close}>
            Close
          </Button>
          <Link
            to={`/admin/employees/${employee.id}`}
            onClick={close}
            className="inline-flex h-10 items-center justify-center rounded-omni bg-primary px-4 text-sm font-medium text-white hover:bg-primary-hover"
          >
            Open employee profile
          </Link>
        </ModalActions>
      </div>
    </Modal>
  );
});

export default TempPasswordModal;
