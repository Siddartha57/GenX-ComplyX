import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

/** Merge Tailwind class names (same helper shadcn/ui and Figma Make components expect). */
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
