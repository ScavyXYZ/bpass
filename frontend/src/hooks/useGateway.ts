import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';

export function useGateway(enabled: boolean) {
  const client = useQueryClient();
  useEffect(() => {
    if (!enabled) return;
    let disposed = false,
      socket: WebSocket | undefined,
      timer: ReturnType<typeof setTimeout>;
    const connect = () => {
      socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`);
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data) as { type: string };
        if (message.type !== 'heartbeat')
          void client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'account' });
      };
      socket.onclose = () => {
        if (!disposed) timer = setTimeout(connect, 3000);
      };
    };
    connect();
    return () => {
      disposed = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [enabled, client]);
}
