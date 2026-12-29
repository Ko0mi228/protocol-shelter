"use client";

import { useSyncExternalStore } from "react";
import type { Cue } from "./cues";

/*
 * Звуки собираются из простых волн и шума прямо в браузере: ни файлов, ни загрузки.
 * Они тихие и короткие, потому что игроки в это время говорят в голосовом чате.
 */

const STORAGE_KEY = "shelter.sound";
const VOLUME = 0.8;

type Tone = { freq: number; to?: number; at?: number; dur: number; gain: number; type?: OscillatorType };
type Noise = { filter: BiquadFilterType; freq: number; to?: number; at?: number; dur: number; gain: number; rise?: number };
type Recipe = { tones?: Tone[]; noises?: Noise[] };

const thud = (at: number, gain: number): Recipe => ({
  tones: [{ freq: 110, to: 38, at, dur: 0.5, gain, type: "sine" }],
  noises: [{ filter: "lowpass", freq: 900, to: 120, at, dur: 0.25, gain: gain * 0.9 }],
});

const RECIPES: Record<Cue, Recipe> = {
  // Два стука в люк
  join: { tones: [{ freq: 220, to: 150, dur: 0.12, gain: 0.35 }, { freq: 220, to: 150, at: 0.16, dur: 0.14, gain: 0.35 }] },
  // Гудение включается, лампа щёлкает
  start: {
    tones: [
      { freq: 55, to: 110, dur: 1.1, gain: 0.35, type: "triangle" },
      { freq: 330, at: 0.75, dur: 0.5, gain: 0.18, type: "triangle" },
      { freq: 494, at: 0.9, dur: 0.6, gain: 0.16, type: "triangle" },
    ],
    noises: [{ filter: "highpass", freq: 3000, at: 0.7, dur: 0.04, gain: 0.2 }],
  },
  // Карту перевернули
  reveal: {
    noises: [{ filter: "bandpass", freq: 1800, to: 4200, dur: 0.11, gain: 0.45 }],
    tones: [{ freq: 520, at: 0.08, dur: 0.12, gain: 0.12, type: "triangle" }],
  },
  turn: {
    tones: [
      { freq: 587, dur: 0.35, gain: 0.3, type: "triangle" },
      { freq: 880, at: 0.14, dur: 0.55, gain: 0.3, type: "triangle" },
    ],
  },
  // Три удара по столу
  vote: {
    tones: [0, 0.2, 0.4].map((at) => ({ freq: 180, to: 90, at, dur: 0.13, gain: 0.4 })),
    noises: [0, 0.2, 0.4].map((at) => ({ filter: "bandpass" as const, freq: 1200, at, dur: 0.04, gain: 0.3 })),
  },
  // Дверь захлопнулась за одним
  exile: {
    tones: [...thud(0, 0.7).tones!, { freq: 311, to: 294, at: 0.35, dur: 0.5, gain: 0.14, type: "triangle" }, { freq: 233, to: 220, at: 0.65, dur: 0.8, gain: 0.14, type: "triangle" }],
    noises: thud(0, 0.7).noises,
  },
  // Далёкая сирена
  event: {
    tones: [
      { freq: 370, to: 494, dur: 0.4, gain: 0.16, type: "sawtooth" },
      { freq: 494, to: 370, at: 0.38, dur: 0.45, gain: 0.16, type: "sawtooth" },
    ],
  },
  power: {
    tones: [392, 494, 587, 784].map((freq, i) => ({ freq, at: i * 0.06, dur: 0.2, gain: 0.18, type: "triangle" as const })),
  },
  // Створка едет и встаёт на место
  doors: {
    noises: [{ filter: "lowpass", freq: 220, to: 480, dur: 1.3, gain: 0.7, rise: 0.5 }, ...thud(1.25, 0.8).noises!],
    tones: [...thud(1.25, 0.8).tones!, { freq: 82, at: 1.3, dur: 1.4, gain: 0.2, type: "triangle" }],
  },
  chapter: {
    noises: [{ filter: "bandpass", freq: 900, to: 2600, dur: 0.22, gain: 0.3, rise: 0.08 }],
    tones: [{ freq: 294, at: 0.15, dur: 0.7, gain: 0.16, type: "triangle" }, { freq: 440, at: 0.3, dur: 0.8, gain: 0.13, type: "triangle" }],
  },
  awards: {
    tones: [
      ...[392, 494, 587].map((freq, i) => ({ freq, at: i * 0.13, dur: 0.25, gain: 0.22, type: "triangle" as const })),
      ...[392, 587, 784].map((freq) => ({ freq, at: 0.42, dur: 1.1, gain: 0.15, type: "triangle" as const })),
    ],
  },
  hurry: { tones: [{ freq: 660, dur: 0.09, gain: 0.2, type: "triangle" }] },
  time: { tones: [{ freq: 330, dur: 0.22, gain: 0.28, type: "triangle" }, { freq: 262, at: 0.26, dur: 0.4, gain: 0.28, type: "triangle" }] },
  on: { tones: [{ freq: 523, dur: 0.12, gain: 0.2, type: "triangle" }, { freq: 784, at: 0.09, dur: 0.2, gain: 0.2, type: "triangle" }] },
};

/** Собирает звук в любом контексте, в том числе без колонок: так его проверяют. */
export function render(ctx: BaseAudioContext, cue: Cue, start = ctx.currentTime) {
  const master = ctx.createGain();
  master.gain.value = VOLUME;
  master.connect(ctx.destination);

  const envelope = (at: number, dur: number, gain: number, rise: number) => {
    const node = ctx.createGain();
    node.gain.setValueAtTime(0.0001, at);
    node.gain.exponentialRampToValueAtTime(gain, at + rise);
    node.gain.exponentialRampToValueAtTime(0.0001, at + dur);
    node.connect(master);
    return node;
  };

  const { tones = [], noises = [] } = RECIPES[cue];
  for (const { freq, to, at = 0, dur, gain, type = "sine" } of tones) {
    const wave = ctx.createOscillator();
    const from = start + at;
    wave.type = type;
    wave.frequency.setValueAtTime(freq, from);
    if (to) wave.frequency.exponentialRampToValueAtTime(to, from + dur);
    wave.connect(envelope(from, dur, gain, 0.008));
    wave.start(from);
    wave.stop(from + dur);
  }
  for (const { filter, freq, to, at = 0, dur, gain, rise = 0.004 } of noises) {
    const buffer = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * dur), ctx.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    const source = ctx.createBufferSource();
    const shape = ctx.createBiquadFilter();
    const from = start + at;
    source.buffer = buffer;
    shape.type = filter;
    shape.frequency.setValueAtTime(freq, from);
    if (to) shape.frequency.exponentialRampToValueAtTime(to, from + dur);
    source.connect(shape).connect(envelope(from, dur, gain, rise));
    source.start(from);
  }
}

// --- выключатель ---

let enabled: boolean | null = null;
const listeners = new Set<() => void>();

function isOn(): boolean {
  if (enabled === null) {
    try {
      enabled = localStorage.getItem(STORAGE_KEY) !== "off";
    } catch {
      enabled = true;
    }
  }
  return enabled;
}

export function setSound(on: boolean) {
  enabled = on;
  try {
    localStorage.setItem(STORAGE_KEY, on ? "on" : "off");
  } catch {
    // выбор подействует до перезагрузки
  }
  listeners.forEach((listener) => listener());
  if (on) play("on");
}

export function useSound(): boolean {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    isOn,
    () => true,
  );
}

// --- воспроизведение ---

let context: AudioContext | null = null;

/** Браузер разрешает звук только после касания. Вызывается на каждое: iOS усыпляет звук после звонка. */
export function unlockSound() {
  if (!isOn()) return;
  try {
    context ??= new AudioContext();
    if (context.state !== "running") void context.resume().catch(() => {});
  } catch {
    // звука в этом браузере нет, игра обойдётся
  }
}

export function play(cue: Cue) {
  if (!isOn()) return;
  if (cue === "on") unlockSound();
  // Пока звук спит, ничего не копим: иначе всё накопленное прозвучит разом
  if (!context || (context.state !== "running" && cue !== "on")) return;
  render(context, cue);
}
