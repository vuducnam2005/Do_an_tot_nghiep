export const ACCOUNT_PROFILE_UPDATED_EVENT = "rda:account-profile-updated";

export interface AccountProfileUpdateDetail {
  userId: number;
  display_name?: string;
  avatar_url?: string | null;
}

const latestPatchesByUserId = new Map<number, AccountProfileUpdateDetail>();

export function getLatestAccountProfilePatch(
  userId: number,
): AccountProfileUpdateDetail | null {
  return latestPatchesByUserId.get(userId) ?? null;
}

export function clearAccountProfilePatches(): void {
  latestPatchesByUserId.clear();
}

export function dispatchAccountProfileUpdated(
  detail: AccountProfileUpdateDetail,
): void {
  const prev = latestPatchesByUserId.get(detail.userId);
  const merged: AccountProfileUpdateDetail = {
    userId: detail.userId,
    display_name: detail.display_name ?? prev?.display_name,
    avatar_url:
      "avatar_url" in detail ? detail.avatar_url : prev?.avatar_url,
  };
  latestPatchesByUserId.set(detail.userId, merged);

  if (typeof window === "undefined") {
    return;
  }
  window.dispatchEvent(
    new CustomEvent<AccountProfileUpdateDetail>(ACCOUNT_PROFILE_UPDATED_EVENT, {
      detail: merged,
    }),
  );
}
