import { useState } from 'react';
import type { Camera, Session, User } from '../types';
import { request, human } from '../services/api';
import { ActionDialog } from '../components/ActionDialog';

export async function waitForSession(id: string, update: (session: Session) => void): Promise<Session> {
  for (let i = 0; i < 170; i++) {
    const session = await request<Session>(`/verification/${id}`);
    update(session);
    if (session.finished_at) return session;
    await new Promise((resolve) => setTimeout(resolve, 120));
  }
  throw new Error('Session timed out; check the event log');
}
export function EnrollmentWizard({
  user,
  cameras,
  demo,
  onClose,
  onDone,
}: {
  user: User;
  cameras: Camera[];
  demo: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const [step, setStep] = useState(0),
    [cameraId, setCamera] = useState(''),
    [progress, setProgress] = useState(''),
    [success, setSuccess] = useState(false);
  const steps = ['Profile', 'Consent', 'Camera', 'Capture', 'Result'];
  async function next(data: FormData) {
    if (step === 4) {
      onClose();
      return;
    }
    if (step === 0 || step === 1) {
      setStep(step + 1);
      return;
    }
    if (step === 2) {
      const selected = String(data.get('camera_id'));
      setCamera(selected);
      setStep(3);
      try {
        const session = await request<Session>('/enrollment', 'POST', {
          user_id: user.id,
          camera_id: selected,
          consent: true,
          policy_version: '1.0',
        });
        const result = await waitForSession(session.id, (row) =>
          setProgress(`${human(row.state)} · ${row.reason}`),
        );
        setSuccess(result.state === 'STANDBY');
        setStep(4);
        onDone();
      } catch (err) {
        setStep(2);
        throw err;
      }
    }
  }
  return (
    <ActionDialog
      title="Voluntary enrollment"
      onClose={onClose}
      onSubmit={next}
      submitLabel={
        step === 2 ? 'Start capture' : step === 4 ? 'Done' : step === 3 ? 'Capturing…' : 'Continue'
      }
    >
      <div className="wizard-steps">
        {steps.map((label, i) => (
          <span key={label} className={step === i ? 'current' : ''}>
            {i + 1}. {label}
          </span>
        ))}
      </div>
      {step === 0 && (
        <>
          <p>
            Enroll <strong>{user.name}</strong> ({user.identifier}).
          </p>
          <p className="muted">
            Three quality-checked samples form one encrypted template. Raw images are not stored.
          </p>
        </>
      )}
      {step === 1 && (
        <>
          <p className="muted">
            Policy 1.0: voluntary, local 1:1 verification. Revoke consent and delete your template at any
            time. PIN remains an alternative.
          </p>
          <label className="check">
            <input type="checkbox" required /> The user explicitly consents to biometric enrollment and local
            processing.
          </label>
        </>
      )}
      {step === 2 && (
        <>
          <label>
            Online camera
            <select name="camera_id" required>
              {cameras
                .filter((c) => c.status === 'ONLINE' && c.access_point_id)
                .map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
            </select>
          </label>
          <p className="muted">
            One face, even lighting, hold still.{' '}
            {demo
              ? 'SIMULATION: fictional vectors, no real biometrics.'
              : 'YuNet/SFace models must be installed.'}
          </p>
        </>
      )}
      {step === 3 && (
        <>
          <img
            className="preview"
            alt="Enrollment preview"
            src={`/api/cameras/${encodeURIComponent(cameraId)}/stream`}
          />
          <p role="status">{progress || 'Waiting for camera samples…'}</p>
        </>
      )}
      {step === 4 && (
        <>
          <p className={success ? 'green' : 'red'}>{progress}</p>
          <p className="muted">
            {demo
              ? 'SIMULATED template. No actual face inference performed.'
              : 'Temporary images were not persisted.'}
          </p>
        </>
      )}
    </ActionDialog>
  );
}
