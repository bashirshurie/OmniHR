import { applyFieldErrors } from '../../api/errors';
import { errorMessage } from './messages';

/**
 * Show a server error inside a form: `fields` go under their inputs; anything else becomes the
 * form's banner. Business-rule errors (409, 429, coded 400s such as invalid_file) always get a
 * banner with the clear message, even when they also carry field errors.
 */
export function showFormError(error, setError, knownFields, setBanner) {
  const leftover = applyFieldErrors(error, setError, knownFields);
  const isPlainValidation = error?.status === 400 && (error.code === 'validation_error' || error.code === 'error');
  if (!isPlainValidation) {
    setBanner(errorMessage(error));
  } else if (leftover) {
    setBanner(leftover);
  }
  return true;
}
