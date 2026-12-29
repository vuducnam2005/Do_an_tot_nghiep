/** Two letters for an avatar: first and last word of the name, or the start of the user name. */
export function getUserInitials(
  displayName: string | null | undefined,
  username: string,
): string {
  const cleaned = (displayName ?? "").trim();
  if (cleaned) {
    const parts = cleaned.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    if (parts[0].length >= 2) {
      return parts[0].slice(0, 2).toUpperCase();
    }
  }
  const handle = username.trim();
  return handle.length >= 2 ? handle.slice(0, 2).toUpperCase() : "ND";
}
