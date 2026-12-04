import type { ServerMessage } from "../contract/types";
import type { LiveStore } from "./store";

const FIRST_DELAY_MS = 500;
const LONGEST_DELAY_MS = 8000;

/** Keeps a socket open. Every new connection starts with a snapshot, which replaces all state. */
export function connect(url: string, store: LiveStore, Socket = WebSocket): () => void {
  let delay = FIRST_DELAY_MS;
  let socket: WebSocket;
  let retry: ReturnType<typeof setTimeout>;
  let stopped = false;

  const open = () => {
    socket = new Socket(url);
    socket.onmessage = (event) => {
      const text = String(event.data);
      const message = JSON.parse(text) as ServerMessage;
      if (message.v !== 1) return;
      if (message.type === "snapshot") {
        delay = FIRST_DELAY_MS;
        store.setConnection("live");
      }
      store.apply(message, performance.now(), text.length);
    };
    socket.onclose = () => {
      if (stopped) return;
      store.setConnection("offline");
      retry = setTimeout(open, delay);
      delay = Math.min(delay * 2, LONGEST_DELAY_MS);
    };
  };

  open();
  return () => {
    stopped = true;
    clearTimeout(retry);
    socket.close();
  };
}
