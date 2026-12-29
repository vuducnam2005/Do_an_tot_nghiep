
export function validateEmailInputVi(raw: string): string | null {
  const cleaned = raw.trim().toLowerCase();
  if (!cleaned) {
    return null;
  }
  if (!/^[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,120}\.[a-z]{2,24}$/.test(cleaned)) {
    return "Email không đúng định dạng.";
  }
  return null;
}
