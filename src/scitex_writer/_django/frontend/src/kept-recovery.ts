/** A draft's room and update. Choices on this page can withdraw its pending recovery. */
export interface KeptUpdate {
  room: string;
  state: string;
}

const listeners = new Set<(kept: KeptUpdate) => void>();
const offers = new Map<string, Map<string, () => boolean>>();

/** A join can claim an offer in the same turn as it read this account's drafts. */
export function offerRecovery(
  { room, state }: Partial<KeptUpdate>,
  stillStored: () => boolean,
): void {
  if (!room || !state) return;
  const sameRoom = offers.get(room) ?? new Map<string, () => boolean>();
  if (!offers.size) void Promise.resolve().then(() => offers.clear());
  offers.set(room, sameRoom);
  sameRoom.set(state, stillStored);
}

export function recoverySource({
  room,
  state,
}: KeptUpdate): (() => boolean) | undefined {
  return offers.get(room)?.get(state);
}

export function watchRecoveryChoices(
  listener: (kept: KeptUpdate) => void,
): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function cancelKeptRecovery({ room, state }: Partial<KeptUpdate>): void {
  if (!room || !state) return;
  for (const listener of listeners) listener({ room, state });
}
