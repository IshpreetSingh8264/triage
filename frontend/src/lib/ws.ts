export interface WsEvent {
  type: string;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  [key: string]: any;
}

type Handler = (event: WsEvent) => void;

const handlers = new Set<Handler>();
let socket: WebSocket | null = null;
let started = false;
let retry = 0;

function url(): string {
  if (import.meta.env.VITE_WS_URL) return import.meta.env.VITE_WS_URL as string;
  const proto = location.protocol === "https:" ? "wss" : "ws";
  return `${proto}://${location.host}/ws`;
}

function connect() {
  if (socket && socket.readyState <= WebSocket.OPEN) return;
  socket = new WebSocket(url());
  socket.onopen = () => {
    retry = 0;
  };
  socket.onmessage = (event) => {
    try {
      const parsed = JSON.parse(event.data) as WsEvent;
      handlers.forEach((handler) => handler(parsed));
    } catch {
      // ignore malformed frames
    }
  };
  socket.onclose = () => {
    socket = null;
    retry = Math.min(retry + 1, 6);
    setTimeout(connect, 400 * retry);
  };
  socket.onerror = () => socket?.close();
}

export function startWs() {
  if (started) return;
  started = true;
  connect();
}

export function subscribe(handler: Handler): () => void {
  handlers.add(handler);
  return () => {
    handlers.delete(handler);
  };
}
