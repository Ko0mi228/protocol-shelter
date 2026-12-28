export const HUMORS = ["family", "dark", "adult", "all"] as const;
export const CHAOS = ["realism", "balance", "trash"] as const;

export type Settings = {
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

export type CardValue = { years?: number; sex?: "male" | "female"; age?: number; level?: string; quirk?: string; fertile?: "yes" | "no" };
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
  /** Кто голосует: без лишённых голоса */
  voters: string[];
  voted: string[];
  mine: string | null;
  /** За кого этому игроку можно голосовать */
  choices: string[];
};
export type VoteResult = {
  round: number;
  kind: "poll" | "exile";
  ballots: Record<string, string>;
  firstBallots: Record<string, string> | null;
  accepted: boolean | null;
  exiled: string | null;
  byLot: boolean;
  extra: Record<string, number>;
  minus: Record<string, number>;
  marks: Record<string, number>;
  /** Чей голос решил ничью */
  byJudge: string | null;
  cancelled: boolean;
};
/** Спецкарта или способность профессии. null в списках = выбирать не нужно */
export type Power = {
  id: string;
  source: "special" | "ability";
  kind: string;
  spent: boolean;
  /** Код причины, почему сейчас сыграть нельзя */
  blocked: string | null;
  targets: string[] | null;
  categories: Category[] | null;
  rooms: string[] | null;
  /** Нужен ещё и второй игрок */
  pair: boolean;
};
export type LogEntry = {
  round: number;
  /** Этап, на котором это случилось */
  stage: Game["stage"];
  source: "special" | "ability" | "event" | "outside";
  card: string;
  outcome: string;
  player: string | null;
  target: string | null;
  category: Category | null;
  room: string | null;
  resource: "food" | "water" | null;
  amount: number;
  second: string | null;
  /** Полученные вещи */
  items: string[];
};
export type Note = {
  round: number;
  id: string | null;
  player: string | null;
  category: Category | null;
  value: CardValue;
};
export type Timer = { left: number; total: number; paused: boolean };
export type NextAction =
  | "start_round" | "skip_turn" | "poll" | "vote" | "close_vote" | "next_round" | "final" | "epilogue";

/** Фраза, которую сервер уже собрал на двух языках */
export type Line = { ru: string; uk: string; mood: "good" | "bad" | null };
export const NEEDS = ["food", "water", "health", "tech", "peace", "safety"] as const;
export type Fate = {
  players: string[];
  chapters: { months: number; chance: number; lines: Line[] }[];
  /** Приходят вместе с последней главой */
  verdict: Line | null;
  needs: Record<(typeof NEEDS)[number], number> | null;
};
export type Epilogue = {
  /** Сколько глав открыл ведущий. 5 = показан итог с наградами */
  shown: number;
  inside: Fate | null;
  outside: Fate | null;
  summary: Line[];
  awards: { id: string; player: string; title: Line; text: Line }[];
};

export type Game = {
  number: number;
  /** Только в финале. null у партий, сыгранных до появления эпилога */
  epilogue: Epilogue | null;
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
  undo: { label: "reveal" | "turn" | "stage" | "vote" | "kick" | "power" | "outside"; player: string | null } | null;
  powers: Power[];
  specialsLeft: Record<string, number>;
  /** Чьи какие были: приходит только в финале */
  specials: Record<string, string[]>;
  /** Вещи сверх десяти карт, видны всем */
  loot: Record<string, (CardState & { category: Category })[]>;
  notes: Note[];
  log: LogEntry[];
  offer: { sender: string; target: string } | null;
  effects: {
    shields: string[];
    muted: string[];
    extra: Record<string, number>;
    minus: Record<string, number>;
    marks: Record<string, number>;
    /** Пары «кто, за кого» голосовать не может */
    bans: [string, string][];
    judge: string | null;
    friends: Record<string, string>;
    truce: boolean;
    excused: string[];
  };
  revotable: string | null;
  canOutside: boolean;
};

export type LocalText = { ru: string; uk: string };
export type CardText = {
  name: LocalText;
  help?: LocalText;
  story?: LocalText;
  threats?: LocalText[];
  system?: string | null;
  curable?: boolean;
  ability?: string;
  heals?: string | null;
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
