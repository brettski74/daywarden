/** Asset Administration's pool pages: their addresses, and where their data lives. There is one set for each kind of pool. */

/** One kind of pool: parts of speech sentences, capitalisation sentences (S040.2), sentence type sentences (S051.2), or word problems (S050.7). */
export type PoolKind = {
  /** The pool list page, under the router's /parent base. */
  list: string;
  /** The pools' data, under /parent/api. */
  data: string;
  /** The list page's title, and what its crumb is called. */
  title: string;
  /** What a pool is called in sentences, such as "parts of speech pool". */
  noun: string;
  /** What a pool holds, as the list's column and a delete message name them: "sentence" or "problem". */
  item: string;
};

export const PARTS_POOLS: PoolKind = {
  list: "/assets/parts-of-speech-pools",
  data: "/parts-of-speech-pools",
  title: "Parts of Speech Pools",
  noun: "parts of speech pool",
  item: "sentence",
};
export const CAPITALISATION_POOLS: PoolKind = {
  list: "/assets/capitalisation-pools",
  data: "/capitalisation-pools",
  title: "Capitalisation Pools",
  noun: "capitalisation pool",
  item: "sentence",
};
export const SENTENCE_TYPE_POOLS: PoolKind = {
  list: "/assets/sentence-type-pools",
  data: "/sentence-type-pools",
  title: "Sentence Type Pools",
  noun: "sentence type pool",
  item: "sentence",
};
export const WORD_PROBLEM_POOLS: PoolKind = {
  list: "/assets/word-problem-pools",
  data: "/word-problem-pools",
  title: "Word Problem Pools",
  noun: "word problem pool",
  item: "problem",
};

/** The pool list page of parts of speech pools, under the router's /parent base. */
export const POOLS = PARTS_POOLS.list;
/** The parts of speech pools' data, under /parent/api. */
export const POOLS_DATA = PARTS_POOLS.data;

/** The kind of pool a page address belongs to. */
export function kindOf(pathname: string): PoolKind {
  if (pathname.includes("/word-problem-pools")) return WORD_PROBLEM_POOLS;
  if (pathname.includes("/sentence-type-pools")) return SENTENCE_TYPE_POOLS;
  return pathname.includes("/capitalisation-pools") ? CAPITALISATION_POOLS : PARTS_POOLS;
}

/** One pool in the list. ``level_of_difficulty`` is empty when the pool sets none. */
export type PoolEntry = { id: string; name: string; level_of_difficulty: string; sentences: number; problem?: string };

export function poolPath(id: string, kind: PoolKind = PARTS_POOLS): string {
  return `${kind.list}/${encodeURIComponent(id)}`;
}

export function poolData(id: string, kind: PoolKind = PARTS_POOLS): string {
  return `${kind.data}/${encodeURIComponent(id)}`;
}

/** What a pool page reports on the page it opens, such as the list after a delete. */
export type PoolReport = { message: string; warnings: string[] };
