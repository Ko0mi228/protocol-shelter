export const PACKS = ["classic", "zombie", "space", "fantasy", "dino"] as const;
export const HUMORS = ["family", "dark", "adult", "all"] as const;
export const CHAOS = ["realism", "balance", "trash"] as const;

export type Pack = (typeof PACKS)[number];

export type Settings = {
  packs: Pack[];
  humor: (typeof HUMORS)[number];
  chaos: (typeof CHAOS)[number];
  capacity: number | null;
  speech_seconds: number;
  discussion_seconds: number;
  events: boolean;
};

export type RoomPlayer = { id: string; name: string; online: boolean };

export type RoomState = {
  code: string;
  phase: "lobby";
  you: string;
  hostId: string;
  hostClaimable: boolean;
  players: RoomPlayer[];
  settings: Settings;
  capacity: number;
};

export type Session = { code: string; playerId: string; token: string };
