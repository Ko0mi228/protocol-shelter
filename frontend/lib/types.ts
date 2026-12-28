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

export const CATEGORIES = [
  "profession", "biology", "body", "health", "trait", "hobby", "phobia", "large", "backpack", "extra",
] as const;
export type Category = (typeof CATEGORIES)[number];

export type CardValue = { years?: number; sex?: "male" | "female"; age?: number; level?: string };
export type CardState = { id: string | null; value: CardValue; open: boolean };
/** null = чужая закрытая карта: сервер не говорит о ней ничего */
export type Character = Record<Category, CardState | null>;

export type World = {
  cataclysm: string;
  survivors: number;
  destruction: number;
  months: number;
  area: number;
  food: number;
  water: number;
  rooms: string[];
  brokenRooms: string[];
  features: string[];
  secret: string | null;
};

export type Game = { number: number; world: World; characters: Record<string, Character> };

export type LocalText = { ru: string; uk: string };
export type CardText = {
  name: LocalText;
  help?: LocalText;
  story?: LocalText;
  threats?: LocalText[];
  system?: string | null;
  curable?: boolean;
  heals?: string;
};
/** Тексты карт, которые сервер уже показал этому игроку */
export type CardTexts = Record<string, CardText>;

export type RoomState = {
  code: string;
  phase: "lobby" | "intro";
  you: string;
  hostId: string;
  hostClaimable: boolean;
  players: RoomPlayer[];
  settings: Settings;
  capacity: number;
  game: Game | null;
};

export type Session = { code: string; playerId: string; token: string };
