import { useEffect, useRef, useState } from 'react';
import { Maximize, RefreshCw, Settings, MoveLeft, MoveRight } from 'lucide-react';
import type { Camera, Point } from '../types';
import { human, number } from '../services/api';
import { Badge } from './ui';

export function CameraCard({
  camera,
  point,
  demo,
  operate,
  admin,
  onReconnect,
  onEdit,
  onMove,
  onDrag,
  onDrop,
}: {
  camera: Camera;
  point?: Point;
  demo: boolean;
  operate: boolean;
  admin: boolean;
  onReconnect: () => void;
  onEdit: () => void;
  onMove: (direction: number) => void;
  onDrag: () => void;
  onDrop: () => void;
}) {
  const ref = useRef<HTMLElement>(null),
    [streamError, setStreamError] = useState(false);
  const imageRef = useRef<HTMLImageElement>(null);
  useEffect(() => {
    if (camera.status !== 'ONLINE') return;
    let disposed = false,
      timer: ReturnType<typeof setTimeout>;
    const image = imageRef.current;
    const next = (delay: number) => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (!disposed && image)
          image.src = `/api/cameras/${encodeURIComponent(camera.id)}/snapshot?t=${Date.now()}`;
      }, delay);
    };
    if (image) {
      image.onload = () => next(100);
      image.onerror = () => next(1200);
      next(100);
    }
    return () => {
      disposed = true;
      clearTimeout(timer);
      if (image) {
        image.onload = null;
        image.onerror = null;
      }
    };
  }, [camera.id, camera.status, streamError]);
  useEffect(() => setStreamError(false), [camera.status]);
  return (
    <article
      className="camera"
      ref={ref}
      draggable
      onDragStart={onDrag}
      onDragOver={(e) => e.preventDefault()}
      onDrop={onDrop}
    >
      <div className="camera-head">
        <span className="camera-name">
          <span className={`dot ${camera.status === 'ONLINE' ? 'online' : ''}`} />
          {camera.name}
        </span>
        <Badge value={camera.status} />
      </div>
      <div className="video-wrap">
        {camera.status === 'ONLINE' && !streamError ? (
          <img
            ref={imageRef}
            src={`/api/cameras/${encodeURIComponent(camera.id)}/snapshot`}
            alt={`${camera.name} live ${demo ? 'synthetic' : ''} stream`}
          />
        ) : (
          <div className="camera-offline">
            <span>{human(camera.status)}</span>
            <small>
              {streamError ? 'Stream unavailable; reconnect to retry' : camera.error || 'Stream paused'}
            </small>
          </div>
        )}
        <div className="video-overlay">
          <span className="mono">{camera.id.slice(0, 12)}</span>
          <span>{demo ? 'SYNTHETIC' : 'LOCAL'}</span>
        </div>
        <div className="camera-controls">
          <button aria-label={`Move ${camera.name} earlier`} onClick={() => onMove(-1)}>
            <MoveLeft size={14} />
          </button>
          <button aria-label={`Move ${camera.name} later`} onClick={() => onMove(1)}>
            <MoveRight size={14} />
          </button>
          <button
            aria-label={`Fullscreen ${camera.name}`}
            onClick={() => void ref.current?.requestFullscreen()}
          >
            <Maximize size={14} />
          </button>
          {operate && (
            <button
              aria-label={`Reconnect ${camera.name}`}
              onClick={() => {
                setStreamError(false);
                onReconnect();
              }}
            >
              <RefreshCw size={14} />
            </button>
          )}
          {admin && (
            <button aria-label={`Edit ${camera.name}`} onClick={onEdit}>
              <Settings size={14} />
            </button>
          )}
        </div>
      </div>
      <div className="camera-footer">
        <span className="mono">
          {number(camera.capture_fps_actual)} FPS / ML {number(camera.inference_fps_actual)} FPS
        </span>
        <span>
          {point?.name || 'Unassigned'} · {human(point?.state || 'UNKNOWN')}
        </span>
      </div>
      <div className="camera-state">{human(camera.verification_state)}</div>
    </article>
  );
}
