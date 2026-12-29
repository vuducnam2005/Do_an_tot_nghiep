import { redirect } from "next/navigation";

/** Unusual sales now arrive as alerts beside the other decisions. */
export default function AnomaliesPage() {
  redirect("/decisions?tab=inbox");
}
