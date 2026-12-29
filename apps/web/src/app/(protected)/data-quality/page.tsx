import { redirect } from "next/navigation";

/** The screen is gone; old links and bookmarks land on the overview. */
export default function DataQualityPage(): never {
  redirect("/dashboard");
}
