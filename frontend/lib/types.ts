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

export type Vote = {
  kind: "poll" | "exile";
  candidates: string[];
  runoff: boolean;
  voted: string[];
  mine: string | null;
};
export type VoteResult = {
  round: number;
  kind: "poll" | "exile";
  ballots: Record<string, string>;
  firstBallots: Record<string, string> | null;
  accepted: boolean | null;
  exiled: string | null;
  byLot: boolean;
};
export type Timer = { left: number; total: number; paused: boolean };
export type NextAction =
  | "start_round" | "skip_turn" | "poll" | "vote" | "close_vote" | "next_round" | "final";

export type Game = {
  number: number;
  world: World;
  characters: Record<string, Character>;
  round: number;
  stage: "reveal" | "discussion" | "vote" | "result" | null;
  step: number;
  /** Порядок за столом на всю партию */
  order: string[];
  turns: string[];
  cardsToOpen: number;
  mustOpen: Category | null;
  lastReveal: { player: string; category: Category } | null;
  exiled: string[];
  removed: string[];
  toRemove: number;
  vote: Vote | null;
  results: VoteResult[];
  timer: Timer | null;
  nextAction: NextAction | null;
  undo: { label: "reveal" | "turn" | "stage" | "vote" | "kick"; player: string | null } | null;
};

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
  phase: "lobby" | "intro" | "round" | "final";
  you: string;
  hostId: string;
  hostClaimable: boolean;
  players: RoomPlayer[];
  settings: Settings;
  capacity: number;
  game: Game | null;
};

export type Session = { code: string; playerId: string; token: string };
