import { EventEmitter, once } from 'node:events';

export class AutoWebError extends Error {
  constructor(code, message) {
    super(message);
    this.name = 'AutoWebError';
    this.code = code;
  }
}

export function check(condition, code, message) {
  if (!condition) throw new AutoWebError(code, message);
}

export class Transport extends EventEmitter {
  #next = 0;
  #pending = new Map();

  static async connect(endpoint, timeout, signal) {
    const connection = new Transport();
    const socket = connection.socket = new WebSocket(endpoint);
    // Waiting for 'open' on a WebSocket EventTarget ignores early refusals.
    const failed = new AbortController();
    const stop = AbortSignal.any([failed.signal, AbortSignal.timeout(timeout), signal].filter(Boolean));
    connection.once('disconnect', () => failed.abort());
    socket.addEventListener('message', event => connection.#receive(JSON.parse(event.data)));
    socket.addEventListener('close', () => connection.shutdown());
    socket.addEventListener('error', () => connection.shutdown());
    try {
      await once(socket, 'open', { signal: stop });
      check(!stop.aborted && !connection.closed, 'Connection', 'Browser connection closed');
      return connection;
    } catch {
      connection.shutdown();
      throw new AutoWebError('Connection', 'Could not open the local browser connection');
    }
  }

  #receive({ id, result, error, sessionId, method, params }) {
    if (id === undefined) {
      this.emit('event', sessionId, method, params);
      return;
    }
    const item = this.#pending.get(id);
    if (!item) return;
    if (error) item.fail(new AutoWebError('Protocol', item.method + ': ' + error.message));
    else item.finish(result);
  }

  send(method, params = {}, sessionId, timeout = 15000) {
    return new Promise((resolve, reject) => {
      check(this.socket.readyState === WebSocket.OPEN, 'Disconnected', 'Browser connection closed');
      const id = ++this.#next;
      const done = callback => value => {
        clearTimeout(timer);
        this.#pending.delete(id);
        callback(value);
      };
      const finish = done(resolve);
      const fail = done(reject);
      const timer = setTimeout(() => fail(new AutoWebError('Timeout', method + ' timed out')), timeout);
      this.#pending.set(id, { method, finish, fail });
      try {
        this.socket.send(JSON.stringify({ id, method, params, sessionId }));
      } catch (error) {
        fail(error);
      }
    });
  }

  shutdown() {
    if (this.closed) return;
    this.closed = true;
    this.socket.close();
    for (const item of this.#pending.values()) {
      item.fail(new AutoWebError('Disconnected', 'Browser connection lost'));
    }
    this.emit('disconnect');
  }
}
