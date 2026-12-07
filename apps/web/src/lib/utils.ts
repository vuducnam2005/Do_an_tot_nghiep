import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

let clientActionSeq = 0;

export function createClientActionKey(prefix: string): string {
  clientActionSeq += 1;
  const rawUuid =
    typeof globalThis.crypto?.randomUUID === "function"
      ? globalThis.crypto.randomUUID().replace(/-/g, "").slice(0, 16)
      : `${Date.now()}_${clientActionSeq}`;
  return `${prefix}-${rawUuid}`.slice(0, 64);
}
