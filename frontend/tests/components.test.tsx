import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { CameraCard } from '../src/components/CameraCard';
import type { Camera } from '../src/types';

afterEach(cleanup);
const camera: Camera = {
  id: 'test',
  name: 'Main entrance',
  source_type: 'synthetic',
  source: '[configured]',
  width: 1280,
  height: 720,
  capture_fps: 30,
  inference_fps: 8,
  enabled: true,
  access_point_id: null,
  priority: 1,
  reconnect_timeout: 3,
  status: 'ONLINE',
  capture_fps_actual: 29.9,
  inference_fps_actual: 0,
  inference_latency_ms: 0,
  dropped_frames: 0,
  errors: 0,
  queue_size: 1,
  verification_state: 'STANDBY',
  error: null,
};
const actions = { onReconnect: vi.fn(), onEdit: vi.fn(), onMove: vi.fn(), onDrag: vi.fn(), onDrop: vi.fn() };
describe('independent camera tiles', () => {
  it('viewer can inspect and reorder without privileged configuration actions', () => {
    render(<CameraCard camera={camera} demo operate={false} admin={false} {...actions} />);
    expect(screen.getByRole('img').getAttribute('alt')).toContain('synthetic');
    expect(screen.queryByRole('button', { name: 'Edit Main entrance' })).toBeNull();
    expect(screen.queryByRole('button', { name: 'Reconnect Main entrance' })).toBeNull();
    expect(screen.getByRole('button', { name: 'Move Main entrance earlier' })).toBeTruthy();
  });
  it('one offline tile does not remove another online video', () => {
    render(
      <>
        <CameraCard camera={camera} demo operate admin {...actions} />
        <CameraCard
          camera={{
            ...camera,
            id: 'failed',
            name: 'Failed source',
            status: 'ERROR',
            error: 'Source unavailable',
          }}
          demo
          operate
          admin
          {...actions}
        />
      </>,
    );
    expect(screen.getAllByRole('img')).toHaveLength(1);
    expect(screen.getByText('Source unavailable')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Reconnect Failed source' })).toBeTruthy();
  });
});
