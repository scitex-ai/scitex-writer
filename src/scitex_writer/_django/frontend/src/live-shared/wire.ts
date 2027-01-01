/** Writer's frame types beside the Yjs sync and awareness payloads. */
export const SYNC = 0;
export const CURSORS = 1;
export const ROOM = 100;
export const RIGHTS = 101;
export const SAVED = 102;
const PART = 103;
const LAST = 10;

/** As in _together/_door.py. */
export const MESSAGE_BYTES = 1_000_000;

export interface Said {
  saved: boolean;
  version: string;
  has: string;
  open: boolean;
  copy: string;
}

export class FramePieces {
  private pieces: Uint8Array[] = [];

  reset(): void {
    this.pieces = [];
  }

  accept(message: Uint8Array): Uint8Array | null {
    if (message[0] !== PART) return message;
    this.pieces.push(message.slice(2));
    if (message[1] !== LAST) return null;
    const pieces = this.pieces.splice(0);
    const whole = new Uint8Array(
      pieces.reduce((total, piece) => total + piece.length, 0),
    );
    let at = 0;
    for (const piece of pieces) {
      whole.set(piece, at);
      at += piece.length;
    }
    return this.accept(whole);
  }
}

export const utf8 = (bytes: Uint8Array): string =>
  new TextDecoder().decode(bytes);
export const hex = (bytes: Uint8Array): string =>
  Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
export const unhex = (text: string): Uint8Array =>
  Uint8Array.from(text.match(/../g) ?? [], (pair) => parseInt(pair, 16));
