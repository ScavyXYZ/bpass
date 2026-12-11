import { useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { X } from 'lucide-react';

export function ActionDialog({
  title,
  children,
  onClose,
  onSubmit,
  submitLabel = 'Save changes',
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  onSubmit: (data: FormData) => Promise<void>;
  submitLabel?: string;
}) {
  const ref = useRef<HTMLDialogElement>(null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    try {
      await onSubmit(new FormData(event.currentTarget));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog ref={ref} onCancel={onClose} aria-labelledby="action-title">
      <header>
        <h2 id="action-title">{title}</h2>
        <button type="button" onClick={onClose} aria-label="Close dialog">
          <X size={16} />
        </button>
      </header>
      <form onSubmit={submit}>
        {children}
        <p className="error-text" role="alert">
          {error}
        </p>
        <div className="actions">
          <button type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="primary" disabled={busy}>
            {busy ? 'Working…' : submitLabel}
          </button>
        </div>
      </form>
    </dialog>
  );
}
export function Input({
  label,
  name,
  value = '',
  type = 'text',
  required = false,
  min,
  max,
}: {
  label: string;
  name: string;
  value?: string | number;
  type?: string;
  required?: boolean;
  min?: number;
  max?: number;
}) {
  return (
    <label>
      {label}
      <input name={name} defaultValue={value} type={type} required={required} min={min} max={max} />
    </label>
  );
}
