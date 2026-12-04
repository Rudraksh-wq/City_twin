import { getJson } from "../api";
import type { ServerMessage, StaticData } from "../contract/types";
import type { Connection } from "./store";

/** Anything that can be fed by a socket: the dashboard's store or a driver's. */
export interface Sink {
  setDetails(details: StaticData): void;
  setConnection(connection: Connection): void;
  apply(message: ServerMessage, now: number, bytes?: number): void;
}

const FIRST_DELAY_MS = 500;
const LONGEST_DELAY_MS = 8000;

const staticData = () => getJson<StaticData>("/api/static");

/**
 * Keeps a socket open. Every new connection starts with a snapshot, which replaces all state.
 * The unchanging details are fetched first; the browser revalidates them by ETag.
 */
export function connect(
  url: string,
  store: Sink,
  Socket = WebSocket,
  load: () => Promise<StaticData> = staticData,
): () => void {
  let delay = FIRST_DELAY_MS;
  let socket: WebSocket | undefined;
  let retry: ReturnType<typeof setTimeout>;
  let stopped = false;

  const again = () => {
    if (stopped) return;
    store.setConnection("offline");
    retry = setTimeout(() => void open(), delay);
    delay = Math.min(delay * 2, LONGEST_DELAY_MS);
  };

  const open = async () => {
    try {
      store.setDetails(await load());
    } catch {
      return again();
    }
    if (stopped) return;
    socket = new Socket(url);
    socket.onmessage = (event) => {
      const text = String(event.data);
      const message = JSON.parse(text) as ServerMessage;
      if (message.v !== 1) return;
      // The first message on a new connection replaces all state.
      if (message.type === "snapshot" || message.type === "driver") {
        delay = FIRST_DELAY_MS;
        store.setConnection("live");
      }
      store.apply(message, performance.now(), text.length);
    };
    socket.onclose = again;
  };

  void open();
  return () => {
    stopped = true;
    clearTimeout(retry);
    socket?.close();
  };
}
