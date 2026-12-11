import type { ReactNode } from 'react';
import { human } from '../services/api';

export function Badge({ value }: { value: string }) {
  return <span className={`badge ${value}`}>{human(value)}</span>;
}
export function Headline({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children?: ReactNode;
}) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      <div className="actions">{children}</div>
    </div>
  );
}
export function Table({ headers, children }: { headers: string[]; children: ReactNode }) {
  return (
    <section className="panel table-wrap">
      <table className="data-table">
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </section>
  );
}
export function Meter({ label, value }: { label: string; value: number | null }) {
  return (
    <div className="meter">
      <div className="meter-label">
        <span>{label}</span>
        <span>{value == null ? 'Unavailable' : `${value.toFixed(1)}%`}</span>
      </div>
      <div className="meter-track">
        <div className="meter-fill" style={{ width: `${Math.min(100, Math.max(0, value || 0))}%` }} />
      </div>
    </div>
  );
}
