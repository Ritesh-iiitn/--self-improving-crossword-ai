import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "—";
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(2)}s`;
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleTimeString([], {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return iso;
  }
}

export function personaLabel(id: string): string {
  switch (id) {
    case "sports_fan":
      return "Sports Enthusiast";
    case "entertainment_fan":
      return "Entertainment Enthusiast";
    case "current_affairs_fan":
      return "Current Affairs Enthusiast";
    default:
      return id.replace(/_/g, " ");
  }
}

export function topicLabel(topic: string): string {
  switch (topic.toLowerCase()) {
    case "sports":
      return "Sports";
    case "entertainment":
      return "Entertainment";
    case "current_affairs":
      return "Current Affairs";
    case "politics":
      return "Politics";
    case "business":
      return "Business";
    case "technology":
      return "Technology";
    default:
      return topic || "Other";
  }
}
